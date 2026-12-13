#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Actividad financiera",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Libro cronológico · Actividad financiera",
  title: "Informe de actividad y movimientos",
  subtitle: "Registro cronológico trazable de desembolsos, abonos recibidos y operaciones de reestructuración en el período.",
  badge: data.period_badge,
  badge-tone: "brand",
  meta: (
    (label: "Período consultado", value: data.period_label),
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Movimientos listados", value: data.count_fmt, mono: true),
    (label: "Flujo neto de efectivo", value: data.net_flow_fmt),
  ),
)

#section-head("01", "Resumen de flujo del período")
#kpi-grid(data.kpis, cols: 4)

#section-head("02", "Totales por tipo de movimiento", right-note: "Sin doble contabilización")
#fin-table(
  columns: (34%, 14%, 26%, 26%),
  aligns: (left, right, left, right),
  headers: ("Tipo de movimiento", "Operaciones", "Efecto en caja", "Monto acumulado"),
  rows: data.type_totals.map(t => (
    status-pill(t.label, tone: t.tone),
    mono(t.count, size: 7.4pt),
    text(fill: c-muted)[#t.effect],
    text(weight: "semibold", fill: if t.tone == "success" { c-success } else if t.tone == "danger" { c-danger } else { c-ink })[#t.amount],
  )),
  totals: ("Flujo neto de caja (Entradas − Salidas)", data.cash_ops_count, "Efectivo neto del período", data.net_flow_fmt),
  font-size: 7.5pt,
  cell-pad-y: 4.5pt,
)

#section-head("03", "Detalle cronológico de movimientos", right-note: data.detail_note)
#fin-table(
  columns: (11%, 15%, 10%, 22%, 14%, 14%, 14%),
  aligns: (left, left, center, left, right, right, right),
  headers: ("Fecha", "Tipo", "Ref.", "Cliente", "Entrada (+)", "Salida (−)", "Desglose / Nota"),
  rows: data.entries.map(e => (
    mono(e.date, size: 7.1pt),
    status-pill(e.type_label, tone: e.tone),
    mono(e.reference, size: 7.1pt, fill: c-muted),
    text(weight: "medium", fill: c-ink)[#e.client],
    if e.inflow != "" { text(weight: "semibold", fill: c-success)[#e.inflow] } else { text(fill: c-subtle)[—] },
    if e.outflow != "" { text(weight: "semibold", fill: c-danger)[#e.outflow] } else { text(fill: c-subtle)[—] },
    text(size: 6.9pt, fill: c-muted)[#e.detail],
  )),
  totals: if data.entries.len() > 0 {
    ("Totales", "", data.count_fmt, "", data.total_inflow_fmt, data.total_outflow_fmt, data.net_flow_fmt)
  } else { none },
  empty-text: "No se registran movimientos financieros en el período consultado.",
  font-size: 7.2pt,
  cell-pad-y: 4pt,
)

#callout(
  tone: "info",
  title: "Criterio de no duplicación",
  body: "Los desembolsos representan salidas de efectivo y los abonos representan entradas (desglosadas en capital, interés y mora). Los refinanciamientos y consolidaciones se listan con fines de trazabilidad sin duplicar entradas ni salidas de efectivo ya registradas.",
)
