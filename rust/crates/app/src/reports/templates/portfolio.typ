#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Informe de cartera",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Cartera de préstamos",
  title: "Informe de cartera",
  subtitle: data.subtitle,
  badge: data.scope_badge,
  badge-tone: data.scope_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Obligaciones incluidas", value: data.loans_count_fmt, mono: true),
    (label: "Filtros aplicados", value: data.filters_label),
    (label: "Saldo total exigible", value: data.total_pending_fmt),
  ),
)

#section-head("01", "Situación general de la cartera")
#kpi-grid(data.row1_kpis, cols: 4)
#kpi-grid(data.row2_kpis, cols: 4)
#kpi-grid(data.row3_kpis, cols: 4)

#section-head("02", "Distribución por condición de cartera", right-note: "Vigente al día vs. en mora vs. cerradas")
#share-bar(
  title: data.status_bar_title,
  segments: data.status_segments,
  caption: data.status_bar_caption,
)
#fin-table(
  columns: (32%, 16%, 28%, 24%),
  aligns: (left, right, right, right),
  headers: ("Condición / Estado", "Obligaciones", "Saldo pendiente", "Participación"),
  rows: data.status_rows.map(s => (
    status-pill(s.label, tone: s.tone),
    mono(s.count, size: 7.4pt),
    text(weight: "semibold")[#s.pending],
    s.share,
  )),
  totals: ("Total cartera", data.loans_count_fmt, data.total_pending_fmt, "100,0 %"),
  font-size: 7.5pt,
  cell-pad-y: 4.3pt,
)

#section-head("03", "Antigüedad del atraso (Aging)", right-note: "Saldo pendiente por rango de mora")
#hbar-chart(
  items: data.aging_bars,
  caption: "Clasificación de obligaciones activas según días de atraso a la fecha de corte.",
)

#if data.concentration_bars.len() > 0 {
  section-head("04", "Concentración de cartera por cliente", right-note: "Top clientes con saldo activo")
  hbar-chart(
    items: data.concentration_bars,
    caption: "Hasta ocho clientes con mayor saldo pendiente. Una concentración alta incrementa el riesgo de la cartera.",
  )
}

#section-head(if data.concentration_bars.len() > 0 { "05" } else { "04" }, "Detalle de obligaciones", right-note: data.detail_note)
#fin-table(
  columns: (14.5%, 4.5%, 7.5%, 9%, 9%, 12%, 11%, 12%, 13%, 7.5%),
  aligns: (left, center, left, left, left, right, right, right, right, right),
  headers: ("Cliente", "#", "Estado", "Inicio", "Vence", "Cap. pend.", "Interés", "Mora", "Saldo", "Atraso"),
  rows: data.detail_rows.map(l => (
    text(weight: "medium", fill: c-ink)[#l.client],
    mono(l.id, size: 6.6pt, fill: c-muted),
    l.status,
    mono(l.start, size: 6.5pt),
    mono(l.due, size: 6.5pt, fill: c-muted),
    l.capital_pending,
    l.interest,
    if l.has_late { text(fill: c-danger, weight: "semibold")[#l.late] } else { text(fill: c-muted)[#l.late] },
    text(weight: "semibold", fill: c-ink)[#l.pending],
    if l.has_late { text(fill: c-danger, weight: "semibold")[#l.delay] } else { text(fill: c-success)[#l.delay] },
  )),
  totals: if data.detail_rows.len() > 0 {
    (
      "Totales",
      data.loans_count_fmt,
      "",
      "",
      "",
      data.capital_pending_fmt,
      data.interest_pending_fmt,
      data.late_pending_fmt,
      data.total_pending_fmt,
      "",
    )
  } else { none },
  empty-text: "No existen obligaciones que coincidan con los filtros seleccionados.",
  font-size: 6.7pt,
  cell-pad-x: 3.2pt,
  cell-pad-y: 3.8pt,
)

#callout(
  tone: "info",
  title: "Criterios del informe de cartera",
  body: "Cada saldo se calcula en tiempo real con el motor financiero a la fecha de corte (capital pendiente + interés corriente + mora). El capital desembolsado corresponde a la suma de los montos originales y no equivale a dinero disponible.",
)
