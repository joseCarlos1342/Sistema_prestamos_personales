# 06 · Dictamen formal de cierre

**Fecha:** 2026-12-12  
**Commit auditado:** `d6707da3ebd2d800caa5c2f29598fec0183c7a23` (`main`, integrando `fix/closure-findings` `9d7798c` y `feature/rust-professional-pdf-reports`)

---

## Dictamen

```text
DICTAMEN DE MIGRACIÓN: PARTIALLY_COMPLETED
DICTAMEN DE PRODUCCIÓN: NO-GO
¿DEJAR SOLO RUST? NO

Justificación por evidencia:
- Integridad financiera base y mora (FIN-01/FIN-02/FIN-03 principales) verificadas: paridad exacta 0,00 en los 18/18 préstamos activos de la copia real (checksum 30323830.10 = 30323830.10), en 1.100 + 30 casos dorados, y en abonos con mora, condonaciones, consolidación y refinanciamiento sintéticos.
- Calidad de ejecución y rendimiento verificados: 471/471 pruebas Rust y 89/89 Python en verde, fmt/check/clippy/doc/release limpios, 0 bloques unsafe de producción, runtime sin dependencias Python (ldd + Dockerfile), motor 7,5× y HTTP 2,3×–9,1× más rápidos que Python, backup create/verify/restore idéntico bit a bit en dump SQLite, y 6 PDFs Typst 0.15 válidos en 4,5–8,0 ms.
- Bloqueadores P1 verificados que impiden emitir GO sobre d6707da:
  1. CI-01 (P1): el pipeline Rust en GitHub está ROJO en main (run 49050165792) y en PR #2 (run 49040654325); cargo audit falla con 2 vulnerabilidades CVSS 7.5 (quick-xml 0.38.4, RUSTSEC-2026-0194/0195 vía typst 0.15) por omisión en .cargo/audit.toml, saltando el job release.
  2. RB-02 (P1): el rollback a Python crashea el login con HTTP 500 TypeError para cualquier usuario creado o con contraseña cambiada en Rust (TEXT vs BLOB esperado por auth.py:252), sin reconciliación en db python-compat.
  3. RB-03 (P1): el rollback a Python rompe el 2FA para secretos cifrados en v2: (inscripción en Rust o user reencrypt2fa), sin reconciliación en db python-compat.
- Hallazgos P2 críticos para operación y seguridad verificados en vivo: TST-11-RES (desactivar 2FA rechaza códigos de respaldo válidos con 6 dígitos), SEC-07-RES (deshacer refinanciamiento rompe la cadena HMAC de logs y borrar extremos o insertar filas sin firma pasa con 0 rupturas), FIN-03-RES (simulación de refinanciamiento omite mora en el desglose y consolidación en ahorro estimado), PAS-04-RES (sin revocación de sesiones ni rate limit al inscribir factores), PAS-01-RES (BCRYPT_COST=12 por defecto frente a BD real coste 14), OFF-02-RES (cola offline sin vínculo de usuario), cobertura real 95,05 % líneas / 0 ramas (objetivo 100 %), rust-anything --check = 1, sin E2E/visual/a11y/fuzz en CI, sin branch protection, docs desactualizados (DOC-01), sin backup histórico/Dropbox real ni validación en móvil físico/lector de pantalla.

Hallazgos: P0 0 · P1 3 · P2 14 · P3 9 · P4 5
Requisitos VERIFIED / aplicables: 11 / 33
Condiciones para cambiar el dictamen:
1. A CONDITIONAL GO (estimación: 1 jornada de ingeniería): cerrar CI-01 (CI verde + release), RB-02 y RB-03 (rollback seguro o corte sin retorno aprobado), TST-11-RES, SEC-07-RES, FIN-03-RES, PAS-04-RES, PAS-01-RES, OFF-02-RES y SEC-06-UI/FIN-01-NOTE.
2. A GO de producción (operación solo-Rust): cumplir (1) + regenerar documentación viva (DOC-01), subir cobertura sobre ramas alcanzables (>96,5 %) o aprobar excepción formal de 100 %/ramas, validar RSS post-PDF (157 MB) en el VPS, probar restauración de backup histórico real y Dropbox real (OPS-01), completar validación manual en móvil físico y lector de pantalla (A11Y-01), resolver o cerrar rust-anything (RS-01), activar protección de rama (TST-06) y pasar re-auditoría de verificación sobre el commit candidato.
3. A retirar el árbol Python del repo: cumplir (2), completar ventana estable solo-Rust de 14–30 días en producción, crear tag anotado inmutable (archive/python-final) y rama de conservación (legacy/python-freeze) antes de eliminar archivos Python.
```

---

## Trazabilidad estricta de `plan.md` (33 secciones aplicables)

Cambios respecto a la auditoría anterior (`8/33 → 11/33`): suben a `VERIFIED` **R-10** (integridad financiera base y mora pagada/condonada; la salvedad `FIN-03-RES` es de presentación/ahorro estimado, no de saldo), **R-21** (motor profesional Typst 0.15 con 16 plantillas y 6 exportaciones probadas) y **R-25** (rendimiento completo medido: motor 7,5×, HTTP p50/p95/p99, carga sostenida 810 req/s y comparación con Python). Permanecen `PARTIAL` o `FAILED` los demás por evidencia directa:

| Estado | Cantidad | Secciones |
|---|---:|---|
| **VERIFIED** | **11** | R-04, R-05, R-08, R-09, R-10, R-11, R-13, R-16, R-18, R-21, R-25 |
| **PARTIAL** | **19** | R-03, R-06, R-07, R-12, R-14, R-15, R-17, R-19, R-20, R-23, R-24, R-26, R-27, R-28, R-29, R-32, R-34, R-37, R-38 |
| **FAILED** | **3** | R-22 (cobertura 95,05 % / 0 ramas vs 100 %), R-33 (CI rojo en `main`, `release` saltado, sin branch protection ni E2E/fuzz), R-36 (definición estricta de finalización) |
| **NOT_APPLICABLE** | **5** | R-01, R-02, R-30, R-31, R-35 |

- **Cumplimiento estricto:** `11 / 33 = 33,3 %` VERIFIED.
- **Avance ponderado** (`VERIFIED = 1`, `PARTIAL = 0,5`): `(11 + 9,5) / 33 = 62,1 %`.

---

## Nota de claridad para el propietario

El núcleo Rust es **sólido, rápido y financieramente exacto**; el paso que falta para pasar de `NO-GO` a `CONDITIONAL GO` es pequeño y muy bien acotado (corregir `.cargo/audit.toml`, los 2 fallos de rollback `RB-02`/`RB-03` o formalizar el corte sin retorno, el resto de `TST-11`, los `DELETE` en tablas de auditoría `SEC-07`, el desglose de mora en simulación `FIN-03`, las sesiones/rate-limit de `PAS-04` y `BCRYPT_COST=14`). No se recomienda ocultar estos hallazgos ni bajar los criterios de cierre: corregirlos antes del corte definitivo elimina riesgos reales de bloqueo de usuarios y falsas alarmas de seguridad.
