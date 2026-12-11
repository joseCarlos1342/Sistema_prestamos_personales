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
| 5 | Base de datos y persistencia | IN_PROGRESS (esquema histórico compatible, repositorios completos; migración sin pérdida verificada) |
| 6 | Motor financiero | IN_PROGRESS (interés, amortización, abonos, consolidación/refinanciamiento verificados; mora clasificada con checksum de cartera idéntico a Python) |
| 7 | Autenticación y autorización | IN_PROGRESS (login, sesiones, rate limit, bloqueo, 2FA y rol admin; queda revisión manual) |
| 8 | Servicios de aplicación | IN_PROGRESS (préstamos, abonos, clientes, dashboard, riesgo, estadísticas, flujo de caja) |
| 9 | API y rutas HTTP | IN_PROGRESS (90 rutas: operación, consulta, administración, cuenta, offline y PDF) |
| 10 | Design System | VERIFIED (`DESIGN_SYSTEM.md`; tokens light/dark y componentes) |
| 11 | Reconstrucción frontend | VERIFIED (31 plantillas MiniJinja; 210 capturas en 11 anchos) |
| 12 | Dashboard administrativo | VERIFIED (resumen, usuarios, sesiones, auditoría, backups y sistema) |
| 13 | Optimización Mobile First | VERIFIED (210 capturas en 11 anchos, light/dark, 0 problemas) |
| 14 | PWA | VERIFIED (manifest, service worker seguro y cola offline validada en navegador) |
| 15 | PDF y reportes | IN_PROGRESS (comprobante, estado de cuenta e informe de cartera con texto extraíble; faltan más tipos y validación visual) |
| 16 | Backups, Dropbox y automatizaciones | VERIFIED (backups cifrados, retención, Dropbox y mantenimiento; restauración por CLI) |
| 17 | Corrección de bugs restantes y refactorización | IN_PROGRESS (revisión @review y auditoría externa con hallazgos corregidos) |
| 18 | Pruebas exhaustivas | IN_PROGRESS (434 pruebas automatizadas, incluida concurrencia de abonos; faltan E2E de navegador completos) |
| 19 | Cobertura del 100 % | PENDING (94,11 % líneas; residual delimitado en `COVERAGE.md`) |
| 20 | Auditoría de seguridad | VERIFIED (`SECURITY_AUDIT.md` con 30 hallazgos y resoluciones en Rust) |
| 21 | Auditoría visual y accesibilidad | IN_PROGRESS (validación en navegador hecha; lector de pantalla pendiente) |
| 22 | Rendimiento | IN_PROGRESS (motor, HTTP, concurrencia, memoria y arranque medidos; faltan p99/carga sostenida y comparación con Python) |
| 23 | Eliminación de fallback a Python | PENDING (el sistema Python se conserva como referencia en `main`) |
| 24 | Eliminación de dependencias antiguas del runtime | PENDING (el runtime Rust no las usa; el de referencia Python sigue en el repo) |
| 25 | CI/CD y empaquetado | IN_PROGRESS (workflow Rust con gates, cobertura, audit/deny y build release; pendiente de ejecutarse en GitHub) |
| 26 | Documentación integral | VERIFIED (documentación viva en `rust/`) |
| 27 | Auditoría final independiente | IN_PROGRESS (auditoría externa 2026-12-09; hallazgos P0/P1 cerrados, repetir tras el resto) |
| 28 | Preparación del despliegue y rollback | IN_PROGRESS (artefactos y guía listos; pendiente ejecución real autorizada) |
