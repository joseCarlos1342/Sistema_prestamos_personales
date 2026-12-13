#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Calendario de pagos",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Planificación y cobranza",
  title: "Calendario de pagos",
  subtitle: data.subtitle,
  badge: data.horizon_badge,
  badge-tone: "brand",
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Horizonte consultado", value: data.horizon_label),
    (label: "Cobro esperado futuro", value: data.expected_horizon_fmt),
    (label: "Saldo vencido actual", value: data.overdue_total_fmt),
  ),
)

#section-head("01", "Resumen del período")
#kpi-grid(data.kpis, cols: 4)
#v(2pt)
#text(size: 7.1pt, fill: c-muted)[
  Los cobros futuros proyectan el plan contractual de cada obligación activa; las obligaciones con cuotas vencidas se consolidan aparte para facilitar el seguimiento operativo.
]

#if data.weekly_bars.len() > 0 {
  section-head("02", "Proyección semanal de cobros esperados", right-note: data.horizon_label)
  vbar-chart(
    items: data.weekly_bars,
    max-label: data.weekly_max_label,
    mid-label: data.weekly_mid_label,
    caption: "Valor esperado de cuotas programadas por semana dentro del horizonte futuro.",
    height: 28mm,
  )
}

#let sec-ov = if data.weekly_bars.len() > 0 { "03" } else { "02" }
#let sec-wk = if data.weekly_bars.len() > 0 { "04" } else { "03" }

#if data.overdue_rows.len() > 0 {
  section-head(sec-ov, "Obligaciones vencidas (cobro prioritario)", right-note: data.overdue_note)
  fin-table(
    columns: (26%, 8%, 13%, 9%, 15%, 14%, 15%),
    aligns: (left, center, left, right, right, right, right),
    headers: ("Cliente", "Prést.", "Próx. vence", "Cuotas", "Esperado", "Mora", "Saldo total"),
    rows: data.overdue_rows.map(o => (
      text(weight: "medium", fill: c-ink)[#o.client],
      mono(o.loan_ref, size: 7.2pt, fill: c-muted),
      mono(o.next_due, size: 7.2pt),
      mono(o.unpaid_installments, size: 7.2pt, weight: "semibold"),
      o.expected,
      text(fill: c-danger, weight: "semibold")[#o.late],
      text(weight: "semibold", fill: c-ink)[#o.pending],
    )),
    totals: (
      "Total vencido",
      data.overdue_loans_count,
      "",
      data.overdue_installments_sum,
      data.overdue_expected_sum,
      data.overdue_late_sum,
      data.overdue_total_fmt,
    ),
    font-size: 7.4pt,
    cell-pad-y: 4.3pt,
  )
}

#section-head(if data.overdue_rows.len() > 0 { sec-wk } else { sec-ov }, "Agenda semanal de vencimientos", right-note: data.weeks_summary_note)
#for week in data.weeks [
  #block(
    width: 100%,
    fill: c-surface-2,
    stroke: 0.5pt + c-border,
    radius: 4pt,
    inset: (x: 9pt, y: 5pt),
    breakable: false,
    sticky: true,
    above: 6pt,
    below: 3pt,
  )[
    #grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      [
        #text(size: 8pt, weight: "bold", fill: c-ink)[#week.title]
        #h(6pt)
        #text(font: "Chivo Mono", size: 7.2pt, fill: c-muted)[#week.range]
      ],
      [
        #text(size: 7.2pt, fill: c-muted)[Esperado: ]
        #text(size: 8.2pt, weight: "bold", fill: if week.has_events { c-brand } else { c-muted })[#week.expected]
      ],
    )
  ]
  #if week.events.len() == 0 {
    pad(left: 4pt, bottom: 2pt)[
      #text(size: 7.2pt, style: "italic", fill: c-muted)[Sin cuotas programadas en esta semana.]
    ]
  } else {
    fin-table(
      columns: (12%, 28%, 8%, 8%, 14%, 13%, 17%),
      aligns: (left, left, center, center, right, right, right),
      headers: ("Fecha", "Cliente", "Prést.", "Cuota", "Capital", "Interés", "Cuota esp."),
      rows: week.events.map(e => (
        mono(e.date, size: 7.3pt),
        text(weight: "medium", fill: c-ink)[#e.client],
        mono(e.loan_ref, size: 7.2pt, fill: c-muted),
        mono(e.number, size: 7.2pt, fill: c-muted),
        e.capital,
        e.interest,
        text(weight: "semibold", fill: c-brand)[#e.installment],
      )),
      font-size: 7.4pt,
      cell-pad-y: 3.8pt,
    )
  }
]

#callout(
  tone: "info",
  title: "Diferencia entre pagos esperados y pagos recibidos",
  body: "Este calendario muestra las cuotas proyectadas según el plan de cada préstamo vigente. Los pagos efectivamente recibidos se registran como abonos y se verifican en el estado de cuenta y en el informe de actividad financiera.",
)
