#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Resumen financiero",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Resumen financiero del cliente",
  title: data.name,
  subtitle: "Situación consolidada de sus obligaciones y pagos registrados a la fecha de corte.",
  badge: data.status_badge,
  badge-tone: data.status_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Registro en sistema", value: data.registered_fmt, mono: true),
    (label: "Obligaciones activas", value: data.active_count_fmt),
    (label: "Obligaciones finalizadas", value: data.finished_count_fmt),
  ),
)

#kpi-grid(data.primary_kpis, cols: 4)

#if data.has_progress {
  progress-card(
    title: "Capital amortizado sobre obligaciones vigentes",
    pct: data.repaid_pct,
    pct-label: data.repaid_pct_label,
    left-detail: data.repaid_left,
    right-detail: data.repaid_right,
    tone: if data.has_overdue { "warning" } else { "success" },
  )
}

#if data.has_pending_share {
  share-bar(
    title: "Composición del saldo pendiente total",
    segments: data.pending_segments,
    caption: "Desglose del saldo exigible a la fecha de corte entre capital, intereses corrientes y mora.",
  )
}

#section-head("01", "Obligaciones vigentes", right-note: data.active_rows_note)
#fin-table(
  columns: (8%, 11%, 13%, 13%, 12%, 12%, 13%, 10%, 8%),
  aligns: (left, left, right, right, right, right, right, left, right),
  headers: ("Ref.", "Inicio", "Monto orig.", "Cap. pend.", "Interés", "Mora", "Saldo total", "Próx. pago", "Estado"),
  rows: data.active_rows.map(r => (
    mono(r.id, size: 7.2pt, weight: "semibold"),
    mono(r.date, size: 7.1pt),
    r.principal,
    r.capital_pending,
    r.interest,
    if r.has_late { text(fill: c-danger, weight: "semibold")[#r.late] } else { text(fill: c-muted)[#r.late] },
    text(weight: "semibold", fill: c-ink)[#r.pending],
    mono(r.next_due, size: 7.1pt, fill: c-muted),
    if r.has_late { text(fill: c-danger, weight: "semibold")[#r.delay] } else { text(fill: c-success, weight: "medium")[#r.delay] },
  )),
  totals: if data.active_rows.len() > 0 {
    (
      "Total",
      "",
      data.active_principal_total,
      data.capital_pending_fmt,
      data.interest_pending_fmt,
      data.late_pending_fmt,
      data.total_pending_fmt,
      "",
      "",
    )
  } else { none },
  empty-text: "El cliente no tiene obligaciones activas a la fecha de corte.",
  font-size: 7.1pt,
  cell-pad-y: 4.2pt,
)

#if data.closed_rows.len() > 0 {
  section-head("02", "Obligaciones finalizadas y cerradas", right-note: data.closed_rows_note)
  fin-table(
    columns: (10%, 14%, 18%, 20%, 16%, 22%),
    aligns: (left, left, left, right, right, left),
    headers: ("Ref.", "Fecha inicio", "Estado", "Monto original", "Tasa mensual", "Modalidad"),
    rows: data.closed_rows.map(r => (
      mono(r.id, size: 7.3pt),
      mono(r.date, size: 7.3pt),
      status-pill(r.status, tone: r.status_tone),
      r.principal,
      r.rate,
      r.frequency,
    )),
    totals: ("Total", "", "", data.closed_principal_total, "", ""),
    font-size: 7.4pt,
    cell-pad-y: 4.2pt,
  )
}

#section-head(if data.closed_rows.len() > 0 { "03" } else { "02" }, "Pagos recientes registrados", right-note: data.payments_note)
#fin-table(
  columns: (11%, 13%, 14%, 22%, 20%, 20%),
  aligns: (left, left, left, right, right, right),
  headers: ("Abono", "Préstamo", "Fecha", "Valor pagado", "Abono capital", "Interés aplicado"),
  rows: data.recent_payments.map(p => (
    mono(p.id, size: 7.3pt, fill: c-muted),
    mono(p.loan_id, size: 7.3pt),
    mono(p.date, size: 7.3pt),
    text(weight: "semibold", fill: c-ink)[#p.amount],
    p.capital,
    p.interest,
  )),
  totals: if data.recent_payments.len() > 0 {
    (
      "Subtotal",
      "",
      "",
      data.recent_total_fmt,
      data.recent_capital_fmt,
      data.recent_interest_fmt,
    )
  } else { none },
  empty-text: "No se registran pagos recientes a la fecha de corte.",
  font-size: 7.5pt,
  cell-pad-y: 4.3pt,
)

#callout(
  tone: "info",
  title: "Sobre este resumen financiero",
  body: "Este documento presenta únicamente la situación de sus obligaciones y pagos calculados por el sistema a la fecha de corte indicada. Las obligaciones finalizadas no tienen saldo pendiente. Para ver el movimiento completo de un préstamo específico, solicite su estado de cuenta individual.",
)
