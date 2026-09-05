---
version: 1
slug: "templates-clients-perfil-cliente-html"
primary_target: "templates/clients/perfil_cliente.html"
related_targets: ["static/css/pages/perfil_cliente.css"]
---

# Perfil de cliente

## Scope

- **Mode:** Operate
- **Primary target:** templates/clients/perfil_cliente.html
- **Related target:** static/css/pages/perfil_cliente.css

## Direction contract

**THESIS:** El perfil debe convertir la información de una persona en una lectura accionable: primero quién es y cómo está su cuenta, después cada préstamo y su cronograma.

**OWN-WORLD:** Centro de control financiero preciso y operativo: superficie sobria, azul para capital y navegación, violeta para saldo pendiente, verde para pagos completados y ámbar sólo para intereses o atención. Sin avatares ficticios ni decoraciones que parezcan datos.

**STORY:** El prestamista identifica al cliente, entiende total prestado/abonado/pendiente, filtra préstamos pendientes o pagados, abre un préstamo para revisar cuotas y entra al historial o estado de cuenta.

**FIRST VIEWPORT:** Cabecera de cliente con acción de estado de cuenta; bloque de salud financiera compacto; lista de préstamos con filtros claros. En móvil se apila con métricas legibles y cada préstamo conserva sus acciones.

**FORM:** Reconstrucción total de la superficie de perfil, código-led; conservar datos Jinja, acordeón, filtros, cronogramas, rutas y navegación global.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
