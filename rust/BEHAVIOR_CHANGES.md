# BEHAVIOR CHANGES — Diferencias intencionales entre Python y Rust

> Cada entrada indica comportamiento original, comportamiento nuevo, motivo,
> impacto en usuarios/datos y evidencia.
> Estados: `IMPLEMENTED` · `VERIFIED` · `HUMAN_REVIEW_REQUIRED`.

## Preservados deliberadamente (compatibilidad)

| ID | Comportamiento | Evidencia | Estado |
|----|----------------|-----------|--------|
| COMPAT-01 | Frecuencias `semanal`/`diario` usan 30 días en los cálculos (el original solo define mensual=30 y quincenal=15). | `financial.py:45-50`; `Frequency::period_days` con prueba | HUMAN_REVIEW_REQUIRED (BUG-04: decidir días reales) |
| COMPAT-02 | Redondeo `ROUND_HALF_UP` (mitad fuera de cero) a centavos en dinero. | 1.100 casos dorados | VERIFIED |
| COMPAT-03 | El excedente de un abono se registra como interés extra, no como capital. | `preview_allocates_interest_then_capital_then_extra` | VERIFIED |
| COMPAT-04 | La tasa de interés se almacena como fracción mensual (0.03 = 3 %). | BD histórica + formularios `/100` | VERIFIED |

## Corregidos (bugs del original)

| ID | Original | Nuevo | Motivo | Impacto | Estado |
|----|----------|-------|--------|---------|--------|
| FIX-16 | Un abono imputado a mora se guardaba pero no reducía el saldo (doble cobro). | La mora pagada se acredita como parte del mismo interés. | FIN-01 (auditoría de cierre) | El saldo baja por el importe abonado; el total coincide con Python. | VERIFIED |
| FIX-17 | La condonación de mora se guardaba en una columna que Python no conoce. | Solo se condona el interés completo (corriente + mora) en la columna de interés corriente; no hay condonación separada de mora. | Decisión FIN-02 | La condonación es representable en ambos runtimes. | VERIFIED |
| FIX-18 | Al consolidar/refinanciar con intereses, la mora no se capitalizaba (se condonaba de facto). | El préstamo nuevo incluye capital + interés completo, como Python. | Decisión FIN-03 | El principal nuevo coincide con el original. | VERIFIED |
| FIX-19 | Contraseña mínima de 8 y sin límite de 72 bytes (truncamiento de bcrypt). | Mínimo 12 caracteres y máximo 72 bytes, con mensaje explícito. | SEC-06 | Contraseñas nuevas más fuertes; los logins existentes no cambian. | VERIFIED |
| FIX-01 | Sin autorización real en `/admin` (todo usuario era admin). | Verificación de sesión y, en Rust, operaciones administrativas con rol explícito (pendiente de rol en BD). | SEC-04 | Ninguno para el usuario legítimo | IN_PROGRESS |
| FIX-02 | Sesiones sin expiración absoluta ni revocación. | Sesiones server-side con expiración idle + absoluta, revocación en logout/cambio de factor. | SEC-09 | Sesiones más cortas por defecto (12 h o 30 días con «recordarme»). | VERIFIED |
| FIX-03 | IP de rate limit tomada de cabeceras falsificables. | Se usa la IP de la conexión (`ConnectInfo`). | SEC-06 | Requiere proxy de confianza bien configurado en despliegue. | VERIFIED |
| FIX-04 | Anti-replay TOTP no aplicado en login; ventana ±2. | Ventana ±1 y actualización atómica de `totp_last_used_at` en login y setup. | SEC-10 | Un código no se puede reutilizar. | VERIFIED |
| FIX-05 | 2FA ausente no bloqueaba la app con `REQUIRE_2FA`. | El login no crea sesión si el usuario tiene 2FA (exige verificarlo) y, con `REQUIRE_2FA`, la navegación redirige al enrolamiento hasta activarlo. | SEC-11 | Mayor fricción de acceso. | VERIFIED |
| FIX-06 | Códigos de respaldo de 32 bits. | 50 bits (base32 de 10 caracteres). | SEC-25 | Códigos más largos. | VERIFIED |
| FIX-07 | Secretos TOTP cifrados con clave directa de SECRET_KEY, fallback a texto plano. | Formato `v2:` con HKDF-SHA256 y sal por registro; nunca se guarda en claro; se descifran los formatos heredados. | SEC-07 | Ninguno: compatibilidad de lectura. | VERIFIED |
| FIX-08 | Path traversal en backups. | Nombres validados (`basename` + sufijo `.db.enc`). | SEC-05 | Ninguno. | VERIFIED |
| FIX-09 | Restauración de backup sin verificación por defecto. | Verificación de integridad obligatoria y restauración atómica con respaldo previo y limpieza de WAL/SHM. | SEC-20 | Ninguno. | VERIFIED |
| FIX-10 | Abonos duplicables por doble envío. | Clave de idempotencia transaccional en el registro de abonos. | Integridad financiera | Ninguno. | VERIFIED |
| FIX-11 | `top_clientes` sumaba reestructuraciones y condonaciones. | Solo abonos reales. | S6 | Métricas más exactas. | VERIFIED |
| FIX-12 | `cartera_mora` mezclaba deuda vencida con saldo total. | Las alertas usan saldo pendiente real y próximo vencimiento. | S8, S9, S10 | Cifras de alertas distintas (correctas). | VERIFIED |
| FIX-13 | Proyección de reinversión con 30 días por mes. | Avance por mes calendario. | S11 | Etiquetas de mes correctas. | VERIFIED |
| FIX-14 | Doble conteo de mora en el factor de rentabilidad del scoring. | Mora contada una vez. | B6 | Puntajes pueden variar. | VERIFIED |
| FIX-15 | `actualizar_puntaje` devolvía True aunque fallara la escritura. | Devuelve el resultado real. | B5 | Ninguno. | VERIFIED |

