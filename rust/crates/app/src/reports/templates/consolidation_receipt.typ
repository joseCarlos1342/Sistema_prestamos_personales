#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Comprobante de consolidación",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Comprobante de consolidación",
  title: data.title,
  subtitle: data.subtitle,
  badge: "OPERACIÓN REGISTRADA",
  badge-tone: "success",
  meta: (
    (label: "Operación", value: data.op_ref, mono: true),
    (label: "Fecha operación", value: data.date_fmt, mono: true),
    (label: "Nueva obligación", value: data.new_loan_ref, mono: true),
    (label: "Préstamos unificados", value: data.originals_count_fmt),
  ),
)

#kpi-grid(data.kpis, cols: 4)

#section-head("01", "Condiciones de la nueva obligación consolidada")
#kv-card(data.conditions, cols: 3)

#section-head("02", "Obligaciones originales consolidadas", right-note: data.originals_count_fmt)
#fin-table(
  columns: (13%, 27%, 18%, 18%, 24%),
  aligns: (left, left, left, right, right),
  headers: ("Préstamo", "Titular", "Fecha origen", "Tasa original", "Saldo al consolidar"),
  rows: data.original_loans.map(l => (
    mono(l.id, size: 7.4pt, weight: "semibold"),
    l.client,
    mono(l.date, size: 7.3pt, fill: c-muted),
    l.rate,
    text(weight: "semibold", fill: c-ink)[#l.balance],
  )),
  totals: ("Total", "", "", "", data.original_balance_fmt),
  font-size: 7.6pt,
  cell-pad-y: 4.8pt,
)

#callout(
  tone: "info",
  title: "Trazabilidad de la consolidación",
  body: data.effect_note,
)

#signature-block("Conforme cliente", "Autorizado por el negocio")
