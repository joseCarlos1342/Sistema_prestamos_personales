# AUDITORÍA DE MIGRACIÓN PYTHON → RUST

**Sistema de Gestión de Préstamos Personales**
Fecha: 2026-12-09 · Auditoría sobre copia aislada de la base de datos de producción (SQLite, 651.264 bytes) · Entorno: Linux, Python 3.14.10, Rust 1.100.1, SQLite 3.54.1.

> **Documento histórico (2026-12-09).** Varios hallazgos P0/P1 de esta auditoría
> se han corregido después (CR-01, AL-01, AL-03, ME-02, paridad funcional) y el
> dictamen "NO APTO" no describe el estado actual. El estado vigente y
> verificado está en `rust/audit/closure/` (2026-12-11) y en
> `rust/BUG_REGISTER.md`.
>
> **DICTAMEN original: NO APTO para sustituir el sistema Python en producción.**
> El motor financiero es equivalente (evidencia diferencial sobre datos reales), pero
> existe un bloqueo crítico de autenticación con la BD real, errores 500 alimentados
> por datos reales y aproximadamente la mitad de la funcionalidad del sistema Python
> no está implementada en Rust.

---

## 1. Resumen ejecutivo

Se restauró una copia aislada de la BD de producción y se levantaron simultáneamente el
sistema Python (puerto 5001) y el sistema Rust (puerto 18080), cada uno sobre su propia
copia. No se tocó la BD real ni el entorno de producción.

**Lo que está bien (verificado, no declarado):**

- La migración de esquema en Rust es **aditiva y sin pérdida**: 6 migraciones aplicadas,
  0 diferencias de contenido en las 24 tablas históricas (1.749 registros), integridad
  `ok`, 3 tablas nuevas y 2 columnas nuevas.
- El **motor financiero es equivalente** sobre la cartera real de 136 préstamos: el
  checksum de saldos coincide exactamente entre Python y Rust
  (**25.509.738,24**), y tras registrar abonos en ambos sistemas vuelve a coincidir
  (**25.329.738,24**).
- **16/16 previsualizaciones de abono** idénticas, **5/5 abonos registrados** con el
  mismo reparto capital/interés, **1/1 simulación de consolidación** idéntica y
  **2/2 flujos E2E** (alta de préstamo + abono por navegador) con filas resultantes
  equivalentes.
- **Backup cifrado compatible**: crear → verificar → restaurar produce una BD con 0
  diferencias de contenido.
- Rendimiento medible superior en Rust: cálculo de saldos de toda la cartera
  **0,415 ms vs 2,655 ms** (Rust release vs Python, mismo checksum) ≈ **6,4×**.
- Suites automatizadas: **89 tests Python** y **210 tests Rust**, todos en verde.

**Lo que bloquea la sustitución:**

1. **CR-01 (crítico):** con la BD real, el login en Rust devuelve **HTTP 500**. La columna
   `usuarios.password_hash` está almacenada como BLOB en producción y Rust la lee como
   `String`. `loan-cli user reset2fa` falla por la misma causa. El sistema Rust **no puede
   autenticar al usuario real**.
2. **AL-01 (alto):** `/consolidacion/historial`, `/consolidacion/detalle/{id}` y
   `/refinanciamiento/historial` devuelven **500** con registros reales que tienen
   `nuevas_cuotas` almacenado como texto vacío (`''`).
3. **AL-02 (alto):** cobertura funcional incompleta: de **98 rutas HTTP** del sistema
   Python, **48 son equivalentes (49 %)**, 5 parciales y **45 faltan**, incluidas
   operaciones financieras esenciales (editar, anular y eliminar préstamos; eliminar
   abonos; condonaciones; simulador; sincronización offline; UI de backups).
4. **AL-03 (alto):** `loan-cli db check` **falla** sobre la BD real por 3 violaciones de
   clave foránea históricas, y `DEPLOYMENT.md` lo exige como paso previo al despliegue.
5. **AL-04 (alto, preexistente en Python):** `/buscar`, `/panel_riesgo` y
   `/admin/usuarios` devuelven 500 en el sistema Python por plantillas ausentes y errores
   de tipos. No son regresiones de la migración, pero afectan la línea base.

## 2. Metodología

1. Lectura de `AGENTS.MD`, `plan.md`, `rust/MAP.md`, `rust/HANDOFF.md`,
   `rust/COMPATIBILITY.md` y documentación de ambos sistemas.
2. Inventario de rutas de ambos sistemas por análisis estático
   (`app/blueprints/*.py` → 103 decoradores de ruta; `rust/crates/web/src/routes/mod.rs`
   → 55 rutas).
