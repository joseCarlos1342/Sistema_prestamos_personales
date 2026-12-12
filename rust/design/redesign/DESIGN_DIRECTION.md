# Dirección creativa V2 — Cámara de Compensación (Midnight Rail & Cobalt Ledger)

## 1. Contexto y reemplazo de mundo visual (Impeccable v4.13.8)

Semilla de dirección: `seed:4b2a6a8de7da726e` (`impeccable concept-seed --scope direction --mode operate --replace-world`, candidato asignado #5).

El rediseño V2 sustituye integralmente la identidad V1 (fondo crema `#f4f3ef`, bloque hero verde pastel `#e6f0ea`, botón verde neón `#63d6a9` en modo oscuro, barra lateral sin iconos y pared de tarjetas en cartera) por un mundo visual operativo propio: **Cámara de Compensación**.

## 2. Investigación de referentes (principios extraídos, sin copias)

| Referente | Principio aplicado al sistema Rust |
|---|---|
| **Stripe Dashboard** | Tablas financieras densas con columnas numéricas a la derecha, encabezados limpios y subnavegación por pestañas en módulos profundos. |
| **Mercury** | Jerarquía saldo-primero, color funcional sobrio, separación nítida entre navegación oscura y superficie de trabajo clara. |
| **Linear** | Paleta de comandos global (`Ctrl+K`), densidad disciplinada, navegación con iconografía uniforme y microinteracciones <200 ms. |
| **Ramp / Wise** | Transparencia total en cascadas de pago (mora → interés → capital → extra) y comparativas «Antes vs. Después» en reestructuraciones. |
| **Actual Budget / Firefly III** | Claridad contable en movimientos, folios identificables (`#1`, `#2`) y separación visual entre capital e intereses. |

## 3. Alternativas evaluadas

### Opción A — Cámara de Compensación (Midnight Rail & Cobalt Ledger) [SELECCIONADA]
- **Paleta**: Riel lateral Midnight Indigo (`#0F172A`), lienzo alabastro (`#F3F5F8`), hojas blancas (`#FFFFFF`), acento Cobalto (`#1D4ED8`), cuatro señales semánticas (Cobalto, Esmeralda, Ámbar, Carmesí).
- **Tipografía**: **Onest** (interfaz + cifras tabulares) + **Chivo Mono** (folios, fechas ISO, códigos 2FA).
- **Firma visual**: Banda proporcional de composición y cascada SVG (100 % CSP-safe) integrada en resúmenes de cartera, detalle de préstamo, comprobante de abono y panel de riesgo.
- **Fortalezas**: Autoridad financiera inmediata, contraste AAA en cifras, distinción clara entre chrome y datos, rendimiento excelente en escritorio y móvil, 0 dependencias externas.

### Opción B — Broadsheet Editorial Financiero (Design Annual Plate)
- **Paleta**: Papel mineral casi blanco, tinta carbón `#16181A`, retícula de 12 columnas con marcas de registro y acento lavanda pálido `#DCDDF3`.
- **Evaluación**: Excelente disciplina tipográfica y de líneas hairline, pero las marcas de registro y el bajo contraste del acento reducen la legibilidad de estados de mora y acciones urgentes bajo luz diurna en móvil. Se conservó su disciplina de reglas hairline limpias sin adoptar su estética editorial.

### Opción C — Tablero Espectral Oscuro (Emission-Line Rail)
- **Paleta**: Carbón profundo con señales únicamente por altura/trazo de línea y longitudes de onda saturadas.
- **Evaluación**: Descartada por legibilidad insuficiente en cobros diurnos en exteriores y riesgo de accesibilidad para usuarios con daltonismo. Se conservó su disciplina de alineación estricta de columnas e indicadores.

## 4. Contrato de dirección (Impeccable)

- **THESIS**: Consola financiera operativa inspirada en una cámara de compensación — rechaza el muro de tarjetas genéricas y el bloque hero pastel, priorizando saldos tabulares, composición proporcional y acción a un toque.
- **OWN-WORLD**: Riel Midnight Indigo (`#0F172A`), hojas blancas sobre alabastro (`#F3F5F8`), acento Cobalto (`#1D4ED8`), tipografía Onest + Chivo Mono y banda SVG de composición/cascada.
- **STORY**: El prestamista identifica en 2 segundos cuánto tiene por cobrar, qué clientes están en mora y registra un abono con previsualización exacta sin cambiar de pantalla innecesariamente.
- **FIRST VIEWPORT**: En escritorio, riel Midnight Indigo con CTA rápido `Registrar abono` + `+`, barra superior con `Ctrl+K`, resumen de cartera con banda proporcional SVG y lista priorizada de vencimientos con botón directo `Abonar`. En móvil, cabecera limpia, saldo y banda proporcional, y barra inferior de 5 destinos con `Abonar` destacado al centro del pulgar.
- **FORM**: Candidato arraigado #5 de 7 (`seed:4b2a6a8de7da726e`), reforzado con disciplina de señalización cromática de `wayfinding-cartography-signage-midnight-transit-diagram` y rigor hairline de `design-annual-s-plate-section`.
- **FINISH**: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
