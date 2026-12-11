# BUG REGISTER — Inventario de bugs y deuda técnica

> Estados: `OPEN` · `IN_PROGRESS` · `FIXED` · `VERIFIED` · `WONTFIX (justificado)`
> · `HUMAN_REVIEW_REQUIRED`. Cada entrada indica evidencia, impacto y decisión.
> Los IDs son estables: `SEC-*` (seguridad, ver SECURITY_AUDIT.md), `BUG-*`
> (funcionales), `ARCH-*` (arquitectura/deuda técnica).

## Seguridad (detalle completo en SECURITY_AUDIT.md)

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| SEC-01 | CRITICAL | SECRET_KEY hardcodeada + fallback a development | OPEN |
| SEC-02 | HIGH | Debugger Werkzeug expuesto | OPEN |
| SEC-03 | HIGH | Admin por defecto `admin/55118189` | OPEN |
| SEC-04 | HIGH | `/admin` sin rol admin | OPEN |
| SEC-05 | HIGH | Path traversal en backups | OPEN |
| SEC-06 | HIGH | Rate limit eludible por cabeceras IP | OPEN |
| SEC-07 | HIGH | Cifrado TOTP débil + fallbacks | OPEN |
| SEC-08 | MEDIUM | Cookies sin Secure / sin HTTPS forzado | OPEN |
| SEC-09 | MEDIUM | Sesiones sin expiración absoluta/revocación | OPEN |
| SEC-10 | MEDIUM | Anti-replay TOTP no aplicado en login | OPEN |
| SEC-11 | MEDIUM | `REQUIRE_2FA` no bloquea sin 2FA | OPEN |
| SEC-12 | MEDIUM | Enumeración de usuarios | OPEN |
| SEC-13 | MEDIUM | GET login con efectos secundarios | OPEN |
| SEC-14 | MEDIUM | 2FA sin rate limit ni re-auth | OPEN |
| SEC-15 | MEDIUM | XSS almacenado en active_sessions | OPEN |
| SEC-16 | MEDIUM | CSP permisiva / header obsoleto | OPEN |
| SEC-17 | MEDIUM | Permisos de archivos sensibles | OPEN |
| SEC-18 | MEDIUM | Claves junto al dato / sales fijas | OPEN |
| SEC-19 | MEDIUM | Política de contraseñas débil | OPEN |
| SEC-20 | MEDIUM | Restauración de backup sin verificación | OPEN |
| SEC-21 | MEDIUM | Fuga de detalles de excepción | OPEN |
| SEC-22 | MEDIUM | `/initial-setup` sin rate limit | OPEN |
| SEC-23 | MEDIUM | Auditoría manipulable | OPEN |
| SEC-24 | LOW | Logout por GET | OPEN |
| SEC-25 | LOW | Backup codes 32 bits | OPEN |
| SEC-26 | LOW | Validador con checks muertos | OPEN |
| SEC-27 | LOW | API CSRF-exempt deshabilitada | OPEN |
| SEC-28 | LOW | Deficiencias de logs | OPEN |
| SEC-29 | LOW | Monitor no bloquea | OPEN |
| SEC-30 | LOW | Compresión + CSRF (BREACH) | OPEN |

## Funcionales

| ID | Sev | Título | Evidencia | Estado |
|----|-----|--------|-----------|--------|
| BUG-01 | HIGH | `/admin/usuarios` renderiza `admin/usuarios.html` inexistente | inventario de rutas / `admin.py` | OPEN |
| BUG-02 | MEDIUM | `/buscar` renderiza `dashboard/buscar.html` inexistente | inventario de rutas / `dashboard.py` | OPEN |
| BUG-03 | MEDIUM | `/flujo_caja/api/datos` y `/api/objetivo` sin `login_required` | inventario de rutas / `cashflow.py` | OPEN |
| BUG-04 | MEDIUM | `Frequency::period_days` mapea semanal/diario a 30 días | `financial.py:45-50` | FIXED (decisión: días reales 7/1; la UI solo ofrece mensual/quincenal) |
| BUG-05 | LOW | Inconsistencia de tasa: entidad exige fracción [0,1], validador acepta porcentaje [0,100] | `entities.py:126`, `validators.py:163` | OPEN |
| BUG-06 | LOW | CSS `editar.css`, `setup_security.css`, `recovery_keys.css` no enlazados | inventario frontend | OPEN |
| BUG-07 | LOW | Doble validación redundante `monto <= 0` en `previsualizar_abono` | `financial.py:1010-1012` | OPEN |