3. Copia de la BD de producción a `/tmp/opencode/auditoria/{python,rust}` con
   `sha256` verificado; migración de la copia Rust con `loan-cli db migrate`.
4. Comparación de esquema y contenido tabla a tabla entre original y migrada
   (`compare_db.py`), y escaneo de clases de almacenamiento por columna (`type_scan.py`).
5. Arranque simultáneo de ambos sistemas con BD y directorios de runtime aislados:
   Python `FLASK_ENV=performance` (2FA desactivado **solo en la instancia aislada**),
   Rust `APP_ENV=development REQUIRE_2FA=false`.
6. Recorrido autenticado de páginas comunes y de **todas** las entidades reales
   (136 préstamos, 33 clientes, 3 consolidaciones, 21 refinanciamientos) en ambos
   sistemas (`crawl_pages.py`, `sweep_entities.py`).
7. Pruebas diferenciales de cálculo y escritura: checksum de cartera, previsualización
   de abonos, registro real de abonos, simulación de consolidación y flujos E2E con
   Playwright/Chromium (`full_flow.js`).
8. Pruebas de seguridad (acceso sin sesión, CSRF, validación de `Origin`),
   idempotencia, backup/restore y rendimiento.
9. Clasificación de hallazgos y redacción de este informe. Todos los scripts y capturas
   se conservan en `audit_data/migration_audit/`.

## 3. Configuración de los entornos

| Aspecto | Python (referencia) | Rust (migrado) |
|---|---|---|
| Runtime | Python 3.14.10 (`.venv`) | rustc 1.100.1 / cargo 1.100.1 |
| Framework | Flask (application factory, 11 blueprints) | axum + Tokio + MiniJinja |
| Puerto | 127.0.0.1:5001 | 127.0.0.1:18080 |
| BD | copia aislada de producción | copia aislada de producción |
| Config | `FLASK_ENV=performance` (2FA off, sin debug) | `APP_ENV=development`, `REQUIRE_2FA=false` |
| Runtime dirs | `/tmp/opencode/auditoria/python/{backups,audit}` | `/tmp/opencode/auditoria/rust` |
| Autenticación | sesión Flask (cookie firmada) | sesión server-side revocable (`active_sessions`) |
| BD de producción | **no modificada** | **no modificada** |

Ajustes técnicos de laboratorio (no alteran la lógica auditada):

- En la copia Rust se convirtió `usuarios.password_hash` de BLOB a TEXT
  (`CAST(... AS TEXT)`, mismos bytes) **después** de documentar CR-01, para poder
  continuar probando el resto del sistema.
- En la copia Rust se desactivó el 2FA del usuario de pruebas con
  `loan-cli user reset2fa` (instancia aislada).
- La copia Python creó automáticamente 2 clientes al navegar (comportamiento propio del
  sistema); en la copia Rust se ejecutó `loan-cli client sync` para igualar el estado
  antes de las comparaciones de clientes.
- Las credenciales se gestionaron exclusivamente mediante un archivo de entorno con
  permisos `0600` fuera del repositorio, eliminado al terminar; no aparecen en este
  documento, en scripts ni en capturas.

## 4. Resultado de la migración de datos

BD de producción: 24 tablas, **1.749 registros**. Tras `loan-cli db migrate`
(6 migraciones):

| Comprobación | Resultado |
|---|---|
| `PRAGMA integrity_check` | `ok` |
| Diferencias de contenido en tablas/columnas comunes | **0** |
| Tablas nuevas | `_rust_migrations`, `idempotency_keys`, `pending_2fa` |
| Columnas nuevas | `active_sessions.expires_at`, `usuarios.is_admin` |
| Identificadores y relaciones | preservados (no hay copia de datos: se migra in situ) |
| `usuarios.is_admin` | backfill a 1 (conserva la capacidad previa) |
| `PRAGMA foreign_key_check` | **3 violaciones preexistentes** (`prestamos_riesgo` 13/19/26 → préstamos inexistentes) |
| Contenido en tablas históricas | 0 filas perdidas, duplicadas o huérfanas nuevas |

Anomalías de tipo detectadas en la BD real (`type_scan.py`):

- `usuarios.password_hash`: **BLOB** (60 bytes) → causa CR-01.
- `consolidaciones.nuevas_cuotas`: 1 fila TEXT (`''`) de 3.
- `refinanciamientos.nuevas_cuotas`: 3 filas TEXT (`''`) de 21.
- `prestamos.cuotas`: 4 filas TEXT, 48 NULL, 84 INTEGER (Rust sí las convierte de forma tolerante).

## 5. Inventario completo de funcionalidades

