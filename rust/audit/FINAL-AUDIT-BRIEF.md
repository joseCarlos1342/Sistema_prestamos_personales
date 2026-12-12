# BRIEFING · Auditoría final de cierre: ¿podemos dejar solo Rust?

> **Cómo usar este documento:** entrégaselo al modelo auditor junto con el
> repositorio. Está pensado para ejecutarse en dos pasos: (1) auditar el
> trabajo más reciente y (2) re-auditar todo el sistema para decidir si el
> sistema Python puede retirarse. Responde en español.

---

## 0. Contexto

Sistema de gestión de préstamos personales con datos financieros reales.
Históricamente era una aplicación Python/Flask; se ha migrado a un backend
nativo en Rust (workspace Cargo). El sistema Python sigue en el repositorio y
en `main` como referencia y plan B. La pregunta final es si ya se puede operar
**solo** la versión Rust con garantías, y si conviene retirar el árbol Python.

La migración ya ha pasado por varias auditorías internas y externas. La más
reciente está en `rust/audit/closure/` (14 documentos: matriz de requisitos,
paridad, finanzas, arquitectura, seguridad, testing, frontend, rendimiento,
producción, hallazgos, plan de cierre, evidencias y dictamen). **No confíes en
esos documentos: son la hipótesis, no la prueba.** Esta auditoría debe
verificarlos de forma independiente y, sobre todo, buscar errores que se les
hayan escapado.

## 1. Línea base

Al empezar, registra y verifica:

