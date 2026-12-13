#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Informe interno de cliente",
  reference: data.reference,
  generated-at: data.generated_at,
  confidential: true,
)

#hero-banner(
  kicker: "Informe administrativo interno · Confidencial",
  title: data.name,
  subtitle: "Análisis integral del cliente: historial de obligaciones, comportamiento de pago, scoring y límite crediticio.",
  badge: "CONFIDENCIAL · USO INTERNO",
  badge-tone: "danger",
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Registro", value: data.registered_fmt, mono: true),
    (label: "Riesgo interno", value: data.risk_category),
    (label: "Puntaje crediticio", value: data.score_short, mono: true),
  ),
)

#callout(
  tone: "danger",
  title: "Documento restringido a administración",
  body: "Contiene evaluaciones internas de riesgo, puntaje crediticio, límites sugeridos y notas privadas. No debe compartirse con el cliente; utilice el Resumen Financiero Externo para entrega al titular.",
)

#section-head("01", "Evaluación crediticia interna", right-note: "Motor de scoring y riesgo")
#score-gauge(
  score: data.credit_score,
  score-band: data.score_band,
  risk-label: data.risk_category,
  risk-tone: data.risk_tone,
  confidence: data.confidence_fmt,
  avg-days: data.avg_days_fmt,
  historical-loans: data.historical_loans_fmt,
  limit-value: data.limit_suggested,
  limit-note: data.limit_justification,
)

#if data.recommendations.len() > 0 {
  block(
    width: 100%,
    fill: white,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 8pt),
    breakable: false,
    above: 4pt,
    below: 4pt,
  )[
    #text(size: 7.4pt, weight: "bold", fill: c-ink)[Recomendaciones del sistema]
    #v(4pt)
    #for rec in data.recommendations [
      #text(size: 7.8pt, fill: c-body)[• #h(3pt) #rec]
      #v(2.5pt)
    ]
  ]
}

#if data.score_history.len() > 0 {
  section-head("02", "Historial de cambios de puntaje", right-note: "Últimos registros")
  fin-table(
    columns: (14%, 13%, 13%, 12%, 48%),
    aligns: (left, right, right, right, left),
    headers: ("Fecha", "Anterior", "Nuevo", "Variación", "Motivo registrado"),
    rows: data.score_history.map(s => (
      mono(s.date, size: 7.3pt),
      mono(s.previous, size: 7.3pt, fill: c-muted),
      mono(s.current, size: 7.3pt, weight: "semibold"),
      text(
        weight: "semibold",
        fill: if s.delta_positive { c-success } else if s.delta_negative { c-danger } else { c-muted },
      )[#s.delta],
      s.reason,
    )),
    font-size: 7.4pt,
    cell-pad-y: 4pt,
  )
}

#let sec-fin = if data.score_history.len() > 0 { "03" } else { "02" }
#let sec-obl = if data.score_history.len() > 0 { "04" } else { "03" }
#let sec-pay = if data.score_history.len() > 0 { "05" } else { "04" }
#let sec-not = if data.score_history.len() > 0 { "06" } else { "05" }

#section-head(sec-fin, "Posición financiera actual")
#kpi-grid(data.primary_kpis, cols: 4)
#kpi-grid(data.secondary_kpis, cols: 4)

#section-head(sec-obl, "Obligaciones del cliente", right-note: data.all_loans_note)
#fin-table(
  columns: (7%, 11%, 11%, 13%, 13%, 11%, 11%, 13%, 10%),
  aligns: (left, left, left, right, right, right, right, right, right),
  headers: ("Ref.", "Inicio", "Estado", "Orig.", "Cap. pend.", "Interés", "Mora", "Saldo", "Atraso"),
  rows: data.all_rows.map(r => (
    mono(r.id, size: 7.1pt, weight: "semibold"),
    mono(r.date, size: 7.0pt),
    r.status,
    r.principal,
    r.capital_pending,
    r.interest,
    if r.has_late { text(fill: c-danger, weight: "semibold")[#r.late] } else { text(fill: c-muted)[#r.late] },
    text(weight: "semibold", fill: c-ink)[#r.pending],
    if r.has_late { text(fill: c-danger, weight: "semibold")[#r.delay] } else { text(fill: c-success)[#r.delay] },
  )),
  totals: if data.all_rows.len() > 0 {
    (
      "Total",
      "",
      "",
      data.all_principal_total,
      data.capital_pending_fmt,
      data.interest_pending_fmt,
      data.late_pending_fmt,
      data.total_pending_fmt,
      "",
    )
  } else { none },
  empty-text: "El cliente no registra obligaciones.",
  font-size: 7.0pt,
  cell-pad-y: 4pt,
)

#section-head(sec-pay, "Pagos recientes registrados", right-note: data.payments_note)
#fin-table(
  columns: (11%, 13%, 14%, 22%, 20%, 20%),
  aligns: (left, left, left, right, right, right),
  headers: ("Abono", "Préstamo", "Fecha", "Valor pagado", "Capital", "Interés"),
  rows: data.recent_payments.map(p => (
    mono(p.id, size: 7.3pt, fill: c-muted),
    mono(p.loan_id, size: 7.3pt),
    mono(p.date, size: 7.3pt),
    text(weight: "semibold", fill: c-ink)[#p.amount],
    p.capital,
    p.interest,
  )),
  totals: if data.recent_payments.len() > 0 {
    ("Subtotal", "", "", data.recent_total_fmt, data.recent_capital_fmt, data.recent_interest_fmt)
  } else { none },
  empty-text: "Sin pagos registrados.",
  font-size: 7.4pt,
  cell-pad-y: 4pt,
)

#if data.notes != "" {
  section-head(sec-not, "Notas administrativas privadas")
  callout(tone: "neutral", title: "Observaciones internas", body: data.notes)
}
