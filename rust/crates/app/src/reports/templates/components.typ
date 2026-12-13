// ============================================================================
// Design System Documental — Sistema de Gestión de Préstamos
// Paleta Midnight Indigo + Cobalt alineada con DESIGN_SYSTEM.md (V2).
// Tipografía: Onest (tabular numerals) + Chivo Mono (folios y fechas).
// ============================================================================

#let c-ink           = rgb("#0f172a")
#let c-slate         = rgb("#1e293b")
#let c-body          = rgb("#334155")
#let c-muted         = rgb("#64748b")
#let c-subtle        = rgb("#94a3b8")
#let c-border        = rgb("#dce2ea")
#let c-border-strong = rgb("#cbd5e1")
#let c-surface       = rgb("#f8fafc")
#let c-surface-2     = rgb("#f1f5f9")

#let c-brand         = rgb("#1d4ed8")
#let c-brand-deep    = rgb("#1e3a8a")
#let c-brand-light   = rgb("#93c5fd")
#let c-brand-soft    = rgb("#eff6ff")
#let c-brand-border  = rgb("#bfdbfe")

#let c-success       = rgb("#047857")
#let c-success-soft  = rgb("#ecfdf5")
#let c-success-border = rgb("#a7f3d0")

#let c-warning       = rgb("#b45309")
#let c-warning-soft  = rgb("#fffbeb")
#let c-warning-border = rgb("#fde68a")

#let c-danger        = rgb("#be123c")
#let c-danger-soft   = rgb("#fff1f2")
#let c-danger-border = rgb("#fecdd3")

#let c-info          = rgb("#0369a1")
#let c-info-soft     = rgb("#f0f9ff")
#let c-info-border   = rgb("#bae6fd")

#let tone-colors(tone) = {
  if tone == "brand" {
    (fg: c-brand, bg: c-brand-soft, border: c-brand-border)
  } else if tone == "success" {
    (fg: c-success, bg: c-success-soft, border: c-success-border)
  } else if tone == "warning" {
    (fg: c-warning, bg: c-warning-soft, border: c-warning-border)
  } else if tone == "danger" {
    (fg: c-danger, bg: c-danger-soft, border: c-danger-border)
  } else if tone == "info" {
    (fg: c-info, bg: c-info-soft, border: c-info-border)
  } else if tone == "dark" {
    (fg: white, bg: c-ink, border: c-ink)
  } else {
    (fg: c-slate, bg: c-surface-2, border: c-border)
  }
}

#let series-color(name) = {
  if name == "brand" { c-brand }
  else if name == "ink" { c-ink }
  else if name == "success" { c-success }
  else if name == "warning" { c-warning }
  else if name == "danger" { c-danger }
  else if name == "info" { c-info }
  else if name == "muted" { c-muted }
  else { c-brand }
}

// Emblema geométrico minimalista (coherente con el icono de cartera del riel web).
#let brand-mark(size: 18pt, bg: c-brand, fg: white) = {
  box(
    width: size,
    height: size,
    radius: size * 0.24,
    fill: bg,
    inset: 0pt,
  )[
    #place(center + horizon)[
      #box(
        width: size * 0.56,
        height: size * 0.42,
        radius: size * 0.10,
        stroke: (paint: fg, thickness: size * 0.085),
      )[
        #place(right + horizon, dx: size * 0.05)[
          #box(
            width: size * 0.22,
            height: size * 0.18,
            radius: size * 0.06,
            fill: bg,
            stroke: (paint: fg, thickness: size * 0.075),
          )[
            #place(center + horizon)[
              #circle(radius: size * 0.035, fill: fg)
            ]
          ]
        ]
      ]
    ]
  ]
}

