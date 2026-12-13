# Inventario completo de exportaciones PDF

Fecha de corte: 2026-12-12 · Rama `feature/rust-professional-pdf-reports`.

## Referencia histórica en Python (solo lectura, intacto)

| ID | Documento | Ruta Python | Plantilla |
|---|---|---|---|
| P1 | Simulación de préstamo | `POST /prestamos/simulador/exportar-pdf` | `templates/loans/simulador_pdf.html` |
| P2 | Proyección de cobranza | `GET /calendario/pdf` | `templates/dashboard/calendario_pdf.html` |
| P3 | Informe económico del negocio | `GET /dashboard/informe-pdf` | `templates/dashboard/informe_negocio_pdf.html` |
| P4 | Informe de cliente | `GET /clientes/<nombre>/pdf` | `templates/clients/reporte_cliente_pdf.html` |
| P5 | Comprobante de refinanciamiento | `GET /refinanciamiento/detalle/<id>/pdf` | `templates/refinancing/reporte_refinanciamiento_pdf.html` |

## Ecosistema Rust V2 (15 documentos profesionales sobre Typst 0.15)

### Familia A — Documentos externos para clientes

| # | Documento | Ruta | Pantalla de origen | Estado |
|---|---|---|---|---|
| E1 | Propuesta / Simulación de préstamo (lineal y francés) | `POST /prestamos/simulador/exportar-pdf` | `/prestamos/simulador` | Renovado (Typst + selector de sistema) |
| E2 | Estado de cuenta por préstamo | `GET /prestamos/{id}/estado.pdf` | `/prestamos/{id}` | Renovado (hero, avance, totales completos) |
| E3 | Comprobante de abono (1 hoja) | `GET /prestamos/{id}/comprobante.pdf[?abono=N]` | `/prestamos/{id}` | Renovado (saldo histórico + distribución) |
| E4 | Resumen financiero del cliente (externo) | `GET /clientes/{name}/estado.pdf` | `/clientes/{name}` | Renovado (vigentes vs cerradas, sin riesgo interno) |
| E5 | Propuesta de refinanciamiento | `POST /refinanciamiento/propuesta.pdf` | `/refinanciamiento/simular` | Renovado (comparación lado a lado, no muta BD) |
| E6 | Comprobante de refinanciamiento | `GET /refinanciamiento/detalle/{id}/exportar` | `/refinanciamiento/detalle/{id}` | Renovado (trazabilidad `#orig → #nuevo`) |
| E7 | Propuesta de consolidación | `POST /consolidacion/propuesta.pdf` | `/consolidacion/simular` | **Nuevo** (detalle obligaciones, no muta BD) |
| E8 | Comprobante de consolidación | `GET /consolidacion/detalle/{id}/exportar` | `/consolidacion/detalle/{id}` | **Nuevo** (trazabilidad completa + firmas) |

### Familia B — Documentos internos administrativos

| # | Documento | Ruta | Permiso | Pantalla de origen | Estado |
|---|---|---|---|---|---|
| I1 | Informe interno de cliente | `GET /admin/clientes/{name}/informe.pdf` | Admin | `/clientes/{name}` | Renovado (medidor visual de score + confidencialidad) |
| I2 | Informe ejecutivo del dashboard | `GET /exportar/informe-ejecutivo.pdf` | Sesión | `/` | Renovado (gráfico mensual, porcentajes 100 %, negativos corregidos) |
| I3 | Informe económico integral | `GET /exportar/informe-economico.pdf` | Sesión | `/flujo_caja` | Renovado (separación contable + gráficos cronológicos) |
| I4 | Informe de cartera (filtrable) | `GET /exportar/cartera.pdf[?estado=&cliente=]` | Sesión | `/prestamos` | Renovado (filtros propagados, aging, tabla 10 col. limpia) |
| I5 | Calendario y proyección de cobranza | `GET /calendario.pdf[?dias=N]` | Sesión | `/calendario` | Renovado (horizonte configurable + gráfico semanal) |
| I6 | Informe de actividad y movimientos | `GET /exportar/actividad.pdf[?desde=&hasta=]` | Sesión | `/flujo_caja` | **Nuevo** (libro cronológico sin doble conteo) |
| I7 | Informe de riesgo crediticio | `GET /exportar/riesgo.pdf` | Sesión | `/riesgo` | **Nuevo** (exposición ordenada por riesgo) |

Todas las respuestas envían `Content-Type: application/pdf`,
`Content-Disposition: attachment` con nombre sanitizado,
`Cache-Control: no-store, private` y `X-Content-Type-Options: nosniff`.
