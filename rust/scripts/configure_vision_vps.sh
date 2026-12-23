#!/usr/bin/env bash
# Configura de forma segura las variables de visión IA (SubQ Savant) en
# `/etc/loan/loan.env` del VPS sin pasar la API key por chat, historial de bash,
# argumentos de proceso (`ps`) ni archivos del repositorio.
#
# La validación contra `https://api.subq.ai/v1/models` se ejecuta directamente
# desde el VPS por SSH (evita cortes de DNS locales y verifica salida a internet
# del propio servidor) antes de escribir `/etc/loan/loan.env`.
#
# Uso:
#   LOAN_VPS_HOST=157.254.174.232 ~/Documents/Paginas_web/Sistema_prestamos_personales/rust/scripts/configure_vision_vps.sh
set -euo pipefail

ENV_FILE="${LOAN_ENV_FILE:-/etc/loan/loan.env}"
VPS_USER="${LOAN_VPS_USER:-mesaops}"
VPS_HOST="${LOAN_VPS_HOST:-}"
SSH_KEY="${LOAN_SSH_KEY:-$HOME/.ssh/id_ed25519_vps_new_20260423}"

echo "=== Configuración segura de IA de comprobantes (SubQ Savant) ==="
echo "La clave se lee de forma oculta y se valida + guarda por SSH cifrado."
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
SUBQ_API_KEY="$(printf '%s' "$SUBQ_API_KEY" | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
if [[ -z "$SUBQ_API_KEY" ]]; then
  echo "error: SUBQ_API_KEY no puede estar vacía." >&2
  exit 1
fi
if [[ "$SUBQ_API_KEY" == *$'\n'* ]]; then
  echo "error: la clave no puede contener saltos de línea." >&2
  exit 1
fi

read -rp "Modelo de visión [subq-savant-1.5]: " VISION_MODEL
VISION_MODEL="$(printf '%s' "$VISION_MODEL" | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
VISION_MODEL="${VISION_MODEL:-subq-savant-1.5}"

read -rp "Destinatario esperado (tu número Nequi o nombre, opcional): " EXPECTED_RECIPIENT
EXPECTED_RECIPIENT="$(printf '%s' "$EXPECTED_RECIPIENT" | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"

echo
echo "· Validando clave y guardando $ENV_FILE desde ${VPS_USER}@${VPS_HOST} ..."
export SUBQ_API_KEY VISION_MODEL EXPECTED_RECIPIENT
python3 - <<'PY' | ssh -i "$SSH_KEY" -o ConnectTimeout=15 "${VPS_USER}@${VPS_HOST}" "sudo python3 - '$ENV_FILE'"
import json, os

data = {
    "UPLOADS_DIR": "/var/lib/loan/comprobantes",
    "SUBQ_API_KEY": os.environ["SUBQ_API_KEY"],
    "VISION_MODEL": os.environ["VISION_MODEL"],
    "EXPECTED_RECIPIENT": os.environ.get("EXPECTED_RECIPIENT", "").strip(),
}

remote_body = r'''
import json, os, stat, sys, tempfile, time, urllib.error, urllib.request

env_path = sys.argv[1]
key = updates["SUBQ_API_KEY"]
model = updates["VISION_MODEL"]

# 1. Validar la clave desde el propio VPS (hasta 3 intentos ante red lenta).
last_err = None
payload = None
for attempt in range(3):
    try:
        req = urllib.request.Request(
            "https://api.subq.ai/v1/models",
            headers={"Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode())
            break
    except urllib.error.HTTPError as err:
        print(f"error: SubQ rechazó la clave (HTTP {err.code}). Verifica que esté activa.", file=sys.stderr)
        sys.exit(1)
    except Exception as err:
        last_err = err
        if attempt < 2:
            time.sleep(2)
if payload is None:
    print(f"error: el VPS no pudo contactar a api.subq.ai ({last_err}).", file=sys.stderr)
    sys.exit(1)

ids = [m.get("id", "") for m in payload.get("data", [])]
if not ids:
    print("error: la cuenta respondió sin modelos habilitados.", file=sys.stderr)
    sys.exit(1)
if model not in ids:
    print(f"error: el modelo '{model}' no figura en los modelos habilitados: {ids}", file=sys.stderr)
    sys.exit(1)
print(f"  OK: clave verificada desde el VPS y modelo '{model}' activo ({len(ids)} modelos).")

# 2. Actualizar /etc/loan/loan.env de forma atómica preservando permisos 600 y dueño.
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

print("  OK: variables actualizadas en", env_path)
print("  Claves configuradas (sin valores):", ", ".join(k for k in keys if updates[k]))
'''
print("import json")
print(f"updates = json.loads({json.dumps(json.dumps(data))})")
print(remote_body)
PY

unset SUBQ_API_KEY

echo
echo "Listo. Las variables quedaron guardadas en $ENV_FILE con permisos intactos."
echo "Cuando despleguemos feat/smart-scoring-v2 y reiniciemos loan-web, la IA quedará activa automáticamente."