// Etiqueta pill semántica (siempre con texto explícito, legible en escala de grises).
#let status-pill(label, tone: "neutral", inverted: false) = {
  if inverted {
    let bg = if tone == "danger" { rgb("#9f1239") }
      else if tone == "success" { rgb("#065f46") }
      else if tone == "warning" { rgb("#92400e") }
      else if tone == "brand" { c-brand }
      else { rgb("#1e293b") }
    let bd = if tone == "danger" { rgb("#fb7185") }
      else if tone == "success" { rgb("#34d399") }
      else if tone == "warning" { rgb("#fbbf24") }
      else if tone == "brand" { rgb("#60a5fa") }
      else { rgb("#475569") }
    box(
      fill: bg,
      stroke: 0.6pt + bd,
      radius: 99pt,
      inset: (x: 7pt, y: 2.8pt),
    )[
      #text(size: 6.8pt, weight: "semibold", fill: white, tracking: 0.35pt)[#label]
    ]
  } else {
    let t = tone-colors(tone)
    box(
      fill: t.bg,
      stroke: 0.6pt + t.border,
      radius: 99pt,
      inset: (x: 6.5pt, y: 2.2pt),
    )[
      #box(baseline: 0.5pt)[#circle(radius: 1.8pt, fill: t.fg)]
      #h(3.5pt)
      #text(size: 6.8pt, weight: "semibold", fill: t.fg)[#label]
    ]
  }
}

#let mono(body, size: 7.8pt, fill: c-slate, weight: "regular") = {
  text(font: "Chivo Mono", size: size, fill: fill, weight: weight)[#body]
}

// Configuración de página y chrome compartido (encabezado en páginas 2+ y pie en todas).
#let doc-setup(
  title: "",
  doc-label: "",
  reference: "",
  generated-at: "",
  confidential: false,
  body,
) = {
  set document(title: title, author: "Sistema de Gestión de Préstamos")
  set page(
    paper: "us-letter",
    margin: (top: 16mm, bottom: 16.5mm, x: 14.5mm),
    header-ascent: 5mm,
    footer-descent: 5mm,
    header: context {
      if counter(page).get().first() > 1 {
        block(width: 100%, below: 4pt)[
          #grid(
            columns: (auto, 1fr, auto),
            column-gutter: 6pt,
            align: (left + horizon, left + horizon, right + horizon),
            brand-mark(size: 12pt),
            [
              #text(size: 7.5pt, weight: "bold", fill: c-ink)[Préstamos]
              #h(4pt)
              #text(size: 7.2pt, fill: c-muted)[· #doc-label]
            ],
            [
              #if confidential {
                text(size: 6.8pt, weight: "semibold", fill: c-danger)[CONFIDENCIAL · ]
              }
              #text(size: 7.2pt, fill: c-muted)[#reference]
            ],
          )
          #v(3pt)
          #line(length: 100%, stroke: 0.5pt + c-border)
        ]
      }
    },
    footer: context {
      block(width: 100%)[
        #line(length: 100%, stroke: 0.5pt + c-border)
        #v(3.5pt)
        #grid(
          columns: (1fr, auto),
          align: (left + horizon, right + horizon),
          [
            #text(size: 7pt, fill: c-muted)[#reference · Generado #generated-at]
          ],
          [
            #text(font: "Chivo Mono", size: 7pt, fill: c-muted)[
              Página #counter(page).display("1 de 1", both: true)
            ]
          ],
        )
      ]
    },
  )
  set text(
    font: "Onest",
    size: 8.6pt,
    fill: c-body,
    lang: "es",
    number-width: "tabular",
  )
  set par(leading: 0.62em, spacing: 0.7em)
  body
}

// Encabezado hero editorial en Midnight Indigo con marca, título, estado y metadatos.
#let hero-banner(
  kicker: "",
  title: "",
  subtitle: none,
  badge: none,
  badge-tone: "brand",
  meta: (),
) = {
  block(
    width: 100%,
    fill: c-ink,
    radius: 7pt,
    inset: (x: 15pt, y: 13pt),
    breakable: false,
  )[
    #grid(
      columns: (1fr, auto),
      column-gutter: 12pt,
      align: (left + top, right + top),
      [
        #grid(
          columns: (auto, 1fr),
          column-gutter: 7pt,
          align: left + horizon,
          brand-mark(size: 16pt, bg: c-brand, fg: white),
          [
            #text(size: 7.2pt, weight: "semibold", fill: c-brand-light, tracking: 0.4pt)[
              #upper(kicker)
            ]
          ],
        )
        #v(5pt)
        #text(size: 17.5pt, weight: "bold", fill: white)[#title]
        #if subtitle != none and subtitle != "" {
          v(2.5pt)
          text(size: 8.8pt, fill: rgb("#cbd5e1"))[#subtitle]
        }
      ],
      [
        #if badge != none and badge != "" {
          status-pill(badge, tone: badge-tone, inverted: true)
        }
        #v(5pt)
        #text(size: 7pt, fill: rgb("#94a3b8"))[Sistema de Préstamos]
      ],
    )
    #if meta.len() > 0 {
      v(9pt)
      line(length: 100%, stroke: 0.5pt + rgb("#24324a"))
      v(7pt)
      grid(
        columns: meta.map(_ => 1fr),
        column-gutter: 10pt,
        ..meta.map(item => [
          #text(size: 6.4pt, weight: "medium", fill: rgb("#94a3b8"), tracking: 0.3pt)[
            #upper(item.label)
          ]
          #v(1.5pt)
          #text(
            size: 8.2pt,
            weight: "semibold",
            fill: white,
            font: if item.at("mono", default: false) { "Chivo Mono" } else { "Onest" },
          )[#item.value]
        ])
      )
    }
  ]
}

