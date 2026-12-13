#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Informe económico integral",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Análisis económico integral",
  title: "Informe económico del negocio",
  subtitle: "Desembolsos, recuperación de capital, intereses efectivamente cobrados, concentración y flujo de caja proyectado.",
  badge: data.health_badge,
  badge-tone: data.health_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Abonos registrados", value: data.payments_count_fmt, mono: true),
    (label: "Tasa recuperación", value: data.recovery_rate_fmt),
    (label: "Horizonte liquidez", value: data.liquidity_horizon),
  ),
)

#section-head("01", "Panorama financiero acumulado", right-note: "Separación estricta de naturaleza contable")
#kpi-grid(data.row1_kpis, cols: 4)
#kpi-grid(data.row2_kpis, cols: 4)
#kpi-grid(data.row3_kpis, cols: 4)

#section-head("02", "Recuperación acumulada por naturaleza")
#fin-table(
  columns: (38%, 38%, 24%),
  aligns: (left, left, right),
  headers: ("Concepto", "Naturaleza económica", "Valor acumulado"),
  rows: data.nature_rows.map(r => (
    text(weight: "medium", fill: c-ink)[#r.concept],
    text(fill: c-muted)[#r.nature],
    text(weight: "semibold", fill: if r.tone == "success" { c-success } else if r.tone == "info" { c-info } else { c-ink })[#r.value],
  )),
  totals: ("Total abonado por clientes", "Capital + intereses (flujo de entrada)", data.recovered_total_fmt),
  font-size: 7.7pt,
  cell-pad-y: 4.8pt,
)
#v(2pt)
#text(size: 7.1pt, fill: c-muted)[
  El capital recuperado devuelve dinero previamente desembolsado y no es ingreso. Las condonaciones reducen el saldo exigible sin ingreso de efectivo. Únicamente los intereses cobrados constituyen ingreso financiero bruto.
]

#section-head("03", "Ingresos por intereses por mes", right-note: data.monthly_note)
#if data.monthly_rows.len() > 0 {
  fin-table(
    columns: (20%, 20%, 20%, 20%, 20%),
    aligns: (left, right, right, right, right),
    headers: ("Mes", "Interés corriente", "Mora cobrada", "Excedentes", "Total cobrado"),
    rows: data.monthly_rows.map(m => (
      mono(m.month, size: 7.4pt),
      m.interest,
      if m.has_late { text(fill: c-warning)[#m.late] } else { text(fill: c-muted)[#m.late] },
      m.extras,
      text(weight: "semibold", fill: c-success)[#m.total],
    )),
    totals: ("Total acumulado", data.monthly_interest_sum, data.monthly_late_sum, data.monthly_extras_sum, data.monthly_total_sum),
    font-size: 7.5pt,
    cell-pad-y: 4.2pt,
  )
  vbar-chart(
    title: "Evolución mensual de intereses cobrados",
    items: data.monthly_bars,
    max-label: data.monthly_max_label,
    mid-label: data.monthly_mid_label,
    height: 30mm,
  )
} else {
  callout(tone: "neutral", title: "", body: "Sin intereses cobrados registrados a la fecha de corte.")
}

#if data.has_liquidity {
  section-head("04", "Flujo de caja proyectado", right-note: data.liquidity_horizon)
  kpi-grid(data.liq_row1, cols: 4)
  kpi-grid(data.liq_row2, cols: 4)
  if data.weekly_bars.len() > 0 {
    vbar-chart(
      title: "Ingresos proyectados por semana",
      items: data.weekly_bars,
      max-label: data.weekly_max_label,
      mid-label: data.weekly_mid_label,
      caption: "Cobros semanales proyectados según el calendario contractual. El saldo final descuenta los egresos registrados.",
      height: 30mm,
    )
  }
}

#section-head(if data.has_liquidity { "05" } else { "04" }, "Principales clientes por abonos históricos", right-note: data.top_clients_note)
#if data.top_clients.len() > 0 {
  hbar-chart(
    items: data.top_client_bars,
    caption: "Participación relativa calculada sobre los clientes listados de mayor volumen de pagos.",
  )
} else {
  callout(tone: "neutral", title: "", body: "Sin abonos históricos registrados.")
}

#callout(
  tone: "warning",
  title: "Limitaciones contables del informe",
  body: "El sistema no registra gastos operativos completos (nómina, impuestos, arrendamiento ni fondeo), por lo que no se declara utilidad neta empresarial. La cartera pendiente no representa efectivo disponible y los intereses pendientes son valores devengados aún no cobrados.",
)
