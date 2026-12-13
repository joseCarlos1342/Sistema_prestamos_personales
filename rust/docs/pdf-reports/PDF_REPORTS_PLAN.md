# Plan de profesionalización del sistema documental PDF (V2 — Typst)

## Objetivo

Elevar todas las exportaciones PDF del backend Rust a un estándar editorial
fintech (Stripe, Mercury, Wise, Nubank), completamente alineado con el Design
System V2 de la aplicación (`Midnight Indigo + Cobalt`, `Onest` + `Chivo Mono`),
100 % nativo en Rust, sin Python ni Chromium en producción.

## Fases ejecutadas

- **Fase 0 — Aislamiento**: worktree independiente
  `../Sistema_prestamos_personales-pdf-reports`, rama
  `feature/rust-professional-pdf-reports` desde `main` (`28b296cb`).
- **Fase 1 — Auditoría**: inventario completo Python vs. Rust, generación e
  inspección visual de las 10 muestras base (`printpdf`) detectando defectos
  visuales y 4 documentos faltantes (consolidación propuesta/comprobante,
  actividad financiera y riesgo crediticio).
- **Fase 2 — Dirección editorial y motor**: evaluación técnica y prototipo de
  `typst 0.15` + `typst-pdf 0.15` con fuentes variables `Onest` y `Chivo Mono`.
- **Fase 3 — Infraestructura documental**: motor sandboxed (`engine.rs`) con
  `OnceLock`, serialización JSON pura (cero inyección de marcado) y librería de
  componentes editoriales (`templates/components.typ`).
- **Fase 4 — Documentos externos para clientes**: simulación (sistemas lineal y
  francés), estado de cuenta, comprobante de abono (1 hoja), resumen financiero
  del cliente, propuestas y comprobantes de refinanciamiento y consolidación.
- **Fase 5 — Documentos internos administrativos**: informe interno de cliente
  (con medidor visual de puntaje), ejecutivo, económico integral, cartera (con
  filtros activos), calendario (con horizonte configurable), actividad
  financiera cronológica e informe de riesgo crediticio.
- **Fase 6 — Integración UI y rendimiento**: `spawn_blocking`, cabeceras de
  seguridad (`no-store, private`, `nosniff`), selector de sistema en simulador,
  propagación de filtros de cartera y botones contextuales mínimos.
- **Fase 7 — Validación**: 100 % de pruebas del workspace en verde,
  `clippy -D warnings`, `fmt --check`, `cargo deny check`, inspección visual de
  las 17 muestras (color y escala de grises).
- **Fase 8 — Cierre**: documentación completa y preservación de rama y worktree.
