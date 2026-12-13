# Auditoría visual de los documentos PDF

## Metodología

1. Generación de línea base antes de cambios (`/tmp/pdfreports/before`, 10 PDFs)
   y rasterización con `pdftoppm`.
2. Generación de todas las muestras tras la migración a Typst 0.15
   (`/tmp/pdfreports/after`, 17 PDFs, 25 páginas totales).
3. Inspección visual página por página en color (`-r 95`) y validación de
   impresión en escala de grises (`pdftoppm -gray`).

## Defectos de la línea base (`printpdf`) resueltos

- Cabeceras de columnas numéricas alineadas a la izquierda sobre cifras
  alineadas a la derecha → **resuelto** (`fin-table` hereda alineación por columna).
- Tablas más angostas que el área útil dejando franjas grises sobrantes en
  simulación, comprobante y resumen de cliente → **resuelto** (100 % del ancho).
- Paleta Teal y Helvetica desconectadas del Design System V2 → **resuelto**
  (Midnight Indigo + Cobalt + Onest tabular + Chivo Mono).
- Signo negativo mal ubicado (`$-3.350.000,00`) → **resuelto** (`-$3.350.000,00`).
- Porcentajes que sumaban `101 %` en ejecutivo → **resuelto** (residuo mayor = `100,0 %`).
- Documentos de cliente (simulación, estado de cuenta, comprobante, resumen)
  visualmente planos sin jerarquía → **resuelto** (hero banners, KPIs destacados,
  barras de avance de amortización, gráficos vectoriales de área y composición).

## Defectos detectados y corregidos durante el ciclo visual V2

| Documento | Hallazgo visual / de datos | Corrección aplicada |
|---|---|---|
| Todos (tarjetas KPI) | Tarjetas sin `hint` quedaban más bajas que sus vecinas en la misma fila | `kpi-grid` detecta filas con `hint` y reserva altura uniforme (`reserve-hint`) |
| Cartera pág. 2 (`06-cartera-2.png`) | Columnas `Interés`, `Mora`, `Saldo` se tocaban y `1046 d` / `Al día` se partían en 2 líneas | Rebalanceo de anchos exactos (100 %) + `cell-pad-x: 3.2pt` y `font-size: 6.7pt` |
| Económico pág. 2 (`08-informe-economico-2.png`) | Meses del gráfico aparecían en orden cronológico inverso | Ordenamiento ascendente por `YYYY-MM` antes de renderizar tabla y gráfico |
| Riesgo (`14-informe-riesgo-1.png`) | Filas ordenadas con `BAJO` antes de `ALTO` | Ordenamiento explícito `ALTO → MEDIO → BAJO`, luego mora y saldo descendente |
| Propuesta consolidación (`16-propuesta-consolidacion-1.png`) | Suma de columna `Saldo total` incluía mora mientras el total del simulador usaba interés corriente | Alineación exacta con `ConsolidationService::simulate` y registro de hallazgo en `FINANCIAL_DATA_CONTRACTS.md` |
| Comprobante consolidación (`17`) | Consulta usaba `p.frecuencia` en lugar de `p.frecuencia_pago` | Corrección de columna SQL y verificación 200 OK |
| Simulación gráfico (`10-simulacion-lineal-1.png`) | Etiqueta inicial y fechas X muy próximas al trazo | Ajuste fino de desplazamiento (`dx: 8pt`) y padding superior de eje X (`5pt`) |

## Impresión en escala de grises

Verificada sobre `01-estado-cuenta.pdf` y `10-simulacion-lineal.pdf` con
`pdftoppm -png -gray`: todos los encabezados, KPIs, píldoras de estado, barras
de progreso, gráficos vectoriales y tablas conservan contraste nítido sin
depender del color.
