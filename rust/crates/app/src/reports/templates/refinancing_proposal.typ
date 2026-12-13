#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Propuesta de refinanciamiento",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Propuesta de refinanciamiento",
  title: data.title,
  subtitle: data.subtitle,
  badge: "PROPUESTA INFORMATIVA · NO EJECUTADA",
  badge-tone: "warning",
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Préstamo origen", value: data.loan_ref, mono: true),
    (label: "Tasa actual → propuesta", value: data.rate_transition),
    (label: "Modalidad propuesta", value: data.term_summary),
  ),
)

#kpi-grid(data.kpis, cols: data.kpis.len())

#section-head("01", "Comparación de condiciones", right-note: "Situación actual frente a propuesta")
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
      status-pill(data.loan_ref, tone: "neutral"),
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
      text(size: 8.5pt, weight: "bold", fill: c-brand-deep)[Nueva obligación propuesta],
      status-pill("Proyección", tone: "brand"),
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

#section-head("02", "Composición del nuevo importe financiado")
#fin-table(
  columns: (65%, 35%),
  aligns: (left, right),
  headers: ("Concepto", "Valor"),
  rows: data.breakdown.map(r => (r.label, text(weight: if r.bold { "semibold" } else { "regular" })[#r.value])),
  totals: ("Nuevo total financiado", data.new_total_fmt),
  font-size: 8pt,
  cell-pad-y: 5pt,
)

#if data.notes != "" {
  section-head("03", "Observaciones de la propuesta")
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
  title: "Documento meramente informativo",
  body: "Esta propuesta simula un refinanciamiento sobre el saldo calculado a la fecha de corte y no ha sido ejecutada. Al exportarla no se modifica ni cierra ningún préstamo. Las cifras definitivas pueden variar si transcurren días o se registran abonos antes de formalizar la operación.",
)
