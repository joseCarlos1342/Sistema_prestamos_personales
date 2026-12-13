#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Informe de riesgo crediticio",
  reference: data.reference,
  generated-at: data.generated_at,
  confidential: true,
)

#hero-banner(
  kicker: "Gestión de riesgo · Uso interno",
  title: "Informe de riesgo crediticio",
  subtitle: "Evaluación de exposición de cartera por nivel de riesgo, probabilidad de impago y días de atraso.",
  badge: "CONFIDENCIAL · RIESGO",
  badge-tone: data.overall_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Obligaciones evaluadas", value: data.total_count_fmt, mono: true),
    (label: "Exposición riesgo alto", value: data.high_balance_fmt),
    (label: "Saldo total evaluado", value: data.total_balance_fmt),
  ),
)

#section-head("01", "Distribución de riesgo de cartera")
#kpi-grid(data.kpis, cols: 4)

#share-bar(
  title: "Composición de obligaciones por nivel de riesgo",
  segments: data.segments,
  caption: "Participación por número de obligaciones evaluadas según el motor interno de riesgo.",
)

#section-head("02", "Detalle de obligaciones evaluadas", right-note: "Ordenado por mayor exposición al riesgo")
#fin-table(
  columns: (20%, 7%, 10%, 8%, 9%, 8%, 15%, 23%),
  aligns: (left, center, left, right, right, right, right, left),
  headers: ("Cliente", "Prést.", "Nivel", "Score", "Impago", "Mora", "Saldo pend.", "Motivo principal"),
  rows: data.rows.map(r => (
    text(weight: "medium", fill: c-ink)[#r.client],
    mono(r.loan_ref, size: 7.0pt, fill: c-muted),
    status-pill(r.level, tone: r.tone),
    mono(r.score, size: 7.1pt, weight: "semibold"),
    mono(r.probability, size: 7.1pt),
    if r.has_late { text(fill: c-danger, weight: "semibold")[#r.delay] } else { text(fill: c-success)[#r.delay] },
    text(weight: "semibold", fill: c-ink)[#r.pending],
    text(size: 6.9pt, fill: c-muted)[#r.reason],
  )),
  totals: if data.rows.len() > 0 {
    ("Totales", data.total_count_fmt, "", "", "", "", data.total_balance_fmt, "")
  } else { none },
  empty-text: "No hay obligaciones disponibles para evaluar el riesgo.",
  font-size: 7.1pt,
  cell-pad-y: 4pt,
)

#callout(
  tone: "warning",
  title: "Uso exclusivamente administrativo",
  body: "Las clasificaciones de riesgo, puntajes y probabilidades son indicadores internos del motor de riesgo basados en mora, saldo y comportamiento histórico. No deben compartirse directamente con clientes.",
)