// Encabezado de sección numerada (sticky para evitar títulos huérfanos).
#let section-head(num, title, right-note: none) = {
  block(breakable: false, sticky: true, above: 12pt, below: 6pt)[
    #grid(
      columns: (auto, 1fr, auto),
      column-gutter: 6pt,
      align: (left + horizon, left + horizon, right + horizon),
      box(
        fill: c-brand-soft,
        stroke: 0.5pt + c-brand-border,
        radius: 3pt,
        inset: (x: 4.5pt, y: 1.8pt),
      )[
        #text(font: "Chivo Mono", size: 7.2pt, weight: "semibold", fill: c-brand)[#num]
      ],
      text(size: 10.5pt, weight: "bold", fill: c-ink)[#title],
      if right-note != none and right-note != "" {
        text(size: 7.3pt, fill: c-muted)[#right-note]
      },
    )
    #v(3.5pt)
    #line(length: 100%, stroke: 0.6pt + c-border)
  ]
}

// Tarjeta KPI individual (soporta variante destacada oscura o acento semántico).
#let kpi-card(
  label: "",
  value: "",
  hint: none,
  reserve-hint: false,
  tone: "neutral",
  featured: false,
) = {
  let hint-text = if hint != none and hint != "" { hint } else if reserve-hint { "\u{00a0}" } else { none }
  if featured {
    let accent = if tone == "danger" { rgb("#fb7185") }
      else if tone == "success" { rgb("#34d399") }
      else if tone == "warning" { rgb("#fbbf24") }
      else { c-brand-light }
    box(
      width: 100%,
      fill: c-ink,
      stroke: 0.7pt + c-ink,
      radius: 5.5pt,
      inset: (x: 9pt, y: 8pt),
    )[
      #text(size: 6.4pt, weight: "semibold", fill: accent, tracking: 0.35pt)[#upper(label)]
      #v(3pt)
      #text(size: 12.6pt, weight: "bold", fill: white)[#value]
      #if hint-text != none {
        v(2pt)
        text(size: 6.7pt, fill: rgb("#cbd5e1"))[#hint-text]
      }
    ]
  } else {
    let t = tone-colors(tone)
    let bar = if tone == "neutral" { c-border-strong } else { t.fg }
    let val-color = if tone == "danger" { c-danger }
      else if tone == "success" { c-success }
      else if tone == "warning" { c-warning }
      else if tone == "brand" { c-brand }
      else { c-ink }
    box(
      width: 100%,
      fill: white,
      stroke: 0.6pt + c-border,
      radius: 5.5pt,
      clip: true,
    )[
      #block(width: 100%, height: 2.2pt, fill: bar, below: 0pt)
      #pad(x: 8.5pt, top: 6pt, bottom: 7.5pt)[
        #text(size: 6.4pt, weight: "semibold", fill: c-muted, tracking: 0.3pt)[#upper(label)]
        #v(2.8pt)
        #text(size: 12pt, weight: "bold", fill: val-color)[#value]
        #if hint-text != none {
          v(2pt)
          text(size: 6.7pt, fill: c-muted)[#hint-text]
        }
      ]
    ]
  }
}

