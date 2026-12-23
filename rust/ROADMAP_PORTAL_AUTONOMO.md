# ROADMAP — Portal PWA de Clientes y Cobro Autónomo (Meta: Febrero 2027)

> Última actualización: 2026-12-22  
> Estado actual: **Fases 1, 3 y 4 implementadas y verificadas en la rama `feat/smart-scoring-v2` (505 tests pasando, 0 warnings clippy)** — esperando únicamente el cierre de la ventana estable solo-Rust (**29 de diciembre**) para ejecutar Fase 2 (retiro Python + fusión a `main` + despliegue a producción en la primera semana de enero).

---

## Objetivo de negocio

Dejar el sistema de préstamos operando de forma prácticamente autónoma antes de **febrero de 2027**:
1. Que cada cliente tenga una **PWA instalable en su celular** (vía enlace privado revocable, sin contraseñas ni pedir cédula) para consultar sus créditos activos, tabla de cuotas, historial de abonos, puntaje/nivel y monto sugerido disponible.
2. Que los clientes puedan **solicitar un préstamo/ampliación** desde su PWA con aviso push inmediato al administrador.
3. Que los clientes **suban la captura de su pago** (Nequi, Daviplata, Bancolombia, Transfiya, Bre-B, etc.), el servidor valide imagen real + duplicados por SHA-256/referencia + análisis forense IA (Gemini Vision), avise al admin por push, y el administrador solo tenga que **confirmar o rechazar en un toque** desde su celular.

---

## Decisiones cerradas e implementadas (2026-12-22)

### A. Motor de Puntaje y Cupo Sugerido v2 (Fase 1 · Completada)
- **Escala unificada `0–1000`:** `800–1000` Excelente (`BAJO`), `650–799` Bueno (`MEDIO-BAJO`), `450–649` Regular (`MEDIO-ALTO`), `0–449` Restringido (`ALTO`).
- **5 pilares ponderados + madurez progresiva (thin-file)** (`0→720/1.00×`, `1→785/1.15×`, `2→890/1.35×`, `3+→1000/1.50×`), penalizaciones con decaimiento temporal, bloqueos duros a `$0`, liquidez real (`CashflowService`), redondeo a múltiplos de `$50.000` y consejos accionables.
- **UI de administración completa:**
  - Editor web de política de riesgo en `/riesgo` (`POST /riesgo/politica` y recálculo masivo `POST /riesgo/recalcular`).
  - Tope individual por cliente (`tope_cliente:<id>`) en `/clientes/{name}` (`POST /clientes/{name}/tope`).
  - Desglose v2 de 5 pilares + penalizaciones + cupo sugerido tanto en `/clientes/{name}` como en `/clientes/{name}/detalle`.
  - Recálculo automático tras pagos, préstamos, refinanciaciones, consolidaciones y mantenimiento (`loan-cli risk simulate/recalc`).

### B. Identificación sin Cédula + Portal PWA + Solicitudes (Fase 3 · Completada)
- **Migración `0011_client_identity_and_portal.sql`:**
  - `clientes.telefono` normalizado (`UNIQUE` parcial) para identificar inequívocamente cada persona y entregar el enlace por WhatsApp.
  - `clientes.alias` privado (p. ej. *"del taller"*), jamás expuesto al cliente.
  - `prestamos.cliente_id` FK inmutable (`ON DELETE SET NULL`) con backfill y asignación automática al crear préstamos.
  - Desambiguación de homónimos con `<datalist>` (`Nombre — Celular · Alias`) al crear nuevos préstamos en `/prestamos/nuevo`.
