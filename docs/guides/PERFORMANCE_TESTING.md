# Pruebas de rendimiento

## Preparar una base E2E

No uses `database.sqlite` para benchmarks. Genera una base temporal:

```bash
PERF_ADMIN_PASSWORD='una-clave-local-de-12-o-mas' \
python scripts/seed_performance.py \
  --database /tmp/opencode/perf-medium.sqlite \
  --profile medium \
  --reset
```

El perfil `medium` crea 10.000 clientes, 30.000 préstamos, 90.000 abonos y
30.000 movimientos. El usuario creado es `perf_admin` salvo que se indique
`PERF_ADMIN_USERNAME`.

## Benchmark de backend

```bash
FLASK_ENV=performance \
DATABASE_PATH=/tmp/opencode/perf-medium.sqlite \
PERF_ADMIN_PASSWORD='una-clave-local-de-12-o-mas' \
python scripts/benchmark_routes.py --runs 3
```

El benchmark reporta status HTTP, p50, p95, tiempo SQL y bytes de respuesta.
Los logs y bases de datos temporales deben permanecer fuera del repositorio.

## Lighthouse CI autenticado

Instala las herramientas Node en el entorno de rendimiento:

```bash
npm install --save-dev @lhci/cli puppeteer
```

Arranca la aplicación con `FLASK_ENV=performance`, `USE_BUNDLES=True` y una
base sembrada. Después ejecuta:

```bash
PERF_BASE_URL=http://127.0.0.1:5000 \
PERF_ADMIN_PASSWORD='una-clave-local-de-12-o-mas' \
npx lhci autorun --config=lighthouserc.cjs
```

Los reportes se escriben en `reports/lighthouse/` y no deben publicarse porque
pueden contener capturas y datos de sesión.

## Open Graph

OpenGraph necesita una URL pública. No puede inspeccionar `localhost`. Usa un
staging sanitizado sin datos financieros reales y revisa allí:

- `og:title`
- `og:description`
- `og:url`
- `og:image` absoluta de 1200x630
- Twitter Card

Las rutas privadas de la aplicación deben permanecer `noindex,nofollow`.
