# COVERAGE — Cobertura de pruebas

> Medición real en `b06973b` (2026-12-11) con `cargo llvm-cov --workspace`
> (rustc 1.100.1, **453 pruebas**), verificada de forma independiente en la
> auditoría de cierre. Reproducible: `cd rust && cargo llvm-cov`.

## Última medición

| Métrica | Valor |
|---|---|
| Líneas | **95,93 %** (16.982 cubiertas de 17.702; medición post-correcciones) |
| Funciones | **95,88 %** (1.607 de 1.676) |
| Regiones | **91,80 %** (18.774 de 20.452) |
| Ramas | herramienta sin soporte de ramas para stable (documentado) |

Objetivo del plan: **100 %** de líneas, funciones y ramas medibles. Estado:
**IN_PROGRESS**; no se declara alcanzado. El CI aplica un umbral de trinquete
del 95 % de líneas (`--fail-under-lines 95`) para evitar regresiones mientras
se cierra la brecha.

## Cobertura por crate

| Crate | % líneas | % funciones |
|---|---:|---:|
| `loan-domain` | 99,85 | 100,00 |
| `loan-app` | 98,73 | 98,72 |
| `loan-backup` | 97,69 | 91,84 |
| `loan-storage` | 95,67 | 96,83 |
| `loan-web` | 94,29 | 94,01 |
| `loan-cli` | 87,63 | 92,86 |

Peores archivos: `web/src/routes/passkey_pages.rs` (46,49 % líneas),
`cli/src/notify.rs` (50,91 %), `storage/src/user_repo.rs` (88,76 %),
`web/src/passkey.rs` (67,48 % funciones). Concentran el 61 % de las 718
líneas sin cubrir; passkeys solas son el 46 %.

## Exclusiones documentadas (técnicamente inevitables)

El recuento residual se concentra en estas categorías, revisadas una a una:

1. **Ramas de error de E/S o SQLite** que exigen fallos del sistema operativo
   (disco lleno, E/S rota) o corrupción no reproducible de forma fiable.
2. **Ramas defensivas tras invariantes**: fila de usuario que desaparece a
   mitad de petición (el middleware la recarga antes), error de QR con una URI
   TOTP siempre válida, plantilla embebida que no puede faltar en runtime.
3. **Rutas de proceso**: `#[cfg(not(unix))]`, cierres de proceso y apagado por
   señal (el arranque y apagado ordenado están cubiertos por la prueba real de
   `serve`).
4. **Líneas de `panic!` dentro de módulos `#[cfg(test)]`**: solo se ejecutan si
   la prueba falla, por lo que no cuentan como código de producción.

No se excluye ningún módulo arbitrariamente ni se maquilla el porcentaje.

## Reglas

- Prohibido añadir pruebas sin aserciones significativas o que siempre pasen.
- Prohibido excluir módulos arbitrariamente para maquillar el porcentaje.
- Cada bug corregido añade su prueba de regresión.