// Grilla de KPIs con altura uniforme por fila.
#let kpi-grid(items, cols: 4) = {
  let has-hints = items.any(it => {
    let h = it.at("hint", default: none)
    h != none and h != ""
  })
  block(breakable: false, above: 6pt, below: 4pt)[
    #grid(
      columns: range(cols).map(_ => 1fr),
      column-gutter: 6.5pt,
      row-gutter: 6.5pt,
      ..items.map(item => kpi-card(
        label: item.label,
        value: item.value,
        hint: item.at("hint", default: none),
        reserve-hint: has-hints,
        tone: item.at("tone", default: "neutral"),
        featured: item.at("featured", default: false),
      ))
    )
  ]
}

// Rejilla de definiciones / condiciones dentro de un panel suave redondeado.
#let kv-card(items, cols: 3) = {
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
  )[
    #grid(
      columns: range(cols).map(_ => 1fr),
      column-gutter: 12pt,
      row-gutter: 7.5pt,
      ..items.map(item => {
        let tone = item.at("tone", default: "neutral")
        let val-fill = if tone == "danger" { c-danger }
          else if tone == "success" { c-success }
          else if tone == "warning" { c-warning }
          else if tone == "brand" { c-brand }
          else { c-ink }
        [
          #text(size: 6.4pt, weight: "semibold", fill: c-muted, tracking: 0.3pt)[#upper(item.label)]
          #v(1.5pt)
          #text(
            size: 8.6pt,
            weight: "semibold",
            fill: val-fill,
            font: if item.at("mono", default: false) { "Chivo Mono" } else { "Onest" },
          )[#item.value]
        ]
      })
    )
  ]
}

// Bloque de nota / advertencia / alcance.
#let callout(tone: "info", title: "", body: "") = {
  let t = tone-colors(tone)
  block(
    width: 100%,
    fill: t.bg,
    stroke: (left: 2.8pt + t.fg, rest: 0.5pt + t.border),
    radius: (right: 4.5pt, left: 1.5pt),
    inset: (x: 10pt, y: 7.5pt),
    breakable: false,
    above: 6pt,
    below: 4pt,
  )[
    #if title != "" {
      text(size: 7.8pt, weight: "bold", fill: t.fg)[#title]
      v(2pt)
    }
    #text(size: 7.7pt, fill: c-body)[#body]
  ]
}

// Barra de progreso de amortización / recuperación.
#let progress-card(
  title: "",
  pct: 0,
  pct-label: "0,0 %",
  left-detail: "",
  right-detail: "",
  tone: "success",
) = {
  let clamped = calc.max(0, calc.min(100, pct))
  let bar-color = series-color(tone)
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 10.5pt, y: 8pt),
    breakable: false,
    above: 5pt,
    below: 4pt,
  )[
    #grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      text(size: 7.6pt, weight: "semibold", fill: c-ink)[#title],
      text(size: 8.4pt, weight: "bold", fill: bar-color)[#pct-label],
    )
    #v(4.5pt)
    #box(width: 100%, height: 6.5pt, radius: 99pt, fill: c-border, clip: true)[
      #if clamped > 0 {
        box(width: clamped * 1%, height: 6.5pt, radius: 99pt, fill: bar-color)
      }
    ]
    #v(4pt)
    #grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      text(size: 7.1pt, fill: c-muted)[#left-detail],
      text(size: 7.1pt, fill: c-muted)[#right-detail],
    )
  ]
}

// Barra apilada 100 % con leyenda detallada (importes + porcentajes normalizados).
#let share-bar(title: none, segments: (), caption: none) = {
  block(
    width: 100%,
    fill: white,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 10.5pt, y: 8.5pt),
    breakable: false,
    above: 4pt,
    below: 5pt,
  )[
    #if title != none and title != "" {
      text(size: 8.3pt, weight: "bold", fill: c-ink)[#title]
      v(5pt)
    }
    #let active = segments.filter(s => s.pct > 0)
    #if active.len() == 0 {
      box(width: 100%, height: 8pt, radius: 99pt, fill: c-surface-2)
    } else {
      box(width: 100%, height: 9pt, radius: 99pt, fill: c-surface-2, clip: true)[
        #grid(
          columns: active.map(s => (s.pct) * 1fr),
          column-gutter: 0pt,
          ..active.map(s => box(width: 100%, height: 9pt, fill: series-color(s.color)))
        )
      ]
    }
    #v(6.5pt)
    #grid(
      columns: range(calc.min(segments.len(), 4)).map(_ => 1fr),
      column-gutter: 10pt,
      row-gutter: 5pt,
      ..segments.map(s => [
        #box(width: 6.5pt, height: 6.5pt, radius: 1.8pt, fill: series-color(s.color), baseline: 0.8pt)
        #h(4pt)
        #text(size: 7.3pt, weight: "semibold", fill: c-ink)[#s.label]
        #h(3pt)
        #text(size: 7.1pt, fill: c-muted)[(#s.pct-label)]
        #if s.at("amount", default: none) != none {
          linebreak()
          pad(left: 10.5pt)[
            #text(size: 7.4pt, weight: "medium", fill: c-slate)[#s.amount]
          ]
        }
      ])
    )
    #if caption != none and caption != "" {
      v(4.5pt)
      text(size: 6.9pt, style: "italic", fill: c-muted)[#caption]
    }
  ]
}