## Frontend / UI (detalle en DESIGN_AUDIT.md y ACCESSIBILITY.md)

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| UI-01 | CRITICAL | Contraste insuficiente en botones/badges de estado | OPEN |
| UI-02 | CRITICAL | Indicador de foco casi invisible + `outline:none` global | OPEN |
| UI-03 | CRITICAL | Menú móvil cerrado enfocable sin trap ni retorno de foco | OPEN |
| UI-04 | CRITICAL | Errores de formulario no anunciados; OTP sin nombre accesible | OPEN |
| UI-05 | HIGH | Tablas no responsive (min-width 780–1200px) | OPEN |
| UI-06 | HIGH | Implementación desktop-first pese a documentarse mobile-first | OPEN |
| UI-07 | HIGH | `env(safe-area-inset-*)` inerte sin `viewport-fit=cover` | OPEN |
| UI-08 | HIGH | Modales sin semántica ni gestión de foco | OPEN |
| UI-09 | HIGH | Sin skip link y con cuatro navegaciones | OPEN |
| UI-10 | HIGH | Doble `h1` y jerarquía de encabezados rota | OPEN |
| UI-11 | HIGH | Página no scrolleable si falla JS (`html.loading`) | OPEN |
| UI-12 | HIGH | `prefers-reduced-motion` anulado en scroll suave inline | OPEN |
| UI-13 | HIGH | Datos financieros offline en claro y sin caducidad (IndexedDB) | OPEN |
| UI-14 | MEDIUM | Deriva y duplicación CSS (1.452 `!important`, paletas por página) | OPEN |
| UI-15 | MEDIUM | Orden de cascada distinto dev/prod | OPEN |
| UI-16 | MEDIUM | Bundles obsoletos/no reproducibles | OPEN |
| UI-17 | MEDIUM | JS muerto, API fantasma y doble carga de scripts | OPEN |
| UI-18 | MEDIUM | Peso y cadena de suministro de terceros (GSAP sin SRI, fuentes) | OPEN |
| UI-19 | LOW | Metadatos PWA inconsistentes (theme_color, orientation) | OPEN |
| UI-20 | LOW | Tokens z-index inexistentes, strings en inglés, claves de tema divergentes | OPEN |

## Revisión independiente del código Rust (2026-12-08)

Hallazgos del subagente @review sobre el workspace. Estados: FIXED (corregido
con prueba), PARTIAL (mitigado, queda parte), OPEN (pendiente).

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| REV-C1 | CRITICAL | La tasa se cuantizaba a centavos al persistir (`Money`) | FIXED (`decimal_to_real` + regresión 0.025/0.004/0.0125) |
| REV-H1 | HIGH | Reiniciar 2FA activo sin re-autenticación | FIXED (409 si ya está activo) |
| REV-H2 | HIGH | Deshacer consolidación/refinanciamiento con abonos del nuevo | FIXED (bloqueado + pruebas) |
| REV-H3 | HIGH | Transacciones DEFERRED donde se documentaba IMMEDIATE; saldos fuera de la transacción | FIXED (`set_transaction_behavior(Immediate)` + cálculo dentro + prueba de concurrencia) |
| REV-H4 | HIGH | Sin auditoría de autenticación ni administración | FIXED (`security_logs` + prueba de eventos) |
| REV-H5 | HIGH | Clave de idempotencia global y sin vínculo a la operación | FIXED (ligada a préstamo/monto, 409 en reutilización, liberada al revertir, migración 0006) |
| REV-M1 | MEDIUM | Ahorro estimado siempre 0 en consolidaciones | FIXED |
| REV-M2 | MEDIUM | Error interno de BD mostrado al usuario | FIXED (`user_message`) |
| REV-M3 | MEDIUM | `APP_ENV` ausente caía a Development | FIXED (por defecto producción) |
| REV-M4 | MEDIUM | Clientes con préstamos no aparecían | FIXED (cliente creado al alta) |
| REV-M5 | MEDIUM | Mutex envenenado tira el servicio; cortes UTF-8 | FIXED (mutex recuperado, cortes por caracteres; fechas: ISO/datetime/zona aceptadas y basura = error explícito, verificado con pruebas) |
| REV-M6 | MEDIUM | `Money`/`Rate` desde `f64` tragan valores no finitos | FIXED (`from_f64_repr` → `Option`; BD corrupta = error de datos) |
| REV-M7 | MEDIUM | Estado de préstamo desconocido tratado como activo | FIXED (`LoanStatus::Unknown`, cerrado) |
| REV-M8 | MEDIUM | Doble conteo de interés en ganancias detalladas | FIXED |
| REV-M9 | MEDIUM | Backup temporal en claro; metadatos 0644; restauración sobre BD viva | PARTIAL (temporales y metadatos 0600; restaurar exige servicio detenido, documentado) |
| REV-M10 | MEDIUM | Sin cambio de contraseña ni reset de 2FA | FIXED (web `/cuenta/password` con revocación + CLI `reset-password`/`reset-2fa`) |
| REV-M11 | MEDIUM | Cobertura diferencial incompleta (`pending_balance`, `preview_payment`) | FIXED (`golden_balances.rs` contra el motor Python) |
| REV-M12 | MEDIUM | Ventana TOTP futura puede rechazar código legítimo; comentario inexacto | FIXED (ventana asimétrica 1/2 + comentarios exactos) |
| REV-M13 | MEDIUM | JSON autenticado sin `no-store` | FIXED (`private, no-store` en HTML y JSON) |
| REV-M14 | MEDIUM | bcrypt dentro del lock global de BD | FIXED (login y 2FA en dos fases: bcrypt entre ambas; alta de usuario, cambio de contraseña y desactivación de 2FA también fuera del lock) |
| REV-M15 | MEDIUM | Consolidación con `include_interest=false`: el préstamo nuevo recibía capital+interés mientras la simulación y el asiento contaban solo capital | FIXED (el capital consolidado respeta `include_interest`; prueba `consolidation_without_interest_executes`) |
| REV-M16 | MEDIUM | `/admin/auditoria?accion=…` devolvía 500: la plantilla usaba un filtro `urlencode` no registrado | FIXED (se usa el filtro `urlpath` existente; la prueba `audit_export_is_csv_and_escaped` verifica la página filtrada) |

