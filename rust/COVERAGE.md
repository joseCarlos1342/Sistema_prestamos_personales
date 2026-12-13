# COVERAGE — Cobertura de pruebas

> Medición real con `cargo llvm-cov --locked --workspace --summary-only`
> (`rustc 1.100.1`, 2026-12-12) tras el cierre de los Bloques 0–3 de la
> auditoría final. Reproducible: `cd rust && cargo llvm-cov --locked --workspace --summary-only`.

## Última medición

| Métrica | Valor |
|---|---|
| Líneas | **96,54 %** (22.757 / 23.573; 816 sin cubrir) |
| Funciones | **96,36 %** (2.012 / 2.088; 76 sin cubrir) |
| Regiones | **92,51 %** (24.220 / 26.180; 1.960 sin cubrir) |
| Ramas | `BRF:0` en `rustc` stable; medido en job `branch-coverage` (`nightly --branch`, `.github/workflows/rust.yml`) |
| Pruebas Rust | **487** (0 fallos, 0 ignoradas) |
| Pruebas JS | **4** (`node --test rust/scripts/offline_queue.test.mjs`) |
| Pruebas Python (referencia) | **89** (`pytest tests/`) |

Política vigente (`ADR-021` en `rust/DECISIONS.md`): trinquete bloqueante en CI
`--fail-under-lines 95`, objetivo operativo **>96,5 %** en todas las ramas
alcanzables y excepción formal aprobada para el residual no alcanzable en CI
(ceremonias WebAuthn que requieren autenticador físico/CDP y ramas defensivas
de error de E/S).

## Cobertura por crate (líneas y funciones)

| Crate | % líneas | Cubiertas / medidas | Sin cubrir | % funciones |
|---|---:|---:|---:|---:|
| `loan-domain` | **99,95 %** | 2.031 / 2.032 | 1 | **100,00 %** (199/199) |
| `loan-storage` | **97,97 %** | 2.173 / 2.218 | 45 | **99,60 %** (252/253) |
| `loan-backup` | **97,69 %** | 508 / 520 | 12 | **91,84 %** (45/49) |
| `loan-app` | **97,19 %** | 7.737 / 7.961 | 224 | **96,30 %** (520/540) |
| `loan-cli` | **96,43 %** | 1.514 / 1.570 | 56 | **97,37 %** (111/114) |
| `loan-web` | **94,84 %** | 8.794 / 9.272 | 478 | **94,86 %** (885/933) |
| **TOTAL** | **96,54 %** | **22.757 / 23.573** | **816** | **96,36 %** (2.012/2.088) |

Concentración del residual (816 líneas): `web/src/routes/passkey_pages.rs`
(293 líneas, ceremonias WebAuthn con autenticador real o emulador CDP) representa
por sí sola el **35,9 %** de todo el código sin cubrir; el resto corresponde a
ramas defensivas de error de E/S/SQLite y manejo de señales del proceso.

## Exclusiones documentadas (ADR-021)

1. **Ceremonias WebAuthn reales** (`passkey_pages.rs`): cubiertas mediante
   `rust/scripts/webauthn_check.sh` con autenticador virtual de Chromium y
   validación manual en dispositivo físico.
2. **Ramas de error de E/S o SQLite** que exigen fallos del sistema operativo
   (disco lleno, E/S rota) o corrupción no reproducible de forma determinista.
3. **Ramas defensivas tras invariantes**: fila de usuario eliminada en mitad de
   una petición, fallo de QR sobre URI TOTP válida o plantilla embebida ausente.
4. **Rutas de proceso**: `#[cfg(not(unix))]` y cierres abruptos (el arranque y
   apagado ordenado con `SIGTERM` están cubiertos en `web/tests/http.rs`).
5. **Líneas de `panic!` dentro de módulos `#[cfg(test)]`**: solo se ejecutan si
   una prueba falla.

No existe ningún atributo `#[coverage(off)]` ni exclusión arbitraria de módulos.

## Reglas

- Prohibido añadir pruebas sin aserciones significativas o que siempre pasen.
- Prohibido excluir módulos arbitrariamente para maquillar el porcentaje.
- Cada bug corregido añade su prueba de regresión.
