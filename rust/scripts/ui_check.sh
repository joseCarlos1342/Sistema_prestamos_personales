#!/usr/bin/env bash
# Prepara una BD sintética, levanta el servidor Rust y ejecuta la validación
# visual en navegador real (Puppeteer/Chromium). No toca datos reales.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUST="$ROOT/rust"
OUT="${OUT_DIR:-/tmp/opencode/ui-check}"
DB="$OUT/database.sqlite"
PORT="${PORT:-18082}"
BASE="http://127.0.0.1:$PORT"
export APP_ENV="development"
export SECRET_KEY="clave-de-validacion-visual-suficientemente-larga-1234"
export DATABASE_PATH="$DB"
export BIND_ADDRESS="127.0.0.1:$PORT"
export STATIC_DIR="$RUST/crates/web/static"
export SESSION_COOKIE_SECURE=false

mkdir -p "$OUT"
rm -f "$DB" "$DB-wal" "$DB-shm"

cd "$RUST"
echo "· Creando usuarios de prueba..."
printf 'clave12345\n' | cargo run -q -p loan-cli -- --database "$DB" user create --username admin --bcrypt-cost 4
printf 'clave12345\n' | cargo run -q -p loan-cli -- --database "$DB" user create --username operador --bcrypt-cost 4

echo "· Levantando servidor en $BASE ..."
# Binario ya compilado: el trap mata al servidor real (no a un wrapper).
cargo build -q -p loan-web
"$RUST/target/debug/loan-web" >"$OUT/server.log" 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 80); do
  if curl -sf "$BASE/api/ping" >/dev/null; then break; fi
  sleep 0.25
done

JAR="$OUT/cookies.txt"
ORIGIN_HEADER="Origin: $BASE"
rm -f "$JAR"
curl -s -c "$JAR" -o /dev/null -H "$ORIGIN_HEADER" -d 'username=admin&password=clave12345' "$BASE/login"

seed_loan() { # cliente monto interes fecha [cuotas] [vencimiento]
  curl -s -b "$JAR" -o /dev/null -H "$ORIGIN_HEADER" -d "nombre_cliente=$1&monto=$2&interes=$3&fecha=$4&cuotas=${5:-12}&frecuencia=mensual&fecha_vencimiento=${6:-}" "$BASE/prestamos/nuevo"
}
seed_payment() { # prestamo_id monto fecha
  local html key
  html=$(curl -s -b "$JAR" -H "$ORIGIN_HEADER" -d "monto=$2&fecha=$3&observaciones=" "$BASE/prestamos/$1/abonos")
  key=$(printf '%s' "$html" | grep -o 'name="idempotency_key" value="[^"]*"' | sed 's/.*value="//; s/"$//')
  curl -s -b "$JAR" -o /dev/null -H "$ORIGIN_HEADER" -d "monto=$2&fecha=$3&observaciones=&idempotency_key=$key" "$BASE/prestamos/$1/abonos/confirmar"
}

echo "· Sembrando datos sintéticos..."
seed_loan "Ana Perez"   1500 3   2025-11-01 12 2025-12-01
seed_loan "Beto Ruiz"    800 2.5 2026-11-01  6 2026-12-01
seed_loan "Carla Gomez" 2500 4   2026-10-01 10 2026-11-01
seed_loan "David Mora"   600 3   2026-12-01  4 2027-01-01
seed_loan "Elena Rios"  1200 3.5 2026-08-01  8 2026-09-01
seed_payment 1 300 2025-11-15
seed_payment 2 100 2026-11-15
seed_payment 3 500 2026-10-20
curl -s -b "$JAR" -o /dev/null -H "$ORIGIN_HEADER" -d "fecha=$(date +%F)&tipo=EGRESO&concepto=Gasto%20operativo&monto=120" "$BASE/flujo_caja/movimiento"
cargo run -q -p loan-cli -- --database "$DB" client sync >/dev/null

echo "· Ejecutando validación en navegador..."
cd "$ROOT"
BASE_URL="$BASE" USER_NAME=admin USER_PASS=clave12345 OUT_DIR="$OUT" \
  CHROME="${CHROME:-/usr/bin/chromium}" THEME="${THEME:-light}" node rust/scripts/ui_check.mjs

kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true
echo "· Capturas e informe en $OUT"
