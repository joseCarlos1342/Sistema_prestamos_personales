# DESIGN SYSTEM — Interfaz Rust

> Describe la interfaz **Rust** y prevalece sobre `DESIGN.md` de la raíz
> (sistema Python histórico, intacto).
> Fuente de verdad: `crates/web/static/css/tokens.css` y
> `crates/web/static/css/{base,layout,components}.css`. Dirección y
> decisiones del rediseño: `design/redesign/`.

## Identidad

**«El libro mayor, hecho pantalla»**: la consola de operación de un
prestamista se lee como un estado financiero correcto. Líneas finas,
columnas alineadas, cifras tabulares, sellos de estado y un único acento
verde tinta.

## Principios

1. **Mobile first real**: la base se escribe para 320–430 px y se amplía con
   `min-width` (480, 768, 1024, 1280).
2. **Un único set de tokens**: sin paletas por página, sin `!important`,
   sin estilos inline (compatible con CSP `style-src 'self'`).
3. **Accesibilidad como criterio de aceptación**: contraste AA, foco
   visible, formularios etiquetados, un solo `h1`, objetivos ≥ 44 px.
4. **Mejora progresiva**: HTML semántico y formularios funcionan sin JS; el
   JS solo mejora (tema, PWA, estado de carga, cierre de la hoja).
5. **Dinero exacto**: los importes se formatean en el servidor
   (`rust_decimal`, filtro `money` → `$23.318.965,07`), nunca con `float` en
   el cliente.

## Tipografía

- **Public Sans** (SIL OFL 1.1), variable 100–900, autoalojada en
  `static/fonts/PublicSans-Variable.woff2` (CSP `font-src 'self'`, offline).
- Escala: `--text-2xs` 11 px · `--text-xs` 12 · `--text-sm` 13 ·
  `--text-base` 15 · `--text-md` 16 · `--text-lg` 18 · `--text-xl` 21 ·
  `--text-2xl` 26 · `--text-3xl` 34.
- **Cifras**: `font-variant-numeric: tabular-nums` en importes, métricas,
  tablas y libros.
- **Micro-etiquetas**: mayúsculas, `letter-spacing: .08–.14em`, peso 700,
  color atenuado (cabeceras de tabla, sellos, grupos de navegación).

## Color

Estrategia contenida: neutros cálidos + un acento. Los temas claro y oscuro
derivan de los mismos tokens semánticos (`data-theme` gana a la preferencia
del sistema).

| Rol | Claro | Oscuro |
|---|---|---|
| Fondo | `#f4f3ef` | `#0f1211` |
| Superficie | `#ffffff` | `#161a18` |
| Superficie 2 | `#faf9f6` | `#1a1f1c` |
| Borde | `#ddd9ce` | `#2c332f` |
| Borde de control | `#8c887c` | `#6e7a73` |
| Texto | `#1a1d1b` | `#e7ebe8` |
| Texto atenuado | `#575c56` | `#a0a9a3` |
| Acento | `#0e5b44` | `#63d6a9` |
| Éxito | `#176a43` | `#6fe0a2` |
| Advertencia | `#7a5200` | `#f2c35b` |
| Peligro | `#a3251d` | `#ff8e84` |
| Información | `#1c568c` | `#9cc8f5` |
| Barra lateral | `#ffffff` | `#0a0d0c` |
| Bloque de saldo | `#e6f0ea` | `#16201b` |

Contraste verificado: texto ≥ 4.5:1 y bordes de control ≥ 3:1 en ambos
temas. El color nunca comunica solo: siempre va con texto (sello, etiqueta).
En tema claro no hay superficies oscuras: la barra lateral es blanca y el
bloque de saldo usa verde papel; en tema oscuro ambos son de tinta.

## Espaciado, forma y profundidad

- Escala de 4 px: `--space-1` … `--space-16`.
- Radios: 4 (sello), 6 (sm), 10 (md), 16 (lg), cápsula solo en chips.
- Sombras solo para capas flotantes (hoja del menú, tarjeta de acceso);
  la estructura usa hairlines y superficies.

## Shell

- **Escritorio (≥1024 px)**: barra lateral de 264 px (marca, búsqueda,
  navegación agrupada, tema y sesión) + contenido centrado a 1240 px.
- **Móvil/tablet**: cabecera compacta (marca, alertas, tema) y barra
  inferior de cinco destinos (Inicio, Cartera, Clientes, Abonar, Menú) con
  hoja de menú completo (`details/summary` + backdrop, sin JS obligatorio).
