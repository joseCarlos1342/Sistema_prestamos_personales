#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Informe ejecutivo",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Resumen ejecutivo · Dashboard",
  title: "Estado del negocio",
  subtitle: "Panorama consolidado de cartera activa, recuperación, cobros prioritarios y liquidez a la fecha de corte.",
  badge: data.health_badge,
  badge-tone: data.health_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Préstamos activos", value: data.active_loans_fmt),
    (label: "En mora", value: data.overdue_loans_fmt),
    (label: "Clientes activos", value: data.active_clients_fmt),
  ),
)

#section-head("01", "Indicadores principales", right-note: "Métricas acumuladas y saldo a corte")
#kpi-grid(data.row1_kpis, cols: 4)
#kpi-grid(data.row2_kpis, cols: 4)
#kpi-grid(data.row3_kpis, cols: 4)

#section-head("02", "Composición de cartera y alertas")
#share-bar(
  title: "Distribución del saldo pendiente total",
  segments: data.composition,
  caption: "El capital corresponde a dinero prestado aún no devuelto; el interés y la mora son valores devengados, no efectivo cobrado.",
)

#if data.alerts.len() > 0 {
  callout(
    tone: "warning",
    title: "Alertas prioritarias de gestión",
    body: data.alerts.join(" · "),
  )
}

#section-head("03", "Próximos vencimientos y mora", right-note: data.upcoming_note)
#fin-table(
  columns: (32%, 10%, 15%, 19%, 24%),
  aligns: (left, center, left, right, right),
  headers: ("Cliente", "Préstamo", "Vencimiento", "Estado / Días", "Saldo pendiente"),
  rows: data.upcoming.map(u => (
    text(weight: "medium", fill: c-ink)[#u.client],
    mono(u.loan_ref, size: 7.3pt, fill: c-muted),
    mono(u.due_date, size: 7.3pt),
    if u.is_overdue {
      text(fill: c-danger, weight: "semibold")[#u.days_label]
    } else {
      text(fill: c-success, weight: "medium")[#u.days_label]
    },
    text(weight: "semibold", fill: c-ink)[#u.pending],
  )),
  empty-text: "Sin vencimientos registrados en el horizonte.",
  font-size: 7.5pt,
  cell-pad-y: 4.3pt,
)

#section-head("04", "Actividad reciente de cobros", right-note: data.recent_note)
#fin-table(
  columns: (14%, 30%, 11%, 11%, 17%, 17%),
  aligns: (left, left, center, center, right, right),
  headers: ("Fecha", "Cliente", "Abono", "Préstamo", "Valor recibido", "Interés"),
  rows: data.recent.map(r => (
    mono(r.date, size: 7.3pt),
    r.client,
    mono(r.payment_ref, size: 7.2pt, fill: c-muted),
    mono(r.loan_ref, size: 7.2pt, fill: c-muted),
    text(weight: "semibold", fill: c-ink)[#r.amount],
    text(fill: c-success)[#r.interest],
  )),
  empty-text: "Sin pagos recientes registrados.",
  font-size: 7.5pt,
  cell-pad-y: 4.3pt,
)

#if data.monthly_bars.len() > 0 {
  section-head("05", "Intereses cobrados por mes", right-note: "Últimos meses con recaudo")
  vbar-chart(
    items: data.monthly_bars,
    max-label: data.monthly_max_label,
    mid-label: data.monthly_mid_label,
    caption: "Intereses efectivamente cobrados (incluye mora y excedentes), agrupados cronológicamente por mes del abono.",
    height: 32mm,
  )
}

#if data.has_liquidity {
  section-head(if data.monthly_bars.len() > 0 { "06" } else { "05" }, "Liquidez proyectada", right-note: data.liq_horizon)
  kpi-grid(data.liq_row1, cols: 4)
  kpi-grid(data.liq_row2, cols: 4)
  v(2pt)
  text(size: 7.1pt, fill: c-muted)[
    Proyección basada en vencimientos programados y movimientos de caja registrados. No equivale a un estado de resultados contable.
  ]
}

#callout(
  tone: "info",
  title: "Alcance y criterios del informe",
  body: "Las cifras se calculan directamente con el motor financiero a la fecha de corte. La cartera pendiente no representa efectivo disponible, el capital recuperado no es ingreso y los intereses cobrados representan ingresos brutos por intereses sin descontar costos operativos.",
)
