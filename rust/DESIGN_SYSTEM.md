# Design System V2 — Cámara de Compensación (Versión Rust)

Única fuente de verdad visual y de interacción para `rust/crates/web/`. Todos los estilos viven en `rust/crates/web/static/css/` (`tokens.css`, `base.css`, `layout.css`, `components.css`, `app.css`) bajo CSP estricta (`style-src 'self'`, `font-src 'self'`, `script-src 'self'`).

## 1. Principios de diseño (Impeccable — Modo Operate)

1. **Claridad financiera primero.** Cifras en `tabular-nums`, alineadas a la derecha en tablas (`.num`), formato colombiano (`$11.278.386,94`), nunca redondeadas ni truncadas de forma ambigua.
2. **Color funcional con intención.** El riel lateral Midnight Indigo (`#0F172A`) ancla la navegación; el área de trabajo en alabastro (`#F3F5F8`) y blanco puro (`#FFFFFF`) maximiza el contraste de datos; el acento Cobalto (`#1D4ED8`) se reserva para acciones primarias y estado activo.
3. **Semántica multimodal (nunca solo color).** Todo estado financiero combina color semántico, etiqueta textual explícita, icono/indicador geométrico y borde sutil completo (sin barras de color en un solo borde lateral).
4. **Elevación declarada una sola vez.** Paneles y hojas de trabajo usan borde hairline de `1px` sin sombras pesadas; las sombras (`--shadow-float`, `--shadow-sheet`) se reservan exclusivamente para capas flotantes (`<dialog>`, hoja móvil, banner offline).
5. **Escala fija en `rem`.** Sin tipografía fluida `clamp()` en interfaz operativa; la adaptabilidad responsive es estructural (riel lateral → barra táctil inferior; tablas densas → filas compactas móviles).
6. **Cero fricción operativa.** Las acciones diarias (`Abonar`, `Nuevo préstamo`, búsqueda `Ctrl+K`, importes rápidos en abonos) viven en su contexto natural sin debilitar confirmaciones ni idempotencia.

## 2. Tipografía (SIL OFL 1.1, autoalojada)

| Rol | Familia | Archivos (`static/fonts/`) | Uso |
|---|---|---|---|
| Interfaz y cifras | **Onest** (variable 100–900) | `onest-latin.woff2`, `onest-latin-ext.woff2` | Encabezados, cuerpo, tablas, formularios, KPIs |
| Técnico / folios | **Chivo Mono** (variable 100–900) | `chivo-mono-latin.woff2`, `chivo-mono-latin-ext.woff2` | IDs `#12`, fechas ISO, códigos 2FA, rutas, auditoría |

Escala fija (`tokens.css`):
- `--text-2xs`: `0.6875rem` (11 px) — encabezados de tabla, micro-etiquetas
- `--text-xs`: `0.75rem` (12 px) — migas de pan, badges, metadatos
- `--text-sm`: `0.8125rem` (13 px) — tablas, botones, navegación lateral
- `--text-base`: `0.875rem` (14 px) — cuerpo de interfaz operativa
- `--text-md`: `1rem` (16 px) — encabezados de panel, inputs móviles (evita zoom iOS)
- `--text-lg`: `1.125rem` (18 px) — subtítulos destacados
- `--text-xl`: `1.375rem` (22 px) — valores KPI, H1 móvil
- `--text-2xl`: `1.625rem` (26 px) — H1 escritorio, importes de comprobante
- `--text-3xl`: `2.125rem` (34 px) — saldo principal de cartera / liquidación

## 3. Paleta cromática y temas (Light & Dark independientes)

