---
version: 1
slug: "templates-offline-html"
primary_target: "templates/offline.html"
related_targets: ["static/css/components/offline-ui.css","static/sw.js"]
---

# Estado offline

## Scope

- **Mode:** Operate
- **Primary target:** templates/offline.html
- **Related target:** static/css/components/offline-ui.css
- **Related target:** static/sw.js

## Direction contract

**THESIS:** La pantalla sin conexión es una estación segura de consulta: aclara el estado, muestra qué sigue disponible y evita prometer operaciones que necesitan servidor.

**OWN-WORLD:** Centro de control financiero en pausa: fondo oscuro estable, azul y violeta para navegación y datos, ámbar para la desconexión, superficies por capas y controles redondeados de 44px. Sin fuentes ni iconos externos.

**STORY:** El usuario confirma que la sesión está offline, entiende sus datos locales, consulta préstamos guardados o calendario/clientes cacheados y sabe exactamente que Nuevo préstamo, Abono y sincronización requieren conexión.

**FIRST VIEWPORT:** Barra superior con marca y estado offline; bloque principal con diagnóstico y acción de reconexión; debajo, dos columnas: consultas disponibles y operaciones bloqueadas, seguidas por préstamos cacheados a ancho completo. En móvil se apila sin perder la acción de reconexión.

**FORM:** Reconstrucción total de la superficie offline, código-led; imagen de referencia del estado actual usada sólo como evidencia del flujo.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
