# Plantillas y arquitectura documental

## Estructura en `rust/crates/app/src/reports/`

```text
reports/
├── mod.rs                # Punto de entrada del módulo
├── engine.rs             # World sandboxed de Typst 0.15 + OnceLock + PDF export
├── format.rs             # Moneda es-CO (-$X.XXX,XX), porcentajes normalizados (100 %), fechas
├── test_util.rs          # Extracción de texto y conteo de páginas en pruebas
├── templates/
│   ├── components.typ            # Design System editorial compartido
│   ├── simulation.typ            # Propuesta de financiación (lineal y francés)
│   ├── statement.typ             # Estado de cuenta por préstamo
│   ├── receipt.typ               # Comprobante de abono (1 hoja)
│   ├── client_external.typ       # Resumen financiero externo del cliente
│   ├── client_internal.typ       # Informe interno confidencial del cliente
│   ├── refinancing_proposal.typ  # Propuesta de refinanciamiento
│   ├── refinancing_receipt.typ   # Comprobante de refinanciamiento
│   ├── consolidation_proposal.typ # Propuesta de consolidación
│   ├── consolidation_receipt.typ  # Comprobante de consolidación
│   ├── executive.typ             # Informe ejecutivo del dashboard
│   ├── economic.typ              # Informe económico integral
│   ├── portfolio.typ             # Informe de cartera (filtrable)
│   ├── calendar.typ              # Calendario de pagos y cobranza
│   ├── activity.typ              # Informe cronológico de actividad y movimientos
│   └── risk.typ                  # Informe de riesgo crediticio
└── documents/
    ├── simulation.rs
    ├── statement.rs
    ├── receipt.rs
    ├── client.rs
    ├── refinancing.rs
    ├── consolidation.rs
    ├── business.rs
    ├── portfolio.rs
    ├── calendar.rs
    ├── activity.rs
    └── risk.rs
```

## Flujo de capas (separación estricta)

1. **Obtención de datos** (`crates/web/src/routes/{report_pages,export_pages,loan_pages,refinancing_pages,consolidation_pages}.rs`): consultas SQLite dentro de `with_db` con una única fecha de corte (`state.today()`).
2. **Modelo tipado** (`documents::*`): recibe valores exactos (`Money`, `Rate`, `NaiveDate`) desde los servicios y el dominio.
3. **Formateo y view-model JSON** (`format.rs` + structs `Serialize`): aplica convenciones es-CO solo en la capa de presentación.
4. **Composición fuera del runtime async**: `render_pdf_blocking` ejecuta `engine::render_template` en `tokio::task::spawn_blocking`.
5. **Entrega HTTP segura**: `pdf_response` añade `Content-Type: application/pdf`, `Content-Disposition` sanitizado, `Cache-Control: no-store, private` y `X-Content-Type-Options: nosniff`.
