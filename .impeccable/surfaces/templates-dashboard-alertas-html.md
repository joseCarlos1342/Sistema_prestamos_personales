---
version: 1
slug: "templates-dashboard-alertas-html"
primary_target: "templates/dashboard/alertas.html"
related_targets: ["static/css/pages/alertas.css"]
---

# Centro de alertas

## Scope

- **Mode:** Operate
- **Primary target:** templates/dashboard/alertas.html
- **Related target:** static/css/pages/alertas.css

## Direction contract

**THESIS:** Las alertas deben funcionar como una bandeja de decisión: mostrar primero la gravedad y el impacto, después permitir filtrar y abrir el préstamo correcto sin ruido visual.

**OWN-WORLD:** Centro de control financiero preciso y operativo: azul para navegación, rojo para mora, ámbar para próximos vencimientos, verde para recuperación y superficies oscuras/claras por capas suaves.

**STORY:** El prestamista entiende cuántos casos requieren atención, distingue mora de vencimientos próximos, identifica cliente y saldo en cada alerta y abre su historial con un toque.

**FIRST VIEWPORT:** Encabezado compacto con regreso a cartera; resumen de mora con saldo, vencidos y próximos vencimientos; KPIs de recuperación; bandeja con filtros accesibles y tarjetas/filas separadas. En móvil se apila sin duplicar contenido.

**FORM:** Reconstrucción total de la superficie `/alertas`, código-led; conservar datos, filtros, enlaces al historial y navegación global.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
