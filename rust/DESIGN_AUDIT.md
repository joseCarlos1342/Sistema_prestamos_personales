# DESIGN AUDIT — Frontend, UI/UX y responsive del sistema original

> Fecha: 2026-12-08 · Método: inspección estática (sin navegador ni ejecución).
> Alcance: `templates/**/*.html`, `static/css/**`, `static/js/**`, `static/sw.js`,
> `static/manifest.json`, `DESIGN.md`, `PRODUCT.md`.
> Conclusión: el sistema original declara un enfoque mobile-first
> (`DESIGN.md:168-226`) pero la implementación real es mayoritariamente
> desktop-first y acumula deriva de estilos. El rediseño en Rust partirá de
> tokens únicos y mobile-first real.

## Resumen

- 71 CSS (39.468 líneas), 15 JS (6.782 líneas), 72 HTML (20.417 líneas).
- 1.292 colores hex, 982 `rgba()`, **1.452 `!important`**, 289 media queries,
  804 `:root`, 219 `transition: all`.
- Breakpoints usados: 768 (36), 767 (35), 480 (30), 1024 (23), min-768 (23),
  1023 (19), 900 (7) y one-offs (992, 950, 580, 420, 380...).
- 153 media queries `max-width` frente a 53 `min-width`: **desktop-first**.
- Cuatro sistemas de navegación simultáneos: navbar escritorio (16 enlaces),
  sidebar (14), menú móvil overlay (8) y bottom nav (5).
- Tres lenguajes de iconos: emoji, SVG inline y Material Symbols.

## Arquitectura CSS

- ITCSS + BEM declarado (`static/css/app.css:5-23`); capas core (7),
  components (17) y ~50 de páginas.
- Tokens razonables (`core/_variables.css`: colores semánticos, escala de
  espaciado 4px, radios, sombras, z-index, motion), pero los breakpoints como
  custom properties no pueden usarse en `@media` → números mágicos repetidos.
- Deriva por página: `pages/calendario.css:9-29` define su propia paleta
  `--cal-*`; ídem `--alerts-*`, `--analyze-*`, `--hist-*`, `--detail-*`.
- Hardcodes: `_layout.css:28` fuerza `#ffffff` en sidebar (también en dark);
  espaciados fuera de escala (5, 7, 9, 10, 13, 14, 18, 22px) y 90 `font-size`
  en px.
- **Cascada distinta dev vs prod:** `app.css:26-62` importa en un orden y
  `scripts/minify.py:43-69` concatena en otro (themes después de motion,
  components al final) → el bundle de producción puede renderizar distinto.
- 265 atributos `style=` y 285 hex inline en templates; `base.html:694-751`
  inyecta un bloque `<style>` de navegación.

## Arquitectura JS

- Sin ES modules: IIFEs y globals (`window.Alerts`, `window.Loading`,
  `window.Validator`, `window.GSAPPremium`).
- Terceros: GSAP 3.12.5 + ScrollTrigger (≈115 KB) desde jsDelivr en todas las
  páginas autenticadas **sin `integrity`** (`base.html:170-179`); Chart.js
  4.4.1 (205 KB) con SRI en 6 vistas; Google Fonts (Space Grotesk + Material
  Symbols).
- 19 `<script>` inline en `base.html` (~520 líneas) y 61 `onclick` inline en
  templates.
- `loading-manager.js:321` monkeypatchea `window.fetch`; sin contador de
  peticiones concurrentes el overlay puede ocultarse antes de tiempo.
- Fugas/duplicados: `MutationObserver` sin desconectar
  (`gsap-premium.js:409-422`), `setInterval` sin limpiar
  (`performance-optimizer.js:730`), overlay de carga mueve el foco y no lo
  restaura (`loading-manager.js:176-198`), doble carga de `lazy-loading.js`
  (`lazy-loading.js:7` expone `LazyLoader` pero el guard mira
  `LazyLoadingManager`; también cargado en `consolidacion_historial.html:770`).
- **Código muerto:** `performance-optimizer.js`, `keyboard-shortcuts.js`
  (956 líneas), `offline-ui.js` (644) y `validacion.js` sin referencias.
  `offline-ui.js:332,372` invoca métodos que ya no existen en
  `offline-store.js:335-362`.
- **Bundles no reproducibles:** `static/dist/` está gitignored, se generó el
  7-sep y el 23-sep cambiaron 12 CSS de página sin rebuild; con
  `USE_BUNDLES=True` en producción (`config.py:136`) se sirven bundles viejos.

