#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Propuesta de financiación",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Propuesta de financiación",
  title: "Simulación de préstamo",
  subtitle: data.subtitle,
  badge: "COP · PROYECCIÓN INFORMATIVA",
  badge-tone: "brand",
  meta: (
    (label: "Monto solicitado", value: data.amount_fmt),
    (label: "Tasa mensual", value: data.rate_fmt),
    (label: "Plazo y frecuencia", value: data.term_summary),
    (label: "Fecha de simulación", value: data.start_long),
  ),
)

#kpi-grid(data.kpis, cols: data.kpis.len())

#section-head("01", "Condiciones de la simulación", right-note: data.system_short)
#kv-card(data.conditions, cols: 3)

#section-head("02", "Visualización del crédito", right-note: "Capital e intereses proyectados")
#share-bar(
  title: "Composición del total proyectado a pagar",
  segments: data.composition,
  caption: "Proporción del monto total entre el capital prestado y los intereses causados a lo largo del plan.",
)
#if data.curve_points.len() >= 2 {
  area-line-chart(
    title: "Evolución del saldo de capital pendiente",
    points: data.curve_points,
    max-label: data.curve_max_label,
    mid-label: data.curve_mid_label,
    start-value-label: data.curve_start_label,
    end-value-label: "Saldo $0,00",
    caption: "Saldo de capital pendiente después de cada cuota. La última cuota liquida completamente la obligación.",
    color: "brand",
    height: 34mm,
  )
}

#section-head("03", "Plan de amortización completo", right-note: data.rows_count_label)
#fin-table(
  columns: (8%, 16%, 19%, 19%, 18%, 20%),
  aligns: (center, left, right, right, right, right),
  headers: ("#", "Fecha est.", "Cuota", "Abono capital", "Interés", "Saldo restante"),
  rows: data.rows.map(r => (
    mono(r.number, size: 7.4pt, fill: c-muted),
    mono(r.date, size: 7.4pt),
    text(weight: "semibold", fill: c-ink)[#r.installment],
    r.capital,
    text(fill: c-warning)[#r.interest],
    r.balance,
  )),
  totals: (
    "",
    "Totales del plan",
    data.total_fmt,
    data.total_capital_fmt,
    data.total_interest_fmt,
    "$0,00",
  ),
  font-size: 7.6pt,
  cell-pad-y: 4.3pt,
)

#section-head("04", "Cómo leer esta propuesta")
#block(
  width: 100%,
  fill: c-surface,
  stroke: 0.6pt + c-border,
  radius: 5.5pt,
  inset: (x: 11pt, y: 8.5pt),
  breakable: false,
)[
  #for item in data.explanation [
    #text(size: 7.9pt, fill: c-body)[• #h(3pt) #item]
    #v(3pt)
  ]
]

#callout(
  tone: "warning",
  title: "Esta simulación es una proyección informativa",
  body: "No constituye aprobación, desembolso ni oferta vinculante de crédito. Las condiciones definitivas se acuerdan al formalizar el préstamo. Las cifras provienen directamente del motor financiero del sistema con los parámetros ingresados y no incluyen comisiones ni seguros adicionales.",
)