Hallazgos LOW del informe:

| ID | Título | Estado |
|----|--------|--------|
| REV-L1 | El rate limit contaba también los logins correctos | FIXED (se limpia el cupo al autenticar; prueba) |
| REV-L2 | El mensaje de cuenta bloqueada revelaba la cuenta | FIXED (solo se anuncia con credenciales correctas; prueba) |
| REV-L3 | `ALTER TABLE` no idempotente en BD históricas | FIXED (sentencias por separado, columna existente tolerada; prueba) |
| REV-L4 | `synchronous=NORMAL` con WAL | ACEPTADO (recomendado con WAL: sin corrupción, solo se pierden las últimas transacciones ante corte de energía; comentado en `db.rs`) |
| REV-L5 | Dependencias sin usar | FIXED (`unicode-normalization` en app, `tempfile` en web, `serde` en storage; `proptest` se retiró entonces y se reincorporó con pruebas de propiedades en 2026-12-11) |
| REV-L6 | Fuentes/estáticos sin usar | REVISADO: no hay fuentes locales; los dos iconos PWA están referenciados |
| REV-L7 | Documentación desactualizada (`FINAL_REPORT.md`) | FIXED (actualizado con el estado y las cifras actuales) |

## Auditoría externa de migración (2026-12-09)

Hallazgos de `AUDITORIA_MIGRACION_PYTHON_RUST.md` (raíz del repo) y su estado.

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| CR-01 | CRITICAL | `password_hash` BLOB ilegible → login 500 con la BD real | FIXED (`text_from_value` en repositorio y web; `user reset2fa` verificado sobre la copia real; pruebas con hash BLOB) |
| AL-01 | HIGH | `nuevas_cuotas` TEXT vacío rompía historial/detalle | FIXED (`int_from_value`; pruebas con consolidación y refinanciamiento reales) |
| AL-02 | HIGH | Cobertura funcional incompleta (49 % de rutas) | FIXED en lo funcional (rutas principales de operación, consulta, administración y cuenta equivalentes; el rediseño difiere a propósito: BA-02). Restaurar backup sigue en el CLI con el servicio detenido por seguridad, y la recuperación de contraseña se sustituyó por el alta segura del CLI (decisión de diseño)) |
| AL-03 | HIGH | `db check` fallaba por 3 FK preexistentes | FIXED (`db check` avisa y sale 0; `--strict` exige cero; `DEPLOYMENT.md` actualizado) |
| AL-04 | HIGH (Python) | `/buscar`, `/panel_riesgo`, `/admin/usuarios` rotos en Python | N/A en Rust (funcionan); no es regresión |
| ME-01 | MEDIUM | Perfil de cliente 404 si falta la fila | FIXED (se crea al navegar como el original; prueba) |
| ME-02 | MEDIUM | POST sin `Origin` aceptado | FIXED (se exige `Origin` o `Referer` del propio host; prueba) |
| ME-03 | MEDIUM | Nombre de cliente con dígitos aceptado | FIXED (regla del original: letras, espacio, `.`, `,`, `-`; máx. 100; prueba) |
| ME-04 | MEDIUM | Convención NULL/0 en abonos | ACEPTADO (ambos lectores tratan NULL como 0; Rust escribe 0.0 de forma consistente; documentado) |
| ME-05 | MEDIUM | Errores de abono como "error interno" | FIXED (mensajes de dominio visibles; prueba) |
| ME-06 | MEDIUM | Agregados de cliente desactualizados | FIXED (se refrescan al registrar y revertir abonos; prueba) |
| ME-07 | MEDIUM | Sesiones/rate limit históricos sin limpieza | FIXED (mantenimiento borra sesiones sin expiración y desafíos 2FA caducados) |