## Templates

- 72 HTML; todos los de aplicación extienden `base.html`.
- Auth: login, verify_2fa, setup_2fa, backup_codes, forgot_password,
  change_password, initial_setup.
- Núcleo: cartera (`dashboard/index`), `dashboard_unificado` (dos dashboards
  solapados enlazados ambos), clientes (lista, detalle, perfil, estado de
  cuenta), préstamos (nuevo, editar, historial, simulador), abonar.
- Análisis: flujo de caja (6), panel de riesgo, calendario, alertas.
- Operaciones: refinanciamiento (5), consolidación (4).
- Admin (7), errores (5), offline, PDFs (5).
- Duplicación desktop/móvil: `desktop-only-view` en 14 lugares y
  `mobile-only-view` en 19 (7 y 9 templates); p. ej. tabla
  `dashboard/index.html:294` vs tarjetas `:370`.
- Parciales reales poco usados: navbar, sidebar, `_mensajes_flash.html`,
  `_calendario_lista.html`; `dashboard_kpis.html` y `search_results.html` sin uso.

## Responsive

- `body { overflow-x: hidden }` (`_layout.css:16`) y wrapper con overflow
  oculto (`base.html:254`) **enmascaran** desbordes en vez de corregirlos.
- `width: 100vw` en `_layout.css:463`, `calendario.css:1335`,
  `consolidacion_historial.css:778`.
- `table { table-layout: fixed }` global (`app.css:483-485`) y min-widths de
  780–1200px; solo 3 tablas usan `.table-responsive`; ≥8 nombres de wrapper
  distintos y tablas sin wrapper (`loans/simulador.html:283`).
- Safe areas usadas (`nav.css:650-655,705,729`) pero sin
  `viewport-fit=cover` (`base.html:10`) → inertes en iOS PWA.
- 37 usos de `100vh` frente a migración parcial a `dvh` (9 archivos).
- `manifest.json:10` fija `orientation: portrait-primary` (bloquea tablet).

## PWA

- Manifest inline en `static/manifest.json` (129 líneas): standalone,
  shortcuts a `/prestamos/nuevo`, `/abonar`, `/alertas`, `/dashboard_unificado`.
  `theme_color #2b6cb0` vs `base.html:26 #3498DB` vs splash `#0e0f12`;
  todos los iconos `maskable any`; orientación bloqueada.
- Service worker `static/sw.js` v3.2.11 (570 líneas): CSS network-first con
  fallback; scripts/imágenes `/static/` cache-first; HTML network-first con
  fallback a `/offline`; escrituras no interceptadas. **Bien:** no precachea
  HTML autenticado, limpia cachés viejas, purga IndexedDB con sesión inválida,
  `Clear-Site-Data` en logout (`auth.py:302`).
- **Riesgos:** cache-first de `/static/` con versión manual; `install` no
  cachea los `@import` de `app.css` y si `addAll` falla solo loguea; datos
  financieros completos en IndexedDB en claro y sin caducidad
  (`offline-store.js:19-38`, `sw.js:410-443`); cachés API/IMAGES sin uso.

## Lo que está bien

- Tokens semánticos en `_variables.css`, documentación `DESIGN.md`/`PRODUCT.md`.
- PWA con estrategia de caché prudente para datos autenticados y purga en logout.
- Cabeceras de caché correctas para HTML/API/estáticos (`middleware.py:110-130`).
- Parciales de mensajes flash reutilizados en 23 templates.
- Uso de `env(safe-area-inset-*)` y algunos `dvh` ya migrados.

## Estrategia para el rediseño Rust

1. **Un único sistema de tokens** (`tokens.css`) con light/dark por
   `prefers-color-scheme` + preferencia persistida; sin paletas por página.
2. **Mobile-first real**: estilos base para 320–430px y progressive
   enhancement con `min-width` en 768/1024/1280/1440.
3. **Navegación única adaptativa**: bottom nav + sheet en móvil, sidebar en
   desktop; un solo set de iconos SVG.
4. **Componentes compartidos** (botones, inputs, cards, tablas→cards,
   badges, alerts, modales con `<dialog>`), documentados con catálogo.
5. **Accesibilidad como criterio de aceptación** (ver `ACCESSIBILITY.md`).
6. **JS mínimo y modular** sin dependencias CDN; sin GSAP salvo valor real.
7. **PWA**: sin datos financieros en claro persistentes; versión de caché
   derivada del build; `viewport-fit=cover` y `orientation: any`.
