#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Comprobante de refinanciamiento",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Comprobante de refinanciamiento",
  title: data.title,
  subtitle: data.subtitle,
  badge: "OPERACIÓN REGISTRADA",
  badge-tone: "success",
  meta: (
    (label: "Operación", value: data.op_ref, mono: true),
    (label: "Fecha operación", value: data.date_fmt, mono: true),
    (label: "Trazabilidad", value: data.loan_transition, mono: true),
    (label: "Registrado por", value: data.user),
  ),
)

#kpi-grid(data.kpis, cols: 4)

#section-head("01", "Condiciones y trazabilidad de la operación")
#kv-card(data.conditions, cols: 3)

#section-head("02", "Distribución financiera aplicada")
#fin-table(
  columns: (65%, 35%),
  aligns: (left, right),
  headers: ("Concepto", "Valor"),
  rows: data.breakdown.map(r => (r.label, r.value)),
  totals: ("Nuevo capital financiado", data.new_total_fmt),
  font-size: 8pt,
  cell-pad-y: 5pt,
)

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
    #text(size: 8pt, fill: c-body)[#data.notes]
  ]
}

#callout(
  tone: "info",
  title: "Efecto de la operación",
  body: data.effect_note,
)

#signature-block("Conforme cliente", "Autorizado por el negocio")
