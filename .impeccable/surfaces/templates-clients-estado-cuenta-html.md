---
version: 1
slug: "templates-clients-estado-cuenta-html"
primary_target: "templates/clients/estado_cuenta.html"
related_targets: ["static/css/pages/estado_cuenta.css"]
---

# Estado de cuenta

## Scope

- **Mode:** Operate
- **Primary target:** templates/clients/estado_cuenta.html
- **Related target:** static/css/pages/estado_cuenta.css

## Direction contract

**THESIS:** El estado de cuenta debe explicar la relación financiera completa del cliente sin obligarlo a reconstruirla: deuda actual, recuperación y detalle por préstamo en un orden natural.

**OWN-WORLD:** Extracto financiero operativo: azul para capital, violeta para saldo total, verde para recuperación, ámbar para interés y superficies sobrias con bordes suaves. Números alineados y acciones de impresión discretas.

**STORY:** El prestamista identifica al cliente, ve cuánto debe y cuánto ha abonado, filtra préstamos activos o pagados, revisa la composición capital/interés y consulta cada abono con fecha, tipo y monto.

**FIRST VIEWPORT:** Cabecera del cliente con acción de imprimir; dos indicadores financieros principales; desglose de préstamos con filtros. En móvil los indicadores se apilan y las tablas se convierten en registros etiquetados, sin scroll horizontal obligatorio.

**FORM:** Reconstrucción total de estado de cuenta, código-led; conservar cálculos Jinja, filtros, historial de abonos, impresión y navegación global.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
