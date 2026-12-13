# Notas de integración con los otros agentes

## Aislamiento del worktree

- **Worktree**: `../Sistema_prestamos_personales-pdf-reports`
- **Rama**: `feature/rust-professional-pdf-reports`
- **Base real**: `main` en `28b296cb91fcf88fa66559285b25dae3ae20e960` (la rama
  `migration/full-rust` ya había sido integrada en `main` mediante `77ea978`,
  junto con el rediseño UI V2 en `ef64f04`).
- No se modificó ningún archivo de Python (`app.py`, `app/`, `templates/`,
  `static/`, `requirements.txt`, pruebas Python) ni del otro worktree.
- No se tocaron reglas financieras de `crates/domain` ni estilos CSS de la
  interfaz web.
- No se realizaron merges, rebases, pushes ni despliegues.

## Archivos compartidos modificados (posibles puntos de revisión)

| Archivo | Motivo del cambio |
|---|---|
| `rust/crates/app/Cargo.toml` y `rust/Cargo.lock` | Sustitución de `printpdf` + `rusttype` por `typst 0.15`, `typst-layout 0.15`, `typst-pdf 0.15` |
| `rust/deny.toml` | Eliminación de `RUSTSEC-2026-0187` (ya no existe); documentación de `RUSTSEC-2026-0194`/`0195` no alcanzables |
| `rust/crates/web/src/routes/mod.rs` | Alta de 4 rutas PDF (`/consolidacion/propuesta.pdf`, `/consolidacion/detalle/{id}/exportar`, `/exportar/actividad.pdf`, `/exportar/riesgo.pdf`) |
| `rust/crates/web/src/routes/report_pages.rs` | `render_pdf_blocking`, cabeceras `nosniff`/`private`, filtros `?estado=&cliente=` en cartera |
| `rust/crates/web/src/routes/export_pages.rs` | `render_pdf_blocking`, `?dias=N` en calendario, nuevos handlers `activity_report` y `risk_report` |
| `rust/crates/web/src/routes/loan_pages.rs` | Campo opcional `sistema` (`lineal`/`frances`) en simulador + `render_pdf_blocking` |
| `rust/crates/web/src/routes/refinancing_pages.rs` | `render_pdf_blocking` |
| `rust/crates/web/src/routes/consolidation_pages.rs` | `proposal_pdf`, `export_detail` y soporte de `ids` separados por coma en `parse_raw_form` |
| `rust/crates/web/templates/loans/simulator.html` | Selector de sistema de amortización (`lineal` / `frances`) y frecuencia semanal |
| `rust/crates/web/templates/loans/list.html` | Propagación de filtros `?estado=&cliente=` al botón `Exportar PDF` |
| `rust/crates/web/templates/consolidation/{simulation,detail}.html` | Botones contextuales de propuesta y comprobante PDF |
| `rust/crates/web/templates/risk/panel.html` | Botón `Informe de riesgo (PDF)` |
| `rust/crates/web/templates/cashflow/index.html` | Botón `Actividad financiera (PDF)` |
| `rust/crates/web/tests/http.rs` | Ampliación de pruebas a 17 muestras PDF + pruebas de seguridad y no mutación |

## Recomendación para la integración final

1. Al integrar con los cambios pendientes del repo principal (`consolidation_service.rs`, `loan_service.rs`, `loan_pages.rs`, `loans/detail.html`, `http.rs`), conservar las adiciones de rutas y los bloques de botones de exportación.
2. Revisar junto con el auditor la discrepancia documentada en `FINANCIAL_DATA_CONTRACTS.md` sobre `ConsolidationService::simulate` vs. `execute` con mora.
3. Re-ejecutar `cargo test --workspace`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo deny check` y regenerar las muestras visuales.