Sistema Python: **11 blueprints, 98 rutas HTTP únicas** (103 decoradores con solapamientos
entre blueprints) y 26.530 líneas de código en `app/`. Sistema Rust: **55 rutas** en 15
módulos de rutas y 20.863 líneas de código Rust.

Además de rutas, el inventario incluye: motor financiero (saldos, mora, amortización
lineal/francesa, condonaciones), servicios de riesgo, estadísticas, flujo de caja,
consolidación/refinanciamiento, repositorios, backups cifrados + Dropbox, PDF,
autenticación/2FA/sesiones/permisos, tareas de mantenimiento, PWA/offline, exportaciones
e importaciones y 61 plantillas Jinja2 en Python frente a 31 en Rust.

### 5.1 Matriz de equivalencia de rutas (E = equivalente, P = parcial, F = faltante)

| Módulo | E | P | F | Rutas faltantes o parciales destacadas |
|---|---:|---:|---:|---|
| Auth (9) | 6 | 1 | 2 | `initial-setup`, `forgot_password`; `regenerate_backup_codes` (P) |
| Admin (15) | 5 | 1 | 9 | UI de backups (listar/crear/restaurar/borrar), búsqueda/exportación/limpieza de auditoría, `logout_all_sessions`, `info_sistema`; logs (P) |
| API (13) | 3 | 0 | 10 | `lazy`, `dashboard-stats`, `tendencias`, 5 endpoints offline/sync, 2 HTMX |
| Flujo de caja (10) | 5 | 0 | 5 | `detallado`, `analizar_prestamo`, página de alertas, `api/datos`, `api/objetivo` |
| Clientes (10) | 5 | 0 | 5 | `api/lista`, recomendaciones, `detalle`, actualizar todos, `api/actualizar_puntajes` |
| Consolidación (7) | 6 | 1 | 0 | filtro por cliente (P) |
| Dashboard (7) | 5 | 1 | 1 | `dashboard_unificado`; `exportar_informe` (P) |
| Préstamos (12) | 2 | 0 | 10 | simulador (+PDF), editar, eliminar, anular, eliminar abono, 4 condonaciones |
| Pagos (4) | 3 | 0 | 1 | eliminar abono |
| PWA (3) | 3 | 0 | 0 | (manifest en otra ruta) |
| Refinanciamiento (8) | 5 | 1 | 2 | detalle y exportación; filtro por cliente (P) |
| **Total (98)** | **48** | **5** | **45** | |

Cobertura: **48/98 = 49,0 %** equivalentes; **53/98 = 54,1 %** contando parciales.
Rust añade ~12 rutas que Python no tiene (lista de préstamos, PDFs de estado/comprobante/
cartera/cliente, alta y administración de usuarios, 2FA en login, `/api/search`).

## 6. Matriz de cobertura de pruebas

| Bloque | Ejecutado | Éxito | Fallo | Bloqueadas / no ejecutadas |
|---|---:|---:|---:|---|
| Suite Python (`pytest`) | 89 | 89 | 0 | — |
| Suite Rust (`cargo test --workspace`) | 210 | 210 | 0 | — |
| Páginas comunes navegadas | 33 | 27 | 6 | — |
| Entidades reales recorridas (PY) | 136+33+3+21 | 193 | 0 | — |
| Entidades reales recorridas (RS) | 136+33+3+1 | 171 | 5 | historial de refinanciamiento |
| Diferenciales financieros | 25 | 25 | 0 | — |
| Flujos E2E Playwright | 2 | 2 | 0 | — |
| Seguridad (CSRF/Origin/acceso) | 7 | 7 | 0 (2 hallazgos) | — |
| Idempotencia | 1 | 1 | 0 | — |
| Backup/verify/restore | 1 | 1 | 0 | — |
| Migración de datos | 24 tablas | 24 | 0 | — |
| Dropbox, email, TOTP real, ejecución de consolidación, PDF byte a byte, cobertura | — | — | — | 8 bloques |

Resumen: **299 tests de suite** y **433 verificaciones de auditoría** ejecutadas;
10 verificaciones fallidas (7 en Rust, 3 preexistentes en Python).

## 7. Resultados de equivalencia funcional

