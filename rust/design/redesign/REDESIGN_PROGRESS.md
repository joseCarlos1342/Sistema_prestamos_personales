# Progreso del rediseño

Actualizado al cierre de cada unidad. Estados: PENDING · IN_PROGRESS ·
IMPLEMENTED · VISUALLY_VERIFIED · FUNCTIONALLY_VERIFIED · COMPLETED · BLOCKED.

## Fases

| Fase | Estado | Notas |
|---|---|---|
| 0. Aislamiento | COMPLETED | Worktree `../Sistema_prestamos_personales-ui-redesign`, rama `design/rust-impeccable-redesign`, base `b06973b`, puerto 18090, BD propia en `/tmp/opencode/ui-redesign`. |
| 1. Diagnóstico | COMPLETED | 141 capturas por tema con datos sintéticos; hallazgos en `VISUAL_AUDIT.md`. |
| 2. Dirección creativa | COMPLETED | «El libro mayor, hecho pantalla» (`DESIGN_DIRECTION.md`). |
| 3. Design System | COMPLETED | Tokens, tipografía, componentes y shell nuevos; `rust/DESIGN_SYSTEM.md`. |
| 4. Núcleo operativo | COMPLETED | Dashboard, cartera, detalle, abono y clientes rediseñados. |
| 5. Operaciones avanzadas | IMPLEMENTED | Consolidación y refinanciamiento heredan el sistema de componentes. |
| 6. Análisis | IMPLEMENTED | Riesgo, flujo de caja, calendario y alertas verificados en captura. |
| 7. Administración y cuenta | IMPLEMENTED | Panel de administración y seguridad con el nuevo sistema. |
| 8. PWA y móvil | IMPLEMENTED | Manifest y service worker actualizados (tema, caché v9, fuente precargada). |
| 9. Refinamiento | COMPLETED | Capturas finales en claro y oscuro, correcciones aplicadas. |
| 10. Validación final | COMPLETED | `cargo test --workspace` en verde y 141 capturas por tema sin problemas. |

## Decisiones registradas

- Un solo acento verde tinta; el color semántico solo con significado y
  siempre acompañado de texto.
- Barra lateral de escritorio (superficie en claro, tinta en oscuro);
  navegación móvil inferior
  de cinco destinos con hoja de menú.
- Public Sans autoalojada (OFL) para consistencia entre plataformas.
- El historial de abonos es a ancho completo en escritorio por la densidad
  de columnas.
- Las operaciones excepcionales del préstamo viven en una zona plegable
  propia.

## Pruebas

- `cargo test --workspace`: 24 suites en verde (incluye 100 pruebas HTTP).
- `ui_check` claro: 141 capturas, 0 problemas, 0 errores de consola, cola
  offline confirmada por el servidor.
- `ui_check` oscuro: 141 capturas, 0 problemas, 0 errores de consola, cola
  offline confirmada.
- Contraste de tokens: 26 pares verificados ≥ AA (texto ≥ 4.5:1, bordes de
  control ≥ 3:1).

## Iteración final (feedback del usuario)

- Tema claro sin superficies oscuras: barra lateral blanca y bloque de saldo
  en verde papel (el tema oscuro conserva la tinta).
- Menú móvil de nuevo con secciones plegables y una sola acción destacada
  («Nuevo préstamo»).
- Acciones rápidas del inicio sin duplicar lo que ya está en la barra
  inferior en móvil; sin botones repetidos en la cabecera de la página.
- Directorio de clientes con filas más separadas.
- Flujo de caja con mayor ritmo vertical entre secciones.
- Corregido el cierre accidental de las secciones del menú al abrirlo.
- Movimiento tipo app nativa: View Transitions entre documentos (contenido
  animado, chrome fijo), hojas y acordeones con curva iOS, feedback táctil y
  capturas deterministas con `prefers-reduced-motion` emulado.

## Pendientes conocidos

- Revisión manual con lector de pantalla (no disponible en el entorno).
- Capturas de estados vacíos/error que el seed no produce de forma natural.
- Integración con la rama de auditoría: ver `INTEGRATION_NOTES.md`.
