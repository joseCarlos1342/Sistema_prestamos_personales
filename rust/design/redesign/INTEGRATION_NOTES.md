# Notas de integración con la auditoría

El rediseño vive en la rama `design/rust-impeccable-redesign` (worktree
`../Sistema_prestamos_personales-ui-redesign`), partiendo de
`migration/full-rust` en `b06973b`. No se ha mergeado, rebasado ni
cherry-pickeado nada del trabajo de auditoría.

## Archivos con posible coincidencia

| Archivo | Cambio del rediseño | Riesgo |
|---|---|---|
| `rust/crates/web/templates/*`, `static/css/*`, `static/js/*` | Rediseño visual completo | Bajo: la auditoría se centra en backend, pruebas y documentación. |
| `rust/crates/web/src/templates.rs` | Registro de `partials/nav.html` y actualización de la prueba del menú | Medio: si la auditoría añade plantillas, conflicto aditivo simple. |
| `rust/crates/web/tests/http.rs` | Una aserción de contenido (`Hola` → `Tu cartera`) | Bajo/medio: conservar ambas intenciones al resolver. |
| `rust/scripts/ui_check.mjs` | La captura del menú ya solo aplica a móvil | Bajo. |
| `rust/DESIGN_SYSTEM.md` | Reescrito para la interfaz Rust | Medio: coordinar si la auditoría también lo actualiza. |
| `rust/crates/web/static/manifest.webmanifest`, `sw.js` | Tema y versión de caché `loan-shell-v9` | Bajo: conservar la versión más nueva si ambas ramas la suben. |

## Sin cambios (verificado)

- Nada fuera de `rust/`: el sistema Python (`app.py`, `app/`, `templates/`,
  `static/`, `tests/` de la raíz) permanece intacto.
- Crates `loan-domain`, `loan-storage`, `loan-app`, `loan-backup`,
  `loan-cli`: sin modificaciones.
- Contratos HTTP, rutas, autorización, cálculos e idempotencia: sin
  modificaciones (los tests existentes lo cubren).

## Integración propuesta

1. Esperar a que la auditoría cierre y actualice `migration/full-rust`.
2. Rebase de `design/rust-impeccable-redesign` sobre esa rama (o merge
   revisado), resolviendo `templates.rs` y `http.rs` conservando ambas
   intenciones.
3. Repetir `cargo test --workspace` y `cargo clippy` del área web.
4. Repetir `rust/scripts/ui_check.sh` en claro y oscuro sobre el árbol
   combinado (el rediseño cambió selectores de menú y estilos).
5. Revisar visualmente la combinación antes de un merge definitivo.

## Limitaciones

- La captura visual usa Chromium (Puppeteer); no sustituye una revisión
  manual con lector de pantalla.
- `axe-core` no está instalado en el entorno: la pasada automática de
  accesibilidad se complementa con revisión manual y las comprobaciones de
  la herramienta (etiquetas, h1, overflow, foco).
