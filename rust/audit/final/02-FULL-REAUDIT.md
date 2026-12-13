# 02 · Re-auditoría integral por dominio (Fase 2)

Re-auditoría independiente ejecutada sobre `main` (`d6707da3ebd2d800caa5c2f29598fec0183c7a23`) el 2026-12-12, verificando los 10 dominios exigidos en `FINAL-AUDIT-BRIEF.md` sin dar por válidos los informes anteriores.

---

## 1. Paridad funcional Python ↔ Rust

- **Inventario medido:** Python declara **98 decoradores `@*.route`** en 11 blueprints (`app/blueprints/*.py`); Rust registra **118 rutas `.route(...)`** en `rust/crates/web/src/routes/mod.rs` (más rutas PWA en `pwa.rs`). No se equipara conteo de rutas con paridad real: se recorrieron en vivo **42 rutas GET** en el binario release sobre copia aislada de la BD real (`exp1_real_db.py`) más flujos POST críticos (`exp2`–`exp4`).
- **Clasificación por capacidad:**

| Capacidad | Clasificación | Evidencia |
|---|---|---|
| Préstamos (lista, alta, detalle, edición, simulador, anulación, eliminación) | **Equivalente / Mejorada** | `GET /prestamos`, `/nuevo`, `/simulador` → `200`; anulación atómica auditada; simulador lineal + francés + PDF Typst. |
| Abonos (previsualización, confirmación idempotente, reversión con check de préstamo) | **Mejorada** | Confirmación idempotente probada (`exp4`: doble envío = 1 registro); reversión valida `loan_id` (`SEC-10`). Defecto menor: nota automática omite mora (`FIN-01-NOTE`). |
| Condonaciones (interés total, capital, reinicio) | **Equivalente** | `tipo=mora` rechazado; interés completo condonado en `interes_corriente_condonado` (`FIN-02`). |
| Consolidación y refinanciamiento (simular, ejecutar, historial, detalle, PDF, deshacer) | **Parcial (con defectos P2)** | Principal nuevo coincide `0,00` con Python (`31360.0` y `21833.33`), pero `RefinanceSimulation` oculta mora en el campo `interest` y `ConsolidationService` omite mora en `cost_current` (`FIN-03-RES`); deshacer refinanciamiento rompe `logs` HMAC (`SEC-07-RES`). |
| Clientes (listado, detalle, puntaje, actualización masiva, PDF interno y externo) | **Mejorada** | `GET /clientes` → `200`; búsqueda sin acentos; dos PDFs diferenciados (cliente externo vs informe interno admin). |
| Panel de riesgo | **Mejorada** | Rust `GET /riesgo` → `200` en 2,10 ms + PDF `/exportar/riesgo.pdf`; Python `/panel_riesgo` lanzó `HTTP 500 AttributeError` sobre la misma copia real (`risk.py:620`). |
| Flujo de caja (resumen, movimientos, análisis préstamo, alertas, configuración) | **Equivalente / Sustituida** | Consolidado en `/flujo_caja`; `GET /flujo_caja/alertas` y `/flujo_caja/configuracion` redirigen `303` a `/flujo_caja` (`PAR-01` cerrado). |
| Dashboard, calendario, alertas, búsqueda, HTMX/API | **Equivalente / Mejorada** | Todos `200 OK`; `dashboard_unificado` consolidado en `/`; `/api/lazy/<type>` eliminado a propósito por endpoints específicos. |
| Administración (usuarios, roles reales en BD, sesiones, sistema, auditoría CSV, backups) | **Mejorada** | Rol real `is_admin` con guarda de último admin, CSV con neutralización de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`), backups con verificación y descarga segura contra traversal/symlinks. |
| Autenticación, 2FA, passkeys/WebAuthn | **Mejorada con defectos P2** | Sesiones server-side revocables, `__Host-session`, passkeys + bloqueo por inactividad. Pendientes: `TST-11-RES` (desactivar 2FA rechaza código respaldo con 6 dígitos), `PAS-04-RES` (no revoca sesiones ni rate-limita inicio), `PAS-01-RES` (`BCRYPT_COST=12` vs BD coste 14). |
| Recuperación por email, setup web inicial, restauración de backup por web | **Eliminada / Sustituida a propósito** | Sustituidas por `loan-cli` (`user reset-password`, `user create`, `backup restore`) por seguridad (documentado en `BEHAVIOR_CHANGES.md`). |
| Reportes PDF | **Mejorada** | 16 plantillas Typst 0.15; 6 exportaciones globales probadas (`200 OK`, `%PDF` válidos, 103–801 KB, 4,5–8,0 ms). |
| PWA y modo offline | **Parcial (`OFF-02-RES`)** | `GET /manifest.webmanifest`, `/sw.js`, `/offline` → `200 OK`; SW cachea solo shell estático, nunca datos financieros. `OFF-01` corregido; falta vínculo de usuario en la cola `localStorage` (`OFF-02-RES`). |

---

## 2. Integridad financiera

- **Paridad sobre copia aislada de la BD real (112 préstamos totales, 18 activos, sin PII):**
  - Checksum global (`bench balances` vs `bench_python.py`): Rust `30323830.10` = Python `30323830.10` (diferencia `0,00`).
  - Comparación préstamo por préstamo (`exp1_real_db.py`): **18 / 18 préstamos activos** coinciden con `max_diff_total = 0.00`.
- **Casos límite verificados:**
  - **Mora pagada (`FIN-01`):** pago de `1.000,00` imputado íntegramente a mora reduce saldo de `21.833,33` a `20.833,33` (delta `1.000,00`), idempotente al reenviar `idempotency_key`.
  - **Condonación (`FIN-02`):** `tipo=interes` condona corriente + mora (`11.833,33`) en `interes_corriente_condonado`, dejando `interes_mora_condonado = 0,0`.
  - **Consolidación y refinanciamiento con mora (`FIN-03`):** principal nuevo coincide `0,00` con Python (`31.360,00` y `21.833,33`), con el defecto de presentación/ahorro documentado en `FIN-03-RES`.
  - **Sobrepago:** préstamo #5 (saldo `16.800,00`, inicio `2025-01-31` fin de mes), pago `17.300,00` → capital `10.000`, interés `300`, mora `6.500`, excedente `500`, estado `pagado`.
  - **Año bisiesto (`2024-02-29`) y fin de mes (`2025-01-31`):** coincidencia exacta Rust vs Python en `exp3`.
  - **Préstamos cerrados:** saldo `0,00` garantizado (`pending_balance` retorna `default()`).
  - **Precisión REAL SQLite:** el almacenamiento usa `REAL` (f64) por compatibilidad con Python, pero el dominio opera en `rust_decimal::Decimal` redondeado a centavos (`Money`), validado en ida y vuelta.
- **Análisis de los casos dorados (`financial_golden.json` + `balances_golden.json`):**
  - `financial_golden.json` contiene exactamente **1.100 casos** (`interest: 300`, `overdue: 200`, `add_months: 100`, `fixed_installment: 100`, `amortization: 100`, `linear_payment: 100`, `total_plan: 100`, `periods: 100`).
  - `balances_golden.json` contiene **30 casos** adicionales (`balances: 18`, `previews: 12`).
  - **Qué cubren:** motor puro de interés, días de atraso, suma de meses, cuota fija/lineal, tablas de amortización lineal/francesa, saldos y previsualizaciones contra Python.
  - **Qué NO cubren:** abonos persistidos con `monto_interes_mora > 0` (por incompatibilidad histórica con Python antes de `db python-compat`), consolidación/refinanciamiento completos, ni neutralizan `interes_mora_condonado` en `golden_balances.rs:55` (ya sin efecto para escrituras nuevas tras `FIN-02`).

---

## 3. Persistencia y datos

- **Migraciones (9):** `0001_baseline` … `0009_audit_chain`. Probadas sobre copia de `database.sqlite`: primera ejecución aplica 3 migraciones pendientes (`7, 8, 9`), segunda ejecución aplica **0** (idempotente).
- **Integridad:** `PRAGMA integrity_check` = `ok`; `db check` detecta las **3 violaciones de FK históricas preexistentes** en `prestamos_riesgo` (filas 13, 19, 26) y las tolera en modo normal mientras `--strict` falla (`exit 1`), comportamiento correcto.
- **Tipos heterogéneos históricos:** verificado en `real_copy.sqlite`: `usuarios.password_hash` es `BLOB`, `usuarios.totp_secret` es Fernet heredado, `consolidaciones.nuevas_cuotas` mezcla `integer` (2) y `text` (1). Rust lee todos sin fallo (`mappers.rs`).
- **Incompatibilidad en sentido inverso (Rust → Python):** descubiertos `RB-02` (`password_hash` escrito como `TEXT` crashea Python `auth.py:252`) y `RB-03` (`totp_secret` escrito en `v2:` rompe Python `two_factor.py`).

---

## 4. Seguridad

- **Controles sólidos verificados en vivo:**
  - Cabeceras presentes en `GET /`: `Content-Security-Policy` restrictiva (sin `'unsafe-inline'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Cache-Control: private, no-store`.
  - CSRF por `Origin` validado en vivo: POST cross-origin → `403`, POST sin `Origin` → `403`.
  - `GET /logout` → `405 Method Not Allowed` (solo POST).
  - Rutas protegidas sin sesión (`/prestamos`, `/api/dashboard-stats`) → `303` a `/login`.
  - Descarga de backups con `..%2Fdatabase.sqlite` → `404`; código verifica nombre simple, canonicalización y `is_file()` (sin symlinks).
  - Auditoría de `| safe` en plantillas: solo 3 usos, todos seguros (`qr_svg` generado por `qrcode` en servidor y `link.href` estático de navegación).
  - Código Rust producción: **0 bloques `unsafe`** fuera de tests (`config.rs:217-228` solo en `#[cfg(test)]`).
  - Motor PDF Typst aislado: sin FS ni red; datos vía JSON puro.
