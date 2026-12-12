# Inventario y matriz de verificación de pantallas Rust (V2)

Cobertura: **33 vistas aplicables + 14 parciales/fragmentos/estados** (100 % de las plantillas en `rust/crates/web/templates/`).

| ID | Ruta | Plantilla | Módulo | Estado | Escritorio | Móvil | Light/Dark | A11y (axe) | Pruebas |
|---|---|---|---|---|---|---|---|---|---|
| SCR-01 | `/` | `dashboard.html` | Operación | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP + E2E |
| SCR-02 | `/prestamos` | `loans/list.html` | Cartera | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP + E2E |
| SCR-03 | `/prestamos/nuevo` | `loans/new.html` | Cartera | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP + E2E Offline |
| SCR-04 | `/prestamos/{id}` | `loans/detail.html` | Cartera | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP + E2E |
| SCR-05 | `/prestamos/{id}/editar` | `loans/edit.html` | Cartera | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-06 | `/prestamos/simulador` | `loans/simulator.html` | Herramientas | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-07 | `/abonar` | `loans/payment_landing.html` | Abonos | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP + E2E |
| SCR-08 | `/prestamos/{id}/abonos` | `loans/confirm_payment.html` | Abonos | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP + E2E |
| SCR-09 | `/clientes` | `clients/list.html` | Clientes | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP |
| SCR-10 | `/clientes/{name}` | `clients/detail.html` | Clientes | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP |
| SCR-11 | `/clientes/{name}/detalle` | `clients/analysis.html` | Clientes | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-12 | `/clientes/{name}/estado_cuenta` | `clients/statement.html` | Clientes | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-13 | `/consolidacion` | `consolidation/index.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-14 | `/consolidacion/simular` | `consolidation/simulation.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-15 | `/consolidacion/historial` | `consolidation/history.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-16 | `/consolidacion/detalle/{id}` | `consolidation/detail.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | Unit + HTTP |
| SCR-17 | `/refinanciamiento` | `refinancing/index.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-18 | `/refinanciamiento/simular` | `refinancing/simulation.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-19 | `/refinanciamiento/historial` | `refinancing/history.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-20 | `/refinanciamiento/detalle/{id}` | `refinancing/detail.html` | Reestructura | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-21 | `/riesgo` | `risk/panel.html` | Análisis | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-22 | `/flujo_caja` | `cashflow/index.html` | Liquidez | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP |
| SCR-23 | `/flujo_caja/detallado` | `cashflow/detailed.html` | Liquidez | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-24 | `/flujo_caja/analizar_prestamo` | `cashflow/analyze.html` | Liquidez | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-25 | `/calendario` | `calendar/index.html` | Control | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-26 | `/alertas` | `alerts/index.html` | Control | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-27 | `/buscar` | `search/index.html` | Global | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP + E2E |
| SCR-28 | `/admin` | `admin/overview.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-29 | `/admin/usuarios` | `admin/users.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-30 | `/admin/sesiones` | `admin/sessions.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-31 | `/admin/auditoria` | `admin/audit.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-32 | `/admin/backups` | `admin/backups.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-33 | `/admin/sistema` | `admin/system.html` | Admin | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-34 | `/cuenta/2fa` | `account/two_factor.html` | Cuenta | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-35 | `/cuenta/2fa/iniciar` | `account/two_factor_setup.html` | Cuenta | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-36 | `/cuenta/2fa/codigos` | `account/backup_codes.html` | Cuenta | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-37 | `/cuenta/huella` | `account/passkeys.html` | Cuenta | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-38 | `/cuenta/password` | `account/password.html` | Cuenta | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-39 | `/login` | `login.html` | Auth | COMPLETED | 1024–1920 | 320–768 | Validado | 0 violaciones | HTTP + E2E |
| SCR-40 | `/login/2fa` | `login_2fa.html` | Auth | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-41 | `/bloqueo` | `lock.html` | Auth | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP |
| SCR-42 | `/offline` | `offline.html` | PWA | COMPLETED | 1440 | 390 | Validado | 0 violaciones | HTTP + E2E |
| PART-01 | — | `base.html`, `partials/nav.html`, `partials/menu_sheet.html`, `partials/icons.html`, `components/*` | Shell / HTMX | COMPLETED | Todos | Todos | Validado | 0 violaciones | Unit + E2E |
