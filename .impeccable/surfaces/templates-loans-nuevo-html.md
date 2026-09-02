---
version: 1
slug: "templates-loans-nuevo-html"
primary_target: "templates/loans/nuevo.html"
related_targets: ["templates/loans/editar.html","templates/payments/abonar.html","static/css/pages/nuevo.css","static/css/pages/abonar.css"]
---

# Formularios financieros

## Scope

- **Mode:** Operate
- **Primary target:** templates/loans/nuevo.html
- **Related target:** templates/loans/editar.html
- **Related target:** templates/payments/abonar.html
- **Related target:** static/css/pages/nuevo.css
- **Related target:** static/css/pages/abonar.css

## Direction contract

**THESIS:** Cada operación financiera debe sentirse como un flujo guiado: completar datos a la izquierda, comprobar el impacto a la derecha y confirmar sólo cuando el resultado es claro.

**OWN-WORLD:** Centro de control financiero preciso y operativo: superficies claras/oscuras por capas suaves, azul para navegación, violeta para cálculos, verde para confirmación y ámbar/rojo sólo para estados. Un lenguaje de controles, radios y foco compartido.

**STORY:** El prestamista identifica la operación, completa los datos en grupos cortos, recibe feedback inmediato del cálculo y encuentra una única acción primaria junto a una salida segura. En móvil el resumen sigue al formulario sin crear columnas comprimidas.

**FIRST VIEWPORT:** Encabezado compacto; panel de contexto con nombre de operación; formulario agrupado en secciones de una tarea; resumen financiero visible debajo o en columna lateral según ancho; acciones sticky sólo en móvil cuando no cubren contenido.

**FORM:** Familia compartida de formularios para abonar, nuevo y editar; código-led; preservar contratos funcionales y estados de validación.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
