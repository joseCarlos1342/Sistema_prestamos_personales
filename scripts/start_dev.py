#!/usr/bin/env python3
"""Inicia el entorno Flask de desarrollo con verificaciones automáticas."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterable
from urllib.error import URLError
from urllib.request import urlopen

import psutil


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5000
STARTUP_TIMEOUT_SECONDS = 15
DEV_SECRET_KEY = "local-only-secret-key-change-me-32chars"


class DevLauncherError(RuntimeError):
    """Error controlado durante el arranque del entorno local."""


def project_root() -> Path:
    """Devuelve la raíz del proyecto a partir de la ubicación del script."""
    return Path(__file__).resolve().parents[1]


def parse_port(value: str) -> int:
    """Convierte y valida un puerto TCP."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("El puerto debe ser un entero") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("El puerto debe estar entre 1 y 65535")
    return port


def listener_pids(port: int) -> list[int]:
    """Obtiene los procesos que escuchan en el puerto indicado."""
    try:
        connections = psutil.net_connections(kind="tcp")
    except psutil.Error as exc:
        raise DevLauncherError(
            f"No se pudo inspeccionar el puerto {port}: {exc}"
        ) from exc

    pids = {
        connection.pid
        for connection in connections
        if connection.status == psutil.CONN_LISTEN
        and connection.laddr
        and connection.laddr.port == port
        and connection.pid
    }
    return sorted(pids)


def process_description(pid: int) -> str:
    """Describe un proceso sin hacer fallar el lanzador si ya terminó."""
    try:
        command = " ".join(psutil.Process(pid).cmdline())
    except (psutil.Error, OSError):
        command = "comando no disponible"
    return f"PID {pid} ({command})"


def stop_processes(pids: Iterable[int]) -> None:
    """Termina procesos que ocupan el puerto y fuerza los que no responden."""
    processes = []
    for pid in pids:
        if pid == os.getpid():
            continue
        try:
            process = psutil.Process(pid)
            process.terminate()
            processes.append(process)
            print(f"[dev] Deteniendo {process_description(pid)}")
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            raise DevLauncherError(
                f"No se pudo detener el proceso que ocupa el puerto: PID {pid}: {exc}"
            ) from exc

    if not processes:
        return

    _, alive = psutil.wait_procs(processes, timeout=3)
    for process in alive:
        try:
            print(f"[dev] Forzando cierre de PID {process.pid}")
            process.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            raise DevLauncherError(
                f"No se pudo cerrar el proceso PID {process.pid}: {exc}"
            ) from exc

    _, still_alive = psutil.wait_procs(alive, timeout=3)
    if still_alive:
        pids_alive = ", ".join(str(process.pid) for process in still_alive)
        raise DevLauncherError(
            f"Estos procesos siguen ocupando el puerto: {pids_alive}"
        )


def ensure_port_available(port: int, kill_existing: bool) -> None:
    """Libera el puerto o informa claramente por qué no puede hacerlo."""
    pids = listener_pids(port)
    if not pids:
        return
    descriptions = ", ".join(process_description(pid) for pid in pids)
    if not kill_existing:
        raise DevLauncherError(f"El puerto {port} está ocupado por {descriptions}")
    print(f"[dev] Puerto {port} ocupado por {descriptions}")
    stop_processes(pids)
    if listener_pids(port):
        raise DevLauncherError(
            f"El puerto {port} continúa ocupado después de limpiarlo"
        )


