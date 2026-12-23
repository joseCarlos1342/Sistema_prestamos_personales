#!/usr/bin/env bash
# Configura de forma segura las variables de visión IA (SubQ Savant) en
# `/etc/loan/loan.env` del VPS sin pasar la API key por chat, historial de bash,
# argumentos de proceso (`ps`) ni archivos del repositorio.
#
# Uso:
#   ./rust/scripts/configure_vision_vps.sh
#
# Variables opcionales para saltar preguntas de conexión:
#   LOAN_VPS_HOST=mi-servidor.ejemplo.com
#   LOAN_VPS_USER=mesaops
#   LOAN_SSH_KEY=~/.ssh/id_ed25519_vps_new_20260423
set -euo pipefail

ENV_FILE="${LOAN_ENV_FILE:-/etc/loan/loan.env}"
VPS_USER="${LOAN_VPS_USER:-mesaops}"
VPS_HOST="${LOAN_VPS_HOST:-}"
SSH_KEY="${LOAN_SSH_KEY:-$HOME/.ssh/id_ed25519_vps_new_20260423}"

echo "=== Configuración segura de IA de comprobantes (SubQ Savant) ==="
echo "La clave se lee de forma oculta y se envía solo por stdin cifrado (SSH)."
echo

if [[ -z "$VPS_HOST" ]]; then
  read -rp "Host o IP del VPS: " VPS_HOST
fi
VPS_HOST="${VPS_HOST// /}"
if [[ -z "$VPS_HOST" ]]; then
  echo "error: debes indicar el host o IP del VPS." >&2
  exit 1
fi

if [[ ! -f "$SSH_KEY" ]]; then
  read -rp "Ruta a tu llave SSH privada [$SSH_KEY]: " custom_key
  if [[ -n "$custom_key" ]]; then
    SSH_KEY="${custom_key/#\~/$HOME}"
  fi
fi
if [[ ! -f "$SSH_KEY" ]]; then
  echo "error: no se encontró la llave SSH en $SSH_KEY" >&2
  exit 1
fi

read -rsp "Pega tu SUBQ_API_KEY (entrada oculta): " SUBQ_API_KEY
echo
SUBQ_API_KEY="${SUBQ_API_KEY//$'\r'/}"
if [[ -z "$SUBQ_API_KEY" ]]; then
  echo "error: SUBQ_API_KEY no puede estar vacía." >&2
  exit 1
fi
if [[ "$SUBQ_API_KEY" == *$'\n'* ]]; then
  echo "error: la clave no puede contener saltos de línea." >&2
  exit 1
fi

read -rp "Modelo de visión [subq-savant-1.5]: " VISION_MODEL
VISION_MODEL="${VISION_MODEL:-subq-savant-1.5}"

read -rp "Destinatario esperado (tu número Nequi o nombre, opcional): " EXPECTED_RECIPIENT

echo
echo "· Verificando la clave contra https://api.subq.ai/v1/models ..."
export SUBQ_API_KEY VISION_MODEL EXPECTED_RECIPIENT
python3 - <<'PY'
import json, os, sys, urllib.error, urllib.request

key = os.environ["SUBQ_API_KEY"]
model = os.environ["VISION_MODEL"]
req = urllib.request.Request(
    "https://api.subq.ai/v1/models",
    headers={"Authorization": f"Bearer {key}"},
)
try:
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode())
except urllib.error.HTTPError as err:
    print(f"error: SubQ rechazó la clave (HTTP {err.code}). Verifica que esté activa.", file=sys.stderr)
    sys.exit(1)
except Exception as err:
    print(f"error: no se pudo contactar a api.subq.ai ({err}).", file=sys.stderr)
    sys.exit(1)

ids = [m.get("id", "") for m in payload.get("data", [])]
if not ids:
    print("error: la cuenta respondió sin modelos habilitados.", file=sys.stderr)
    sys.exit(1)
if model not in ids:
    print(f"aviso: el modelo '{model}' no figura en {ids}; revisa el nombre antes de continuar.", file=sys.stderr)
    sys.exit(1)
print(f"  OK: clave válida y modelo '{model}' disponible ({len(ids)} modelos activos).")
PY

echo "· Actualizando $ENV_FILE en ${VPS_USER}@${VPS_HOST} (preservando permisos 600) ..."
python3 - <<'PY' | ssh -i "$SSH_KEY" -o ConnectTimeout=15 "${VPS_USER}@${VPS_HOST}" "sudo python3 - '$ENV_FILE'"
import json, os, sys

# Emite un payload JSON por stdin hacia el VPS (nunca en argumentos CLI).
data = {
    "UPLOADS_DIR": "/var/lib/loan/comprobantes",
    "SUBQ_API_KEY": os.environ["SUBQ_API_KEY"],
    "VISION_MODEL": os.environ["VISION_MODEL"],
    "EXPECTED_RECIPIENT": os.environ.get("EXPECTED_RECIPIENT", "").strip(),
}
remote_script = r'''
import json, os, stat, sys, tempfile

env_path = sys.argv[1]
updates = json.load(sys.stdin)

st = os.stat(env_path)
with open(env_path, "r", encoding="utf-8") as f:
    lines = f.read().splitlines()

keys = list(updates.keys())
seen = set()
out = []
for line in lines:
    stripped = line.strip()
    matched = None
    if stripped and not stripped.startswith("#") and "=" in stripped:
        k = stripped.split("=", 1)[0].strip()
        if k in updates:
            matched = k
    if matched is not None:
        if matched not in seen:
            out.append(f"{matched}={updates[matched]}")
            seen.add(matched)
    else:
        out.append(line)

missing = [k for k in keys if k not in seen]
if missing:
    if out and out[-1].strip():
        out.append("")
    out.append("# Comprobantes IA (SubQ Savant)")
    for k in missing:
        out.append(f"{k}={updates[k]}")

content = "\n".join(out) + "\n"
parent = os.path.dirname(env_path) or "."
fd, tmp_path = tempfile.mkstemp(prefix=".loan.env.", dir=parent)
try:
    os.fchmod(fd, stat.S_IMODE(st.st_mode))
    with os.fdopen(fd, "w", encoding="utf-8") as tmp:
        tmp.write(content)
    os.chown(tmp_path, st.st_uid, st.st_gid)
    os.replace(tmp_path, env_path)
except Exception:
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
    raise

print("OK: variables actualizadas en", env_path)
print("Claves presentes (sin valores):", ", ".join(k for k in keys if updates[k]))
'''
# Enviamos primero el script? No: el comando remoto ejecuta python3 - sobre stdin.
# Mejor: este bloque imprime un script python autocontenido con los datos serializados
# únicamente en el stream cifrado de SSH stdin (sin tocar discos locales).
print("import json, os, stat, sys, tempfile")
print(f"updates = json.loads({json.dumps(json.dumps(data))})")
print("env_path = sys.argv[1]")
print(remote_script.split("updates = json.load(sys.stdin)\n", 1)[1])
PY

unset SUBQ_API_KEY

echo
echo "Listo. Las variables quedaron guardadas en $ENV_FILE con permisos intactos."
echo "Cuando despleguemos feat/smart-scoring-v2 y reiniciemos loan-web, la IA quedará activa automáticamente."
