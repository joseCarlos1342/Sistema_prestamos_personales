# Matriz de pruebas

Todas las pruebas se ejecutan con `cargo test --workspace` en `rust/`.

## Motor

| Prueba | Ubicación | Verifica |
|---|---|---|
| `width_matches_pdf_rendering` | `reports/text.rs` | La medición de texto coincide con el ancho real renderizado por Helvetica (±0,1 pt) |
| `sanitize_keeps_spanish_and_maps_symbols` | `reports/text.rs` | Español intacto; símbolos no WinAnsi mapeados |
| `wrap_respects_width`, `wrap_breaks_very_long_words` | `reports/text.rs` | Ajuste de línea por ancho y corte de palabras |
| `ellipsize_shortens` | `reports/text.rs` | Recorte con elipsis sin desbordar |
| `renders_multipage_with_page_numbers` | `reports/canvas.rs` | Multipágina, "Página X de Y" correcto |
| `page_break_creates_new_page` | `reports/canvas.rs` | Saltos explícitos |
| `formats_money_and_dates` | `reports/format.rs` | Moneda es-CO, porcentajes, fechas |

## Documentos

| Prueba | Ubicación | Verifica |
|---|---|---|
| `totals_match_the_amortization_table` | `documents/simulation.rs` | Totales = suma de la tabla; saldo final cero |
| `document_renders_conditions_and_disclaimer` | `documents/simulation.rs` | Contenido esperado y advertencia de proyección |
| `many_installments_paginate` | `documents/simulation.rs` | 360 cuotas: varias páginas, totales presentes |
| `external_report_never_includes_internal_data` | `documents/client.rs` | El PDF externo no contiene puntaje, riesgo, recomendaciones, límite ni notas |
| `internal_report_includes_evaluation` | `documents/client.rs` | El interno sí contiene la evaluación |
| `overdue_installments_aggregate_and_future_events_appear` | `documents/calendar.rs` | Cuotas vencidas agregadas y eventos futuros |
| `loan_without_schedule_projects_its_balance` | `documents/calendar.rs` | Préstamo sin plan proyecta su saldo |
| `aging_buckets_cover_every_loan` | `documents/portfolio.rs` | Los rangos de mora cubren todas las obligaciones y su total cuadra |

## Integración HTTP

| Prueba | Ubicación | Verifica |
|---|---|---|
| `pdf_documents_are_downloadable` | `crates/web/tests/http.rs` | Content-Type, Content-Disposition, 404 sin abono o préstamo inexistente |
| `pdf_samples_are_valid_and_optionally_saved` | `crates/web/tests/http.rs` | 10 documentos reales: `%PDF`, parseables con lopdf, `no-store`; guarda muestras si `PDF_SAMPLE_DIR` está definido; el comprobante de un abono ajeno devuelve 404 |
| `refinancing` (bloque PDF) | `crates/web/tests/http.rs` | Comprobante de refinanciamiento descargable |
| Simulador | `crates/web/tests/http.rs` | POST del simulador y su PDF |

## Cobertura no incluida (declarada)

- No hay pruebas de carga con 50.000 obligaciones: el límite y el procesado
  por lotes están implementados, pero la medición a esa escala queda pendiente.
- No se compara pixel a pixel: la inspección visual es humana y se documenta
  en `VISUAL_AUDIT.md`.
- No hay snapshot binario de PDF (los metadatos de fecha son variables): las
  comprobaciones son semánticas sobre el texto extraído.