## Re-auditoría de la migración (2026-12-11)

Hallazgos de la re-auditoría del workspace (gates, BD real y documentación).

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| AUD-01 | LOW | `loan-cli db check` sobre una ruta inexistente crea una BD vacía y sale 0 (`Integridad: ok`, 0 tablas): una errata de ruta pasaría el gate de despliegue | FIXED (error si el archivo no existe; prueba) |

## Auditoría funcional Python ↔ Rust (2026-12-11)

Ejecutada sobre copias aisladas de la BD de producción adjunta por el usuario
(136 préstamos, 321 abonos), con ambos servidores en marcha y el mismo usuario
de pruebas; se compararon las filas resultantes de cada operación.

Verificados equivalentes (mismas filas de negocio): alta y edición de préstamo,
abono y reversión, condonación de interés/capital y restauración, anulación y
eliminación, consolidación (simulación, ejecución y deshacer), refinanciamiento
(simulación, ejecución y deshacer), marcado de alertas, alta/baja de movimiento
de flujo de caja y simulador de préstamos (mismo total; el cronograma está
cubierto por los casos dorados). Páginas comunes: 55 comprobadas, con
`/buscar`, `/panel_riesgo` y `/admin/usuarios` en 500 solo en Python (AL-04).

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| FUN-01 | MEDIUM | `/clientes/<nombre>/detalle` (dashboard de análisis crediticio) y `/clientes/<nombre>/estado_cuenta` sin equivalente completo en Rust (perfil y PDF cubren parte) | FIXED (`/clientes/{name}/detalle` y `/estado_cuenta` con estadísticas, distribución, recomendaciones, consolidaciones y abonos; pruebas HTTP) |
| FUN-02 | MEDIUM | Recálculo automático de puntaje sin ruta en Rust (el servicio existía) | FIXED (`POST /clientes/{name}/recalcular` + botón en el perfil; prueba HTTP) |
| FUN-03 | LOW | `/prestamos/simulador/exportar-pdf` sin equivalente en Rust (el simulador HTML sí está) | FIXED (`POST /prestamos/simulador/exportar-pdf` con `genpdf`; prueba HTTP) |
| FUN-04 | LOW | `/api/lazy/<tipo>` sin equivalente directo; Rust pagina en el servidor | ACEPTADO (rediseño) |
| FUN-05 | LOW | `/admin/security/audit/cleanup` sin equivalente en Rust | FIXED (`POST /admin/auditoria/limpiar`, retención de 90 días; prueba HTTP) |
| DAT-01 | LOW | `fecha_vencimiento` vacía: Python guarda `''`, Rust `NULL` | ACEPTADO (NULL es correcto; ambos lectores lo toleran) |
| DAT-02 | LOW | `tipo_movimiento`: Python guarda lo recibido, Rust normaliza a mayúsculas | ACEPTADO (la UI original ya envía mayúsculas) |
| DAT-03 | INFO | `refinanciamientos.diferencia_tasa`: Python `-0.010000000000000002` (float), Rust `-0.01` exacto | INFORMATIVO (Rust exacto) |
| PYB-01 | LOW | Python devuelve 500 si `usuarios.password_hash` es TEXT (solo tolera BLOB) | PREEXISTENTE (Rust tolera ambos) |
| PYB-02 | LOW | Python registra `puntaje_anterior` inconsistente en el historial (731→748 con fila previa 748) | PREEXISTENTE |
| PYB-03 | INFO | Endpoints offline de Python deshabilitados (410); Rust los implementa con idempotencia | PREEXISTENTE / Rust mejora |

## Arquitectura / deuda técnica

| ID | Sev | Título | Estado |
|----|-----|--------|--------|
| ARCH-01 | MEDIUM | Singleton global y estado de módulo (`_financial_service_instance`, `_CUSTOM_DB_PATH`) dificultan tests y concurrencia | OPEN |
| ARCH-02 | MEDIUM | `database.sqlite` con datos reales en el checkout; usar copia sintética para pruebas | OPEN |
| ARCH-03 | LOW | Rutas HTML y JSON mezcladas en los mismos blueprints | OPEN |
| ARCH-04 | LOW | `app/utils/safe_math.py` es un stub con cálculos en float no usados por el motor real | OPEN |