- **Portal PWA aislado (`/p/{token}`):**
  - `manifest.webmanifest` dinámico con iconos reales (`192x192`, `512x512`, `maskable`) + registro de Service Worker (`/sw.js` vía `pwa.js`) → instalable en Android e iPhone.
  - Verificación de dispositivo con últimos 4 dígitos del celular o PIN personalizado de 4 dígitos, rate-limited por IP real (`TRUSTED_PROXIES`).
  - Aislamiento estricto: tabla `portal_sessions` y cookie propia (`__Host-portal` / `portal_session`) que nunca conceden acceso a rutas administrativas; cabeceras `Referrer-Policy: same-origin`, `X-Robots-Tag: noindex, nofollow`, `Cache-Control: private, no-store`.
  - Privacidad estricta: solo muestra créditos activos, tabla interactiva de cuotas, historial saneado de abonos, puntaje/cupo/consejos; oculta `alias`, `observaciones`, `observaciones_cliente` y notas internas de abonos.
  - Gestión completa desde `/clientes/{name}`: guardar WhatsApp/alias, activar portal, copiar enlace, compartir directo por WhatsApp, rotar enlace (invalida el anterior al instante), resetear PIN y desactivar portal.
- **Bandeja de solicitudes (`/solicitudes`) + Push OneSignal + Recordatorios a clientes:**
  - Envío desde PWA con validación contra cupo sugerido y bloqueo de solicitudes duplicadas.
  - Push inmediato al admin vía OneSignal (`ONESIGNAL_REST_API_KEY`) estrictamente aislado de clientes (`role != "client"`) + aviso en Dashboard `/`.
  - Aprobación en `/solicitudes/{id}/aprobar` que crea el préstamo real vía `LoanService::create` o rechazo con motivo visible al cliente.
  - **Recordatorios de pago al cliente (doble vía):**
    - Botón **WhatsApp en 1 toque** en `/alertas` con mensaje prellenado (saldo, fecha y enlace privado al portal).
    - **Push automático desde `loan-cli notify`** (3 días antes, día de vencimiento y mora) dirigido únicamente al alias `cliente:<id>` suscrito desde la pestaña *Cuenta* de su PWA (`role = "client"`), con deduplicación diaria y deep-link directo a `/p/<token>?tab=creditos`.

### C. Comprobantes de Pago + IA de Visión + Confirmación en 1 Toque (Fase 4 · Completada)
- **Migración `0012_payment_proofs.sql` (`comprobantes_pago`)** y `ProofRepository`.
- **Subida segura desde el portal (`/p/{token}/comprobante`):**
  - Validación estricta por magic bytes (JPG, PNG, WebP · máx. 5 MB), guardado fuera de `/static/` (`UPLOADS_DIR`, permisos `0700`/`0600`) con nombre UUID.
  - Detección inmediata y determinista de imágenes duplicadas por `SHA-256` y referencias bancarias repetidas (funciona incluso sin API key de IA).
  - Anti-spam (máx. 3 comprobantes pendientes por préstamo activo) y verificación estricta de propiedad del crédito.
- **Análisis forense por IA de visión (`vision.rs`):**
  - Integración opcional con **SubQ (`SUBQ_API_KEY`, modelo `subq-savant-1.5` por defecto)**, cualquier proveedor OpenAI-compatible (`VISION_API_KEY` + `VISION_API_BASE`) o Google Gemini (`GEMINI_API_KEY`), especializada en comprobantes colombianos (Nequi, Daviplata, Bancolombia, Transfiya, Bre-B, PSE).
  - Cruces antifraude en servidor: duplicado SHA-256, referencia duplicada, signos de edición, discrepancia de monto o fecha, verificación de cuenta destinataria (`EXPECTED_RECIPIENT`) y cruce positivo con los últimos 4 dígitos del celular del cliente.
  - Aviso push automático por OneSignal al admin con veredicto IA y enlace directo a `/comprobantes`.
- **Cola de confirmación en 1 toque (`/comprobantes`):**
  - Imagen servida solo tras sesión autenticada (`/comprobantes/{id}/imagen`, nunca pública ni cacheada) + visor ampliado en modal.
  - Veredicto IA, alertas antifraude en rojo, botón **Confirmar y registrar abono** prellenado (ejecuta `PaymentService::register`: aplica mora/interés/capital, cierra el préstamo si se salda, escribe auditoría HMAC y recalcula score v2), botón **Rechazar** con motivo visible en el portal del cliente y botón **Re-analizar con IA**.
  - Aviso combinado en el Dashboard `/` cuando hay comprobantes o solicitudes pendientes.

