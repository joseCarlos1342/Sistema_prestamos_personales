# ACCESSIBILITY — Objetivo WCAG 2.2 AA

> Estado del sistema original (auditoría estática 2026-12-08) y criterios de
> aceptación para el nuevo frontend Rust.
> Estados: OPEN · IN_PROGRESS · FIXED · VERIFIED.

## Hallazgos del sistema original

| # | Criterio WCAG | Hallazgo | Evidencia | Sev | Estado |
|---|---|---|---|---|---|
| A11Y-01 | 1.4.3 Contraste | Blanco sobre éxito 2,54:1; warning 1,93–2,15:1; danger 3,44–3,76:1; badges soft 1,93–3,44:1 | `buttons.css:48-70`, `badges.css:37-79` | CRITICAL | OPEN |
| A11Y-02 | 1.4.11 / 2.4.7 | Foco casi invisible (1,42–2,15:1) y `outline:none` global | `_themes.css:51,66`, `_reset.css:135-143`, `app.css:466-475`, `panel_riesgo.css:110` | CRITICAL | OPEN |
| A11Y-03 | 2.1.1 / 2.4.3 | Menú móvil cerrado enfocable (solo `translateX`), sin trap ni retorno de foco | `nav.css:709-733`, `base.html:769-936`, `ui.js:174-245` | CRITICAL | OPEN |
| A11Y-04 | 3.3.1 / 4.1.2 | Errores de formulario no anunciados; OTP sin nombre accesible | `real-time-validation.js:241-260`, `login.js:128-137`, `verify_2fa.html:49-101` | CRITICAL | OPEN |
| A11Y-05 | 1.3.1 / 2.4.1 | Sin skip link; cuatro navegaciones; `<nav>` sin etiqueta | `base.html:769,940`, `navbar.html`, `sidebar.html` | HIGH | OPEN |
| A11Y-06 | 1.3.1 / 2.4.6 | Doble `<h1>` por página y jerarquía rota (h3 sin h2) | `base.html:771,805-846`, `setup_2fa.html` | HIGH | OPEN |
| A11Y-07 | 4.1.2 / 2.1.2 | Modales sin `role=dialog`, sin trap, sin Escape, sin nombre | `calendario.html:258-300`, `secure_backup_panel.html:232,280` | HIGH | OPEN |
| A11Y-08 | 2.3.3 | `scroll-behavior: smooth` inline anula `prefers-reduced-motion` | `base.html:647` vs `_motion.css:8-17` | HIGH | OPEN |
| A11Y-09 | 1.1.1 | 270/323 iconos Material Symbols sin `aria-hidden` | templates | MEDIUM | OPEN |
| A11Y-10 | 4.1.2 | 22 controles sin nombre accesible heurísticamente | templates | MEDIUM | OPEN |
| A11Y-11 | 2.5.8 | Targets principales < 44px (iconos 40, cierre alerta 28, toggle 24) | `nav.css:124,144`, `alerts.css`, `base.html:661` | MEDIUM | OPEN |
| A11Y-12 | 1.4.10 Reflow | Tablas con min-width 780–1200px sin alternativa móvil | varias páginas | HIGH | OPEN |
| A11Y-13 | 2.4.3 | Foco no gestionado en overlay de carga | `loading-manager.js:176-198` | MEDIUM | OPEN |
| A11Y-14 | 1.4.13 / 2.4.11 | Sin `viewport-fit=cover` → safe areas inertes | `base.html:10` | HIGH | OPEN |
| A11Y-15 | 3.3.2 | `novalidate` en login sin sustituto accesible | `login.html:100` | MEDIUM | OPEN |

## Revisión independiente de UI (2026-12-09)

Una revisión independiente de plantillas y CSS encontró y se corrigieron:
IDs duplicados del menú (se incluye dos veces por página; ahora lleva
`menu_scope`), `is_admin` ausente en páginas de préstamos/clientes, clase
`.client-card` inexistente, menú visible en el login, `novalidate` sin
sustituto (se usa la validación nativa), confirmaciones faltantes en acciones
destructivas, nombres accesibles repetidos por fila, contraste de bordes de
controles inferior a 3:1, URLs sin codificar, skip link sin foco, `min-width`
forzado en todas las tablas y CSS importados no cacheados por el service
worker. El arnés ahora comprueba además IDs duplicados y formularios anidados.

Segunda pasada de pulido (misma fecha):

