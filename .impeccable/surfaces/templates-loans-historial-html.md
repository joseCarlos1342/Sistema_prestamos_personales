---
version: 1
slug: "templates-loans-historial-html"
primary_target: "templates/loans/historial.html"
related_targets: ["static/css/pages/historial.css"]
---

# Historial de abonos

## Scope

- **Mode:** Operate
- **Primary target:** templates/loans/historial.html
- **Related target:** static/css/pages/historial.css

## Direction contract

**THESIS:** El historial debe responder rápidamente cuánto se pagó, cuándo y cómo impactó el préstamo, sin convertir cada registro en una tabla ilegible.

**OWN-WORLD:** Bitácora financiera precisa: azul para contexto del préstamo, verde para pagos, violeta para saldo, ámbar para condonaciones y rojo sólo para eliminación. Superficies separadas, números alineados y acciones explícitas.

**STORY:** El usuario identifica el préstamo y cliente, revisa saldo y plan, consulta o elimina un abono, y gestiona condonaciones sólo cuando existe saldo pendiente.

**FIRST VIEWPORT:** Cabecera con acceso al cliente; cuatro datos esenciales del préstamo; registro de abonos como lista de filas independientes. Condonaciones quedan debajo como acciones sensibles. En móvil cada registro muestra fecha, tipo, monto y acción sin scroll horizontal.

**FORM:** Reconstrucción total de historial, código-led; conservar datos, CSRF, eliminación, condonaciones y navegación global.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