| Prueba | Python | Rust | Veredicto |
|---|---|---|---|
| Checksum saldo cartera (136 préstamos) | 25.509.738,24 | 25.509.738,24 | **Idéntico** |
| Checksum tras abonos | 25.329.738,24 | 25.329.738,24 | **Idéntico** |
| Previsualización de abono (8 préstamos × 2 montos) | — | — | **16/16 idénticas** |
| Abono real: reparto capital/interés (5 préstamos) | — | — | **5/5 idéntico** |
| Simulación consolidación (Danilo Moreno, 123+176) | saldo 4.181.736,92; cuota nueva 881.510,15; tasa 5 %→4 %; ahorro 0 | idénticos | **Idéntico** |
| E2E alta préstamo + abono | préstamo 181 | préstamo 182 | **Campos idénticos** |
| Estado de préstamo tras abono | activo | activo | Idéntico |
| Detalle de préstamo (136/136) | 200 | 200 | **136/136 OK** |
| Perfil de cliente (33/33) | 200 | 31 OK, 2×404 | Diferencia (ME-01) |
| Historial consolidación | 200 | **500** | **Fallo (AL-01)** |
| Detalle consolidación | 3/3 OK | 2 OK + **1×500** | **Fallo (AL-01)** |
| Historial refinanciamiento | 21/21 OK | **500** | **Fallo (AL-01)** |

Diferencias menores de formato en abonos: Python escribe `NULL` en `monto_interes_mora`,
Rust escribe `0.0` (mismo efecto contable, distinto valor almacenado).

## 8. Resultados de integridad de datos

- **Migración sin pérdida** (sección 4): 0 diferencias de contenido, identificadores y
  relaciones preservados, `integrity_check` ok.
- **Integridad referencial:** 3 violaciones preexistentes en `prestamos_riesgo`
  (ids 13, 19, 26). El sistema Python arranca y opera igualmente; `loan-cli db check`
  las trata como error fatal (exit 1) → AL-03.
- **Tipos heterogéneos históricos:** 4 préstamos con `cuotas` TEXT son soportados por
  Rust; `nuevas_cuotas` TEXT vacío **no** lo es → AL-01.
- **Hash de contraseña BLOB:** soportado por Python; no por Rust → CR-01.
- **Duplicados de clientes:** no hay duplicados exactos normalizados; sí variantes de
  grafía preexistentes (`Alcibiades Bahamon`, `Alcibiadez Bahamon`, `Alcibiadez Bahamom`)
  y clientes sin fila para préstamos existentes.
- **Agregados de clientes:** desactualizados en ambos sistemas
  (`total_abonado_historico` almacenado < suma real de abonos). Rust ofrece
  `loan-cli client sync`; Python ofrece `/clientes/actualizar_todos`.
- **Higiene operativa:** 135 sesiones activas y 52 eventos de rate limit históricos
  arrastrados en producción.

## 9. Resultados de pruebas automatizadas

- **Python:** `89 passed in 1.13s` (7 archivos de test en `tests/`).
- **Rust:** `210 passed, 0 failed` en 14 binarios de test
  (`loan-domain`, `loan-storage`, `loan-app`, `loan-web`, `loan-cli`).
- **Diferenciales propios:** scripts en `audit_data/migration_audit/` con salidas reales
  (`sweep_resultados.txt`).
- **E2E Playwright** (Chromium 1280×800, headless): login, alta de préstamo, abono
  previsualizado y confirmado en ambos sistemas; capturas en
  `audit_data/migration_audit/evidence/`. 0 errores de consola en los flujos ejecutados.
- **Idempotencia Rust:** dos confirmaciones con la misma clave → 1 solo abono creado.

## 10. Comparativa de rendimiento

Cálculo de saldos de la cartera completa (136 préstamos, mismo checksum):

| Implementación | Mediana | Nota |
|---|---:|---|
| Python (`calcular_saldo_lote`) | **2,655 ms** | 20 iteraciones |
| Rust debug (`loan-cli bench balances`) | 2,351 ms | binario debug |
| Rust release | **0,415 ms** | 50 iteraciones, ≈ 6,4× vs Python |

Latencia HTTP (mediana de 5, servidor Rust **debug** vs Flask dev):

| Página | Python | Rust | Ratio |
|---|---:|---:|---:|
| Dashboard | 16,7 ms | 4,6 ms | 3,6× |
| Detalle préstamo | 4,5 ms | 1,7 ms | 2,6× |
| Clientes | 3,3 ms | 1,8 ms | 1,8× |
| Flujo de caja | 8,1 ms | 2,1 ms | 3,9× |

Conclusión: la ventaja de Rust es real y medible, pero estas cifras no miden concurrencia
ni memoria bajo carga; no se asume superioridad por el lenguaje.

## 11. Hallazgos clasificados por gravedad

### CR-01 · Crítico · Autenticación y usuarios

- **Módulo:** Auth / usuarios · **Funcionalidad:** login y administración de 2FA.
- **Descripción:** con la BD de producción, Rust no puede leer al usuario.
- **Python:** login 302 correcto (acepta el hash BLOB).
- **Rust:** `POST /login` → **500**; `loan-cli user reset2fa` →
  `Invalid column type Blob at index: 2, name: password_hash`.
