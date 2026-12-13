#import "/components.typ": *

#let data = json("/data.json")

#show: doc-setup.with(
  title: data.doc_title,
  doc-label: "Estado de cuenta",
  reference: data.reference,
  generated-at: data.generated_at,
)

#hero-banner(
  kicker: "Estado de cuenta de préstamo",
  title: data.title,
  subtitle: data.subtitle,
  badge: data.status_badge,
  badge-tone: data.status_tone,
  meta: (
    (label: "Fecha de corte", value: data.cutoff_long),
    (label: "Fecha de otorgamiento", value: data.start_short, mono: true),
    (label: "Monto original", value: data.principal_fmt),
    (label: "Próximo vencimiento", value: data.next_due_fmt, mono: true),
  ),
)

#kpi-grid(data.primary_kpis, cols: 4)

#progress-card(
  title: "Avance de amortización de capital",
  pct: data.repaid_pct,
  pct-label: data.repaid_pct_label,
  left-detail: data.repaid_left,
  right-detail: data.repaid_right,
  tone: if data.is_overdue { "warning" } else { "success" },
)

#kpi-grid(data.paid_kpis, cols: 4)

#section-head("01", "Condiciones del préstamo")
#kv-card(data.conditions, cols: 3)

#callout(
  tone: "info",
  title: "Criterios del estado de cuenta",
  body: data.criteria_note,
)

#section-head("02", "Movimientos cronológicos", right-note: data.entries_count_label)
#fin-table(
  columns: (11%, 15%, 7%, 14%, 14%, 13%, 12%, 14%),
  aligns: (left, left, center, right, right, right, right, right),
  headers: ("Fecha", "Movimiento", "Ref.", "Valor", "Capital", "Interés", "Mora", "Saldo"),
  rows: data.rows.map(r => {
    if r.kind == "note" {
      (kind: "note", text: r.text)
    } else if r.kind == "disbursement" {
      (
        mono(r.date, size: 7.2pt, fill: c-muted),
        text(weight: "medium", fill: c-brand)[#r.label],
        mono("—", size: 7.2pt, fill: c-muted),
        text(fill: c-muted)[#r.amount],
        text(fill: c-muted)[#r.capital],
        text(fill: c-muted)[—],
        text(fill: c-muted)[—],
        text(weight: "semibold", fill: c-slate)[#r.balance],
      )
    } else {
      (
        mono(r.date, size: 7.2pt),
        r.label,
        mono(r.ref_code, size: 7.2pt, fill: c-muted),
        text(weight: "semibold", fill: c-ink)[#r.amount],
        r.capital,
        r.interest,
        if r.has_late { text(fill: c-danger, weight: "semibold")[#r.late] } else { text(fill: c-muted)[#r.late] },
        text(weight: "medium", fill: c-slate)[#r.balance],
      )
    }
  }),
  totals: (
    "",
    "Total abonos",
    data.payments_count_short,
    data.total_paid_fmt,
    data.capital_paid_fmt,
    data.interest_only_paid_fmt,
    data.late_paid_fmt,
    data.total_pending_fmt,
  ),
  font-size: 7.3pt,
  cell-pad-y: 4.3pt,
)

#v(4pt)
#text(size: 7pt, fill: c-muted)[
  El saldo de cada fila se reconstruye con el motor financiero a la fecha del movimiento; un guion («—») indica que el préstamo está cerrado y no se reconstruye saldo histórico fila a fila. Los abonos revertidos se eliminan del registro del sistema y no aparecen en el historial.
]