// Gráfico vectorial de barras horizontales con pista y valores alineados.
#let hbar-chart(title: none, items: (), caption: none) = {
  let max-val = items.fold(0.0, (m, it) => calc.max(m, it.value))
  block(
    width: 100%,
    fill: white,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
    above: 4pt,
    below: 5pt,
  )[
    #if title != none and title != "" {
      text(size: 8.5pt, weight: "bold", fill: c-ink)[#title]
      v(6pt)
    }
    #if items.len() == 0 {
      text(size: 7.8pt, style: "italic", fill: c-muted)[Sin datos para el período seleccionado.]
    } else {
      grid(
        columns: (34%, 1fr, auto),
        column-gutter: 8pt,
        row-gutter: 5.5pt,
        align: (left + horizon, left + horizon, right + horizon),
        ..items.map(it => {
          let ratio = if max-val > 0 { calc.max(0, calc.min(1, it.value / max-val)) } else { 0 }
          let fill-c = series-color(it.at("color", default: "brand"))
          (
            [
              #text(size: 7.6pt, weight: "medium", fill: c-slate)[#it.label]
              #if it.at("sub", default: none) != none {
                h(3pt)
                text(size: 6.8pt, fill: c-muted)[#it.sub]
              }
            ],
            box(width: 100%, height: 7.5pt, radius: 3.5pt, fill: c-surface-2, clip: true)[
              #if ratio > 0 {
                box(width: calc.max(1.5, ratio * 100) * 1%, height: 7.5pt, radius: 3.5pt, fill: fill-c)
              }
            ],
            text(size: 7.6pt, weight: "semibold", fill: c-ink)[#it.value-label],
          )
        }).flatten()
      )
    }
    #if caption != none and caption != "" {
      v(5.5pt)
      text(size: 6.9pt, style: "italic", fill: c-muted)[#caption]
    }
  ]
}