- **Esperado:** autenticación equivalente sobre datos históricos.
- **Datos de entrada:** BD de producción adjunta; usuario `gomezjose7042@gmail.com`.
- **Pasos:** copiar BD → `loan-cli db migrate` → `POST /login` con credenciales.
- **Evidencias:** `server.log`, salida CLI, `login_check.py`.
- **Impacto:** bloqueo total del sistema Rust para usuarios reales.
- **Causa raíz:** `row.get::<_, String>(2)` sobre valor BLOB.
- **Archivos:** `rust/crates/storage/src/user_repo.rs:75`,
  `rust/crates/web/src/auth.rs:429`.
- **Propuesta:** leer como `rusqlite::types::Value`/`Vec<u8>` y convertir a UTF-8;
  añadir test de regresión con hash BLOB; idem en el comando CLI.

### AL-01 · Alto · Consolidación / refinanciamiento

- **Módulo:** consolidación y refinanciamiento · **Funcionalidad:** historial y detalle.
- **Descripción:** páginas de lectura devuelven 500 con registros reales.
- **Python:** 200 en historial y detalle.
- **Rust:** `/consolidacion/historial` 500, `/consolidacion/detalle/151` 500,
  `/refinanciamiento/historial` 500.
- **Esperado:** renderizar con `nuevas_cuotas` textual o vacío.
- **Datos de entrada:** consolidación id 4 (`nuevas_cuotas=''`), refinanciamientos 2-4 (`''`).
- **Evidencias:** `server.log`: `Invalid column type Text at index: 7, name: nuevas_cuotas`.
- **Impacto:** historial financiero inoperativo; impide auditar y deshacer desde la UI.
- **Causa raíz:** lectura como `Option<i64>` sin conversión tolerante.
- **Archivos:** `rust/crates/web/src/routes/consolidation_pages.rs:286,331`,
  `rust/crates/web/src/routes/refinancing_pages.rs:225`.
- **Propuesta:** helper tolerante (vacío/NULL → None), tests con BD real,
  normalización opcional documentada.

### AL-02 · Alto · Cobertura funcional

- **Módulo:** global · **Funcionalidad:** sustitución completa del sistema Python.
- **Descripción:** 45 de 98 rutas faltan y 5 son parciales (sección 5.1).
- **Python:** todas existen y responden (salvo las 3 con bug preexistente).
- **Rust:** ausentes operaciones como editar/eliminar/anular préstamo, eliminar abono,
  condonaciones, simulador, sincronización offline, UI de backups, detalle/exportación
  de refinanciamiento, endpoints HTMX y de estadísticas.
- **Esperado:** paridad funcional para sustituir en producción.
- **Impacto:** operación diaria incompleta; varias tareas no tienen alternativa en Rust.
- **Propuesta:** priorizar operaciones financieras destructivas/correctivas, backup UI y
  offline; mantener Python como referencia hasta cerrar la matriz.

### AL-03 · Alto · Operación / datos

- **Módulo:** CLI / datos · **Funcionalidad:** `loan-cli db check`.
- **Descripción:** falla sobre la BD real: `Integridad: ok · Violaciones de FK: 3` → exit 1.
- **Python:** convive con esas 3 filas huérfanas (`prestamos_riesgo` 13/19/26).
- **Rust:** el chequeo es correcto pero bloquea el checklist de `DEPLOYMENT.md`.
- **Esperado:** arranque/despliegue con un gate que distinga errores nuevos de deuda histórica.
- **Impacto:** despliegue detenido por un dato histórico, no por un fallo del migrado.
- **Propuesta:** limpiar/corregir las filas (con backup) o hacer que `db check` reporte
  violaciones preexistentes como advertencia configurable; documentar en DEPLOYMENT.

### AL-04 · Alto (preexistente en Python) · Dashboard / admin

- **Módulo:** dashboard, admin · **Funcionalidad:** `/buscar`, `/panel_riesgo`,
  `/admin/usuarios`.
- **Descripción:** 500 en el sistema de referencia.
- **Causa raíz:** `TemplateNotFound: dashboard/buscar.html`, `TemplateNotFound:
  admin/usuarios.html`, `AttributeError: 'str' object has no attribute 'month'`
  (servicio de riesgo).
- **Rust:** `/buscar`, `/riesgo` y `/admin/usuarios` responden 200.
- **Nota:** no son regresiones de la migración; Rust los mejora. Se registran para no
  atribuirlos al nuevo sistema en la comparación.

### ME-01 · Medio · Clientes

