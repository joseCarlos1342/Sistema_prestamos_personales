# Auditoría visual y comparativa Antes / Después (Impeccable Critique & Audit)

## 1. Hallazgos críticos en la versión inicial (Antes — SHA `77ea978`)

Evaluados mediante capturas reales en Chromium (132 vistas) e inspección bajo `craft-floor.md` y `mode-operate.md`:

| # | Problema detectado | Evidencia | Resolución en V2 |
|---|---|---|---|
| 1 | **Muro de tarjetas en Cartera (`/prestamos`)**: 7 tarjetas cuadradas con botón «Abrir» desalineado en filas con mora; sin botón directo de abono. | `loans-list-1440-light.png` | Tabla financiera híbrida en ≥768 px con columnas `.num` a la derecha y botones `Abonar` + `Detalle`; filas táctiles limpias en <768 px. |
| 2 | **Bloque hero genérico pastel + botón verde neón en Dark Mode** (`#e6f0ea` / `#63d6a9`). | `dashboard-1440-light.png`, `dashboard-1440-dark.png` | Reemplazo total por mundo **Cámara de Compensación**: riel Midnight Indigo (`#0F172A`), hoja blanca, acento Cobalto (`#1D4ED8` / `#2563EB`) y banda SVG de composición. |
| 3 | **Barra lateral sin iconos y con doble indicador** (borde izquierdo `inset 2px` + punto verde) y altura desfasada en páginas largas. | `dashboard-1440-light.png` | Riel Midnight Indigo de altura completa con icono uniforme en cada destino, CTA superior (`Registrar abono` + `+`), sin barras laterales en ítems. |
| 4 | **Violaciones de `craft-floor.md`**: `.page-kicker` sobre `<h1>` en 3 vistas, barras de color de un solo lado (`border-left: 3px`) en `.alert` y `.offline-banner`, `backdrop-filter` decorativo, encabezados `clamp()`, doble elevación (borde + sombra) en `auth-card`. | `loan-detail-1440-light.png`, `login-1440-light.png` | Eliminados el 100 %: reemplazados por `<nav class="breadcrumb">`, bordes completos semánticos + icono, escala fija `rem` y elevación declarada una sola vez. |
| 5 | **Login genérico flotando en vacío beige**, sin identidad de producto ni contexto de seguridad. | `login-1440-light.png` | Diseño arquitectónico dividido `.auth-split` (panel Midnight Indigo + formulario blanco) en Login, 2FA y Bloqueo. |
| 6 | **Columnas monetarias alineadas a la izquierda** en tablas de historial, flujo de caja y estado de cuenta. | `loan-detail-1440-light.png`, `cashflow-1440-light.png` | Clase `.num` (`text-align: right; font-variant-numeric: tabular-nums`) en todas las columnas monetarias y numéricas. |
| 7 | **Bugs HTML preexistentes**: etiqueta `</div>` literal dentro de `<title>` en `cashflow/index.html`, `</div>` huérfano al final de `dashboard.html`, aviso «Desliza horizontalmente» visible a 1440 px en `loans/detail.html`. | Código fuente y capturas | Corregidos por completo. |
| 8 | **Destello de tema (FOUC)** al cargar en modo oscuro/claro porque `app.js` usa `defer`. | `base.html` | Nuevo `/static/js/theme.js` síncrono en `<head>` (100 % compatible con CSP `script-src 'self'`). |
| 9 | **Hallazgos iterativos de Impeccable + Playwright E2E durante V2**: `overused-font` (`Geist`), `nested-interactive` en `/abonar`, recorte inferior del sidebar a 900 px, `Escape` interceptado en `<input type="search">` de `Ctrl+K`, y banner offline tapando el botón submit en móvil 390 px. | `impeccable detect`, `audit-mid`, `e2e_flows.mjs` | Todos resueltos y verificados: cambio a **Onest + Chivo Mono** (**0 hallazgos `slop`**), enlace fuera de `<summary>`, sidebar compacto visible completo a 900 px, cierre inmediato con `Escape` y banner offline reubicado bajo la cabecera en móvil. |

## 2. Resultado de Impeccable Detect (después)

- **Hallazgos de categoría `slop`**: **0** (sobre todos los archivos CSS y plantillas HTML en `rust/crates/web/`).
- **Nota**: Las únicas advertencias restantes de `impeccable detect` son de comparación contra el `DESIGN.md` heredado del sistema Python en la raíz del repositorio (que permanece intacto por restricción obligatoria de alcance).