- **Vulnerabilidades / brechas abiertas verificadas:**
  - `CI-01` (P1): `cargo audit` falla con 2 CVSS 7.5 (`quick-xml 0.38.4`), mitigadas en runtime por aislamiento de Typst pero rompiendo CI y `release`.
  - `TST-11-RES` (P2): fallo funcional de autenticación al desactivar 2FA con código de respaldo válido que contenga 6 dígitos (`account_pages.rs:526`), más falta de anti-replay en `disable` y `trim()` en `auth.rs:644`.
  - `SEC-07-RES` (P2): cadena HMAC rota por operaciones legítimas (`undo` de refinanciamiento, borrado de usuario) y vulnerable a truncado en cabeza/cola o inyección de filas sin `hmac`.
  - `PAS-04-RES` (P2): inscripción de 2FA/passkey no revoca otras sesiones ni tiene rate limit en verificación de contraseña.
  - `PAS-01-RES` (P2): default `BCRYPT_COST=12` frente a hash real `$2b$14$`.
  - `OFF-02-RES` (P2): cola offline compartida entre usuarios en mismo navegador.
  - `SEC-06-UI` (P3): HTML sigue aceptando `minlength="8" maxlength="128"`.

---

## 5. Testing y cobertura

Resumen (detalle completo en `04-COVERAGE.md`):
- **471 pruebas Rust** (0 fallos, 0 ignoradas) + **89 pruebas Python** (0 fallos).
- Cobertura real medida en `d6707da`: **95,05 % líneas** (`21.403 / 22.517`, `1.114` sin cubrir), **95,00 % funciones**, **91,18 % regiones**, **0 ramas** (`BRF:0`).
- Capas faltantes respecto al plan: E2E de navegador en CI (`TST-04`), fuzzing (`TST-05`), mutation testing (`TST-07`), cobertura de ramas (`TST-08`), pruebas automatizadas del JS offline.