## Cambios de arquitectura (sin impacto funcional esperado)

| ID | Cambio | Motivo |
|----|--------|--------|
| ARCH-10 | Monolito modular en 6 crates frente a la app Flask única. | ADR-001 |
| ARCH-11 | Dinero exacto (`rust_decimal`) en vez de float/Decimal mezclados. | ADR-002 |
| ARCH-12 | Plantillas embebidas en el binario (MiniJinja). | Despliegue reproducible |
| ARCH-13 | Configuración fail-closed (sin SECRET_KEY no arranca; producción exige cookies Secure salvo decisión explícita). | SEC-01, SEC-08 |
| ARCH-14 | Frontend SSR con CSS propio basado en tokens y sin dependencias CDN. | ADR-008, UI-18 |
| ARCH-15 | **Mora clasificada dentro del interés** (no es un cargo extra): es la parte del interés ya devengado que corresponde a los días posteriores al primer vencimiento impago, a la tasa del préstamo y sin capitalizar; se imputa primero en los abonos y se condona aparte. El saldo total coincide con Python. | Decisión de negocio (BLOCKERS): evita interés sobre interés. |

| ARCH-16 | **Sincronización offline habilitada** (`/offline/sync/loan`, `/offline/sync/payment`): el original respondía 410. Idempotente por `offline_id` del cliente o clave derivada del contenido; las escrituras validan saldo y estado como online. | Decisión del usuario (mejor que el original) |

### Detalle de la mora (ARCH-15)

- Es una **clasificación** del interés: `mora = interés devengado a la fecha −
  interés devengado al primer vencimiento impago`. El total pendiente
  (capital + interés) es idéntico al de Python, que cobra esos días dentro del
  mismo interés sin etiquetarlos.
- No hay anatocismo: nunca se cobra interés sobre interés ni se suma dos veces
  el tramo de atraso.
- Los campos son disjuntos: interés corriente + mora = interés total; la mora
  nunca supera el interés realmente pendiente.
- Un abono se imputa en orden **mora → interés → capital → excedente**, y la
  mora pagada se acredita como interés (antes se perdía, FIN-01).
- Se muestra en el detalle del préstamo, la previsualización del abono y los PDF.
- Solo se condona el interés completo (corriente + mora), no la mora por
  separado (FIN-02): queda en la columna que Python también entiende.
- En consolidación/refinanciamiento la mora se capitaliza con el interés, igual
  que Python (FIN-03).
- Verificación diferencial: los checksums de cartera de Python y Rust
  coinciden (136 préstamos, 25.613.152,18 al 2026-12-11).

## Pendientes de decisión humana

- BUG-04: **decidido** (días reales 7/1).
- Umbrales de categoría de riesgo del cliente (el original usa 4 niveles con
  cortes 750/650/500; el modelo de puntaje de préstamos usa 650/450).
- Política de mora: **decidida e implementada** (ARCH-15 + FIN-01/02/03, ver
  `rust/audit/closure/14-FIX-LOG.md`).
