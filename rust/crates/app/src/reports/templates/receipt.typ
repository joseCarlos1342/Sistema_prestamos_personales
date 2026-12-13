#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Comprobante de abono",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Comprobante de abono",
  title: data.amount_fmt,
  subtitle: data.subtitle,
  badge: data.kind_badge,
  badge-tone: "success",
  meta: (
    (label: "Comprobante", value: data.receipt_ref, mono: true),
    (label: "Préstamo", value: data.loan_ref, mono: true),
    (label: "Fecha del abono", value: data.payment_date_long),
    (label: "Moneda", value: "Peso colombiano (COP)"),
  ),
)

#section-head("01", "Aplicación del abono", right-note: "Distribución registrada")
#fin-table(
  columns: (52%, 20%, 28%),
  aligns: (left, right, right),
  headers: ("Concepto aplicado", "Participación", "Valor"),
  rows: data.breakdown.map(b => (
    b.label,
    text(fill: c-muted)[#b.pct_label],
    text(
      weight: if b.highlight { "semibold" } else { "regular" },
      fill: if b.tone == "danger" { c-danger } else if b.tone == "success" { c-success } else { c-ink },
    )[#b.amount],
  )),
  totals: ("Total recibido", "100,0 %", data.amount_fmt),
  font-size: 8.1pt,
  cell-pad-y: 5.5pt,
)

#if data.composition.len() > 0 {
  share-bar(
    segments: data.composition,
    caption: "Proporción de cada concepto dentro del valor recibido en este abono.",
  )
}

#section-head("02", "Saldo del préstamo después del abono", right-note: data.balance_context_label)
#if data.has_balance {
  kpi-grid(data.balance_kpis, cols: data.balance_kpis.len())
  text(size: 7.2pt, fill: c-muted)[
    Saldo reconstruido con el motor financiero a la fecha exacta del movimiento (#data.payment_date_short), correspondiente al momento inmediatamente posterior a este abono y no necesariamente al saldo actual del préstamo.
  ]
} else {
  callout(
    tone: "neutral",
    title: "Saldo histórico no reconstruible",
    body: "El préstamo se encuentra cerrado (pagado, refinanciado, consolidado o anulado), por lo que el motor financiero no reconstruye el saldo posterior de movimientos históricos individuales.",
  )
}

#if data.notes != "" {
  section-head("03", "Observaciones registradas")
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 5pt,
    inset: (x: 10pt, y: 7.5pt),
    breakable: false,
  )[
    #text(size: 8.2pt, fill: c-body)[#data.notes]
  ]
}

#callout(
  tone: "info",
  title: "Naturaleza del comprobante",
  body: "Comprobante informativo del movimiento registrado en el sistema para control entre las partes. No constituye factura electrónica ni documento tributario. Los valores corresponden exactamente a los registrados en el préstamo.",
)

#signature-block("Recibido / conforme cliente", "Entregado / registrado por el negocio")
