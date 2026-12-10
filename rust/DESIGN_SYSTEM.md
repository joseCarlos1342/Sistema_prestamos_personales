# DESIGN SYSTEM — Frontend Rust

> Fuente de verdad: `crates/web/static/css/tokens.css` y
> `crates/web/static/css/{base,layout,components}.css`.
> Validado en navegador real (282 capturas, 31 páginas, 320–1920 px,
> light/dark) con `rust/scripts/ui_check.sh`. Referencias de la auditoría:
> `DESIGN_AUDIT.md`.

## Principios

1. **Mobile First real**: la base se escribe para 320–430 px y se amplía con
   `min-width` (768, 1024, 1440).
2. **Un único set de tokens**: sin paletas por página, sin `!important`, sin
   estilos inline (compatible con CSP `style-src 'self'`).
3. **Accesibilidad como criterio de aceptación**: contraste AA, foco visible,
   formularios etiquetados, un solo `h1`, targets ≥ 44 px.
4. **Progressive enhancement**: HTML semántico y formularios funcionan sin JS;
   el JS solo mejora (tema, PWA, estado de carga, cierre de la hoja inferior).
5. **Dinero exacto**: los importes se formatean en el servidor con
   `rust_decimal` (nunca `float` en la UI) y se muestran como `$23.318.965,07`
   (filtro MiniJinja `money`; en informes PDF, `loan_app::format::format_amount`).

## Iconos

- Set propio en línea en `templates/partials/icons.html` (sprite de
  `<symbol>`), sin CDN ni fuentes de iconos. Se usa con
  `<svg class="icon" aria-hidden="true" focusable="false"><use href="#icon-x"/></svg>`.
- Trazo uniforme de 1,8 px sobre rejilla de 24×24, color heredado con
  `currentColor`; tamaño por contexto (`.icon`, barra inferior, marca).
- La marca de la app es una cartera (coherente con el icono PWA); los iconos
  decorativos siempre van ocultos a lectores de pantalla.

## Cabecera y navegación

- En móvil/tablet (< 1024 px) la cabecera muestra solo marca y tema; seguridad,
  administración y cierre de sesión viven en la hoja del menú inferior
  (`.icon-link--desktop` se oculta por CSS). En escritorio se muestran todos.
- La hoja inferior del menú tiene backdrop atenuado, asa, entrada animada y se
  cierra con el backdrop, clic fuera o Escape (`details/summary` + JS mínimo).
- Los botones "Volver" (`.back-link`) se ocultan en pantallas con barra
  inferior: la navegación ya está a un toque.

## Tokens (`tokens.css`)

| Grupo | Variables | Ejemplos |
|---|---|---|
| Tipografía | `--font-sans`, `--font-mono`, `--text-*`, `--leading-*`, `--weight-*` | escala de 0.75 a 1.875 rem |
| Espaciado | `--space-*` | escala 4 px: 1, 2, 3, 4, 5, 6, 8, 10, 12, 16 |
| Radios/sombras | `--radius-*`, `--shadow-*` | sm/md/lg/full |
| Movimiento | `--duration-*`, `--ease-standard` | respeta `prefers-reduced-motion` |
| Z-index | `--z-header`, `--z-bottom-nav`, `--z-skip-link` | sin números mágicos |
| Color semántico | `--color-bg`, `--color-surface(-muted)`, `--color-border`, `--color-text(-muted)`, `--color-accent(-hover)`, `--color-on-accent`, `--color-focus`, `--color-success/warning/danger/info` + `--color-on-*` y `--color-*-soft` | light y dark |

Temas: `prefers-color-scheme` por defecto; `data-theme="light|dark"` en `<html>`
persiste la preferencia en `localStorage` (clave `theme`).

Contraste verificado en pares semánticos: texto normal ≥ 4.5:1 y foco ≥ 3:1
(los `--color-on-*` se eligen sobre su fondo correspondiente).

## Layout (`layout.css`)

- `app-header` sticky con `brand`, `app-nav` (desktop ≥ 1024), menú "Más"
  (`<details>`, sin JS) y `app-actions` (seguridad, admin si aplica, tema,
  logout POST). En móvil solo marca + tema.
- `app-main` con ancho máximo 1280 px y entrada suave (respeta
  `prefers-reduced-motion`).
- `bottom-nav` fija en móvil (< 1024) con safe-area de iOS, indicador del
  destino activo y centrada en tablet; oculta en login.
- `skip-link` al inicio del documento.
- Rejillas: `.metric-grid` (auto-fit 150 px; 4 columnas en escritorio y 2 en
  320 px), `.split` (2 columnas ≥ 768), `.card-list` (1/2/3 columnas en
  320/1024/1440).

## Componentes (`components.css`)

| Componente | Clases | Notas |
|---|---|---|
| Botón | `.button`, `--primary/--secondary/--danger/--block` | ≥ 44 px de alto |
| Campo | `.field`, `.field__label/__hint/__error`, `.input`, `.select`, `.textarea` | `aria-invalid` estilizado |
| Checkbox | `.checkbox` | área táctil 44 px |
| Alerta | `.alert`, `--danger/--success` | `role="alert"`/`status` en la plantilla |
| Badge | `.badge`, `--danger/--success/--warning` | texto sobre fondo con contraste AA |
| Panel | `.panel` | superficie + borde + sombra suave |
| Métrica | `.metric`, `.metric__label`, `.metric__value` | `tabular-nums` |
| Lista | `.list`, `.list__item/__main/__meta/__amount` | patrón tarjeta en móvil |
| Tarjeta de préstamo | `.loan-card*` | datos en `dl` |
| Detalle | `.detail-list` | etiqueta/valor |
| Tabla | `.table-wrapper` (scroll con `tabindex=0` y `role=region`), `.table` | alternativa móvil vía scroll accesible |
| Login | `.auth-card` | tarjeta centrada |
| Gráfico | `.bar-chart` con `<progress>` nativo | accesible, sin JS |
| Utilidades | `.mono`, `.wrap-anywhere`, `.code-grid`, `.visually-hidden` | |

## Reglas de plantillas

- Todas las páginas extienden `base.html` y reciben `current` para marcar
  `aria-current="page"`.
- Un solo `<h1>` por página (título de la vista).
- Navegación móvil/escritorio por CSS, no duplicando marcado.
- Formularios: `label[for]` para cada control; mensajes con `role`.
- Tablas financieras siempre dentro de `.table-wrapper` con nombre accesible.
- Sin `onclick` ni `<script>`/`<style>` inline.
- Iconos decorativos con `aria-hidden="true"`; botones con `aria-label`.

## Responsive verificado

Anchos probados en Chromium real: 320, 360, 375, 390, 412, 430, 768, 1024,
1280, 1440 y 1920. Sin desbordamiento horizontal accidental (se permite scroll
deliberado dentro de regiones con `overflow-x: auto`).

## Pendiente

- Revisión manual con lector de pantalla y teclado en dispositivo real.
- Catálogo de componentes como página viva (hoy documentado aquí).
- Sustituir tablas por tarjetas en móvil donde el scroll no sea la mejor opción.
