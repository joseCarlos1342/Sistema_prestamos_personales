# 13 · Dictamen final

## Dictamen 1 · Cumplimiento de la migración: **PARTIALLY_COMPLETED**

Hay avance significativo, verificado e independiente: el sistema Rust funciona sobre la base histórica, el motor financiero base es equivalente a Python, 450 pruebas pasan, el CI del HEAD está verde y el servicio está desplegado. Pero permanecen requisitos originales incumplidos: cobertura del 100 %, gate de cobertura, E2E/visuales/accesibilidad automatizados, fuzz, mutation testing, metodología `rust-anything` en rojo, ensayo de rollback con preservación de datos, validación en dispositivo físico/lector de pantalla, integridad financiera (FIN-01) y documentación consistente. El estado no es `COMPLETED` ni `BLOCKED`: es parcial.

## Dictamen 2 · Preparación para producción: **NO-GO**

Con las condiciones actuales no puede recomendarse producción. La razón decisiva es FIN-01: un abono que incluye mora no reduce el saldo y puede suponer un doble cobro al cliente. Le siguen RB-01 (rollback sin preservación de datos demostrada y sin RPO/RTO) y OFF-01 (pérdida silenciosa de operaciones en cola). La ausencia de vulnerabilidades altas/críticas y los backups verificados son positivos, pero no compensan un defecto financiero crítico. Una vez corregidos FIN-01, la política de mora y el ensayo de rollback, el dictamen podría pasar a **CONDITIONAL GO** con las condiciones de las etapas A–E del plan de cierre.

## Indicadores cuantitativos

| Indicador | Denominador | Resultado |
|---|---|---|
| Cumplimiento del plan (estricto) | 33 secciones aplicables de `plan.md` | **8/33 = 24,2 %** VERIFIED |
| Avance ponderado | 33 secciones (VERIFIED=1, PARTIAL=0,5) | **≈ 58 %** |
| Fases de migración cerradas | 29 fases | VERIFIED 7 · PARTIAL 20 · FAILED 2 |
| Paridad funcional | 98 rutas Python únicas | **≈ 93 %** equivalentes o mejores (estimación sobre inventario + recorrido); 7 diferencias conocidas |
| Integridad financiera | Condición demostrada | **NO** (FIN-01 abierto; motor base equivalente) |
| Seguridad | Vulnerabilidades abiertas | 0 P0 · 0 P1 · 0 P2 · 4 P3 · 12 P4 |
| Calidad de código | Gates de código | fmt/check/clippy/doc OK; 0 `unsafe` de producción; 4 `expect` justificados |
| Testing | Capas exigidas por el plan | 5/10 presentes (unitarias, integración, diferenciales, property parcial, seguridad parcial) |
| Cobertura | Código de producción medible | **95,92 % líneas** · 95,86 % funciones · 91,76 % regiones · 0 ramas |
| Frontend | Arnés visual | 282 capturas, 0 problemas detectados por el arnés; axe no verificable |
| Mobile-first | Anchos del plan | 11 anchos emulados en 6/31 páginas; 3 en el resto; sin dispositivo físico |
| Accesibilidad | WCAG 2.2 AA | **Parcial**; 2 P2 + 1 P3 abiertos; sin validación manual |
| Rendimiento | Medición reproducible | Motor 5–7×; HTTP mediana 0,77–1,57 ms; sin p99/carga sostenida |
| Compatibilidad de datos | Copia de la BD real | Migración sin cambios de contenido; rollback parcial |
| Backups | Ciclo crear/verificar/restaurar | **1/1 verificado** (volcado idéntico); histórico y Dropbox real sin probar |
| CI/CD | Gates exigidos por el plan | 4/10 automatizados (fmt, clippy, tests, build); sin umbral, E2E, visual, a11y, fuzz, rust-anything ni secretos |
| Documentación | Documentos vivos requeridos | Todos existen; múltiples contradicciones (DOC-01) |
| Despliegue | Verificación | Operativo y accesible externamente; sin acceso interno para auditar |
| Rollback | Ensayo completo | **No certificado** |

## Lista de cierre del encargo

- [ ] Paridad funcional completa y verificada → **NO** (alta, pero 7 diferencias y FIN-01)
- [ ] Integridad financiera demostrada → **NO**
- [ ] Política de mora confirmada → **NO** (implementada pero defectuosa y sin decisión del propietario)
- [ ] Compatibilidad de datos históricos → **PARCIAL**
- [x] Sin vulnerabilidades altas o críticas abiertas → **SÍ** (0 P0/P1)
- [ ] Cobertura original satisfecha o excepciones autorizadas → **NO**
- [ ] Pruebas E2E de recorridos críticos aprobadas → **NO**
- [x] CI/CD ejecutado satisfactoriamente → **SÍ** en HEAD
- [x] Runtime independiente de Python → **SÍ** por evidencia estática/deps
- [x] Backups y restauración verificados → **SÍ**
- [ ] Rollback con preservación de datos probado → **NO**
- [ ] Rendimiento satisfactorio bajo carga → **PARCIAL**
- [ ] Experiencia móvil y accesibilidad validadas → **PARCIAL**
- [x] Infraestructura de producción preparada → **SÍ** (desplegada y operativa)
- [ ] Auditoría independiente con dictamen GO → **NO**