// Gráfico vectorial de barras verticales (ideal para ganancias mensuales / flujo semanal).
#let vbar-chart(title: none, items: (), max-label: "", mid-label: "", caption: none, height: 34mm) = {
  let max-val = items.fold(0.0, (m, it) => calc.max(m, it.value))
  block(
    width: 100%,
    fill: white,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
    above: 4pt,
    below: 5pt,
  )[
    #if title != none and title != "" {
      text(size: 8.5pt, weight: "bold", fill: c-ink)[#title]
      v(6pt)
    }
    #if items.len() == 0 or max-val <= 0 {
      text(size: 7.8pt, style: "italic", fill: c-muted)[Sin valores positivos para graficar en el período.]
    } else {
      let plot-h = height
      grid(
        columns: (14mm, 1fr),
        column-gutter: 6pt,
        align: (right + top, left + top),
        // Eje Y
        box(width: 100%, height: plot-h)[
          #place(top + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#max-label]]
          #place(horizon + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#mid-label]]
          #place(bottom + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[\$0]]
        ],
        // Área de barras con líneas guía
        box(width: 100%, height: plot-h)[
          #place(top + left)[#line(length: 100%, stroke: 0.4pt + c-border)]
          #place(horizon + left)[#line(length: 100%, stroke: (paint: c-border, thickness: 0.4pt, dash: "dashed"))]
          #place(bottom + left)[#line(length: 100%, stroke: 0.6pt + c-border-strong)]
          #pad(x: 4pt)[
            #grid(
              columns: items.map(_ => 1fr),
              column-gutter: if items.len() > 10 { 3pt } else { 7pt },
              align: bottom + center,
              ..items.map(it => {
                let ratio = calc.max(0, calc.min(1, it.value / max-val))
                let bar-h = plot-h * 0.84 * ratio
                let fill-c = series-color(it.at("color", default: "brand"))
                box(width: 100%, height: plot-h)[
                  #if it.value > 0 {
                    place(bottom + center)[
                      #stack(
                        dir: ttb,
                        spacing: 2pt,
                        if items.len() <= 8 {
                          align(center)[#text(size: 6.2pt, weight: "semibold", fill: c-slate)[#it.short-label]]
                        },
                        align(center)[
                          #box(
                            width: if items.len() > 10 { 72% } else { 58% },
                            height: calc.max(1.5pt, bar-h),
                            radius: (top: 2.5pt),
                            fill: fill-c,
                          )
                        ],
                      )
                    ]
                  }
                ]
              })
            )
          ]
        ],
        [],
        // Etiquetas eje X
        pad(x: 4pt, top: 3.5pt)[
          #grid(
            columns: items.map(_ => 1fr),
            column-gutter: if items.len() > 10 { 3pt } else { 7pt },
            align: center,
            ..items.enumerate().map(((idx, it)) => {
              let show-lbl = items.len() <= 8 or calc.rem(idx, 2) == 0 or idx == items.len() - 1
              if show-lbl {
                text(size: 6.3pt, fill: c-muted)[#it.label]
              }
            })
          )
        ],
      )
    }
    #if caption != none and caption != "" {
      v(5pt)
      text(size: 6.9pt, style: "italic", fill: c-muted)[#caption]
    }
  ]
}

// Gráfico vectorial de línea y área (evolución del saldo en simulaciones).
#let area-line-chart(
  title: none,
  points: (),
  max-label: "",
  mid-label: "",
  start-value-label: "",
  end-value-label: "",
  caption: none,
  color: "brand",
  height: 36mm,
) = {
  let stroke-c = series-color(color)
  let fill-c = stroke-c.transparentize(88%)
  block(
    width: 100%,
    fill: white,
    stroke: 0.6pt + c-border,
    radius: 5.5pt,
    inset: (x: 11pt, y: 9pt),
    breakable: false,
    above: 4pt,
    below: 5pt,
  )[
    #if title != none and title != "" {
      text(size: 8.5pt, weight: "bold", fill: c-ink)[#title]
      v(6pt)
    }
    #if points.len() < 2 {
      text(size: 7.8pt, style: "italic", fill: c-muted)[Se requieren al menos dos puntos para graficar la evolución.]
    } else {
      let max-val = points.fold(0.0, (m, p) => calc.max(m, p.value))
      let denom = if max-val > 0 { max-val } else { 1.0 }
      let n = points.len()
      layout(avail => {
        let axis-w = 15mm
        let gap-w = 6pt
        let plot-w = avail.width - axis-w - gap-w
        let plot-h = height
        let coords = points.enumerate().map(((i, p)) => {
          let x = plot-w * (i / (n - 1))
          let y = plot-h * (1.0 - calc.max(0, calc.min(1, p.value / denom)))
          (x, y)
        })
        let area-verts = ((0pt, plot-h),) + coords + ((plot-w, plot-h),)
        grid(
          columns: (axis-w, plot-w),
          column-gutter: gap-w,
          align: (right + top, left + top),
          box(width: axis-w, height: plot-h)[
            #place(top + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#max-label]]
            #place(horizon + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#mid-label]]
            #place(bottom + right)[#text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[\$0]]
          ],
          box(width: plot-w, height: plot-h)[
            // Líneas guía horizontales
            #place(top + left)[#line(length: plot-w, stroke: 0.4pt + c-border)]
            #place(horizon + left)[#line(length: plot-w, stroke: (paint: c-border, thickness: 0.4pt, dash: "dashed"))]
            #place(bottom + left)[#line(length: plot-w, stroke: 0.6pt + c-border-strong)]
            // Área bajo la curva
            #place(top + left)[
              #polygon(fill: fill-c, stroke: none, ..area-verts)
            ]
            // Polilínea principal
            #place(top + left)[
              #curve(
                stroke: (paint: stroke-c, thickness: 1.8pt, cap: "round", join: "round"),
                curve.move(coords.first()),
                ..coords.slice(1).map(pt => curve.line(pt)),
              )
            ]
            // Puntos clave
            #for (i, pt) in coords.enumerate() {
              if i == 0 or i == n - 1 or n <= 12 {
                place(top + left, dx: pt.at(0) - 2pt, dy: pt.at(1) - 2pt)[
                  #circle(radius: 2pt, fill: white, stroke: 1.3pt + stroke-c)
                ]
              }
            }
            // Etiqueta inicial y final
            #if start-value-label != "" {
              place(top + left, dx: 8pt, dy: -1pt)[
                #box(fill: white.transparentize(10%), radius: 2pt, inset: (x: 3.5pt, y: 1pt))[
                  #text(size: 6.6pt, weight: "semibold", fill: stroke-c)[#start-value-label]
                ]
              ]
            }
            #if end-value-label != "" {
              place(bottom + right, dx: -6pt, dy: -7pt)[
                #box(fill: white.transparentize(10%), radius: 2pt, inset: (x: 3.5pt, y: 1pt))[
                  #text(size: 6.6pt, weight: "semibold", fill: c-success)[#end-value-label]
                ]
              ]
            }
          ],
          [],
          // Etiquetas X (inicio, medio, fin)
          pad(top: 5pt)[
            #let mid-idx = calc.floor((n - 1) / 2)
            #grid(
              columns: (1fr, 1fr, 1fr),
              align: (left, center, right),
              text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#points.first().label],
              text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#points.at(mid-idx).label],
              text(font: "Chivo Mono", size: 6.5pt, fill: c-muted)[#points.last().label],
            )
          ],
        )
      })
    }
    #if caption != none and caption != "" {
      v(5pt)
      text(size: 6.9pt, style: "italic", fill: c-muted)[#caption]
    }
  ]
}

