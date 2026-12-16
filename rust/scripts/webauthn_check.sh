#!/usr/bin/env bash
# Verifica el acceso con huella (WebAuthn) en un navegador real con el
# autenticador virtual de Chromium contra el servidor Rust y una BD temporal.
# No toca datos reales. Requiere puppeteer (node_modules del proyecto).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUST="$ROOT/rust"
OUT="${OUT_DIR:-/tmp/opencode/webauthn-check}"
DB="$OUT/database.sqlite"
PORT="${PORT:-18083}"
# WebAuthn exige un origen seguro: localhost lo es (HTTP en 127.0.0.1 no).
BASE="http://localhost:$PORT"
export APP_ENV="development"
export SECRET_KEY="clave-de-verificacion-webauthn-suficientemente-larga-1234"
export DATABASE_PATH="$DB"
export BIND_ADDRESS="127.0.0.1:$PORT"
export STATIC_DIR="$RUST/crates/web/static"
export SESSION_COOKIE_SECURE=false
export WEBAUTHN_ORIGIN="$BASE"
export WEBAUTHN_RP_ID="localhost"
# Ventana mínima de bloqueo: la prueba espera ~65 s de inactividad.
export PASSKEY_LOCK_MINUTES=1
export REQUIRE_2FA=false

mkdir -p "$OUT"
rm -f "$DB" "$DB-wal" "$DB-shm"

cd "$RUST"
echo "· Creando usuario de prueba..."
printf 'clave123456789\n' | cargo run -q -p loan-cli -- --database "$DB" user create --username admin --admin --bcrypt-cost 4

echo "· Levantando servidor en $BASE ..."
cargo build -q -p loan-web
"$RUST/target/debug/loan-web" >"$OUT/server.log" 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 80); do
  if curl -sf "http://127.0.0.1:$PORT/api/ping" >/dev/null; then break; fi
  sleep 0.25
done

echo "· Ejecutando la ceremonia WebAuthn en Chromium..."
cd "$ROOT"
WEBAUTHN_TEST_DB="$DB" BASE_URL="$BASE" APP_USER=admin APP_PASSWORD=clave123456789 \
  CHROME="${CHROME:-/usr/bin/chromium}" node rust/scripts/webauthn_check.mjs

kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true
echo "· Registro del servidor en $OUT/server.log"
