#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Propuesta de consolidación",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Propuesta de consolidación de obligaciones",
  title: data.title,
  subtitle: data.subtitle,
  badge: "PROPUESTA INFORMATIVA · NO EJECUTADA",
  badge-tone: "warning",
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Obligaciones a unificar", value: data.loans_count_fmt),
    (label: "Tasa media → propuesta", value: data.rate_transition),
    (label: "Modalidad propuesta", value: data.term_summary),
  ),
)

#kpi-grid(data.kpis, cols: data.kpis.len())

#section-head("01", "Comparación financiera", right-note: "Múltiples obligaciones frente a una sola")
#grid(
  columns: (1fr, 1fr),
  column-gutter: 8pt,
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
  )[
    #grid(
      columns: (1fr, auto),
      text(size: 8.5pt, weight: "bold", fill: c-ink)[Situación actual],
      status-pill(data.loans_count_fmt, tone: "neutral"),
    )
    #v(6pt)
    #for item in data.before_items [
      #grid(
        columns: (1fr, auto),
        text(size: 7.7pt, fill: c-muted)[#item.label],
        text(size: 7.9pt, weight: "semibold", fill: c-ink)[#item.value],
      )
      #v(3.5pt)
    ]
  ],
  block(
    width: 100%,
    fill: c-brand-soft,
    stroke: 0.7pt + c-brand-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
  )[
    #grid(
      columns: (1fr, auto),
      text(size: 8.5pt, weight: "bold", fill: c-brand-deep)[Obligación consolidada],
      status-pill("1 obligación", tone: "brand"),
    )
    #v(6pt)
    #for item in data.after_items [
      #grid(
        columns: (1fr, auto),
        text(size: 7.7pt, fill: c-slate)[#item.label],
        text(size: 7.9pt, weight: "bold", fill: c-brand-deep)[#item.value],
      )
      #v(3.5pt)
    ]
  ],
)

#section-head("02", "Obligaciones incluidas en la propuesta", right-note: data.loans_count_fmt)
#fin-table(
  columns: (10%, 15%, 13%, 21%, 20%, 21%),
  aligns: (left, left, right, right, right, right),
  headers: ("Préstamo", "Fecha inicio", "Tasa mens.", "Capital pend.", "Interés corr.", "Saldo a cons."),
  rows: data.original_loans.map(l => (
    mono(l.id, size: 7.4pt, weight: "semibold"),
    mono(l.date, size: 7.3pt),
    l.rate,
    l.capital,
    l.interest,
    text(weight: "semibold", fill: c-ink)[#l.total],
  )),
  totals: (
    "Total",
    "",
    data.avg_rate_fmt,
    data.total_capital_fmt,
    data.total_interest_fmt,
    data.total_pending_fmt,
  ),
  font-size: 7.5pt,
  cell-pad-y: 4.5pt,
)

#if data.notes != "" {
  section-head("03", "Observaciones")
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 5pt,
    inset: (x: 10pt, y: 7.5pt),
    breakable: false,
  )[
    #text(size: 8pt, fill: c-body)[#data.notes]
  ]
}

#callout(
  tone: "warning",
  title: "Propuesta informativa no vinculante",
  body: "Este documento refleja una simulación de consolidación con los saldos calculados a la fecha de corte y no ha ejecutado cambios en la base de datos. Las comparaciones de costo son estimaciones orientativas basadas en los parámetros indicados.",
)