---

## 6. Frontend, PWA, mobile-first y accesibilidad

- **Plantillas y assets:** 47+ plantillas MiniJinja con design system V2 (`tokens.css`, `base.css`, `layout.css`, `components.css`), tema claro/oscuro, paleta de comandos `Ctrl+K`, cierre de menú por Escape, `lock.html` con logout por `POST` (`A11Y-02` cerrado).
- **PWA:** `/manifest.webmanifest`, `/sw.js` (`loan-shell-v10`, network-first para `/static/` y `/offline` fallback), `/push/onesignal/OneSignalSDKWorker.js` verificados.
- **Brechas abiertas:**
  - `A11Y-01` (P2): **0** ocurrencias de `aria-invalid` y solo **1** de `aria-describedby` (`login_2fa.html`) en todo `templates/`.
  - **Sin validación en dispositivo físico ni con lector de pantalla** (solo emulación previa en Chromium headless; sin Firefox/WebKit; `axe-core` opcional en `ui_check.mjs`, `UI-01`).
  - `SEC-06-UI` (P3): formularios de contraseña aún con `minlength="8" maxlength="128"`.

---

## 7. Rendimiento

Mediciones reproducibles en la misma máquina (8 vCPUs, 15 GiB RAM) sobre copia aislada de la BD real (`112` préstamos):