## Informe ejecutivo para el propietario

1. **Cumplimiento verificado:** 24,2 % estricto por secciones del plan; ≈ 58 % ponderado.
2. **Estado general:** migración muy avanzada y funcional, no terminada ni certificada.
3. **Completamente migradas:** motor de interés/capital/amortización, persistencia compatible, alta y consulta de préstamos, abonos (salvo mora), clientes, consolidación y refinanciamiento, dashboard, administración, 2FA, backups, CLI, PDF básicos, PWA.
4. **Parcialmente migradas:** mora (pago, condonación, refinanciamiento), flujo de caja (2 páginas), reportes PDF, offline, accesibilidad, rendimiento bajo carga, despliegue interno.
5. **Faltantes:** 100 % de cobertura con gate, E2E/visual/a11y en CI, fuzz, mutation testing, ensayo de rollback completo, validación física/lector, restauración de backup histórico, Dropbox real, gate rust-anything.
6. **Beneficios reales de Rust:** aritmética decimal exacta, idempotencia, sesiones revocables, admin real, configuración fail-closed, migraciones con checksum, backups verificados, 5–7× en el motor de saldos, tipado y ausencia de pánicos en producción.
7. **Testing:** 450 Rust + 89 Python en verde; 100 HTTP; 1.100 casos diferenciales; sin E2E/fuzz/visuales en la suite.
8. **Cobertura:** 95,92 % líneas, 95,86 % funciones, 0 ramas; objetivo 100 % no alcanzado.
9. **Riesgos financieros:** FIN-01 (P0, doble cobro de mora), FIN-02/03 (divergencias de mora con Python), FIN-04 (sin cobertura).
10. **Riesgos de seguridad:** sin altas/críticas; P3: enumeración por tiempo, traversal admin en descarga de backups, rate limit 2FA, re-auth de factores; P4 de endurecimiento.
11. **Estado de producción:** el servicio Rust está desplegado y responde por HTTPS, pero no se recomienda como sustituto certificado; la BD requiere revisión por el defecto de mora.
12. **Hallazgos por severidad:** P0 1 · P1 2 · P2 17 · P3 18 · P4 16.
13. **Tareas obligatorias pendientes:** A1–A6, B1–B4, C1–C9, D3/D4, E1–E7, F1–F3 (ver 11).
14. **Decisiones que debe tomar usted:** política de mora (acreditación, condonación, refinanciamiento), aceptación de sustituciones (recuperación por email, setup inicial, restauración por CLI, `/api/lazy`), umbral de cobertura aceptable o excepción, re-atestación de rust-anything, plan de GitHub/estrategia de bloqueo de merges, Dropbox real y restauración histórica, validación en dispositivo físico/lector.
15. **Próxima tarea:** **A1** (corregir la acreditación de la mora) con decisión previa sobre su representación compatible con Python.
16. **Orden recomendado:** A1 → A2 → A3/A4 → A5/A6 → C3/C1 → B1–B4 → C4–C9 → D3/D4 → E1–E7 → F1–F3.

---

## Adenda (2026-12-12): tras las correcciones del propietario

El propietario decidió la política de mora y el resto de correcciones pedidas
(FIN-02/03/04, RB-01, PAS-01/03/04, SEC-06/07/12/13/14) y se implementaron en
`migration/full-rust`. Detalle y pruebas en `14-FIX-LOG.md`.

- **Dictamen de migración:** sigue **PARTIALLY_COMPLETED**. El P0 y los P1
  conocidos están cerrados, pero no se alcanza el 100 % de cobertura, no hay
  E2E/visual/a11y/fuzz/mutation automatizados, `rust-anything --check` sigue en
  1 y falta validación física/manual.
- **Dictamen de producción:** pasa de NO-GO a **CONDITIONAL GO**, con estas
  condiciones explícitas antes de una sustitución definitiva del sistema
  anterior:
  1. Repetir una auditoría independiente sobre el nuevo commit (F1).
  2. Validación en dispositivo físico y con lector de pantalla (D4).
  3. Ejecutar el ensayo de rollback real en el VPS con una ventana aprobada
     (RPO/RTO ya definidos en `DEPLOYMENT.md`).
  4. Resolver `rust-anything` (re-atestiguación humana) o aceptar por escrito
     la equivalencia alternativa.
  5. Probar Dropbox real y restaurar un backup histórico con su clave
     legítima.
- **Por qué no GO completo:** esas cinco condiciones dependen de personas,
  credenciales o de una nueva auditoría, no solo de código; y el plan exige
  cobertura y pruebas de capas que aún no existen.
