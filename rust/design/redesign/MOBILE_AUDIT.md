# Auditoría Mobile First y Responsive (V2)

## 1. Matriz de viewports validados en Chromium real

Todas las vistas clave (`/`, `/prestamos`, `/prestamos/1`, `/abonar`, `/clientes`, `/clientes/Ana Perez`, `/flujo_caja`, `/login`) fueron validadas en los **10 viewports obligatorios** en tema claro y oscuro:

| Ancho (px) | Dispositivo representativo | Desbordamiento horizontal (`scrollWidth > innerWidth`) | Observaciones |
|---|---|---|---|
| **320 px** | Móvil compacto (SE) | **0 px** (0 incidencias) | Marca compacta (oculta texto en ≤359 px), barra inferior y hoja de menú utilizables sin corte. |
| **360 px** | Android estándar | **0 px** | Tarjetas móviles de cartera y abonos legibles con cifras completas. |
| **375 px** | iPhone estándar | **0 px** | Navegación con una mano; `Abonar` centrado en la zona natural del pulgar. |
| **390 px** | iPhone 14/15 | **0 px** | Flujo offline + envío de formulario verificados sin obstrucción tras reubicar `.offline-banner` bajo la cabecera. |
| **430 px** | Móvil pantalla grande | **0 px** | Composición proporcional y leyenda en 2 columnas equilibradas. |
| **768 px** | Tablet vertical | **0 px** | Transición limpia a tablas financieras densas (`.desktop-only`) y rejillas `.split` de 2 columnas. |
| **1024 px** | Tablet horizontal / laptop | **0 px** | Activación del riel lateral Midnight Indigo (`256px`) y barra superior con `Ctrl+K`. |
| **1280 px** | Portátil estándar | **0 px** | Todos los grupos de navegación lateral visibles sin scroll forzado. |
| **1440 px** | Escritorio estándar | **0 px** | Máxima densidad operativa con `max-width: 1280px` centrado y márgenes limpios. |
| **1920 px** | Monitor Full HD | **0 px** | Sin estiramiento de líneas de lectura ni tablas deformadas. |

## 2. Ergonomía táctil y teclado virtual

- **Objetivos táctiles**: Botones y campos con `min-height: 44px` en `<1024px`; ítems de barra inferior `58px` de altura con `env(safe-area-inset-bottom)`.
- **Prevención de zoom automático en iOS**: Inputs, selects y textareas a `16px` (`--text-md`) en `<768px`.
- **Acción principal al alcance del pulgar**: `Abonar` ocupa el botón central de la barra inferior con cápsula cobalto de alto contraste.
- **Tablas anchas**: En `<768px` las listas principales (`/prestamos`, `/clientes`, `/riesgo`) adoptan filas/tarjetas compactas dedicadas; las tablas de amortización/historial usan `.table-wrapper` con scroll táctil aislado (`overflow-x: auto; -webkit-overflow-scrolling: touch`) sin desbordar jamás el documento.
- **Hallazgo real detectado y resuelto en pruebas E2E**: En modo sin conexión a 390×844, el banner `.offline-banner` anclado arriba de la barra inferior interceptaba el clic sobre el botón `Registrar préstamo`. Se movió a la franja superior bajo `.app-header`, dejando el botón de envío 100 % accesible.
