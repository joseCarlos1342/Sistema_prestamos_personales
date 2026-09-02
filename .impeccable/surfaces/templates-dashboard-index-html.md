---
version: 1
slug: "templates-dashboard-index-html"
primary_target: "templates/dashboard/index.html"
related_targets: ["static/css/pages/index.css","static/js/pages/dashboard.js"]
---

# Cartera autenticada

## Scope

- **Mode:** Operate
- **Primary target:** templates/dashboard/index.html
- **Related target:** static/css/pages/index.css
- **Related target:** static/js/pages/dashboard.js

## Direction contract

**THESIS:** La pantalla de cartera se reconstruye desde cero como una consola de atención: primero revela qué requiere acción y después permite explorar el resto, sin heredar la composición visual acumulada.

**OWN-WORLD:** Centro de control financiero preciso y operativo: azul de confianza, violeta de énfasis, estados semánticos, superficies redondeadas y profundidad contenida. El shell global permanece estable; esta superficie tiene una composición nueva.

**STORY:** El usuario entiende la salud inmediata, identifica los préstamos vencidos y actúa con Abonar, Perfil o Historial; después consulta el panorama y explora el listado completo.

**FIRST VIEWPORT:** Encabezado compacto arriba; debajo, una franja de atención con vencidos, atraso máximo y saldo comprometido; luego una cola priorizada a la izquierda y un panorama financiero a la derecha. En móvil todo se apila en ese orden.

**FORM:** Reconstrucción total de la superficie `/`, posición 1; código-led; seed key 6bf62dee. Preservar datos, rutas, filtros, CSRF, autenticación, PWA y navegación global.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
