# COVERAGE — Cobertura de pruebas

> Medición real con `cargo llvm-cov --workspace` (rustc 1.100.1) tras las
> correcciones de la auditoría de cierre (2026-12-12, rama
> `migration/full-rust`). Reproducible: `cd rust && cargo llvm-cov`.

## Última medición

| Métrica | Valor |
|---|---|
| Líneas | **95,25 %** (22.450 medidas, 1.067 sin cubrir) |
| Funciones | **95,51 %** |
| Regiones | **91,74 %** |
| Ramas | herramienta sin soporte de ramas para stable (documentado) |

Objetivo del plan: **100 %** de líneas, funciones y ramas medibles. Estado:
**IN_PROGRESS**; no se declara alcanzado. El CI aplica un umbral de trinquete
del 95 % de líneas (`--fail-under-lines 95`) para evitar regresiones mientras
se cierra la brecha.

## Cobertura por crate (líneas)

| Crate | % líneas | Cubiertas / medidas |
|---|---:|---:|
| `loan-domain` | 99,85 | 2.022 / 2.025 |
| `loan-backup` | 97,69 | 508 / 520 |
| `loan-app` | 96,50 | 8.019 / 8.310 |
| `loan-storage` | 95,72 | 1.900 / 1.985 |
| `loan-web` | 93,65 | 7.969 / 8.509 |
| `loan-cli` | 87,65 | 965 / 1.101 |

Concentración del residual: `web/src/routes/passkey_pages.rs` (~45 %, las
ceremonias WebAuthn requieren un autenticador real), `cli/src/notify.rs` (~51 %,
requiere OneSignal real), y ramas de error de E/S/SQLite. Passkeys solas son
casi la mitad de las líneas sin cubrir.

## Exclusiones documentadas (técnicamente inevitables o pendientes)

1. **Ramas de error de E/S o SQLite** que exigen fallos del sistema operativo
   (disco lleno, E/S rota) o corrupción no reproducible de forma fiable.
2. **Ramas defensivas tras invariantes**: fila de usuario que desaparece a
   mitad de petición, error de QR con una URI TOTP válida, plantilla embebida
   que no puede faltar en runtime.
3. **Rutas de proceso**: `#[cfg(not(unix))]`, cierres de proceso y apagado por
   señal (el arranque y apagado ordenado están cubiertos por la prueba real de
   `serve`).
4. **Ceremonias WebAuthn reales** y avisos push reales: requieren autenticador
   o credenciales externas (validación manual).
5. **Líneas de `panic!` dentro de módulos `#[cfg(test)]`**: solo se ejecutan si
   la prueba falla, por lo que no cuentan como código de producción.

No se excluye ningún módulo arbitrariamente ni se maquilla el porcentaje.

## Reglas

- Prohibido añadir pruebas sin aserciones significativas o que siempre pasen.
- Prohibido excluir módulos arbitrariamente para maquillar el porcentaje.
- Cada bug corregido añade su prueba de regresión.