- Rama y commit exactos (`git rev-parse HEAD`), fecha, estado del árbol.
- Si el trabajo reciente está en `fix/closure-findings` (PR #2) o ya fusionado
  en `main`. Verifica `git log --oneline -10` y `git status --short`.
- Relación con `main` (`git merge-base`, `git diff --stat`).
- Toolchain Rust (`rustc --version`, `cargo --version`), Python del `.venv`,
  Node, SQLite, y herramientas (`cargo llvm-cov`, `cargo audit`,
  `cargo deny`, `rust-anything`, `gh`, `node`, `pnpm`).
- Hardware y recursos (CPU, RAM, disco). Usa `CARGO_INCREMENTAL=0` si hay poco
  disco.

Puntos de referencia conocidos (verifícalos, no los asumas):

- `main` contenía la última integración del rediseño y de la migración.
- El trabajo de corrección más reciente estaba en `fix/closure-findings`
  (`e36bcd9` al redactar este briefing), con un CI en verde en GitHub para
  commits anteriores de la rama.
- Producción: el servicio Rust está desplegado en el VPS de CubePath
  (`https://vps30781.cubepath.net`). **No toques producción.**

## 2. Reglas de la auditoría

- No modifiques `main`, producción, datos reales ni la infraestructura.
- No despliegues, no hagas merges, no cierres el PR.
- Read-only sobre el código. Solo puedes escribir entregables de auditoría en
  `rust/audit/` (o en el directorio que se te indique) y scripts/fixtures en
  `/tmp/opencode`.
- Usa copias aisladas de la base de datos (`/tmp/opencode/...`), nunca la
  original. No imprimas nombres de clientes ni importes personales en los
  informes; no envíes la BD a servicios externos.
- Evidencia > afirmación. `VERIFIED` solo con una ejecución reproducible.
- No reduzcas criterios del plan original para declarar terminado.
- Si algo no se puede verificar, regístralo como pendiente con motivo y
  procedimiento, nunca como éxito.
- Distingue: implementado ≠ verificado; pruebas en verde ≠ preparado para
  producción; ausencia de vulnerabilidades ≠ seguridad demostrada.

## 3. Fase 1 · Auditar el trabajo más reciente

Objetivo: verificar las correcciones de la última ronda y buscar regresiones o
arreglos cosméticos. Diff sugerido:

```bash
git log --oneline <base>..HEAD
git diff --stat <base>..HEAD
git diff <base>..HEAD -- rust/
```

Requisitos que se afirmaron corregidos (comprueba cada uno con código y prueba):

| ID | Afirmación | Qué verificar |
|---|---|---|
| FIN-01 (P0) | La mora pagada se acredita al saldo | `Payment::to_entry` suma `late_interest` al interés; un abono con `monto_interes_mora` reduce el saldo exactamente por su importe; no hay doble conteo (el total sigue siendo capital + interés total); hay regresión y propiedad `proptest` |
| FIN-02 | Solo se condona el interés completo | No hay escrituras nuevas a `interes_mora_condonado`; el límite de condonación es interés corriente + mora; se guarda en `interes_corriente_condonado` (representable en Python) |
| FIN-03 | Consolidación/refinanciamiento capitalizan la mora como Python | El principal del préstamo nuevo = capital + interés completo cuando `include_interest`; compáralo con el `ConsolidationService`/`RefinancingService` de Python sobre una BD sintética equivalente |
| RB-01 | Rollback con datos preservados | `db python-compat`; ensayo completo: operar en Rust, reconciliar, arrancar Python y comprobar que los saldos coinciden; RPO/RTO documentados |
| PAS-01 | Señuelo bcrypt al coste configurado | No queda hash señuelo fijo de coste 12; no se hashea dentro del lock |
| PAS-03 | Rate limit en gestión 2FA | Regenerar, confirmar y desactivar comparten limitador persistente |
| PAS-04 | Re-autenticación al inscribir factores | 2FA y passkey exigen contraseña; ¿se revocan sesiones? |
| SEC-06 | Contraseñas 12–72 | Validador y todos los formularios/CLI; ¿login sigue aceptando hashes viejos? |
| SEC-07 | Cadena HMAC de auditoría | Migración 0009; `AUDIT_HMAC` con clave derivada de `SECRET_KEY`; `db audit-verify` detecta manipulación; ¿qué pasa al purgar logs por retención? ¿Se declara válido lo no verificado? |
| SEC-12 | `__Host-session` y rotación | Con HTTPS el nombre cambia; al cambiar rol se revocan sesiones |
| SEC-13 | Retirada masiva de admins | `user demote-all-admins --keep`; no puede quedar sin admins |
| SEC-14 | Re-cifrado de 2FA | `user reencrypt2fa`; ¿preserva el secreto y no acepta clave incorrecta? |
| CR-02 | Lectura de `password_hash` BLOB | Cambio de contraseña, desactivación de 2FA, borrado de passkey y desbloqueo con la BD real (BLOB) |
| TST-11 | TOTP vs código de respaldo | Un código de 10 caracteres con 6 dígitos no se trata como TOTP |

Además:

- Revisa que no se hayan **debilitado pruebas** para que pasen (valores
  esperados cambiados, asserts eliminados, `ignore`, tolerancias nuevas).
- Revisa que las correcciones no introduzcan regresiones: ejecuta toda la suite,
  clippy, fmt, doc, audit y deny.
- Comprueba que la documentación actualizada (`COVERAGE`, `HANDOFF`,
  `BEHAVIOR_CHANGES`, `DECISIONS`, `CHANGELOG`, `DEPLOYMENT`, `SECURITY`,
  `audit/closure/*`) coincide con la realidad medida.

## 4. Fase 2 · Re-auditoría integral

Repite el análisis completo con independencia, aunque ya exista un informe:

1. **Paridad funcional Python ↔ Rust.** Inventario de rutas/blueprints de
   `app/blueprints` frente a `rust/crates/web/src/routes`. Recorre ambos
   sistemas con sesión real sobre copias aisladas y clasifica cada capacidad:
   equivalente, mejorada, parcial, no migrada, eliminada a propósito,
   sustituida, regresión. Presta atención a: préstamos (alta, edición,
   anulación, eliminación), abonos y reversión, condonaciones, consolidación,
   refinanciamiento, clientes, riesgo, flujo de caja, administración, backup,
   2FA, passkeys, offline, PDF y PWA. No mezcles cantidades de rutas con
   paridad real.
2. **Integridad financiera.** Motor de interés, capital, mora, distribución de
   abonos, condonaciones, consolidación/refinanciamiento, redondeo, precisión
   REAL de SQLite, idempotencia, concurrencia. Casos límite: años bisiestos,
   fin de mes, pagos parciales/totales/duplicados, sobrepagos, préstamos
   cerrados. Compara por préstamo y componente, no solo por checksum global.
   Reproduce los 1.100 casos dorados y di qué cubren y qué no.
3. **Persistencia y datos.** Migraciones (hoy 9), idempotencia, integridad,
   FK, transacciones, WAL, recuperación, tipos heterogéneos históricos (BLOB,
   TEXT vacío), compatibilidad con la BD real.
4. **Seguridad.** Autenticación, sesiones, CSRF, autorización/IDOR, 2FA,
   passkeys/WebAuthn, rate limit, inyección, XSS, secretos, cabeceras,
   dependencias, backups, privacidad de la cola offline. Intenta explotar algo
   en local (sin producción).
5. **Testing y cobertura.** Ver §6.
6. **Frontend, PWA, mobile-first y accesibilidad.** Plantillas reales, CSS,
   temas, estados, offline, cola, service worker, axe si es posible, teclado.
   Distingue emulación de dispositivo físico.
7. **Rendimiento.** Motor, HTTP p50/p95/p99, carga sostenida, memoria,
   arranque, comparación con Python bajo condiciones equivalentes.
8. **Producción y operación.** systemd, TLS, secretos, permisos, backups,
   restauración, health checks, observabilidad, RPO/RTO, rollback.
9. **rust-anything.** `obligations . --check`, atestaciones/renuncias,
   `gate`/`app replay` si procede. Verifica que no se hayan manipulado.
10. **Documentación.** Consistencia entre documentos vivos y realidad.

## 5. Fase 3 · ¿Se puede dejar solo Rust?

Responde con una lista PASS/FAIL y evidencia para cada criterio. La respuesta
"dejar solo Rust" exige:

- [ ] Paridad funcional completa y verificada de las capacidades válidas.
- [ ] Integridad financiera demostrada (incluida la mora) y reglas acordadas.
- [ ] Compatibilidad de datos históricos verificada (lectura, migración y
      significado) y estrategia de rollback segura.
- [ ] Runtime de producción sin Python (demostrado en un entorno limpio o por
      evidencia de empaquetado concluyente).
- [ ] Backups históricos restaurables y restauración probada.
- [ ] Sin vulnerabilidades altas/críticas abiertas y excepciones justificadas.
- [ ] Cobertura exigida o excepciones aprobadas; pruebas por capas suficientes.
- [ ] CI/CD verde y gates obligatorios; calidad reproducible.
- [ ] Documentación y operación completas; observabilidad mínima.
- [ ] Validación manual en dispositivo físico y lector de pantalla.
- [ ] Auditoría independiente con dictamen GO.

Después responde por separado a dos preguntas distintas:

1. **¿Se puede operar solo Rust?** (runtime y datos)
2. **¿Se puede borrar/archivar el árbol Python del repo?** Si aún no, di qué
   evidencia falta y recomienda cómo conservarlo (tag/rama de rollback) en vez
   de eliminarlo. No propongas borrarlo sin una estrategia de recuperación.

## 6. Cobertura de pruebas

Está documentada, pero hay que verificarla:

- `rust/COVERAGE.md` (en la rama de correcciones) declara **95,25 % líneas /
  95,51 % funciones / 91,74 % regiones** con **470 pruebas**, medición del
  2026-12-12. En `main` quedó una cifra anterior (95,93 % / 453 pruebas) que
  puede estar desactualizada tras integrar el rediseño: no la cites sin
  re-medir.
- El CI aplica un umbral de trinquete del 95 % de líneas; el objetivo del plan
  es **100 %** de líneas, funciones y ramas medibles.
- Las ramas no se miden (stable no soporta `--branch`; requeriría nightly).
  Evalúa si esa limitación es aceptable o evitable con un job nightly.

Tareas:

1. Ejecuta `cd rust && cargo llvm-cov --locked --workspace --summary-only` y
   genera el lcov (`cargo llvm-cov report --lcov --output-path ...`). Anota
   líneas, funciones, regiones y ramas, y el total de pruebas.
2. Compara con lo documentado. Marca cualquier discrepancia.
3. Da el desglose por crate y los peores archivos. Clasifica cada línea sin
   cubrir: código crítico, alcanzable con prueba, error inyectable, defensivo
   tras invariante, inalcanzable o de test.
4. Comprueba si las exclusiones están justificadas o si hay módulos excluidos
   arbitrariamente.
5. Evalúa si la cobertura prueba aserciones significativas: no hay mutation
   testing; propón `cargo-mutants` al menos sobre `loan-domain` y di si es
   viable en esta sesión.
6. Verifica el desglose de pruebas por capa (unitarias, integración, HTTP,
   diferenciales, property, concurrencia, E2E, visuales, accesibilidad, fuzz,
   seguridad, resiliencia) y qué falta.

## 7. Comandos de evidencia

```bash
# Gates del workspace
cd rust
cargo fmt --all -- --check
cargo check --locked --workspace --all-targets
cargo clippy --locked --workspace --all-targets -- -D warnings
cargo test --locked --workspace
cargo build --locked --workspace --release
cargo doc --locked --workspace --no-deps
cargo llvm-cov --locked --workspace --summary-only
cargo audit
cargo deny check

# Sistema Python original (solo referencia, entorno aislado)
cd ..
.venv/bin/python -m pytest tests/ -q

# rust-anything
rust-anything obligations . --check
rust-anything obligations .            # inventario

# CI real en GitHub
gh run list --branch <rama> --limit 10
gh run view <id> --json jobs --jq '.jobs[] | {name, conclusion}'

# Copias aisladas de la BD (nunca la original)
mkdir -p /tmp/opencode/audit
cp database.sqlite /tmp/opencode/audit/db.sqlite
```

## 8. Entregables

Escribe los resultados en `rust/audit/final/` (o indica dónde):

- `00-EXECUTIVE-SUMMARY.md` · resumen para el propietario.
- `01-LATEST-WORK-AUDIT.md` · Fase 1, hallazgo a hallazgo.
- `02-FULL-REAUDIT.md` · Fase 2 por dominio.
- `03-PYTHON-RETIREMENT.md` · Fase 3, criterios PASS/FAIL y recomendación.
- `04-COVERAGE.md` · medición real, desglose y comparación con lo documentado.
- `05-FINDINGS.md` · registro con ID, severidad P0–P4, evidencia, reproducción,
  causa raíz, solución y criterio de aceptación.
- `06-VERDICT.md` · dictamen formal.
- `07-EVIDENCE-INDEX.md` · comandos, salidas y archivos reproducibles.

## 9. Formato del dictamen

```
DICTAMEN DE MIGRACIÓN: COMPLETED | PARTIALLY_COMPLETED | BLOCKED
DICTAMEN DE PRODUCCIÓN: GO | CONDITIONAL GO | NO-GO
¿DEJAR SOLO RUST? SÍ | NO | CONDICIONAL (con condiciones)

Justificación por evidencia:
- ...
Hallazgos: P0 n · P1 n · P2 n · P3 n · P4 n
Requisitos VERIFIED / aplicables: n / n
Condiciones para cambiar el dictamen:
1. ...
```

No emitas un GO con errores financieros críticos, pérdida de datos,
vulnerabilidades altas/críticas, fallos de autenticación, pruebas críticas
fallidas o sin estrategia segura de recuperación.
