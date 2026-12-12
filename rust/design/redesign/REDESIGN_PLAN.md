# Plan de rediseño integral V2 — Versión Rust

- **Rama base**: `main` (merge de `migration/full-rust`) en SHA `77ea9788e27bc6afea26a5be442b3c20f48fda8a`
- **Rama independiente**: `design/rust-impeccable-redesign`
- **Worktree aislado**: `../Sistema_prestamos_personales-ui-redesign`
- **Puerto aislado**: `127.0.0.1:18190` (BD SQLite sintética y backups en directorio temporal aislado fuera del repo)
- **Alcance estricto**: Exclusivamente `rust/` (`rust/crates/web/`, `rust/DESIGN_SYSTEM.md`, `rust/design/redesign/`). Sistema Python intacto al 100 %.

## Fases ejecutadas

1. **Fase 0 — Aislamiento**: Inspección Git, creación de worktree independiente, compilación en `CARGO_TARGET_DIR` propio, servidor sintético aislado en puerto `18190`, verificación de Impeccable v4.13.8.
2. **Fase 1 — Diagnóstico inicial**: Captura de 132 vistas iniciales (33 rutas × 2 viewports × 2 temas) + auditoría `axe-core` + `impeccable detect` + mapeo de flujos.
3. **Fase 2 — Dirección creativa**: Ejecución de `impeccable concept-seed --scope direction --mode operate --replace-world` (`seed:4b2a6a8de7da726e`), evaluación de 3 direcciones y selección de **Cámara de Compensación (Midnight Rail & Cobalt Ledger)** con tipografía autoalojada **Onest + Chivo Mono**.
4. **Fase 3 — Design System y Shell**: Reconstrucción completa de `tokens.css`, `base.css`, `layout.css`, `components.css`, `theme.js` (cero FOUC), `app.js` (paleta `Ctrl+K`, importes rápidos, filtros en vivo, cola offline), `base.html`, `partials/nav.html`, `partials/menu_sheet.html`, `partials/icons.html`, `sw.js` y `manifest.webmanifest`.
5. **Fase 4 — Núcleo operativo**: Rediseño completo de Dashboard, Cartera (tabla híbrida), Nuevo/Editar préstamo, Simulador, Detalle de préstamo, Registro rápido de abonos (`/abonar`), Confirmación de abono y módulo de Clientes (directorio, perfil hub, análisis, estado de cuenta).
6. **Fase 5 — Operaciones avanzadas**: Consolidación y Refinanciamiento (subnavegación, comparativa lado a lado «Actual vs. Proyectado», historial y detalle).
7. **Fase 6 — Análisis financiero**: Panel de riesgo (banda proporcional SVG + tabla híbrida), Flujo de caja (corrección de HTML roto en `<title>`, subnavegación, tablas numéricas a la derecha), Calendario, Alertas y Búsqueda global.
8. **Fase 7 — Administración, cuenta y autenticación**: Subnavegación unificada en las 6 vistas de `/admin/*` y 3 de `/cuenta/*`, autenticación dividida `.auth-split` en Login, 2FA y Bloqueo por inactividad, pantalla Offline.
9. **Fase 8 y 9 — Refinamiento iterativo**: Inspección visual real de capturas, corrección de 9 hallazgos de contraste/alineación/accesibilidad/E2E (incluyendo `nested-interactive`, `overused-font`, `Escape` en paleta `Ctrl+K` y solapamiento de banner offline en móvil).
10. **Fase 10 — Validación final**: 466 pruebas Rust del workspace en verde, `clippy -D warnings` limpio, 260 vistas en 10 viewports × 2 temas con 0 violaciones axe-core, 8/8 flujos E2E interactivos y verificación estricta de aislamiento Git.
