# 02 · Paridad funcional Python ↔ Rust

**Método:** inventario estático de rutas Flask (`app/blueprints/*.py`, prefijos de blueprint) frente a las declaraciones de ruta de axum (`rust/crates/web/src/routes/mod.rs` + `pwa.rs`), complementado con un recorrido HTTP autenticado real de ambos sistemas en paralelo sobre copias aisladas de la base de datos (sesiones válidas creadas para la auditoría en las copias, nunca credenciales reales), y revisión manual de cada brecha.
**Límite:** una ruta puede consolidarse, dividirse o resolverse con otra arquitectura; no se compara el número de rutas como métrica de paridad.

## Inventario

| Sistema | Rutas / declaraciones | Plantillas | Líneas relevantes |
|---|---:|---:|---|
| Python/Flask (original) | 113 reglas método+ruta (98 rutas únicas, 11 blueprints) | 61 Jinja2 | `app/` 26.530 líneas |
| Rust (axum) | 104 declaraciones `.route(` (100 en `mod.rs` + 4 PWA) | 47 MiniJinja | 33.825 líneas `.rs` (85 archivos) |

## Matriz por dominio

| Dominio | Capacidad Python | Rust | Clasificación | Evidencia |
|---|---|---|---|---|
| Dashboard | `/` con métricas | `/` con métricas reales | Equivalente/Mejorado | Recorrido 200/200 |
| Préstamos | alta, editar, historial, eliminar, anular, condonar, condonaciones, eliminar abono | `/prestamos`, `/{id}`, `/{id}/editar`, `/{id}/eliminar`, `/{id}/anular`, `/{id}/condonar`, `/{id}/condonaciones/eliminar`, `/{id}/abonos/{p}/eliminar` | Equivalente | `BUG_REGISTER` (auditoría funcional 2026-12-11) |
| Simulador | `/prestamos/simulador` + PDF | `/prestamos/simulador` + `/exportar-pdf` | Equivalente | `routes/mod.rs:38-44` |
| Abonos | `/abonar`, previsualizar, registrar, eliminar abono | `/abonar`, `/prestamos/{id}/abonos`, `/confirmar` | Equivalente salvo **FIN-01** en acreditación de mora | 03 |
| Clientes | lista, perfil, detalle, estado de cuenta, puntajes, recomendaciones | `/clientes`, `/{name}`, `/{name}/detalle`, `/{name}/estado_cuenta`, `/{name}/puntaje`, `/{name}/recalcular`, APIs | Equivalente | Recorrido 200/200 con cliente real |
| Consolidación | simular, ejecutar, historial, detalle, deshacer, filtro por cliente | mismos, filtro por `?cliente=` | Equivalente salvo mora (FIN-03) | `consolidation_pages.rs` |
| Refinanciamiento | simular, ejecutar, historial, detalle, exportar, deshacer, filtro | mismos | Equivalente salvo mora (FIN-03) | `refinancing_pages.rs` |
| Flujo de caja | resumen, detallado, analizar, alertas, configuración GET+POST, APIs, movimientos | resumen, detallado, analizar, APIs, movimientos, configuración POST, marcar alerta | **Parcial**: falta GET `/flujo_caja/alertas` (404 medido) y GET `/flujo_caja/configuracion` (405 medido) | Recorrido HTTP |
| Riesgo | `/panel_riesgo` (500 en Python) | `/riesgo` (200) | Mejorado | Recorrido |
| Búsqueda | `/buscar` (500 en Python) | `/buscar` (200) + `/api/search` | Mejorado | Recorrido |
| Administración | usuarios, sesiones, logs, auditoría/export/limpieza, backups (crear/restaurar/borrar), info sistema, logout de sesiones | usuarios, sesiones, auditoría/export CSV/limpieza, backups (crear/verificar/borrar/descargar), sistema | Equivalente salvo **restauración de backup** (solo CLI con servicio detenido, decisión documentada) | `admin_pages.rs` |
| Autenticación | login, logout, 2FA, cambiar contraseña, códigos, forgot password, initial-setup | `/login`, `/logout` (POST), `/login/2fa`, `/cuenta/{password,2fa,huella}` | Equivalente salvo **recuperación por email** y **initial-setup**, sustituidos por el CLI (decisión documentada) | `auth_routes.rs`, `account_pages.rs` |
| Passkeys | no existe | registro, borrado, desbloqueo por huella/contraseña | Mejorado (nuevo) | ADR-015 |
| Offline/PWA | endpoints offline devuelven 410 | `/offline/*` con idempotencia | Mejorado (con OFF-01/02/03) | `api.rs`, `js/app.js` |
| Reportes PDF | comprobante, informe, exportaciones | comprobante, estado de cuenta, cartera, cliente, simulador | Parcial (faltan tipos) | `report_pages.rs` |
| HTMX | `/htmx/search`, `/htmx/kpis` | `/htmx/search`, `/htmx/kpis` | Equivalente | `mod.rs:193-194` |
| `/api/lazy/<tipo>` | carga diferida | no existe (paginación en servidor) | Eliminada intencionalmente (aceptada) | `BUG_REGISTER` FUN-04 |

## Recorrido HTTP real (extracto verificado)

- Comunes con 200 en ambos: `/`, `/prestamos/nuevo`, `/prestamos/simulador`, `/abonar`, `/flujo_caja/detallado`, `/flujo_caja/analizar_prestamo`, `/calendario`, `/alertas`, `/consolidacion/historial`, `/refinanciamiento/historial`, `/admin/info_sistema`↔`/admin/sistema`, `/admin/security/backup`↔`/admin/backups`.
- Solo Python en 500 (preexistente, no regresión): `/buscar`, `/panel_riesgo`, `/admin/usuarios`.
- Solo Rust con 200 (Python 404/500): `/riesgo`, `/admin/sesiones`, `/admin/auditoria`, `/cuenta/huella`.
- Brechas reales: `/flujo_caja/alertas` (404) y GET `/flujo_caja/configuracion` (405).

## Conclusión

La paridad de la superficie operativa principal es **alta y verificada en navegador/servidor real**, muy por encima del 49 % del dictamen histórico del 2026-12-09. Las diferencias restantes son: dos páginas de flujo de caja (PAR-01), restauración de backup solo por CLI, recuperación de contraseña/setup inicial por CLI y `/api/lazy`. Las tres últimas son sustituciones de diseño documentadas que el propietario debe aceptar formalmente. No se declara paridad completa mientras PAR-01 siga abierta y FIN-01 afecte al registro de abonos.
