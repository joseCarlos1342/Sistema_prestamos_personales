# Rediseño de la interfaz Rust

## Estado

- Worktree: `../Sistema_prestamos_personales-ui-redesign`
  (`/home/jose/Documents/Paginas_web/Sistema_prestamos_personales-ui-redesign`)
- Rama: `design/rust-impeccable-redesign`
- Base: `migration/full-rust` en
  `b06973b28e28c3670a549658cd75d0e19533cbff`
- Alcance: interfaz de `rust/crates/web` (plantillas MiniJinja, CSS, JS, PWA).
  El sistema Python de la raíz no se modifica.

## Aislamiento de recursos

| Recurso | Valor |
|---|---|
| Puerto del servidor | `18090` |
| Base de datos | `/tmp/opencode/ui-redesign/out/database.sqlite` |
| Directorio de compilación | `rust/target` del worktree (separado del principal) |
| Capturas | `/tmp/opencode/ui-redesign/{baseline,redesign}-{light,dark}/` |
| Runner de captura | `/tmp/opencode/ui-redesign/ui_check.sh` |

## Restricciones

- Sin cambios en rutas, campos de formulario, contratos HTTP, autorización,
  cálculos financieros, idempotencia ni reglas de negocio.
- Sin dependencias frontend nuevas (sin frameworks JS); CSS y JS progresivo.
- Sin tocar los informes de auditoría del otro agente.
- Commits pequeños y locales, solo en esta rama.

## Fases

0. Aislamiento (worktree, puerto, BD, runner).
1. Diagnóstico: capturas base (claro/oscuro, móvil/escritorio) e inventario.
2. Dirección creativa y DS.
3. Shell (navegación, sidebar, cabecera, hoja móvil).
4. Núcleo operativo (dashboard, cartera, detalle, abono, clientes).
5. Operaciones avanzadas (simulación, consolidación, refinanciamiento).
6. Análisis (riesgo, flujo de caja, calendario, alertas).
7. Administración, cuenta y autenticación.
8. PWA y móvil.
9. Refinamiento (captura real, correcciones, accesibilidad).
10. Validación final (`cargo test -p loan-web`, capturas, informe).