- **Descripción:** hay préstamos cuyo `nombre_cliente` no existe en `clientes`.
- **Python:** autocrea la fila al navegar (2 clientes creados durante la auditoría).
- **Rust:** devuelve 404 en el perfil (`Jorge Reye`, `Listo Asesora`) hasta ejecutar
  `loan-cli client sync`.
- **Impacto:** perfiles inaccesibles tras el corte si no se sincroniza.
- **Propuesta:** sincronizar en la migración o en el arranque, o resolver por nombre de
  préstamo con aviso.

### ME-02 · Medio · Seguridad web

- **Descripción:** Rust no usa token CSRF; valida `Origin` y `SameSite=Lax`.
- **Evidencia:** `Origin` hostil → 403; **sin `Origin` → 200** (aceptado). Python exige
  token (400 sin él).
- **Impacto:** defensa en profundidad menor ante clientes que omitan `Origin`.
- **Propuesta:** token CSRF por sesión o exigir `Origin`/`Referer` en todos los POST.

### ME-03 · Medio · Validación

- **Descripción:** Python rechaza nombres de cliente con dígitos
  (`AUDITORIA E2E`: *Nombre inválido*), Rust los acepta y creó el préstamo.
- **Impacto:** datos que Rust admite pueden no ser procesables por herramientas Python
  (relevante durante la coexistencia y para migraciones bidireccionales).
- **Propuesta:** explicitar la regla de negocio y alinear validadores.

### ME-04 · Medio · Higiene de datos

- **Descripción:** Rust escribe `0.0` en `monto_interes_mora`/`monto_interes_extra` donde
  Python escribe `NULL`/`0.0`.
- **Impacto:** consultas que distinguen `NULL` de 0 pueden discrepar (informes,
  agregaciones con `COUNT(columna)`).
- **Propuesta:** unificar la convención en la migración.

### ME-05 · Medio · UX de errores

- **Descripción:** abono negativo o sobrepago en Rust → *"Ha ocurrido un error interno"*;
  Python rechaza y redirige con mensaje de validación.
- **Impacto:** el usuario no sabe por qué falló.
- **Propuesta:** mapear los errores de dominio a mensajes específicos.

### ME-06 · Medio · Datos

- **Descripción:** agregados de cliente desactualizados en ambos sistemas
  (almacenado < real). Rust ofrece `client sync`; Python `actualizar_todos`.
- **Impacto:** indicadores de cartera engañosos si se leen de `clientes`.
- **Propuesta:** recalcular tras abonos o programar sincronización.

### ME-07 · Medio · Datos operativos

- **Descripción:** 135 sesiones y 52 eventos de rate limit históricos sin limpieza en
  producción; Rust añade `expires_at`, pero no depura los legados automáticamente.
- **Propuesta:** tarea de mantenimiento de limpieza con retención.

### BA-01 · Bajo · PWA

- Manifest servido en `/manifest.json` (Python) vs `/manifest.webmanifest` (Rust);
  ambos referenciados correctamente. Sin impacto funcional.

### BA-02 · Bajo · UI/UX

- Rediseño visual completo (61 plantillas Jinja vs 31 MiniJinja): las diferencias visuales
  son intencionales; no se evalúa equivalencia píxel a píxel. Capturas disponibles.

### IN-01 · Informativo · Mejoras del sistema Rust

- Dinero exacto (`Decimal`, 2 dp HALF_UP), pagos idempotentes, rol de administrador real
  (Python solo exige sesión), `Origin` check, configuración fail-closed, migraciones con
  checksum, sesiones revocables, backup compatible, 210 tests vs 89, y mayor rendimiento.

### IN-02 · Informativo · Cobertura

- La cobertura declarada (82,56 % líneas) no fue re-medida en esta auditoría; se verificaron
  los 210 tests, no el porcentaje.

### IN-03 · Informativo · Integraciones no verificadas

- Dropbox, correo de recuperación y TOTP real no se probaron (sin credenciales/secretos
  operativos en el entorno de auditoría).

## 12. Funcionalidades faltantes

Ver sección 5.1. Las de mayor impacto operativo:

1. Anular / eliminar préstamo y eliminar abonos (corrección de errores contables).
2. Condonar interés/capital y revertir condonaciones.
3. Editar préstamo e historial de préstamo con acciones.
4. Simulador de préstamos y exportación PDF.
5. Sincronización offline (PWA) y cola de sincronización.
6. UI de backups (crear/restaurar/eliminar) y búsqueda/exportación de auditoría.
7. Detalle y exportación de refinanciamientos; filtro por cliente en consolidación/refinanciamiento.
8. Dashboard unificado, estadísticas API, tendencias y recomendaciones de clientes.
9. HTMX (`/htmx/search`, `/htmx/kpis`) y endpoints de flujo de caja (`api/datos`, `api/objetivo`).
10. Recuperación de contraseña y setup inicial (Rust los sustituye por CLI, según diseño).

