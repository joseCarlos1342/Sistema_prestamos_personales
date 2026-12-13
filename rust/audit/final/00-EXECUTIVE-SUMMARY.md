# 00 · Resumen ejecutivo — Auditoría final de cierre (Python → Rust)

**Fecha:** 2026-12-12  
**Repositorio:** `/home/jose/Documents/Paginas_web/Sistema_prestamos_personales`  
**Commit auditado (`HEAD` / `main`):** `d6707da3ebd2d800caa5c2f29598fec0183c7a23` (`Merge branch 'feature/rust-professional-pdf-reports' into main`)  
**Rama `fix/closure-findings` (PR #2):** `9d7798c301ffc4dca29ed54856a318b11f99cf79` — **ya fusionada en `main`** el 2026-12-13T01:16:07Z (`9eda2c5`), seguida de `feature/rust-professional-pdf-reports` (`d6707da`).  
**Reglas aplicadas:** auditoría independiente de solo lectura sobre el código, copias aisladas de la BD en `/tmp/opencode/audit/`, cero modificaciones a `main`, producción o datos reales, sin rebajar ningún criterio del plan original.

---

## Dictamen formal

```text
DICTAMEN DE MIGRACIÓN: PARTIALLY_COMPLETED
DICTAMEN DE PRODUCCIÓN: NO-GO
¿DEJAR SOLO RUST? NO (operación solo-Rust: CONDICIONAL; borrado del árbol Python: NO)

Justificación por evidencia:
- El defecto financiero crítico P0 (FIN-01: acreditación de mora pagada) está corregido y verificado de forma reproducible (saldo baja exactamente por el importe abonado; paridad 0,00 en los 18 préstamos activos de la copia real y en casos sintéticos de mora, condonación, consolidación y refinanciamiento).
- El runtime Rust es 100 % independiente de Python (ldd, Dockerfile), compila en release, supera a Python 7,5× en el motor de saldos y 2,3×–9,1× en HTTP, pasa 471/471 pruebas Rust (0 fallos, 0 ignoradas) y 89/89 pruebas Python, y completa un ciclo crear/verificar/restaurar backup idéntico bit a bit en volcado SQLite.
- Sin embargo, la auditoría independiente descubrió 3 bloqueadores P1 nuevos no detectados antes:
  1. CI-01 (P1): el CI de GitHub está ROJO tanto en main (d6707da, run 49050165792) como en PR #2 (9d7798c, run 49040654325). En main, cargo audit falla con 2 vulnerabilidades CVSS 7.5 en quick-xml 0.38.4 (RUSTSEC-2026-0194 / RUSTSEC-2026-0195 vía typst 0.15) porque se ignoraron en deny.toml pero se omitieron en .cargo/audit.toml; por ello el job release fue saltado.
  2. RB-02 (P1): el rollback a Python falla con HTTP 500 TypeError al iniciar sesión si el usuario fue creado o cambió contraseña en Rust (Rust guarda password_hash como TEXT; Python auth.py:252 exige BLOB/bytes en bcrypt.checkpw; db python-compat no lo corrige).
  3. RB-03 (P1): el rollback a Python bloquea el 2FA para cualquier secreto en formato v2: (inscrito en Rust o migrado con user reencrypt2fa), porque Python two_factor.py:72-95 no entiende v2: y pasa el literal a pyotp.
- Además se verificaron 14 hallazgos P2 abiertos, entre ellos defectos funcionales/de seguridad en correcciones declaradas cerradas: TST-11-RES (desactivar 2FA en account_pages.rs:526 sigue rechazando códigos de respaldo válidos con 6 dígitos), SEC-07-RES (deshacer un refinanciamiento legítimo rompe la cadena HMAC de logs y borrar extremos o insertar filas sin firma pasa con 0 rupturas), FIN-03-RES (simulación de refinanciamiento omite la mora en el desglose visible y consolidación omite la mora en el ahorro estimado), PAS-04-RES (inscribir 2FA/passkey no revoca otras sesiones y /cuenta/2fa/iniciar carece de rate limit), PAS-01-RES (BD real usa bcrypt coste 14 frente a BCRYPT_COST=12 por defecto), OFF-02-RES (cola offline sin vínculo de usuario), cobertura en 95,05 % (cayó -0,20 pp y sin ramas), rust-anything --check = 1, sin E2E/visual/a11y/fuzz en CI, documentación desactualizada tras Typst y falta de validación en móvil físico/lector de pantalla y restauración de backup histórico real.

Hallazgos: P0 0 · P1 3 · P2 14 · P3 9 · P4 5 (total 31)
Requisitos VERIFIED / aplicables: 11 / 33 (33,3 % estricto; ≈ 63,6 % ponderado)
Condiciones para cambiar el dictamen:
1. Para pasar a CONDITIONAL GO: corregir CI-01 (alinear .cargo/audit.toml o actualizar cadena XML y lograr CI verde con job release ejecutado), RB-02 y RB-03 (soporte completo de rollback o corte sin retorno aprobado), TST-11-RES, SEC-07-RES, FIN-03-RES, PAS-04-RES, PAS-01-RES y OFF-02-RES.
2. Para pasar a GO de producción y operar solo Rust: además de (1), regenerar documentación viva con las cifras reales (DOC-01), validar RSS post-PDF (157 MB) en el VPS, ejecutar ensayo real de restauración de backup histórico y prueba real de Dropbox (OPS-01), completar validación manual en móvil físico y lector de pantalla (A11Y-01), y obtener re-auditoría limpia sobre el commit resultante.
3. Para retirar/archivar el árbol Python del repositorio: completar (1) y (2), operar una ventana estable solo-Rust sin incidencias, crear tag anotado inmutable (p. ej. archive/python-final) y rama de conservación antes de eliminar archivos Python.
```

---

## Qué cambió realmente desde la auditoría de cierre anterior

1. **Mejoras reales verificadas:**
   - **FIN-01 (P0) cerrado:** pagar mora reduce el saldo exactamente por su importe (`1.000,00` → delta `1.000,00`), sin doble conteo y con idempotencia probada.
   - **FIN-02 y FIN-03 (principales):** no se vuelve a escribir `interes_mora_condonado`; el capital nuevo en consolidación y refinanciamiento coincide al centavo (`0,00`) con Python sobre préstamos vencidos con mora.
   - **RB-01 (parte financiera):** `loan-cli db python-compat` reconcilia correctamente abonos con mora y condonaciones de mora; verificado en vivo que tras ejecutarlo Rust y Python producen exactamente el mismo checksum (`80060.20` vs `80060.20`, frente a `+1000.00` antes de reconciliar).
   - **Motor PDF profesional (Typst 0.15):** reemplazó la cadena `genpdf/printpdf/lopdf` por Typst 0.15 puro Rust con 16 plantillas embebidas y fuentes `Onest` y `Chivo Mono`; las 6 rutas PDF globales probadas devuelven `200 OK` y `%PDF` válidos en 4,5–8,0 ms.
   - **Endurecimiento verificado:** `CR-02` (lectura de `password_hash` BLOB en login, cambio de clave, 2FA y desbloqueo), `SEC-12` (`__Host-session` con HTTPS y revocación de sesión al cambiar rol), `SEC-13` (`user demote-all-admins --keep`), `SEC-14` (`user reencrypt2fa` rechaza clave errónea en Fernet heredado), `OFF-01` (cola offline ya no descarta en 401/403/redirect HTML/5xx).
2. **Hallazgos nuevos que impiden declarar cierre:**
   - **CI rojo en `main` (`CI-01`)** y merges realizados sin bloquear por CI rojo (`TST-06`).
   - **Rollback a Python roto en autenticación (`RB-02`, `RB-03`)** si se crean usuarios, cambian contraseñas o se usa 2FA `v2:` en Rust.
   - **Correcciones parciales o con regresión silenciosa** en `TST-11` (`account_pages.rs:526`), `SEC-07` (`undo` rompe cadena + evasión en extremos/sin firma), `FIN-03` (desglose de simulación y ahorro), `PAS-04` (sesiones no revocadas + falta de rate limit), `PAS-01` (`BCRYPT_COST=12` frente a BD real `$2b$14$`), `SEC-06` (plantillas HTML siguen en `8–128`), `OFF-02` (sin vínculo de usuario).
   - **Cobertura real a la baja:** `95,05 %` líneas (`1.114` sin cubrir), a solo **+0,05 pp** del trinquete del 95 % en CI, y `COVERAGE.md` / `HANDOFF.md` / `PERFORMANCE.md` desactualizados tras integrar Typst.

---

## Mapa de entregables de esta auditoría

| Archivo | Contenido |
|---|---|
| `00-EXECUTIVE-SUMMARY.md` | Resumen ejecutivo y dictamen para el propietario |
| `01-LATEST-WORK-AUDIT.md` | Fase 1: auditoría hallazgo a hallazgo (`fix/closure-findings` + `feature/rust-professional-pdf-reports`) |
| `02-FULL-REAUDIT.md` | Fase 2: re-auditoría integral en los 10 dominios del briefing |
| `03-PYTHON-RETIREMENT.md` | Fase 3: matriz PASS/FAIL de 11 criterios y respuesta separada a operar solo Rust vs borrar Python |
| `04-COVERAGE.md` | Medición real con `cargo llvm-cov`, desglose por crate, peores archivos, clasificación y `cargo-mutants` |
| `05-FINDINGS.md` | Registro completo de los 31 hallazgos (P0–P4) con reproducción, causa raíz, solución y aceptación |
| `06-VERDICT.md` | Dictamen formal, trazabilidad estricta (11/33) y hoja de ruta mínima de cierre |
| `07-EVIDENCE-INDEX.md` | Comandos exactos, salidas medidas, artefactos reproducibles en `/tmp/opencode/audit/` |