- **Acceso/bloqueo**: sin navegación; tarjeta centrada sobre el fondo.
- La navegación vive en `partials/nav.html` (un origen para barra lateral y
  hoja): grupos Operación, Herramientas, Análisis, Administración, Cuenta.
  `sheetOnly` reserva enlaces al menú completo cuando se llega a ellos
  desde su módulo.

## Componentes

- **Botones** `.button` + `--primary` (acento), `--secondary` (superficie y
  borde), `--danger`, `--ghost`, `--small`, `--block`. Altura mínima 44 px.
- **Campos** `.input`, `.select`, `.textarea`: borde de control, foco con
  anillo de acento, error con `aria-invalid`.
- **Sellos** `.badge` (+ `--danger`, `--success`, `--warning`, `--info`):
  texto corto en mayúsculas con punto de estado; nunca solo color.
- **Paneles** `.panel` con `.panel__head` (título + enlace de contexto).
- **Métricas** `.metric-grid`/`.metric`: franja tipo libro contable con
  etiqueta micro y cifra tabular; sin tarjetas individuales.
- **Listas** `.list__item` (asunto, meta, importe a la derecha).
- **Tablas** `.table-wrapper` con scroll táctil, cabecera sticky, hover de
  fila; el desbordamiento se anuncia con `.scroll-hint`.
- **Hero de saldo** `.balance-hero`: bloque de tinta con importe grande y
  desglose capital/interés/mora.
- **Libro** `.ledger__row`: pares etiqueta–importe con hairline.
- **Acciones rápidas** `.quick-action`: accesos frecuentes de 48 px.
- **Comprobante** `.receipt`: cabecera con importe, distribución con
  `<progress>` (valores del servidor), saldo resultante destacado.
- **Zona sensible** `.danger-zone`: operaciones excepcionales plegadas,
  separadas y en rojo.
- **Estados**: `.alert`, `.empty-state`, `.offline-banner`, `aria-busy` en
  botones y `[hidden]` siempre efectivo.

## Movimiento

- **Transiciones entre páginas**: View Transitions entre documentos
  (`@view-transition { navigation: auto }`). El contenido (`.app-main`) entra
  con un desplazamiento corto y fundido (260 ms, `cubic-bezier(0.22, 1, 0.36, 1)`)
  y sale en 140 ms; la cabecera y la barra lateral conservan su nombre de
  transición y no se mueven. Sin soporte, la navegación es instantánea.
- **Hojas y acordeones**: curva tipo iOS `cubic-bezier(0.32, 0.72, 0, 1)`,
  320 ms para la hoja inferior y 260 ms para secciones plegables
  (`::details-content` + `interpolate-size`, mejora progresiva).
- **Feedback táctil**: escala 0.96–0.99 al presionar, indicador de destino que
  se despliega, sin resaltado azul del navegador (`touch-action: manipulation`).
- Todo el movimiento se anula con `prefers-reduced-motion: reduce`; las
  capturas de regresión se toman con esa preferencia emulada.

## Patrones de página

- **Dashboard**: hero de saldo → acciones rápidas → libro de cartera y
  ganancias → vencimientos y abonos recientes (dos columnas desde 1024).
- **Cartera**: filtros en panel, recuento, tarjetas de préstamo con importe
  principal y acción «Abrir».
- **Detalle**: hero de saldo, abono, historial a ancho completo y datos /
  operaciones en columna lateral (áreas de rejilla).
- **Clientes**: directorio en una sola lista densa; perfil con préstamos
  primero y ajuste de puntaje después.
- **Acceso**: tarjeta única centrada con nota de seguridad.

## Accesibilidad

WCAG 2.2 AA como referencia: contraste, foco visible en todos los
interactivos, navegación por teclado, `aria-current` en la navegación,
regiones con nombre para tablas desplazables, `prefers-reduced-motion`,
objetivos táctiles de 44 px y estados con texto además de color.

## PWA

`manifest.webmanifest` (tema tinta `#16201b`, fondo papel `#f4f3ef`) y
`sw.js` con precarga del shell estático (incluida la fuente). La cola
offline mantiene la idempotencia: una operación no se presenta como
registrada hasta que el servidor la confirma.

## Mantenimiento

1. Un color nuevo entra como token semántico en `tokens.css` (claro y
   oscuro), nunca literal en un componente.
2. Una clase nueva solo si el patrón se repite en dos o más páginas; si no,
   se compone con lo existente.
3. Nada de estilos inline ni scripts inline (CSP).
4. Tras cambios visuales: capturas en navegador real con
   `rust/scripts/ui_check.sh` (móvil, tablet, escritorio; claro y oscuro).