## 13. Regresiones detectadas

| ID | Regresión | Evidencia |
|---|---|---|
| CR-01 | Login funcional en Python, 500 en Rust con la BD real | BLOB `password_hash` |
| AL-01 | Historial/detalle de consolidación y refinanciamiento operativos en Python, 500 en Rust | `nuevas_cuotas` TEXT |
| ME-01 | Perfil de cliente autocreado en Python, 404 en Rust | clientes sin fila |
| AL-03 | Python arranca con datos huérfanos; el gate de Rust falla | 3 FK |

## 14. Mejoras identificadas

- Precisión monetaria exacta y aritmética decimal en Rust frente a `REAL`/float de Python.
- Idempotencia de pagos (probada: 2 envíos → 1 abono).
- Autorización de administrador real en Rust (Python: cualquier sesión accede a `/admin`).
- Validación de origen, cookies seguras y configuración fail-closed.
- Migraciones versionadas con checksum e idempotencia (probadas sobre BD real).
- Sesiones server-side revocables con expiración y listado por usuario.
- Backup/restore compatible y verificado; CLI de mantenimiento.
- 210 tests automatizados frente a 89, y ~6,4× en el motor de saldos.
- Rust corrige 3 páginas que Python tiene rotas (`/buscar`, `/riesgo`, `/admin/usuarios`).

## 15. Causas raíz identificadas / hipótesis pendientes

**Confirmadas:**

1. `row.get::<_, String>` sobre columnas con clase de almacenamiento BLOB/TEXT
   heterogénea (CR-01, AL-01).
2. Datos históricos con tipos no homogéneos (`cuotas`, `nuevas_cuotas`,
   `password_hash`) que el sistema Python tolera por su naturaleza dinámica.
3. Filas huérfanas históricas que un chequeo estricto convierte en bloqueo (AL-03).
4. Ausencia de implementación de rutas (AL-02), no un fallo de las existentes.

**Hipótesis pendientes:**

- El 500 de `/consolidacion/detalle/151` es el mismo problema de `nuevas_cuotas`
  (confirmado por el log del mismo periodo); conviene añadir test de regresión.
- La diferencia de agregados de clientes (ME-06) viene de escrituras históricas sin
  recálculo; no se reconstruyó el origen exacto.

## 16. Recomendaciones técnicas

1. **Bloqueante:** corregir la lectura de `password_hash` (BLOB→texto) y añadir tests con
   la BD real anonimizada. Sin esto no hay despliegue posible.
2. Normalizar/parsear de forma tolerante todas las columnas numéricas históricas
   (`nuevas_cuotas` y similares) con tests alimentados por la BD real.
3. Resolver las 3 filas huérfanas (con backup previo) o convertir `db check` en advertencia
   configurable documentada.
4. Completar las operaciones financieras faltantes antes de retirar Python (anulación,
   borrado, condonaciones, edición).
5. Implementar la UI de backup y la búsqueda/exportación de auditoría.
6. Añadir token CSRF o exigir `Origin`/`Referer` en todos los POST.
7. Alinear validadores y convenciones NULL/0 entre ambos sistemas.
8. Sincronizar clientes al migrar y recalcular agregados.
9. Ampliar la suite E2E de Playwright a todos los flujos de la matriz y añadir pruebas
   de concurrencia (dos abonos simultáneos, consolidación concurrente).
10. Ejecutar la auditoría funcional sobre un entorno desechable para las operaciones
    destructivas (consolidar, refinanciar, deshacer) y comparar estados completos.

## 17. Plan de corrección priorizado

| Prioridad | Trabajo | Criterio de cierre |
|---|---|---|
| P0 | CR-01 lectura BLOB + tests | login y `user reset2fa` con la BD real |
| P0 | AL-01 parseo tolerante `nuevas_cuotas` | historial/detalle 200 en todos los registros reales |
| P1 | AL-03 datos huérfanos / gate | `db check` verde o excepción documentada |
| P1 | Operaciones financieras faltantes (anular, borrar, condonar, editar) | paridad de rutas financieras |
| P1 | Backup UI + auditoría export/search | paridad admin |
| P2 | Offline sync + API stats + dashboard unificado | paridad PWA/API |
| P2 | CSRF/origen, validadores, NULL/0, mensajes de error | hallazgos ME cerrados |
| P3 | Simulador, refinamiento de detalles, HTMX, flujo de caja detallado | cobertura ≥ 95 % |
| P3 | E2E completo, concurrencia, cobertura 100 % | CI reproducible en GitHub |

## 18. Pruebas pendientes o bloqueadas

