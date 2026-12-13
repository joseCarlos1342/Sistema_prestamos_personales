# TEST MATRIX — Inventario de pruebas

> 470 pruebas Rust en verde (2026-12-12) + 89 pruebas Python originales de
> línea base. `cargo test --workspace` / `pytest tests/`.
> Además: `rust/scripts/ui_check.sh` (UI real con Puppeteer/axe) y
> `rust/scripts/webauthn_check.sh` (ceremonia WebAuthn real con autenticador
> virtual de Chromium).

## Dominio (`crates/domain`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`money`, `dates`, `financial`, `amortization`, `validators`, `entities`, `risk`, `totp`) | Redondeo monetario HALF_UP, aritmética de fechas con recorte de fin de mes, devengo de interés por tramos, distribución de abonos, condonaciones, tablas lineal/francesa, validadores, clasificación de riesgo, TOTP contra vectores RFC 6238, base32. |
| `tests/golden_financial.rs` | **1.100 casos diferenciales** contra el Python original (semilla fija): 300 interés, 200 mora, 100 suma de meses, 100 cuota fija, 100 amortización, 100 pago lineal, 100 plan total, 100 períodos. Igualdad numérica exacta. |

## Persistencia (`crates/storage`)

| Suite | Qué verifica |
|---|---|
| Unitarias | Conversión REAL→dinero exacta en ida y vuelta, fechas TEXT con y sin hora, migraciones idempotentes con checksum, esquema base. |
| `tests/integration.rs` | CRUD de préstamos, filtros/orden, condonaciones optimistas, abonos y totales, carga por lote, clientes/puntajes/historial, configuración y logs, foreign keys, y **compatibilidad con copia temporal de la BD histórica real**. |

## Aplicación (`crates/app`)

| Suite | Qué verifica |
|---|---|
| Unitarias (`loan_service`, `payment_service`, `client_service`, `dashboard_service`, `report_service`, `format`, `normalization`) | Validación y normalización, edición bloqueada con abonos, anulación auditada atómica, borrado protegido, previsualización/registro/reversión de abonos, idempotencia, formato monetario, clientes y métricas del dashboard; PDFs válidos con texto extraíble, importes, paginación y documentos largos. |
| `tests/consolidation.rs` | Consolidación y refinanciamiento completos con asientos, estados, historial y reversión; rechazos de entradas inválidas. |
| `tests/risk.rs` | Evaluación activa/liquidada/inexistente, mora degrada el score, recálculo persistente con historial, límite de crédito. |
| `tests/statistics.rs` | KPIs, ganancias detalladas y extras, alertas próximas/vencidas, rotación, tops, comparativa, deudores, KPIs de alertas y proyección. |
| `tests/cashflow.rs` | Saldo de caja, proyección con cuotas/vencimientos, probabilidades, alertas, resumen, agrupación semanal, capacidad de préstamo, movimientos y alertas persistidas. |

## Web (`crates/web`)

| Suite | Qué verifica |
|---|---|
| Unitarias | Sesiones (alta/expiración idle y absoluta/revocación), bloqueo de cuenta, rate limit, cookies, tokens, bcrypt señuelo, 2FA (v2/heredado/plano, códigos de respaldo, RFC), configuración fail-closed, errores HTTP seguros, plantillas, middleware de cookies, desafíos WebAuthn (un solo uso, ligados al usuario, expiración), rate limit de desbloqueo y validación de `next` local. |
| `tests/http.rs` | Login/logout, páginas protegidas, cookie forjada, CSRF por origen, ping con BD, alta de préstamo, detalle, previsualización y confirmación idempotente de abono, errores de formulario, clientes y puntaje, flujo 2FA completo (setup + login en dos pasos + consumo de código de respaldo), administración con rol (admin 200 / operador 403 / anónimo redirect), revocación de sesiones, panel de riesgo, flujo de caja con movimientos y configuración, consolidación completa con reversión, refinanciamiento completo con reversión, calendario y alertas, endpoints PWA. **Acceso con huella:** bloqueo tras inactividad (con huellas registradas), desbloqueo con contraseña (correcta/incorrecta), 401 JSON en APIs con sesión bloqueada, sin bloqueo si no hay huellas, gestión en `/cuenta/huella` deshabilitada sin `WEBAUTHN_ORIGIN`, borrado de huella solo con contraseña correcta y rechazo de desafíos inválidos. |

## CLI (`crates/cli`)

| Suite | Qué verifica |
|---|---|
| Unitarias | Backups: alta/listado/verificación/restauración atómica/borrado/retención, rechazo de path traversal, clave incorrecta, prioridad de claves y derivación heredada. Mantenimiento diario con limpieza. Comandos de BD. Dropbox con servidor HTTP local (token refresh, subida, verificación). |

## Frontend

| Suite | Qué verifica |
|---|---|
| `scripts/ui_check.sh` | Capturas en Chromium real de todas las páginas y anchos, sin desbordamientos, controles sin etiqueta ni violaciones axe-core. |
| `scripts/webauthn_check.sh` | Ceremonia WebAuthn completa con el autenticador virtual de Chromium: login, registro de huella, bloqueo tras inactividad, desbloqueo con huella y acceso inmediato posterior sin volver a pedirla. |
