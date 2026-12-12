# 06 · Testing y cobertura

**Medición propia en HEAD (`b06973b`), 2026-12-11:** `cargo test --locked --workspace` y `cargo llvm-cov` + informe `lcov` agregado (LF/LH).

## 1. Inventario de las 450 pruebas

| Crate | Unitarias (`src/`) | Integración (`tests/`) | Total |
|---|---:|---:|---:|
| loan-domain | 70 | 14 (8 doradas + 6 property) | 84 |
| loan-storage | 13 | 25 | 38 |
| loan-app | 61 | 61 (consolidación 24, cashflow 19, estadísticas 11, riesgo 5, saldos dorados 2) | 122 |
| loan-backup | 12 | 0 | 12 |
| loan-web | 60 | 100 HTTP | 160 |
| loan-cli | 18 | 16 | 34 |
| Doc-tests | 0 | 0 | 0 |
| **Total** | **234** | **216** | **450** |

0 fallidas, 0 ignoradas, 0 omitidas.

Por naturaleza: 100 HTTP de integración, 10 tests diferenciales contra Python (8 dorados + 2 de saldos/previews), 6 property-based (`proptest`, solo dominio), 4 de concurrencia/carreras, ~42 unitarias y ~50 HTTP con semántica de seguridad. **0 E2E de navegador en la suite, 0 visuales, 0 de accesibilidad automatizados, 0 fuzz, 0 mutation testing.**

## 2. Cobertura

| Métrica | Medida en HEAD | Documentada (`COVERAGE.md`) |
|---|---:|---:|
| Líneas | **95,92 %** (16.864 / 17.582) | 94,11 % |
| Funciones | **95,86 %** (1.598 / 1.667) | 98,21 % |
| Regiones | **91,76 %** (18.649 / 20.324) | 98,67 % |
| Ramas | **0 % medidas** (`BRF:0`/`BRH:0`) | "herramienta sin soporte" |

El 94,11 % documentado corresponde a un commit anterior (con 434 pruebas); el HEAD añadió las passkeys con baja cobertura. Las cifras 94,17 % (`BLOCKERS`) y 93,74 % (`HANDOFF`) no tienen medición que las respalde.

| Crate | % líneas | % funciones |
|---|---:|---:|
| loan-domain | 99,85 | 100,00 |
| loan-app | 98,73 | 98,72 |
| loan-backup | 97,69 | 91,84 |
| loan-storage | 95,67 | 96,83 |
| loan-web | 94,29 | 94,01 |
| loan-cli | 87,63 | 92,86 |

Peores archivos: `web/src/routes/passkey_pages.rs` (46,49 % líneas), `cli/src/notify.rs` (50,91 %), `storage/src/user_repo.rs` (88,76 %), `web/src/passkey.rs` (67,48 % funciones). Los tres primeros concentran el 61 % de las 718 líneas sin cubrir. La cobertura de ramas es una limitación real de stable (requiere nightly con `--branch`), documentada pero no inevitable en términos absolutos.

## 3. CI/CD

Workflow `.github/workflows/rust.yml` (push/PR con cambios en `rust/**`): jobs `quality` (fmt, clippy `-D warnings`, test, doc), `cobertura` (llvm-cov → lcov como artefacto), `security` (audit, deny) y `release` (build release + binarios, depende solo de `quality`).

| Hecho verificado | Resultado |
|---|---|
| Run del commit auditado (48898202519) | **success** (4/4 jobs) |
| Runs previos | 5 fallidos consecutivos por el test flaky de SIGTERM (`http.rs:425`), 1 fallido en quality |
| Umbral de cobertura | **No existe** (solo se sube el artefacto) |
| Gates de E2E / visuales / a11y / fuzz / rust-anything / secretos | **No existen** |
| Semgrep sobre la rama | Nunca ejecutado (solo en `main`) |
| Protección de rama / checks requeridos | **Imposible** en repo privado con plan gratuito (403 verificado) |
| Toolchain fijada | No: `stable` (local 1.100.1; `rust-version` 1.90) |

## 4. Hallazgos

| ID | Sev | Hallazgo | Criterio de aceptación |
|---|---|---|---|
| TST-01 | P2 | Sin umbral de cobertura en CI pese a que el plan lo exige | Job con `--fail-under-lines` o equivalente y política escrita |
| TST-02 | P2 | Cifras de cobertura/pruebas desactualizadas y contradictorias en 4 documentos vivos | Fuente única regenerada desde el último run |
| TST-03 | P2 | Test `binary_serves_and_shuts_down_gracefully_on_sigterm` flaky (causa de 5 runs rojos) | Test determinista o cuarentena justificada; N runs verdes |
| TST-04 | P2 | Sin E2E de navegador, visuales ni accesibilidad en CI; `ui_check`/`webauthn_check` son manuales y axe es opcional | Job en el pipeline o excepción humana documentada |
| TST-05 | P2 | Sin fuzz testing ni targets | Al menos validadores/parsers con corpus y ejecución periódica |
| TST-06 | P2 | El CI no bloquea merges (sin branch protection ni PR obligatorio) | Rama protegida o gate local equivalente |
| TST-07 | P3 | Sin mutation testing (`cargo-mutants` no instalado) | Informe sobre `loan-domain` con mutantes triados |
| TST-08 | P3 | Sin cobertura de ramas | Decisión escrita o job nightly |
| TST-09 | P3 | Toolchain no fijada; se usa `cargo test` en vez de nextest | Versión fija y comando reproducible |
| TST-10 | P3 | Sin escaneo de secretos; Semgrep nunca corrió en la rama | Gitleaks/secret scanning y Semgrep en la rama |

## 5. Dictamen

Lo verificado: 450 pruebas en verde, gates de compilación/lint/seguridad en verde y CI ejecutado con éxito en HEAD. **No** puede declararse la sección §22–23 del plan como VERIFIED: la cobertura no es del 100 %, no hay ramas, no hay umbral obligatorio y faltan capas (E2E, fuzz, visual, accesibilidad, mutation). El estado `IN_PROGRESS` de `MIGRATION_PLAN.md` es el correcto.
