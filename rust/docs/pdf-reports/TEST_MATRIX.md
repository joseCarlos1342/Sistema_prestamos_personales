# Matriz de pruebas del sistema documental PDF

## Suite automatizada ejecutada

| Nivel | Comando | Resultado |
|---|---|---|
| Pruebas unitarias de informes (`loan-app`) | `cargo test -p loan-app reports::` | 17 passed, 0 failed |
| Suite completa del workspace (6 crates) | `cargo test --workspace` | 100 % passed (incl. 101 pruebas HTTP en `loan-web`) |
| Análisis estático | `cargo clippy --workspace --all-targets -- -D warnings` | 0 advertencias, 0 errores |
| Formato | `cargo fmt --all -- --check` | Limpio |
| Auditoría de dependencias y licencias | `cargo deny check` | `advisories ok, bans ok, licenses ok, sources ok` |

## Cobertura funcional y de regresión

| Caso probado | Ubicación | Qué valida |
|---|---|---|
| Formateo es-CO y negativos | `reports::format::tests` | `$1.234,50`, `-$3.350.000,00`, fechas en español, suma exacta `100,0 %` |
| Simulación lineal y francesa | `reports::documents::simulation::tests` | Invariantes `Σ capital + Σ interés = total`, saldo final `$0,00`, etiqueta "Cuota fija" solo en francés, paginación 360 cuotas (>5 páginas) |
| Estado de cuenta | `reports::documents::statement::tests` | Desembolso inicial, notas, totales de columnas, 1 página |
| Comprobante de abono | `reports::documents::receipt::tests` | Ajuste en 1 hoja, saldo histórico reconstruido, desglose |
| Privacidad externo vs. interno | `reports::documents::client::tests` | Ausencia total de puntaje/riesgo/límite/notas en externo; presencia y aviso confidencial en interno |
| Refinanciamiento y consolidación | `reports::documents::{refinancing,consolidation}::tests` | Etiqueta "PROPUESTA INFORMATIVA" en propuestas; comprobantes con referencias trazables |
| Actividad financiera y riesgo | `reports::documents::{activity,risk}::tests` | Flujo neto sin doble contabilización; ordenamiento por riesgo |
| Integración HTTP completa (17 PDFs) | `crates/web/tests/http.rs` (`pdf_samples_are_valid_and_optionally_saved`) | `%PDF`, parseables con `lopdf`, `Content-Type: application/pdf`, `Cache-Control: no-store, private`, no mutación de BD en propuestas, `404` en IDOR de abono ajeno, `400` en fechas invertidas, `303` sin sesión |

## Casos borde validados

- 0 registros (cartera vacía filtrada, sin pagos recientes, semanas sin vencimientos).
- 360 cuotas (documento multipágina con cabeceras repetidas y totales cohesivos).
- Caracteres españoles (`áéíóúñÁÉÍÓÚÑ`, `«»`, `—`).
- Importes negativos (`-$3.350.000,00`) y valores elevados (millones de COP).
- Préstamos al día, en mora prolongada (>1000 días) y finalizados.
- Comprobantes históricos antiguos y rechazo de abonos de otro préstamo.
