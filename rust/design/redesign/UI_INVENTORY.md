# Inventario de pantallas (interfaz Rust)

Plantillas en `rust/crates/web/templates`. Estado: PENDING · IN_PROGRESS ·
IMPLEMENTED · VISUALLY_VERIFIED · FUNCTIONALLY_VERIFIED · COMPLETED · BLOCKED.

| ID | Ruta | Plantilla | Función | Estado |
|---|---|---|---|---|
| S01 | `/` | `dashboard.html` | Panel de cartera | COMPLETED |
| S02 | `/prestamos` | `loans/list.html` | Cartera y filtros | COMPLETED |
| S03 | `/prestamos/nuevo` | `loans/new.html` | Alta de préstamo | VISUALLY_VERIFIED |
| S04 | `/prestamos/{id}` | `loans/detail.html` | Detalle, abono y operaciones | COMPLETED |
| S05 | `/prestamos/{id}/editar` | `loans/edit.html` | Edición | IMPLEMENTED |
| S06 | `/prestamos/simulador` | `loans/simulator.html` | Simulación | VISUALLY_VERIFIED |
| S07 | `/abonar` | `loans/payment_landing.html` | Selector de abono | COMPLETED |
| S08 | `/prestamos/{id}/abonos` | `loans/confirm_payment.html` | Confirmación de abono | FUNCTIONALLY_VERIFIED |
| S09 | `/clientes` | `clients/list.html` | Listado de clientes | COMPLETED |
| S10 | `/clientes/{name}` | `clients/detail.html` | Perfil de cliente | VISUALLY_VERIFIED |
| S11 | `/clientes/{name}/estado_cuenta` | `clients/statement.html` | Estado de cuenta | IMPLEMENTED |
| S12 | `/clientes/{name}/detalle` | `clients/analysis.html` | Análisis de cliente | IMPLEMENTED |
| S13 | `/riesgo` | `risk/panel.html` | Panel de riesgo | VISUALLY_VERIFIED |
| S14 | `/flujo_caja` | `cashflow/index.html` | Flujo de caja | VISUALLY_VERIFIED |
| S15 | `/flujo_caja/detallado` | `cashflow/detailed.html` | Flujo detallado | IMPLEMENTED |
| S16 | `/flujo_caja/analizar_prestamo` | `cashflow/analyze.html` | Análisis de préstamo | IMPLEMENTED |
| S17 | `/calendario` | `calendar/index.html` | Calendario de pagos | VISUALLY_VERIFIED |
| S18 | `/alertas` | `alerts/index.html` | Centro de alertas | IMPLEMENTED |
| S19 | `/buscar` | `search/index.html` | Búsqueda global | VISUALLY_VERIFIED |
| S20 | `/consolidacion` | `consolidation/index.html` | Consolidación | VISUALLY_VERIFIED |
| S21 | `/consolidacion/simulacion` | `consolidation/simulation.html` | Simulación | IMPLEMENTED |
| S22 | `/consolidacion/{id}` | `consolidation/detail.html` | Detalle | IMPLEMENTED |
| S23 | `/consolidacion/historial` | `consolidation/history.html` | Historial | IMPLEMENTED |
| S24 | `/refinanciamiento` | `refinancing/index.html` | Refinanciamiento | VISUALLY_VERIFIED |
| S25 | `/refinanciamiento/simulacion` | `refinancing/simulation.html` | Simulación | IMPLEMENTED |
| S26 | `/refinanciamiento/{id}` | `refinancing/detail.html` | Detalle | IMPLEMENTED |
| S27 | `/refinanciamiento/historial` | `refinancing/history.html` | Historial | IMPLEMENTED |
| S28 | `/admin` | `admin/overview.html` | Administración | VISUALLY_VERIFIED |
| S29 | `/admin/usuarios` | `admin/users.html` | Usuarios | VISUALLY_VERIFIED |
| S30 | `/admin/sesiones` | `admin/sessions.html` | Sesiones | IMPLEMENTED |
| S31 | `/admin/auditoria` | `admin/audit.html` | Auditoría | IMPLEMENTED |
| S32 | `/admin/backups` | `admin/backups.html` | Respaldos | VISUALLY_VERIFIED |
| S33 | `/admin/sistema` | `admin/system.html` | Sistema | IMPLEMENTED |
| S34 | `/cuenta/2fa` | `account/two_factor.html` | Seguridad 2FA | VISUALLY_VERIFIED |
| S35 | `/cuenta/2fa/configurar` | `account/two_factor_setup.html` | Alta 2FA | IMPLEMENTED |
| S36 | `/cuenta/2fa/codigos` | `account/backup_codes.html` | Códigos de respaldo | IMPLEMENTED |
| S37 | `/cuenta/huella` | `account/passkeys.html` | Passkeys | IMPLEMENTED |
| S38 | `/cuenta/password` | `account/password.html` | Contraseña | VISUALLY_VERIFIED |
| S39 | `/login` | `login.html` | Inicio de sesión | COMPLETED |
| S40 | `/login/2fa` | `login_2fa.html` | Verificación 2FA | FUNCTIONALLY_VERIFIED |
| S41 | `/bloqueo` | `lock.html` | Sesión bloqueada | FUNCTIONALLY_VERIFIED |
| S42 | `/offline` | `offline.html` | Sin conexión | VISUALLY_VERIFIED |
| S43 | error 404/500 | generado en `error.rs` | Página de error | IMPLEMENTED |

Parciales: `base.html`, `partials/icons.html`, `partials/menu_sheet.html`,
`partials/nav.html`, `components/search_results.html`,
`components/dashboard_kpis.html`.

Se declara COMPLETED solo tras inspección en navegador (móvil y escritorio,
tema claro y oscuro) y prueba funcional del recorrido.
