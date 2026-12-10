# MIGRATION PLAN — Fases de la migración

> Estados: PENDING · IN_PROGRESS · IMPLEMENTED · TESTED · VERIFIED · BLOCKED ·
> HUMAN_REVIEW_REQUIRED. Una unidad solo es VERIFIED con evidencia reproducible.

| Fase | Descripción | Estado |
|------|-------------|--------|
| 0 | Protección, Git, entorno y línea base | VERIFIED (rama `migration/full-rust`; Rust 1.100.1; baseline 89 tests) |
| 1 | Auditoría funcional, técnica, financiera y de seguridad | VERIFIED (informes en rust/*.md) |
| 2 | Inventario de bugs y deuda técnica | VERIFIED (rust/BUG_REGISTER.md) |
| 3 | Configuración de rust-anything y registro de comportamiento | IN_PROGRESS (rust-anything 5.2.0 instalado; registro de comportamiento cubierto por fixtures dorados propios) |
| 4 | Arquitectura Rust y Cargo Workspace | VERIFIED (5 crates, ADR-001) |
| 5 | Base de datos y persistencia | IN_PROGRESS (esquema histórico compatible + repositorios núcleo) |
| 6 | Motor financiero | IN_PROGRESS (interés, amortización, abonos, consolidación/refinanciamiento verificados) |
| 7 | Autenticación y autorización | IN_PROGRESS (login, sesiones, rate limit, bloqueo; falta 2FA y roles) |
| 8 | Servicios de aplicación | IN_PROGRESS (préstamos, abonos, clientes, dashboard, riesgo, estadísticas, flujo de caja) |
| 9 | API y rutas HTTP | IN_PROGRESS (login/logout/dashboard/ping) |
| 10 | Design System | PENDING |
| 11 | Reconstrucción frontend | PENDING |
| 12 | Dashboard administrativo | PENDING |
| 13 | Optimización Mobile First | VERIFIED (210 capturas en 11 anchos, light/dark, 0 problemas) |
| 14 | PWA | IN_PROGRESS (manifest, service worker seguro, offline; falta validación en navegador) |
| 15 | PDF y reportes | IN_PROGRESS (comprobante, estado de cuenta e informe de cartera con texto extraíble; faltan más tipos y validación visual) |
| 16 | Backups, Dropbox y automatizaciones | PENDING |
| 17 | Corrección de bugs restantes y refactorización | PENDING |
| 18 | Pruebas exhaustivas | PENDING |
| 19 | Cobertura del 100 % | PENDING |
| 20 | Auditoría de seguridad | PENDING |
| 21 | Auditoría visual y accesibilidad | IN_PROGRESS (validación en navegador hecha; axe-core y lector de pantalla pendientes) |
| 22 | Rendimiento | IN_PROGRESS (benchmark del motor medido; HTTP y memoria pendientes) |
| 23 | Eliminación de fallback a Python | PENDING |
| 24 | Eliminación de dependencias antiguas del runtime | PENDING |
| 25 | CI/CD y empaquetado | IN_PROGRESS (workflow Rust con gates, cobertura, audit/deny y build release; pendiente de ejecutarse en GitHub) |
| 26 | Documentación integral | PENDING |
| 27 | Auditoría final independiente | PENDING |
| 28 | Preparación del despliegue y rollback | IN_PROGRESS (artefactos y guía listos; pendiente ejecución real autorizada) |
