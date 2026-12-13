# 03 · Decisión: ¿Se puede dejar solo Rust y retirar Python? (Fase 3)

Evaluación estricta criterio a criterio según §5 de `FINAL-AUDIT-BRIEF.md`, seguida de respuestas separadas para (1) operar solo Rust y (2) borrar/archivar el árbol Python del repositorio.

---

## 1. Matriz de criterios obligatorios (PASS / FAIL)

| # | Criterio exigido | Estado | Evidencia reproducible |
|---|---|---|---|
| 1 | Paridad funcional completa y verificada de las capacidades válidas | **PARTIAL / FAIL** | Alta paridad en 42 rutas GET y flujos CRUD/financieros probados, pero abiertas `TST-11-RES` (desactivar 2FA falla con código respaldo de 6 dígitos), `FIN-03-RES` (desglose de simulación de refinanciamiento omite mora y consolidación omite mora en ahorro estimado) y `OFF-02-RES` (cola offline sin vínculo de usuario). |
| 2 | Integridad financiera demostrada (incluida la mora) y reglas acordadas | **PASS (con salvedad P2 en simulación)** | `FIN-01` y `FIN-02` verificados; paridad `0,00` en 18/18 préstamos activos reales, en los 1.100+30 casos dorados y en principales de consolidación/refinanciamiento (`FIN-03`). Queda pendiente solo el desglose/ahorro informativo `FIN-03-RES` y nota `FIN-01-NOTE` (no alteran saldos ni asientos). |
| 3 | Compatibilidad de datos históricos verificada (lectura, migración y significado) y estrategia de rollback segura | **FAIL** | Lectura y migración de la BD histórica **PASS** (9 migraciones idempotentes, BLOB `password_hash`, Fernet 2FA, `nuevas_cuotas` TEXT, 3 FK históricas toleradas). **Rollback FAIL:** `db python-compat` reconcilia la mora financiera (`80060.20 = 80060.20`), pero `RB-02` (P1, `password_hash` TEXT crashea Python login con 500 `TypeError`) y `RB-03` (P1, `totp_secret` `v2:` rompe 2FA en Python) invalidan el retorno seguro a Python. |
| 4 | Runtime de producción sin Python (entorno limpio o evidencia de empaquetado concluyente) | **PASS** | `ldd` sobre `loan-web` y `loan-cli` (`release`) muestra solo `libc`, `libm`, `libgcc_s`, `libssl`, `libcrypto`, `libz`, `libzstd` (0 Python). `rust/Dockerfile` usa `debian:bookworm-slim` sin Python; ningún código de producción invoca subprocesos Python. |
| 5 | Backups históricos restaurables y restauración probada | **PARTIAL / FAIL** | Ciclo `backup create` → `verify` → `restore` en Rust probado y **100 % idéntico** en dump SQLite (`347.815` chars). **Pendiente:** restauración verificada de un backup histórico previo de producción con su clave real y prueba real de Dropbox (`OPS-01`). |
| 6 | Sin vulnerabilidades altas/críticas abiertas y excepciones justificadas | **FAIL (en gate CI)** | En runtime no hay vulnerabilidades altas/críticas explotables (Typst no parsea XML/SVG de usuario), pero `cargo audit` reporta **2 vulnerabilidades CVSS 7.5** (`RUSTSEC-2026-0194/0195` en `quick-xml 0.38.4`) sin excepción sincronizada en `.cargo/audit.toml` (`CI-01` P1), además de `SEC-07-RES` y `PAS-04-RES` (P2). |
| 7 | Cobertura exigida o excepciones aprobadas; pruebas por capas suficientes | **FAIL** | Cobertura real **95,05 % líneas / 95,00 % funciones / 0 ramas** frente al objetivo 100 % del plan (sin excepción formal aprobada y con caída de -0,20 pp tras Typst). Faltan E2E de navegador en CI, fuzzing, mutation testing y pruebas JS de cola offline. |
| 8 | CI/CD verde y gates obligatorios; calidad reproducible | **FAIL** | CI en GitHub está **ROJO** en `main` (`d6707da`, run `49050165792`) y en PR #2 (`9d7798c`, run `49040654325`), con el job `release` saltado; sin branch protection (`TST-06`) y `rust-anything --check` sale `1` (`RS-01`). |
| 9 | Documentación y operación completas; observabilidad mínima | **PARTIAL / FAIL** | Units systemd endurecidos y `DEPLOYMENT.md` completos; pero múltiples documentos vivos contradicen la realidad medida tras el merge de Typst (`DOC-01`), y el salto de RSS post-PDF (`19,9 → 157,1 MB`) aún no está documentado ni contrastado con la RAM del VPS (`PERF-MEM`). |
| 10 | Validación manual en dispositivo físico y lector de pantalla | **FAIL** | No realizada; solo existe emulación previa en Chromium headless. `aria-invalid` sigue en 0 ocurrencias (`A11Y-01`). |
| 11 | Auditoría independiente con dictamen GO | **FAIL** | Esta auditoría independiente emite **`NO-GO`** sobre `d6707da` (ver `06-VERDICT.md`). |