// Indicador visual de puntaje crediticio interno (0–1000) con bandas de riesgo.
#let score-gauge(
  score: 500,
  score-band: "Regular",
  risk-label: "MEDIO",
  risk-tone: "warning",
  confidence: "—",
  avg-days: "—",
  historical-loans: "0",
  limit-value: none,
  limit-note: none,
) = {
  let pct = calc.max(0, calc.min(100, (score / 1000.0) * 100.0))
  block(
    width: 100%,
    fill: c-surface,
    stroke: 0.6pt + c-border,
    radius: 6pt,
    inset: (x: 12pt, y: 10pt),
    breakable: false,
    above: 4pt,
    below: 5pt,
  )[
    #grid(
      columns: (auto, 1fr),
      column-gutter: 16pt,
      align: (left + horizon, left + horizon),
      // Bloque puntaje grande
      [
        #text(size: 6.5pt, weight: "semibold", fill: c-muted, tracking: 0.35pt)[PUNTAJE INTERNO]
        #v(2pt)
        #text(size: 22pt, weight: "bold", fill: c-ink)[#score]
        #text(size: 9pt, fill: c-muted)[ \/ 1000]
        #v(3pt)
        #status-pill([Riesgo #risk-label · #score-band], tone: risk-tone)
      ],
      // Barra de bandas + métricas de respaldo
      [
        #layout(avail => {
          let w = avail.width
          let marker-x = calc.max(3pt, calc.min(w - 3pt, w * (pct / 100.0)))
          box(width: w, height: 18pt)[
            #place(top + left, dy: 5pt)[
              #box(width: w, height: 7pt, radius: 99pt, clip: true)[
                #grid(
                  columns: (40fr, 30fr, 30fr),
                  box(width: 100%, height: 7pt, fill: c-danger),
                  box(width: 100%, height: 7pt, fill: c-warning),
                  box(width: 100%, height: 7pt, fill: c-success),
                )
              ]
            ]
            #place(top + left, dx: marker-x - 4pt, dy: 3pt)[
              #circle(radius: 4.5pt, fill: c-ink, stroke: 1.5pt + white)
            ]
          ]
        })
        #grid(
          columns: (40fr, 30fr, 30fr),
          text(size: 6.3pt, fill: c-danger)[0–399 Alto],
          align(center)[#text(size: 6.3pt, fill: c-warning)[400–699 Medio]],
          align(right)[#text(size: 6.3pt, fill: c-success)[700–1000 Bajo]],
        )
        #v(7pt)
        #grid(
          columns: (1fr, 1fr, 1fr, 1fr),
          column-gutter: 8pt,
          [
            #text(size: 6.2pt, weight: "semibold", fill: c-muted)[CONFIANZA]
            #linebreak()
            #text(size: 8.5pt, weight: "bold", fill: c-ink)[#confidence]
          ],
          [
            #text(size: 6.2pt, weight: "semibold", fill: c-muted)[PROM. PAGO]
            #linebreak()
            #text(size: 8.5pt, weight: "bold", fill: c-ink)[#avg-days]
          ],
          [
            #text(size: 6.2pt, weight: "semibold", fill: c-muted)[HISTÓRICOS]
            #linebreak()
            #text(size: 8.5pt, weight: "bold", fill: c-ink)[#historical-loans]
          ],
          [
            #text(size: 6.2pt, weight: "semibold", fill: c-muted)[LÍMITE SUGERIDO]
            #linebreak()
            #text(size: 8.5pt, weight: "bold", fill: c-brand)[#(if limit-value != none { limit-value } else { "—" })]
          ],
        )
      ],
    )
    #if limit-note != none and limit-note != "" {
      v(6pt)
      line(length: 100%, stroke: 0.4pt + c-border)
      v(5pt)
      text(size: 7.4pt, fill: c-body)[*Criterio del límite:* #limit-note]
    }
  ]
}