| Prueba | Python | Rust (`release`) | Factor |
|---|---:|---:|---:|
| Motor de saldos (100 iteraciones, 112 préstamos) | `2,582 ms/iter` (mediana `2,369 ms`) | **`0,342 ms/iter`** | **7,54×** |
| `GET /` (autenticado, 200 OK) | p50 `12,99 ms` · p95 `15,81 ms` · p99 `54,57 ms` | p50 **`1,43 ms`** · p95 **`2,45 ms`** · p99 **`3,50 ms`** | **9,1×** |
| `GET /clientes` | p50 `1,74 ms` · p95 `2,26 ms` · p99 `11,90 ms` | p50 **`0,76 ms`** · p95 **`1,05 ms`** · p99 **`1,44 ms`** | **2,3×** |
| `GET /flujo_caja` | p50 `6,52 ms` · p95 `8,07 ms` · p99 `13,03 ms` | p50 **`0,87 ms`** · p95 **`1,30 ms`** · p99 **`1,45 ms`** | **7,5×** |
| `GET /api/dashboard-stats` | p50 `6,58 ms` · p95 `7,62 ms` · p99 `7,99 ms` | p50 **`1,04 ms`** · p95 **`1,37 ms`** · p99 **`2,04 ms`** | **6,3×** |
| `GET /riesgo` vs `/panel_riesgo` | **HTTP 500** (`AttributeError`) | p50 **`2,10 ms`** · p95 **`2,75 ms`** · p99 **`3,70 ms`** | Rust sano |
| `GET /exportar/cartera.pdf` (Typst, 374 KB) | — | p50 **`8,04 ms`** · p95 **`9,12 ms`** | Muy rápido |
| `GET /exportar/informe-ejecutivo.pdf` (Typst, 103 KB) | — | p50 **`4,51 ms`** · p95 **`5,35 ms`** | Muy rápido |
| Carga sostenida (500 reqs secuenciales mixtas) | — | **500/500 OK en 0,62 s (`810,4 req/s`)** | Excelente |
| Arranque `loan-web` release | — | **`9,7 ms`** | Instantáneo |
| Tamaño binarios (`release`) | — | `loan-web` **`55 MB`** · `loan-cli` **`8,0 MB`** | +38 MB por Typst |
| Memoria RSS `loan-web` | — | Inicial **`19,91 MB`** → post-PDF + carga **`157,08 MB`** | Vigilar en VPS |

---

## 8. Producción y operación

- **Endurecimiento systemd (`rust/deploy/*.service`):** `UMask=0077` (`SEC-05` cerrado), `NoNewPrivileges=true`, `ProtectSystem=strict`, `ProtectHome=true`, `PrivateTmp=true`, `MemoryDenyWriteExecute=true`, `EnvironmentFile=/etc/loan/loan.env` (600), `ReadWritePaths` mínimos. Timers de mantenimiento diario (03:00) y notificaciones OneSignal (14:00 `America/Bogota`).
- **Empaquetado (`rust/Dockerfile`):** multi-stage `rust:1.100-bookworm` → `debian:bookworm-slim`, usuario no root `loan` (10001), `HEALTHCHECK` con `loan-cli db check`, **cero Python**.
- **Backups:** ciclo `backup create` → `backup verify` → `backup restore` probado sobre copia real (`exp2`): **100 % idéntico** en volcado SQLite (`347.815` caracteres, 31 tablas, 1.559 registros).
- **Pendientes operativos (`OPS-01`):** no se probó restauración de un backup histórico previo de producción con su clave real, ni subida/descarga real contra la API de Dropbox, ni ensayo real de rollback en ventana controlada en el VPS (y el rollback presenta `RB-02`/`RB-03`).

---

## 9. Metodología `rust-anything`

- `rust-anything obligations . --check` falla con **`exit 1`** (`RS-01`): las 6 familias atestiguadas bajo `ADR-009` (`2026-12-09`) en `rust/obligations-decisions.toml` ya no coinciden con el escaneo actual (`rust-anything 5.2.0`), por lo que la atestación queda invalidada.
- Las **1.279 obligaciones** detectadas en el árbol Python están renunciadas en bloque bajo `ADR-010`. No existen `app-cases` ni `audit.jsonl`. No se observaron manipulaciones fraudulentas, pero el gate metodológico permanece en **ROJO** y requiere decisión/re-atestación humana explícita.

---

## 10. Documentación

- Existen todos los documentos vivos exigidos por el plan (`HANDOFF`, `COVERAGE`, `PERFORMANCE`, `FINAL_REPORT`, `DEPLOYMENT`, `SECURITY`, `DECISIONS`, `CHANGELOG`, `COMPATIBILITY`, `BEHAVIOR_CHANGES`, `BLOCKERS`, `TEST_MATRIX`, `docs/pdf-reports/*`).
- **Desincronización tras integrar Typst (`DOC-01` P2):** múltiples documentos aún reportan 470 o 453 pruebas (real: **471**), 95,25 % o 95,92 % de cobertura (real: **95,05 %**), `genpdf`/`printpdf`/`lopdf` (reemplazados por **Typst 0.15**), 8 migraciones (real: **9**), binario de 17,1 MB (real: **55 MB**) y RSS de ~20 MB (real post-PDF: **157,1 MB**).
