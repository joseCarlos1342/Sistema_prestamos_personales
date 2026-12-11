# CONTRIBUTING

## Entorno

- Rust estable (1.90+; el CI usa estable), Python 3.11+ solo para el sistema
  original de referencia, Node 20+ para la validación visual.
- Toolchain extra: `cargo-nextest`, `cargo-llvm-cov`, `cargo-audit`,
  `cargo-deny`.

## Flujo

1. Lee `HANDOFF.md` (estado actual) y `MIGRATION_PLAN.md`.
2. Rama corta desde `migration/full-rust`.
3. Cambios pequeños y reversibles; test-first cuando aplique.
4. Gates obligatorios (desde `rust/`):
   ```bash
   cargo fmt --all -- --check
   cargo clippy --workspace --all-targets -- -D warnings
   cargo test --workspace
   cargo audit && cargo deny check
   ```
5. Validación visual si afecta a la UI:
   `./rust/scripts/ui_check.sh` (0 problemas esperado).
6. Actualiza los documentos afectados (HANDOFF, BUG_REGISTER,
   BEHAVIOR_CHANGES, TEST_MATRIX...).
7. Commit en Conventional Commits, en el idioma del repositorio (español):
   `tipo(alcance): descripción`.

## Reglas de código

- Sin `unwrap`/`expect` en rutas de producción (excepciones justificadas).
- Dinero siempre con `Money`/`Decimal`; nunca `f64` para cálculos nuevos.
- Sin `unsafe`, sin TODOs de trabajo incompleto, sin lints desactivados para
  ocultar problemas.
- Errores tipados (`thiserror`) y mensajes de usuario en español sin detalles
  técnicos.
- Comentarios para decisiones e invariantes, no para repetir el código.

## Versionado

- La versión vive en un solo sitio: `[workspace.package] version` de
  `rust/Cargo.toml` (todos los crates la heredan). Aparece en el pie de página
  y en **Administración → Sistema**.
- Cada cambio funcional sube la versión con [SemVer](https://semver.org/lang/es/):
  `feat` → MINOR, `fix`/`perf` → PATCH, cambio incompatible → MAJOR. Los
  cambios solo de documentación o tests no la suben.
- El mismo commit añade la entrada en `rust/CHANGELOG.md` bajo la nueva
  versión.
- Se despliega el binario recién compilado: la versión visible en la web debe
  coincidir con la del commit desplegado.

## Pruebas

- Unitarias en el módulo, integración en `tests/`.
- Diferenciales contra el Python original con `rust/scripts/gen_golden.py`
  cuando cambie el motor financiero (regenerar y ejecutar la suite dorada).
- Datos sintéticos o copias temporales; nunca datos reales en pruebas.
