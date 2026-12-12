# Plan del sistema documental PDF

## Objetivo

Profesionalizar todas las exportaciones PDF de la versión Rust: documentos
financieramente exactos, legibles, imprimibles, compartibles y consistentes con
la identidad del sistema, sin tocar el sistema Python y sin interferir con la
auditoría ni con el rediseño UI/UX paralelos.

## Principios

1. **Una sola fuente de verdad financiera**: los documentos consumen el motor
   del dominio (`pending_balance`, `amortization`, servicios de aplicación);
   nunca recalculan reglas por su cuenta.
2. **Separación de capas**: datos (rutas/repositorios) → modelo tipado →
   validación → formato → composición → PDF → entrega HTTP.
3. **Importes exactos hasta el final**: `Money`/`Rate`/`NaiveDate` en los
   modelos; el texto formateado se produce solo al dibujar.
4. **Dos audiencias explícitas**: documentos para clientes y documentos
   internos; el modelo externo no contiene datos internos.
5. **Sin truncamientos silenciosos**: los límites de datos producen errores
   explícitos o recorrido paginado completo.
6. **Documentos, no capturas de la web**: composición editorial propia.

## Fases

| Fase | Estado |
|---|---|
| 0. Aislamiento (worktree y rama) | Hecho |
| 1. Auditoría e inventario | Hecho (`EXPORT_INVENTORY.md`) |
| 2. Dirección editorial y motor | Hecho (`DOCUMENT_DESIGN_SYSTEM.md`, `PDF_ENGINE_DECISION.md`) |
| 3. Infraestructura documental | Hecho (`rust/crates/app/src/reports/`) |
| 4. Documentos para clientes | Hecho |
| 5. Documentos administrativos | Hecho |
| 6. Integración UI | Hecho (accesos contextuales mínimos) |
| 7. Validación | Hecho (`TEST_MATRIX.md`, `VISUAL_AUDIT.md`, `PERFORMANCE.md`) |
| 8. Cierre | Hecho (`FINAL_REPORT.md`) |

## Estructura implementada

```text
rust/crates/app/src/reports/
├── mod.rs            # API del sistema documental
├── theme.rs          # paleta, tipografía, márgenes, tamaños
├── text.rs           # saneado WinAnsi, medición, ajuste de línea
├── format.rs         # moneda es-CO, porcentajes y fechas
├── canvas.rs         # paginación, cabecera/pie, numeración, primitivas
├── components.rs     # títulos, KPIs, tablas, notas, totales, leyendas
├── charts.rs         # barras, línea y participación
├── test_util.rs      # utilidades de prueba (solo cfg(test))
└── documents/
    ├── simulation.rs     # propuesta de financiación
    ├── receipt.rs        # comprobante de abono
    ├── statement.rs      # estado de cuenta
    ├── client.rs         # informe externo e interno de cliente
    ├── portfolio.rs      # informe de cartera
    ├── business.rs       # informe ejecutivo y económico
    ├── calendar.rs       # calendario de cobranza
    └── refinancing.rs    # propuesta y comprobante
```

Las rutas que orquestan datos viven en `crates/web/src/routes/`:
`report_pages.rs` (documentos de cliente/cartera), `export_pages.rs`
(administrativos) y `loan_pages.rs` / `refinancing_pages.rs` (simulación y
refinanciamiento).