| Token | Light Mode | Dark Mode | Propósito |
|---|---|---|---|
| `--color-bg` | `#f3f5f8` | `#0b1120` | Fondo del espacio de trabajo |
| `--color-surface` | `#ffffff` | `#111827` | Paneles, tablas, formularios |
| `--color-surface-2` | `#f8fafc` | `#162033` | Encabezados de tabla, bandas suaves |
| `--color-border` | `#dce2ea` | `#243047` | Reglas hairline estructurales |
| `--color-text` | `#0f172a` | `#f1f5f9` | Tinta principal (contraste > 15:1) |
| `--color-text-muted` | `#475569` | `#94a3b8` | Texto secundario (contraste > 6.8:1) |
| `--color-accent` | `#1d4ed8` | `#60a5fa` | Enlaces, foco y elementos activos |
| `--color-accent-solid` | `#1d4ed8` | `#2563eb` | Botones primarios sobre `#ffffff` (≥ 5.1:1) |
| `--color-success` | `#047857` | `#34d399` | Recuperado, pagado, riesgo bajo |
| `--color-warning` | `#b45309` | `#fbbf24` | Próximos vencimientos, riesgo medio, cola local |
| `--color-danger` | `#be123c` | `#fb7185` | Mora, riesgo alto, acciones destructivas |
| `--color-info` | `#0369a1` | `#38bdf8` | Información operativa y plazos |
| `--color-rail-bg` | `#0f172a` | `#070c17` | Riel lateral Midnight Indigo |

Persistencia sin destello (FOUC): `/static/js/theme.js` se ejecuta de forma síncrona en `<head>` (100 % compatible con CSP `script-src 'self'`).

## 4. Ritmo espacial, forma y movimiento

- **Espaciado**: escala estricta de 4 px (`--space-1` a `--space-12`).
- **Radios**: `--radius-xs` (4 px), `--radius-sm` (6 px), `--radius-md` (8 px), `--radius-lg` (12 px), `--radius-full` (solo sellos y píldoras de filtro).
- **Movimiento**: `--duration-fast` (`130ms`), `--duration-normal` (`200ms`), curva exponencial `--ease-out: cubic-bezier(0.16, 1, 0.3, 1)`. Totalmente suprimido bajo `prefers-reduced-motion: reduce`.

## 5. Firma visual y componentes principales

| Componente | Clases CSS | Comportamiento y alcance |
|---|---|---|
| **Banda de composición** (firma) | `.ledger-summary`, `.composition`, `.composition__svg` | Barra proporcional SVG 100 % CSP-safe (`Capital` / `Interés` / `Mora` / `Recuperado`) con leyenda tabular en Dashboard, Detalle de préstamo, Comprobante y Panel de riesgo. |
| **Franja KPI** | `.kpi-strip`, `.kpi` | Indicadores estructurados con divisores hairline (2 col móvil, 3–5 col escritorio). |
| **Tabla híbrida** | `.desktop-only .table-wrapper`, `.mobile-only .card-list` | Tabla financiera densa con columnas `.num` a la derecha en ≥768 px; tarjetas/filas táctiles en <768 px. |
| **Paleta de comandos** | `<dialog id="cmdk-dialog" class="cmdk">` | Atajo `Ctrl+K` / `⌘K`, búsqueda en vivo contra `/api/search`, navegación por teclado (`↑`/`↓`/`Enter`/`Esc`), fallback nativo a `/buscar`. |
| **Importes rápidos** | `.quick-amounts`, `.quick-pill[data-fill-target]` | Rellena `#monto` con valores exactos del backend (Interés, Mora, Liquidar total) sin duplicar matemática en JS. |
| **Subnavegación** | `.subnav`, `.subnav__link` | Pestañas con estado `aria-current="page"` en Clientes, Flujo de caja, Consolidación, Refinanciamiento, Administración y Cuenta. |
| **Migas de pan** | `.breadcrumb` | Reemplaza por completo cualquier eyebrow/kicker sobre `<h1>`. |
| **Comparativa financiera** | `.compare-grid`, `.compare-card` | Comparación lado a lado «Actual vs. Proyectado» en Consolidación y Refinanciamiento. |
| **Autenticación dividida** | `.auth-split`, `.auth-aside`, `.auth-card` | Panel arquitectónico Midnight Indigo + formulario limpio en Login, 2FA y Bloqueo por inactividad. |
| **Shell móvil táctil** | `.bottom-nav`, `.bottom-nav__pill`, `.menu-sheet` | 5 destinos al alcance del pulgar con acción central `Abonar`, safe-areas iOS/Android y hoja inferior plegable sin JS obligatorio. |