def ensure_project_ready(root: Path, python_executable: Path) -> None:
    """Comprueba los prerrequisitos mínimos antes de iniciar Flask."""
    if not python_executable.is_file():
        raise DevLauncherError(
            f"No existe el intérprete del entorno virtual: {python_executable}"
        )
    if not (root / "app.py").is_file():
        raise DevLauncherError(f"No se encontró app.py en {root}")
    if not (root / "database.sqlite").is_file():
        print("[dev] database.sqlite no existe; Flask intentará inicializarla.")

    dependency_check = subprocess.run(
        [
            str(python_executable),
            "-c",
            "import flask, flask_compress, flask_wtf, cachelib, psutil",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if dependency_check.returncode != 0:
        details = dependency_check.stderr.strip() or dependency_check.stdout.strip()
        raise DevLauncherError(
            "Faltan dependencias del entorno virtual. "
            f"Ejecuta: {python_executable} -m pip install -r "
            f"requirements.txt\n{details}"
        )

    pip_check = subprocess.run(
        [str(python_executable), "-m", "pip", "check"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if pip_check.returncode != 0:
        details = pip_check.stdout.strip() or pip_check.stderr.strip()
        raise DevLauncherError(f"Dependencias incompatibles:\n{details}")


def server_is_ready(host: str, port: int) -> bool:
    """Comprueba el endpoint de salud sin depender del login."""
    try:
        with urlopen(f"http://{host}:{port}/api/ping", timeout=2) as response:
            return 200 <= response.status < 300
    except (OSError, URLError):
        return False


def wait_for_server(process: subprocess.Popen, host: str, port: int) -> None:
    """Espera a que Flask responda o muestra el fallo de arranque."""
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if server_is_ready(host, port):
            return
        if process.poll() is not None:
            raise DevLauncherError(
                f"Flask terminó durante el arranque con código {process.returncode}"
            )
        time.sleep(0.25)
    raise DevLauncherError(
        f"Flask no respondió en {STARTUP_TIMEOUT_SECONDS} segundos. "
        "Revisa logs/dev-server.log."
    )


def build_environment(host: str, port: int) -> dict[str, str]:
    """Construye variables explícitas para el proceso de desarrollo."""
    environment = os.environ.copy()
    environment.update(
        {
            "FLASK_ENV": "development",
            "DEBUG": "true",
            "HOST": host,
            "PORT": str(port),
        }
    )
    environment.setdefault("SECRET_KEY", DEV_SECRET_KEY)
    return environment


def launch(args: argparse.Namespace) -> int:
    """Ejecuta el flujo completo de preparación y arranque."""
    root = project_root()
    python_executable = root / ".venv" / "bin" / "python"
    ensure_project_ready(root, python_executable)
    ensure_port_available(args.port, kill_existing=not args.no_kill)

    log_path = root / "logs" / "dev-server.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    environment = build_environment(args.host, args.port)
    command = [str(python_executable), "app.py"]

    if args.foreground:
        print(f"[dev] Ejecutando en primer plano: http://{args.host}:{args.port}")
        return subprocess.call(command, cwd=root, env=environment)

    with log_path.open("a", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=root,
            env=environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    try:
        wait_for_server(process, args.host, args.port)
    except DevLauncherError:
        if process.poll() is None:
            process.terminate()
        raise

    print("[dev] Entorno listo")
    print(f"[dev] URL: http://{args.host}:{args.port}")
    print(f"[dev] Login: http://{args.host}:{args.port}/auth/login")
    print(f"[dev] PID: {process.pid}")
    print(f"[dev] Logs: {log_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construye la interfaz de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Inicia el entorno Flask dev y libera el puerto si es necesario."
    )
    parser.add_argument(
        "--host", default=DEFAULT_HOST, help="Host local (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port",
        type=parse_port,
        default=DEFAULT_PORT,
        help="Puerto TCP (default: 5000)",
    )
    parser.add_argument(
        "--no-kill",
        action="store_true",
        help="No detener el proceso que ya ocupa el puerto",
    )
    parser.add_argument(
        "--foreground",
        action="store_true",
        help="Ejecutar Flask en primer plano",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del lanzador."""
    args = build_parser().parse_args(argv)
    try:
        return launch(args)
    except DevLauncherError as error:
        print(f"[dev] ERROR: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[dev] Arranque cancelado")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
