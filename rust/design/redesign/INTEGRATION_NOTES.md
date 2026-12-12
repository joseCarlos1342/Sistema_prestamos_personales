# Notas de integración y coordinación con auditoría paralela

## 1. Alcance verificado y excepción mínima en backend

- **Modificaciones fuera de `rust/`**: **Ninguna (0 archivos)**. El sistema Python (`app.py`, `app/`, `templates/`, `static/`, `requirements.txt`, pruebas Python) permanece 100 % intacto.
- **Crates de negocio protegidos (`loan-domain`, `loan-storage`, `loan-app`, `loan-backup`, `loan-cli`)**: **0 modificaciones**.
- **Única modificación en código Rust (`rust/crates/web/src/routes/loan_pages.rs`, función `payment_landing`)**:
  - **Cambio**: +7 líneas puramente aditivas de presentación en el contexto JSON pasado a `loans/payment_landing.html` (`date`, `rate_percent`, `capital_pending`, `interest_pending`, `late_interest`, `days_overdue`, `today`), todos valores ya calculados por `LoanService::list_with_balances` en la misma función.
  - **Justificación**: Permitir que `/abonar` muestre el desglose real de capital/interés/mora y habilite el formulario de abono rápido en línea (`POST /prestamos/{id}/abonos`) sin duplicar cálculos en JS ni cambiar contratos HTTP.
  - **Riesgo de conflicto**: Bajo y localizado únicamente en las líneas 500–524 de `rust/crates/web/src/routes/loan_pages.rs`.

## 2. Áreas de posible cruce con cambios de auditoría

| Área | Riesgo de conflicto | Estrategia de integración recomendada |
|---|---|---|
| `rust/crates/web/templates/**/*.html` | Medio si la auditoría añadió campos o atributos de seguridad en formularios. | Revisar `git diff` por archivo antes de fusionar; conservar cualquier atributo `name`, `required`, `maxlength`, `data-confirm` o `idempotency_key` añadido por auditoría. |
| `rust/crates/web/static/js/app.js` y `sw.js` | Medio si la auditoría endureció cola offline o `CACHE_VERSION`. | Conservar `loan-shell-v10` (o superior) y todas las guardas `OFF-01`/`OFF-02` (ya preservadas en V2). |
| `rust/crates/web/src/routes/loan_pages.rs` | Bajo (solo bloque `json!` de `payment_landing`). | Resolución trivial en 3 vías manteniendo los campos aditivos de presentación. |
| `rust/crates/web/static/css/*` y `fonts/*` | Muy bajo (propiedad exclusiva del rediseño). | Integración directa sin conflicto esperado. |

## 3. Protocolo sugerido para integración futura (NO ejecutado automáticamente)

1. Revisar los hallazgos finales de la auditoría y fusionar primero las correcciones de seguridad/dominio en la rama destino.
2. Integrar `design/rust-impeccable-redesign` de forma controlada (`git merge --no-ff` en una rama de integración dedicada).
3. Repetir obligatoriamente tras la fusión:
   - `cargo test --workspace`
   - `cargo clippy --workspace --all-targets -- -D warnings`
   - Validación visual en navegador real (`rust/scripts/ui_check.sh` o suite Playwright + `axe-core` en light/dark y móvil 320–430 px).
   - Prueba E2E de cola offline, paleta `Ctrl+K`, 2FA, passkeys y confirmación idempotente de abonos.
