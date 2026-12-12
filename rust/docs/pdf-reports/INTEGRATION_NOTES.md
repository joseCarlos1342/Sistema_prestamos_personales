# Notas de integración con los otros agentes

## Aislamiento

- Worktree: `../Sistema_prestamos_personales-pdf-reports`
- Rama: `feature/rust-professional-pdf-reports`
- Base: `migration/full-rust` en `b06973b28e28c3670a549658cd75d0e19533cbff`
- Al cerrar el trabajo la rama base ya estaba en `0af8eab`: avanzó con
  correcciones financieras y de web durante la tarea. **Antes de integrar hay
  que rebasar sobre la base actual y volver a validar**: un cambio en las
  reglas de saldo/mora altera las cifras de todos los documentos a la vez
  (es deseable, pero debe revisarse).
- No se ejecutaron merges, rebases, cherry-picks, pushes ni despliegues.
- El worktree y la rama se conservan para revisión.
- Los otros worktrees (auditoría y `design/rust-impeccable-redesign`) no se
  tocaron. No se usaron sus bases de datos ni procesos.

## Archivos compartidos que pueden generar conflictos

Alto riesgo de conflicto (los tocan otros agentes):

| Archivo | Cambio realizado |
|---|---|
| `rust/crates/web/src/routes/mod.rs` | 5 rutas nuevas + módulo `export_pages` |
| `rust/crates/web/src/routes/loan_pages.rs` | Reescritura de `simulate_pdf`, campo `cliente` en el simulador |
| `rust/crates/web/src/routes/refinancing_pages.rs` | Comprobante tipado y propuesta PDF |
| `rust/crates/web/src/routes/report_pages.rs` | Reescritura completa |
| `rust/crates/web/tests/http.rs` | Nuevo test de muestras PDF |
| `rust/crates/web/templates/dashboard.html` | Botón de informe ejecutivo |
| `rust/crates/web/templates/clients/detail.html` | Botones de informe externo/interno |
| `rust/crates/web/templates/loans/detail.html` | Enlace de comprobante por abono |
| `rust/crates/web/templates/loans/simulator.html` | Campo opcional "Cliente" |
| `rust/crates/web/templates/calendar/index.html` | Botón "Exportar PDF" |
| `rust/crates/web/templates/cashflow/index.html` | Botón de informe económico |
| `rust/crates/web/templates/refinancing/simulation.html` | Formulario de propuesta PDF |
| `rust/crates/storage/src/payment_repo.rs` | `recent_for_loans` |
| `rust/crates/app/src/lib.rs`, `Cargo.toml`, `web/Cargo.toml`, `Cargo.lock` | Módulo `reports`, dependencia `rusttype`, eliminación de `genpdf`, `lopdf` de pruebas |

No se modificaron:

- Nada del sistema Python (`app.py`, `app/`, `templates/`, `static/`,
  `requirements.txt`, pruebas).
- Reglas financieras del dominio (`crates/domain`).
- Tokens ni CSS de la aplicación.
- `BUG_REGISTER.md`.

## Rutas añadidas

| Ruta | Método | Permiso |
|---|---|---|
| `/exportar/informe-ejecutivo.pdf` | GET | Sesión |
| `/exportar/informe-economico.pdf` | GET | Sesión |
| `/calendario.pdf` | GET | Sesión |
| `/admin/clientes/{name}/informe.pdf` | GET | Administrador |
| `/refinanciamiento/propuesta.pdf` | POST | Sesión |
| `/prestamos/{id}/comprobante.pdf?abono=N` | GET | Sesión (abono del préstamo) |

## Estrategia de integración sugerida

1. Integrar primero la auditoría (dominio), luego el rediseño UI y por último
   este trabajo, que depende de las plantillas.
2. Resolver conflictos de plantillas a mano: los cambios son bloques pequeños
   (botones y un campo), fáciles de recolocar sobre el rediseño.
3. En `routes/mod.rs` conservar todas las rutas: las de este trabajo son
   adiciones al bloque protegido y al de admin.
4. Re-ejecutar `cargo test --workspace` y una inspección visual de las muestras
   después de integrar los tres agentes.
5. Si el rediseño cambia los tokens de color de la web, decidir si el tema PDF
   se alinea; hoy usa la identidad teal vigente.