// Tabla financiera profesional (100 % ancho, cabeceras alineadas con sus datos,
// repetición automática en páginas múltiples y fila de totales cohesiva).
#let fin-table(
  columns: (),
  aligns: (),
  headers: (),
  rows: (),
  totals: none,
  empty-text: "No se registran elementos para este criterio.",
  font-size: 7.7pt,
  cell-pad-x: 6pt,
  cell-pad-y: 4.8pt,
) = {
  if rows.len() == 0 {
    callout(tone: "neutral", title: "", body: empty-text)
  } else {
    let total-idx = if totals != none { rows.len() + 1 } else { -1 }
    table(
      columns: columns,
      align: (x, _) => aligns.at(x, default: left),
      inset: (x: cell-pad-x, y: cell-pad-y),
      stroke: (_, y) => (
        top: if y == 0 { 0.8pt + c-border-strong }
          else if y == total-idx { 1.1pt + c-ink }
          else { 0pt },
        bottom: if y == 0 { 0.9pt + c-border-strong }
          else if y == total-idx { 0.9pt + c-ink }
          else { 0.45pt + rgb("#e8edf3") },
        left: 0pt,
        right: 0pt,
      ),
      fill: (_, y) => if y == 0 { c-surface-2 }
        else if y == total-idx { c-surface-2 }
        else if calc.rem(y, 2) == 0 { c-surface }
        else { white },
      table.header(
        repeat: true,
        ..headers.map(h => text(size: 7.0pt, weight: "bold", fill: c-slate)[#h])
      ),
      ..rows.map(row => {
        if type(row) == dictionary and row.at("kind", default: "") == "note" {
          (
            table.cell(
              colspan: columns.len(),
              fill: rgb("#fafbfc"),
              inset: (x: 8pt, y: 3.2pt),
              align: left,
            )[
              #text(size: 6.9pt, style: "italic", fill: c-muted)[#row.text]
            ],
          )
        } else {
          row.map(cell => text(size: font-size)[#cell])
        }
      }).flatten(),
      ..(if totals != none {
        totals.map(cell => text(size: font-size, weight: "bold", fill: c-ink)[#cell])
      } else { () }),
    )
  }
}

// Líneas de firma en dos columnas para comprobantes.
#let signature-block(left-label, right-label) = {
  block(breakable: false, above: 22pt)[
    #grid(
      columns: (1fr, 14mm, 1fr),
      [
        #line(length: 100%, stroke: 0.6pt + c-border-strong)
        #v(3.5pt)
        #text(size: 7.4pt, fill: c-muted)[#left-label]
      ],
      [],
      [
        #line(length: 100%, stroke: 0.6pt + c-border-strong)
        #v(3.5pt)
        #text(size: 7.4pt, fill: c-muted)[#right-label]
      ],
    )
  ]
}
