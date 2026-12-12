# 00 · Resumen ejecutivo

**Proyecto:** migración integral Python/Flask → Rust del sistema de préstamos personales.
**Rama auditada:** `migration/full-rust` · **Commit:** `b06973b28e28c3670a549658cd75d0e19533cbff` · **Fecha:** 2026-12-11.
**Naturaleza:** auditoría independiente de cierre. No se modificó `main`, ni la infraestructura, ni datos reales.

## Qué se ha construido (verificado)

- Un workspace Rust de **6 crates** (`loan-domain`, `loan-storage`, `loan-app`, `loan-backup`, `loan-web`, `loan-cli`) con dependencias hacia dentro y dominio puro sin I/O.
- **450 pruebas Rust en verde** (0 fallos), 100 de ellas HTTP sobre el router real, más 89 pruebas del sistema Python original.
- Motor financiero portado con **1.100 casos dorados diferenciales** y saldos/previsualización comparados contra el motor Python sobre una BD generada por Python.
- Persistencia SQLite compatible con la base histórica: 8 migraciones aditivas, idempotentes, sin cambios de contenido en las tablas históricas, `integrity_check` ok.
- Backups cifrados: crear → verificar → restaurar produce un volcado **idéntico** a la base original.
- Seguridad web moderna: bcrypt, sesiones revocables server-side, TOTP con anti-replay, WebAuthn/passkeys, roles administrados desde BD, cabeceras CSP, configuración fail-closed.
- Frontend SSR mobile-first rediseñado (47 plantillas, design system propio) y PWA con service worker que no cachea datos financieros.
- El sistema Rust está **desplegado y responde en producción** (`https://vps30781.cubepath.net`, verificado externamente: 200 en `/login`, versión 0.3.3).

## Estado real

| Indicador | Resultado |
|---|---|
| Cumplimiento estricto del plan (secciones VERIFIED / aplicables) | **8 / 33 ≈ 24 %** |
| Progreso ponderado (VERIFIED=1, PARTIAL=0,5) | **≈ 58 %** |
| Paridad de la superficie operativa principal | Alta, con brechas concretas |
| Integridad financiera | **NO demostrada** |
| Seguridad: vulnerabilidades altas/críticas abiertas | **0** |
| Cobertura | **95,92 % líneas / 95,86 % funciones / 0 % ramas** (objetivo 100 %) |
| Dictamen de migración | **PARTIALLY_COMPLETED** |
| Dictamen de producción | **NO-GO** en el commit auditado; **CONDITIONAL GO** tras las correcciones (ver 13) |

## Por qué NO-GO

1. **FIN-01 (P0):** un abono imputado a mora se registra pero **no reduce el saldo**. El motor descarta `monto_interes_mora` al construir la entrada de pago, de modo que el cliente paga la mora y la sigue debiendo (riesgo de doble cobro). Verificado sobre una copia aislada de la base real: el checksum de cartera es idéntico con y sin el abono.
2. **RB-01 (P1):** el rollback a Python no preserva el significado de los datos nuevos escritos solo por Rust (mora pagada/condonada, claves de idempotencia, passkeys, notificaciones). Python arranca y opera sobre la BD migrada, pero no interpreta correctamente esos datos; no hay RPO/RTO definidos.
3. **OFF-01 (P1):** la cola offline puede descartar una operación financiera sin confirmación si la sesión expiró, se cerró o está bloqueada.
4. Quedan requisitos originales sin cumplir: cobertura del 100 %, gate obligatorio de cobertura, E2E/visuales/accesibilidad automatizados, fuzz, mutation testing, gate de `rust-anything` (hoy sale 1), validación en dispositivos físicos y lector de pantalla, y documentación consistente.

## Lo que Rust aporta realmente

Precisión decimal exacta, idempotencia de pagos, sesiones revocables, autorización de administrador real, configuración fail-closed, migraciones versionadas con checksum, backups compatibles verificados, tipado que elimina clases de errores y un motor de saldos medido **entre 5 y 7 veces más rápido** que Python según la ejecución (misma máquina, mismo resultado numérico). El rendimiento HTTP medido es de ~0,8–1,6 ms de mediana.

## Qué debe hacer el propietario

Ver `11-CLOSURE-ROADMAP.md` y la sección de decisiones humanas: política de mora (acreditación, condonación, refinanciamiento), umbrales de riesgo, estrategia de rollback, cobertura aceptable y validación en dispositivo real. **La primera tarea es corregir FIN-01.**