---

## Plan por Fases

| Fase | Ventana | Entregables clave | Estado |
|---|---|---|---|
| **Fase 1 · Score + Cupo v2** | 22 dic | Motor `domain::scoring`, `RiskService` v2, recálculo automático, `loan-cli risk simulate/recalc`, editor de política `/riesgo`, tope por cliente, vista `analysis.html`, tests HTTP | **Completada en `feat/smart-scoring-v2`** |
| **Fase 3 · Identidad + Portal PWA + Solicitudes** | 22 dic | Migración `0011`, WhatsApp único + alias privado + `cliente_id`, portal `/p/<token>` instalable, verificación 4 dígitos/PIN, `/solicitudes` + push OneSignal, desambiguación de homónimos | **Completada en `feat/smart-scoring-v2`** |
| **Fase 4 · Comprobantes IA + 1 toque** | 22 dic | Migración `0012`, subida multipart segura en portal, detección duplicados SHA-256/referencia, análisis Gemini Vision + cruces antifraude, `/comprobantes` con aprobación en 1 toque y push | **Completada en `feat/smart-scoring-v2`** |
| **Fase 2 · Cierre beta + Despliegue** | **29 dic – 3 ene** | 1) Confirmar purga `>15 d` en Dropbox (`/backups/rust`) el 28–29 dic. 2) Tag `archive/python-final`, rama `legacy/python-freeze` y retiro del árbol Python. 3) Revisar `loan-cli risk simulate` con nombres reales. 4) Fusionar `feat/smart-scoring-v2` a `main`, compilar y desplegar en VPS, añadir `GEMINI_API_KEY` y `EXPECTED_RECIPIENT` en `/etc/loan/loan.env`, y correr `loan-cli risk recalc`. | **Pendiente fecha (29 dic)** |
| **Piloto real con clientes** | **4 – 31 ene** | Activar portales por lotes (primeros 5–10 clientes), cargar celulares/alias, probar solicitudes y comprobantes Nequi/Daviplata reales con Gemini Vision, afinar pesos/topes si hace falta antes de febrero | **Listo para iniciar en enero** |

---

## Checklist para el 29 de diciembre (despliegue a producción)

1. Verificar en logs de Dropbox del VPS que la purga automática `> 12 días` eliminó copias antiguas en `/backups/rust`.
2. Congelar Python: crear tag `archive/python-final`, rama `legacy/python-freeze` y eliminar el árbol Python en PR/commit limpio (y cerrar entradas históricas Python en `rust/BUG_REGISTER.md`).
3. Ejecutar `loan-cli risk simulate` sobre una copia local de la BD para confirmar puntajes/cupos con nombres reales.
4. Fusionar `feat/smart-scoring-v2` → `main`, compilar `release` (`loan-web` + `loan-cli`) y desplegar al VPS (`157.254.174.232`).
5. Configurar en `/etc/loan/loan.env` del VPS:
   - `SUBQ_API_KEY=...` (SubQ `subq-savant-1.5`, o `GEMINI_API_KEY` como alternativa)
   - `EXPECTED_RECIPIENT=...` (tu número Nequi o nombre titular para el cruce antifraude)
   - Verificar que `ONESIGNAL_REST_API_KEY` ya está presente para que lleguen los push de solicitudes y comprobantes.
6. Al reiniciar `loan-web`, las migraciones `0011` y `0012` se aplican automáticamente (aditivas e idempotentes). Ejecutar `loan-cli risk recalc` para inicializar los puntajes v2 de todos los clientes existentes.
7. Opcional (limpieza de repo): borrar ramas viejas fusionadas (`feat/backup-dropbox-5h-15d`, `origin/fix/closure-findings`) y decidir destino de `.kiro/`.