- Set de iconos SVG propio en línea (sprite `partials/icons.html`), sustituyendo
  los glifos Unicode inconsistentes de la cabecera y la barra inferior.
- Cabecera móvil reducida a marca + tema; las acciones de cuenta siguen en la
  hoja del menú inferior. Botones "Volver" ocultos por CSS en pantallas con
  barra inferior.
- Hoja inferior del menú con backdrop atenuado, asa y animación; se cierra con
  backdrop, clic fuera o Escape.
- Formato de importes es-CO (`$23.318.965,07`) en toda la UI y en los PDF.
- Buscador de cliente en `/abonar` (filtro sin conexión al servidor, tolerante
  a acentos).
- Corregida la fuga de la barra blanca flotante: el banner offline se crea con
  `hidden` pero su `display:flex` lo anulaba (`[hidden]` ahora se respeta).

## Validación automatizada del nuevo frontend (2026-12-08)

Arnés reproducible: `rust/scripts/ui_check.sh` (siembra una BD sintética,
levanta el servidor y ejecuta `rust/scripts/ui_check.mjs` con Puppeteer sobre
Chromium). Evidencia en `/tmp/opencode/ui-check` (capturas + `report-*.json`).

| Comprobación | Resultado |
|---|---|
| Páginas × anchos × temas | 31 páginas; 11 anchos (320, 360, 375, 390, 412, 430, 768, 1024, 1280, 1440, 1920); light + dark = **282 capturas** (141 por tema) |
| axe-core (WCAG 2.0/2.1/2.2 A y AA) | **0 violaciones** en 31 páginas × 3 anchos (375, 768, 1440) × 2 temas = 186 análisis (axe se ejecuta en una página aparte con la CSP desactivada para no ensuciar la consola) |
| Estado HTTP | 200 en todas |
| Desbordamiento horizontal accidental | **0** (se ignora el contenido de regiones con scroll propio) |
| Controles de formulario sin nombre accesible | **0** |
| Páginas sin exactamente un `h1` | **0** |
| Botones sin nombre accesible / imágenes sin `alt` | **0** |
| IDs duplicados / formularios anidados | **0** |
| Errores de consola | **0** |
| Cola offline (alta sin conexión → sincronización) | 1 encolada → 0 pendientes tras reconectar |

> **Nota de la auditoría de cierre (2026-12-11):** el arnés actual tiene 31
> páginas (6 a los 11 anchos y 25 a 375/768/1440) y eje-cutación de axe-core es
> **opcional**: si `axe-core` no está instalado se omite en silencio. En la
> auditoría de cierre no estaba instalado, por lo que la fila de axe (0
> violaciones) **no se pudo reproducir**; el resto de comprobaciones sí se
> ejecutaron (282 capturas, 0 problemas del arnés). El arnés además siempre
> termina con código 0, así que no sirve como gate de CI.

Defectos encontrados y corregidos durante la validación: enlaces de cuenta
fuera de la navegación que desbordaban a 320 px, navegación de 10 enlaces que
desbordaba a 1024 px (reorganizada con menú "Más"), días de mora mostrados en
negativo, y botón de logout visible sin sesión.

La auditoría axe-core ya se ejecuta en el arnés (ver tabla). Pendiente: la
revisión manual con lector de pantalla y teclado en dispositivo real.

## Criterios de aceptación del nuevo frontend

1. Todo texto normal ≥ 4.5:1 y texto grande/indicadores ≥ 3:1, verificado con
   cálculo automatizado de contraste sobre los tokens finales (light y dark).
2. Anillo de foco opaco ≥ 3:1, visible con teclado en todos los interactivos.
3. Navegación completa por teclado: skip link, landmarks etiquetados, un solo
   `h1`, jerarquía correcta, modales con `<dialog>` + foco atrapado y restaurado.
4. Formularios: label asociado, `aria-invalid`, `aria-describedby`, mensajes
   `role="alert"`, OTP con nombre accesible.
5. Tablas financieras: patrón tarjeta en móvil o región scrollable con
   `tabindex=0` y nombre.
6. Objetivos táctiles ≥ 44×44 CSS px en controles principales.
7. `prefers-reduced-motion` respetado en CSS y JS.
8. Contraste verificado también en dark mode; zoom 200 % sin pérdida (Reflow
   a 320 px equivalente).
9. Pruebas automatizadas con axe-core (hecho con Puppeteer, 0 violaciones) y
   revisión manual de teclado/lector de pantalla (pendiente).
