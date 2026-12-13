# Design System documental (V2 — Typst)

Identidad editorial propia armonizada con el rediseño web V2 (`DESIGN_SYSTEM.md`),
construida en `crates/app/src/reports/templates/components.typ` e inspirada en
estándares fintech modernos (Stripe, Mercury, Wise).

## Página y retícula

- **Formato**: US Letter (215,9 × 279,4 mm), estándar colombiano.
- **Márgenes**: `14,5 mm` laterales, `16 mm` superior, `16,5 mm` inferior.
- **Encabezado corriente**: suprimido en página 1 (donde gobierna el bloque
  hero); activo desde página 2 con marca geométrica, nombre del documento y
  referencia.
- **Pie de página**: referencia, fecha de generación y `Página X de Y` en
  `Chivo Mono` en todas las páginas.

## Paleta editorial y accesibilidad

| Token | Hex | Uso |
|---|---|---|
| Ink (Midnight Indigo) | `#0F172A` | Encabezado hero, tarjeta KPI destacada, reglas de totales |
| Brand (Cobalt) | `#1D4ED8` | Acento funcional, índices de sección, serie principal de gráficos |
| Slate / Body / Muted | `#1E293B` / `#334155` / `#64748B` | Jerarquía tipográfica de 3 niveles |
| Surface / Surface 2 / Border | `#F8FAFC` / `#F1F5F9` / `#DCE2EA` | Paneles, cabeceras de tabla, zebra sutil y bordes finos |
| Success (Emerald) | `#047857` / `#ECFDF5` | Al día, pagado, recuperado, entradas |
| Warning (Amber) | `#B45309` / `#FFFBEB` | Interés corriente, proyecciones informativas, riesgo medio |
| Danger (Rose) | `#BE123C` / `#FFF1F2` | Mora, vencido, déficit, riesgo alto, confidencialidad |
| Info (Sky) | `#0369A1` / `#F0F9FF` | Criterios de cálculo, condonaciones |

**Accesibilidad en impresión B/N**: ningún estado depende únicamente del color;
todas las píldoras incluyen texto explícito y borde diferenciado, validado en
escala de grises (`pdftoppm -gray`).

## Tipografía

- **Onest** (`Onest-Variable.ttf`, SIL OFL 1.1) con `number-width: "tabular"`
  global: encabezados, cuerpo, tablas y cifras monetarias alineadas por dígito.
- **Chivo Mono** (`ChivoMono-Variable.ttf`, SIL OFL 1.1): identificadores
  (`#12`, `CONS-#1`), fechas (`12/12/2026`), folios y numeración de páginas.
- **Formato monetario es-CO**: `$1.234.567,89` y negativos `-$3.350.000,00`
  (signo antes de `$`).

## Componentes reutilizables (`components.typ`)

1. `hero-banner`: cabecera Midnight Indigo con emblema vectorial, kicker,
   título, subtítulo, píldora de estado/audiencia y tira de metadatos.
2. `section-head`: sección numerada (`01`, `02`, …) con `sticky: true` para
   eliminar títulos huérfanos.
3. `kpi-grid` / `kpi-card`: rejilla de 2–4 tarjetas con altura uniforme por
   fila y variante destacada oscura (`featured: true`) para jerarquía clara.
4. `kv-card`: panel suave de condiciones en 2–3 columnas.
5. `progress-card`: barra de avance de amortización con porcentaje y extremos.
6. `share-bar`: barra apilada 100 % con porcentajes normalizados (suma exacta
   `100,0 %`) y leyenda con importes.
7. `area-line-chart`, `vbar-chart`, `hbar-chart`: gráficos vectoriales puros
   en Typst con ejes formateados y texto seleccionable.
8. `score-gauge`: medidor visual de puntaje interno `0–1000` con bandas de
   riesgo.
9. `fin-table`: tabla 100 % ancho con cabeceras alineadas al tipo de dato,
   `table.header(repeat: true)` multipágina, notas de ancho completo y totales
   cohesivos.
10. `callout` y `signature-block`.