| Prueba | Motivo |
|---|---|
| Integración Dropbox | sin credenciales/utilización real en el entorno |
| Recuperación por correo | sin SMTP; además Rust no tiene la ruta |
| Login TOTP real con 2FA | secreto del usuario de producción no disponible; se desactivó en la copia |
| Ejecución y reversión de consolidación/refinanciamiento | operación destructiva; el historial ya falla con datos reales |
| Concurrencia de abonos/consolidaciones | requiere arnés dedicado; solo se probó idempotencia |
| Comparación visual píxel a píxel | rediseño intencional; solo capturas |
| Contenido de PDF byte a byte | no implementado en el arnés |
| Cobertura de código Rust | no re-medida |
| Carga y estabilidad prolongada | no ejecutada |

## 19. Limitaciones

- No se probó el navegador real de los usuarios (Chromium headless 1280×800).
- El servidor Rust comparado fue el binario **debug**; el benchmark de motor usó release.
- Se ajustaron copias de laboratorio (BLOB→TEXT, 2FA, `client sync`) para poder seguir
  probando; los hallazgos se documentaron **antes** del ajuste.
- La BD de producción es una instantánea; los datos cambiantes y procesos programados
  no se reproducen.
- No se ejecutaron operaciones destructivas sobre la copia de producción.
- El idioma de comparación de UI es español; variantes de plantilla no se evaluaron.

## 20. Conclusiones

El trabajo de migración es **técnicamente sólido en lo construido**: la base de datos
migra sin pérdida, el motor financiero reproduce los mismos resultados sobre datos reales,
los cálculos monetarios son exactos, los backups son compatibles y el rendimiento mejora.
Pero el sistema Rust **no es un reemplazo funcional completo** del sistema Python: falla
al autenticar con la BD real, rompe páginas de historial con datos reales y carece de
operaciones financieras y administrativas esenciales. Las fortalezas son reales y
medibles; también lo son las brechas.

## 21. Dictamen sobre preparación para producción

**NO APTO.** Preparación estimada: bloqueo crítico de acceso (CR-01) + 3 altos
funcionales/operativos + cobertura del 49 % de rutas. Se recomienda no sustituir el
sistema Python en producción hasta cerrar P0/P1 del plan y repetir esta auditoría.

## 22. Métricas cuantificables

| Métrica | Valor |
|---|---:|
| Funcionalidades identificadas (rutas HTTP Python) | 98 (11 blueprints) |
| Rutas Rust | 55 (+ ~12 no presentes en Python) |
| Funcionalidades con equivalente Rust completo | 48 |
| Parciales | 5 |
| Faltantes | 45 |
| Cobertura funcional (equivalente) | **49,0 %** |
| Cobertura funcional (con parciales) | **54,1 %** |
| Equivalencia en operaciones financieras comparadas | **100 %** (25/25) |
| Prestamos con checksum idéntico | 136/136 |
| Tests de suite ejecutados | 299 (89 Python + 210 Rust) |
| Tests de suite exitosos | 299 |
| Verificaciones de auditoría ejecutadas | 433 |
| Verificaciones de auditoría exitosas | 423 |
| Verificaciones de auditoría fallidas | 10 (7 Rust, 3 Python preexistentes) |
| Bloqueadas / no ejecutadas | 8 bloques |
| Hallazgos críticos | 1 |
| Hallazgos altos | 4 (1 preexistente en Python) |
| Hallazgos medios | 7 |
| Hallazgos bajos | 2 |
| Hallazgos informativos | 3 |
| Diferencias de contenido tras migración | 0 |
| Violaciones FK preexistentes | 3 |
| Mejora de rendimiento del motor de saldos | ≈ 6,4× |

---

### Anexo A · Evidencias y scripts

Todo en `audit_data/migration_audit/`:

- Scripts reproducibles: `compare_db.py`, `type_scan.py`, `login_check.py`,
  `crawl_pages.py`, `sweep_entities.py`, `diff_preview.py`, `diff_payment.py`,
  `diff_payment2.py`, `diff_consolidation.py`, `security_probe.py`, `py_checksum.py`,
  `py_bench.py`, `http_latency.py`, E2E en `e2e/`.
- Salidas: `sweep_resultados.txt`.
- Capturas: `evidence/*.png` (formularios y flujos E2E en ambos sistemas).

### Anexo B · Datos de producción usados

Copia aislada de la BD aportada por el usuario: 24 tablas, 1.749 registros, 136 préstamos,
321 abonos, 31 clientes, 1 usuario. La BD original no fue modificada. Las credenciales se
usaron solo en memoria/entorno `0600` y fueron eliminadas del entorno de trabajo.