**Resumen:** **2 PASS** (criterios 2 parcial-ok y 4) · **9 FAIL / PARTIAL**.

---

## 2. Respuesta separada a las dos preguntas clave

### Pregunta 1 · ¿Se puede operar **solo Rust** (runtime y datos)?

**Veredicto: NO certificado en `d6707da` (CONDICIONAL tras cerrar los bloqueadores inmediatos).**

- **Desde el punto de vista del motor financiero y del runtime**, Rust **ya es técnicamente superior a Python**: tiene paridad exacta (`0,00`), cero dependencia de Python, 7,5× más rápido en cálculo de cartera, 2,3×–9,1× más rápido en HTTP, PDFs nativos Typst en <10 ms, y no sufre el crash `HTTP 500` que hoy presenta Python en `/panel_riesgo`.
- **Por qué todavía NO se emite GO para operar solo Rust sobre `d6707da`:**
  1. `d6707da` tiene **CI rojo y sin artefacto `release`** (`CI-01`). No se debe promover a producción un commit cuyo pipeline de seguridad/release falló.
  2. Hay bugs reproducibles en seguridad/operación cotidiana que afectan directamente a usuarios reales: `TST-11-RES` (código de respaldo válido rechazado al desactivar 2FA), `SEC-07-RES` (deshacer un refinanciamiento rompe la cadena HMAC de auditoría), `PAS-04-RES` (sin revocación de sesiones ni rate limit al inscribir factores), `PAS-01-RES` (coste bcrypt 12 por defecto frente a BD real coste 14), `FIN-03-RES` (desglose de simulación de refinanciamiento omite mora) y `OFF-02-RES` (cola offline sin usuario).
  3. Faltan validaciones operativas no automatizables por código: comprobar headroom de RAM en VPS ante el pico de **157 MB RSS** tras PDFs Typst, restaurar un backup histórico real con su clave legítima, verificar Dropbox real, y ejecutar validación manual en móvil físico + lector de pantalla.
- **Nota importante sobre `RB-02` y `RB-03`:** si el propietario decide **mantener Python como plan B durante la transición**, corregir `RB-02` y `RB-03` (en `db python-compat` o en Python) es obligatorio. Si decide **operar solo Rust sin vuelta atrás a Python**, entonces el plan B pasa a ser rollback de versión de binario Rust + backup cifrado verificado (`loan-cli backup restore`), pero solo después de certificar la restauración real y cerrar el resto de bloqueadores.

### Pregunta 2 · ¿Se puede borrar/archivar el árbol Python del repositorio?

**Veredicto: NO todavía.**

No conviene eliminar `app/`, `templates/`, `static/`, `tests/`, `requirements.txt` ni `Procfile` en este momento por tres razones:
1. Sigue siendo la referencia diferencial ejecutable (89 pruebas `pytest` + `bench_python.py` + `gen_golden*.py`) mientras se corrigen `FIN-03-RES` y se certifica el cierre final.
2. El sistema Rust aún no ha completado una ventana estable certificada en producción bajo un commit `GO` con CI verde.
3. No existe todavía un punto de conservación inmutable etiquetado y verificado.

**Estrategia segura recomendada cuando se cumplan las condiciones de `GO`:**
1. Completar los arreglos P1/P2, lograr CI 100 % verde con `release`, y completar al menos **14–30 días de operación estable solo-Rust** en producción con backups diarios verificados y al menos una restauración ensayada.
2. Antes de eliminar un solo archivo Python del árbol de `main`, crear una **etiqueta Git anotada e inmutable** (por ejemplo `archive/python-final`) y una **rama de archivo protegida** (`legacy/python-freeze`) apuntando al último commit que contiene ambos sistemas integrados y probados, y subir ambas al remoto.
3. Registrar la retirada en `rust/DECISIONS.md` (nuevo ADR) y `rust/CHANGELOG.md`, actualizar `rust-anything` (o declarar formalmente cerrada la transición) y eliminar el árbol Python en un PR dedicado con CI verde.
