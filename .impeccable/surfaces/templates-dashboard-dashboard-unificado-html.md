---
version: 1
slug: "templates-dashboard-dashboard-unificado-html"
primary_target: "templates/dashboard/dashboard_unificado.html"
related_targets: ["static/css/pages/dashboard_unificado.css"]
---

# Dashboard financiero

## Scope

- **Mode:** Operate
- **Primary target:** templates/dashboard/dashboard_unificado.html
- **Related target:** static/css/pages/dashboard_unificado.css

## Direction contract

**THESIS:** El dashboard debe convertir métricas dispersas en una lectura financiera progresiva: salud de cartera primero, tendencias después y proyección/detalle al final.

**OWN-WORLD:** Centro de control financiero preciso y operativo: azul para capital, violeta para análisis, verde para recuperación, ámbar/rojo para riesgo y superficies sobrias por capas. Tipografía sans estable y números monoespaciados para comparar.

**STORY:** El prestamista identifica capital activo, recuperación y mora en segundos; entiende la tendencia mensual; ajusta la proyección; finalmente consulta distribución, concentración y ganancias por mes.

**FIRST VIEWPORT:** Cabecera con exportación; banda de cuatro métricas principales; dos gráficos de lectura rápida; la proyección y el detalle quedan debajo sin competir con la salud inmediata. En móvil todo se apila en ese orden, con gráficos de altura controlada.

**FORM:** Reconstrucción total de composición conservando IDs de Chart.js, campos de proyección, exportación, datos Jinja y navegación global; código-led.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
