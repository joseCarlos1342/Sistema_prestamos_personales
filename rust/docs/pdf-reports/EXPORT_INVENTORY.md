# Inventario de exportaciones PDF

Fecha de corte del inventario: 2026-12-11, rama
`feature/rust-professional-pdf-reports` (base `migration/full-rust`).

## Sistema Python (referencia histórica, solo lectura)

Motor: WeasyPrint sobre plantillas HTML con CSS embebido
(`flask_weasyprint`). No se modificó nada del sistema Python.

| # | Documento | Ruta | Plantilla | Datos clave |
|---|---|---|---|---|
| P1 | Simulación de préstamo | `POST /prestamos/simulador/exportar-pdf` | `loans/simulador_pdf.html` | monto, tasa, cuotas, frecuencia, cliente opcional, tabla de amortización, totales |
| P2 | Proyección de cobranza | `GET /calendario?export=pdf` | `dashboard/calendario_pdf.html` | resumen 30 días y mora, eventos por semana |
| P3 | Informe ejecutivo del negocio | `GET /exportar_informe` | `dashboard/informe_negocio_pdf.html` | KPIs de cartera, proyección, flujo, ganancias mensuales, top deudores y clientes, préstamos activos |
| P4 | Análisis crediticio del cliente | `GET /clientes/<nombre>/exportar_reporte_v2` | `clients/reporte_cliente_pdf.html` | puntaje, riesgo, estadísticas, rentabilidad, límite sugerido, recomendaciones, historial |
| P5 | Comprobante de refinanciamiento | `GET /refinanciamiento/detalle/<id>/exportar` | `refinancing/reporte_refinanciamiento_pdf.html` | operación, préstamo original vs nuevo, ahorro, capital adicional |

Notas: los cinco exigen solo sesión iniciada (`login_required`). El sistema
Python también expone exportaciones TXT/CSV del calendario y un stub de
exportación de auditoría (no implementado). El generador ReportLab de
`app/services/report_service.py` era código muerto sin ruta.

## Sistema Rust antes de esta tarea

| # | Documento | Ruta | Estado |
|---|---|---|---|
| R1 | Estado de cuenta | `GET /prestamos/{id}/estado.pdf` | Implementado, visualmente básico |
| R2 | Comprobante de abono | `GET /prestamos/{id}/comprobante.pdf` | Implementado con defectos (ver abajo) |
| R3 | Informe de cliente | `GET /clientes/{name}/estado.pdf` | Implementado; incluía datos internos y límite de 500 préstamos |
| R4 | Informe de cartera | `GET /exportar/cartera.pdf` | Implementado; límite de 1.000.000 y sin detalle visual |
| R5 | Simulación | `POST /prestamos/simulador/exportar-pdf` | Implementado; tabla sin contexto comercial |
| R6 | Comprobante de refinanciamiento | `GET /refinanciamiento/detalle/{id}/exportar` | Implementado; pares etiqueta/valor |

Defectos confirmados en el código original:

- **R2 seleccionaba el abono equivocado**: usaba `payments.first()` (el más
  reciente) en lugar del abono elegido, y mostraba el saldo actual del
  préstamo como "saldo tras el abono".
- **R3** podía omitir obligaciones: `LoanFilter { limit: 500 }` sin paginar.
- **R4** cargaba hasta un millón de préstamos en una sola consulta, sin
  estrategia de memoria ni error explícito.
- Los documentos no compartían lenguaje visual ni tenían numeración de
  páginas, cabeceras repetidas, gráficos ni bloques de condiciones.

## Sistema Rust después de esta tarea

| # | Documento | Ruta | Audiencia | Paridad |
|---|---|---|---|---|
| R1 | Estado de cuenta | `GET /prestamos/{id}/estado.pdf` | Cliente | Propia (no existía en Python) |
| R2 | Comprobante de abono | `GET /prestamos/{id}/comprobante.pdf?abono=N` | Cliente | Propia |
| R3a | Resumen financiero | `GET /clientes/{name}/estado.pdf` | Cliente | P4 (solo información compartible) |
| R3b | Informe interno de cliente | `GET /admin/clientes/{name}/informe.pdf` | Administración | P4 (análisis completo) |
| R4 | Informe de cartera | `GET /exportar/cartera.pdf` | Administración | Propia |
| R5 | Simulación | `POST /prestamos/simulador/exportar-pdf` | Cliente | P1 |
| R6 | Comprobante de refinanciamiento | `GET /refinanciamiento/detalle/{id}/exportar` | Cliente | P5 |
| R7 | Propuesta de refinanciamiento | `POST /refinanciamiento/propuesta.pdf` | Cliente | Nueva (prevista en el prompt) |
| R8 | Informe ejecutivo | `GET /exportar/informe-ejecutivo.pdf` | Administración | P3 (resumen) |
| R9 | Informe económico | `GET /exportar/informe-economico.pdf` | Administración | P3 (análisis ampliado) |
| R10 | Calendario de cobranza | `GET /calendario.pdf` | Administración | P2 |

Todas las rutas PDF exigen sesión; R3b exige rol de administrador. Las
respuestas usan `Content-Type: application/pdf`,
`Content-Disposition: attachment` y `Cache-Control: no-store`.

## Divergencias respecto a Python (documentadas, no ocultas)

- Python imprimía la página HTML con estilos morados; Rust usa una identidad
  documental propia (teal) coherente con la aplicación Rust.
- El informe de cliente externo de Rust ya no incluye puntaje, riesgo ni
  recomendaciones: esos datos pasaron al informe interno con permiso de admin.
- El "informe de negocio" de Python se separó en ejecutivo y económico.
- No hay firma digital, sello de autenticidad ni código de verificación: no
  existen mecanismos reales que los respalden.
