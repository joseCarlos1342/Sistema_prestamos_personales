# COVERAGE — Cobertura de pruebas

> Medición real con `cargo llvm-cov --workspace --summary-only`
> (rustc 1.100.1, 2026-12-09, **421 pruebas**). Reproducible: `cd rust && cargo llvm-cov`.

## Última medición

| Métrica | Valor |
|---|---|
| Líneas | **94,23 %** (18493 medidas, 1067 sin cubrir) |
| Funciones | **98,16 %** (1519 medidas, 28 sin cubrir) |
| Regiones | **98,76 %** (15911 medidas, 197 sin cubrir) |
| Ramas | herramienta sin soporte de ramas para esta toolchain (documentado) |

Objetivo del plan: **100 %** de líneas, funciones y ramas medibles. Estado:
**IN_PROGRESS**; no se declara alcanzado.

## Cobertura por crate (resumen)

- `loan-domain`: 99,8 %+ (motor, amortización, TOTP, riesgo, validadores).
- `loan-storage`: repositorios con integración real sobre SQLite en memoria y
  sobre copia de la BD histórica, incluidos esquemas corruptos tipados.
- `loan-app`: servicios con pruebas de integración (consolidación,
  refinanciamiento, riesgo, estadísticas, flujo de caja, reportes PDF).
- `loan-web`: 52 pruebas unitarias + 81 HTTP sobre el router real; login,
  sesiones, 2FA, rate limit, administración, offline y PDF.
- `loan-cli`: backups, Dropbox contra servidor local, mantenimiento, usuarios
  y comandos de BD ejecutando el binario real.
- `loan-backup`: ciclo completo crear/verificar/restaurar/borrar, claves,
  metadatos y errores de configuración.

## Exclusiones documentadas (técnicamente inevitables)

El recuento residual se concentra en estas categorías, revisadas una a una:

1. **Ramas de error de E/S o SQLite** que exigen fallos del sistema operativo
   (disco lleno, E/S rota) o corrupción no reproducible de forma fiable.
2. **Ramas defensivas tras invariantes**: fila de usuario que desaparece a
   mitad de petición (el middleware la recarga antes), error de QR con una URI
   TOTP siempre válida, plantilla embebida que no puede faltar en runtime.
3. **Rutas de proceso**: `#[cfg(not(unix))]`, cierres de proceso y apagado por
   señal (el arranque y apagado ordenado ya están cubiertos por la prueba TCP
   real de `serve`).
4. **Líneas de `panic!` dentro de módulos `#[cfg(test)]`**: solo se ejecutan si
   la prueba falla, por lo que no cuentan como código de producción.

No se excluye ningún módulo arbitrariamente ni se maquilla el porcentaje.

## Reglas

- Prohibido añadir pruebas sin aserciones significativas o que siempre pasen.
- Prohibido excluir módulos arbitrariamente para maquillar el porcentaje.
- Cada bug corregido añade su prueba de regresión.
