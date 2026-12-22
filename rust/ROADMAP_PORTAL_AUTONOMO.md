# ROADMAP — Portal PWA de Clientes y Cobro Autónomo (Meta: Febrero 2027)

> Última actualización: 2026-12-22  
> Estado actual: **Fase 1 implementada y calibrada en rama `feat/smart-scoring-v2`** (sin tocar `main` ni producción hasta cerrar la ventana estable el 29 de diciembre).

---

## Objetivo de negocio

Dejar el sistema de préstamos operando de forma prácticamente autónoma antes de **febrero de 2027**:
1. Que cada cliente tenga una **PWA instalable en su celular** (vía enlace privado revocable, sin contraseñas ni pedir cédula) para consultar sus créditos activos, tabla de cuotas, historial de abonos, puntaje/nivel y monto sugerido disponible.
2. Que los clientes reciban recordatorios de pago y puedan **solicitar un préstamo/ampliación** desde su PWA con aviso push inmediato al administrador.
3. Que los clientes **suban la captura de su pago** (Nequi, Daviplata, Bancolombia, etc.), una IA de visión valide autenticidad, monto, fecha, referencia y no duplicidad, y el administrador solo tenga que **confirmar o rechazar en un toque** desde su celular.

---

## Decisiones ya cerradas (2026-12-22)

### A. Motor de Puntaje y Cupo Sugerido v2 (Fase 1)
- **Escala unificada `0–1000`:**
  - `800–1000`: **Excelente** (`BAJO`)
  - `650–799`: **Bueno** (`MEDIO-BAJO`)
  - `450–649`: **Regular** (`MEDIO-ALTO`)
  - `0–449`: **Restringido** (`ALTO`)
- **5 pilares ponderados:** Puntualidad real contra la frecuencia del préstamo (35 %), créditos completados limpios (25 %), carga de deuda real usando capital pendiente y avance de amortización (20 %), antigüedad (10 %), tendencia reciente de últimos 6 pagos (10 %).
- **Madurez progresiva (thin-file):**
  - `0` créditos pagados limpios: techo `720` (*Bueno*), multiplicador máx `1,00×`.
  - `1` crédito pagado limpio: techo `785` (*Bueno*), multiplicador máx `1,15×`.
  - `2` créditos pagados limpios: techo `890` (*Excelente*), multiplicador máx `1,35×`.
  - `3+` créditos pagados limpios: hasta `1000` (*Excelente*), multiplicador máx `1,50×`.
- **Bloqueos duros de cupo a `$0`:**
  - `>= 1` día de mora activa.
  - `>= 2` préstamos activos simultáneos.
  - Primer préstamo con `< 60 %` amortizado sin mora (o sin historial previo).
  - Condonación de capital en últimos 12 meses.
  - Puntaje `< 450`.
- **Refinanciamientos y condonaciones:**
  - Refinanciamiento penaliza moderado (con decaimiento temporal: `-60` ≤ 90 d, `-30` ≤ 365 d, `-10` > 365 d) y **congela aumentos de cupo (`<= 1,00×`) durante 90 días**.
  - Condonaciones penalizan fuerte y bloquean aumentos (`<= 0,75×` en 24 m; bloqueo duro si fue de capital en 12 m).
- **Cupo final:** base demostrada (65 % máximo de últimos 3 pagados limpios + 35 % máximo histórico limpio) × multiplicador, tope global configurable (`$5.000.000` por defecto o `tope_cliente:<id>`), menos capital pendiente real, limitado por liquidez disponible (`CashflowService` menos `umbral_liquidez`), redondeado hacia abajo a **múltiplos de `$50.000`**, con consejos accionables.

### B. Identificación y Verificación de Clientes (Fase 3 · sin pedir CC)
- **Identificador técnico inmutable:** nueva columna `cliente_id` en `prestamos` (FK a `clientes.id`). Permite homónimos reales (dos personas con el mismo nombre) y editar nombres o celulares sin romper historial, puntajes ni enlaces.
- **Identificador único de persona:** **número de celular (WhatsApp)** normalizado (`clientes.telefono`, `UNIQUE` parcial `WHERE telefono IS NOT NULL`).
  - Desambigua nombres parecidos o idénticos en la creación de préstamos.
  - Sirve para entregar y recuperar el enlace privado de la PWA.
  - Permite cruce automático contra el remitente de comprobantes Nequi/Daviplata en la Fase 4.
- **Alias interno privado:** `clientes.alias` (p. ej. *"del taller"*, *"referido por Juan"*), solo visible para el administrador, nunca expuesto al cliente.
- **Acceso PWA sin contraseñas ni CC:** enlace privado con token criptográfico revocable (`/p/<token>`) + `manifest.webmanifest` dinámico por cliente para instalar como PWA + verificación ligera al abrir en dispositivo nuevo con **últimos 4 dígitos del celular o PIN de 4 dígitos** elegido por el cliente.

### C. Privacidad del Portal del Cliente (Fase 3)
- **Visible para el cliente:** solo sus créditos **activos**, condiciones, tabla/cronograma de cuotas (pagadas/parciales/pendientes), historial de abonos, saldo pendiente hoy, puntaje/banda, monto sugerido disponible y consejos para mejorarlo.
- **Estrictamente oculto:** notas internas (`prestamos.observaciones`, `clientes.observaciones_cliente`, `clientes.alias`), datos de otros clientes, rutas administrativas y métricas globales de la cartera.
- **Aislamiento de seguridad:** middleware dedicado que restringe sesiones/tokens del portal exclusivamente a `/p/*` (prevención total de IDOR y escalación de privilegios).

---

## Plan por Fases

| Fase | Ventana | Entregables clave | Estado |
|---|---|---|---|
| **Fase 1 · Score + Cupo v2** | 22–28 dic | Motor puro `domain::scoring`, `RiskService` v2, recálculo automático, `loan-cli risk simulate/recalc`, UI en `/clientes/{name}` | **Hecho en `feat/smart-scoring-v2`** (ver pendientes menores abajo) |
| **Fase 2 · Cierre beta Rust** | 29 dic – 2 ene | Verificar purga >15 d en Dropbox, tag `archive/python-final`, rama `legacy/python-freeze`, retirar árbol Python, fusionar y desplegar Fase 1 | Pendiente fecha (29 dic) |
| **Fase 3 · Identidad + Portal PWA + Solicitudes** | 3 – 16 ene | Migración `cliente_id` + `telefono` + `alias`, portal PWA `/p/<token>` instalable, verificación 4 dígitos/PIN, solicitudes de crédito con push OneSignal al admin, recordatorios push al cliente | Por iniciar tras Fase 2 |
| **Fase 4 · Comprobantes IA + 1 toque** | 17 – 31 ene | Subida de comprobante desde PWA, análisis por IA de visión (monto, fecha, banco, referencia, destinatario, cruce celular, detección de duplicado por hash/referencia y manipulación), push al admin con resumen + imagen, aprobar/rechazar en 1 toque | Por iniciar tras Fase 3 |

---

## Pendientes y trabajo a medias (auditoría 2026-12-22)

### 1. En la rama `feat/smart-scoring-v2` (a medias / mejoras opcionales antes de fusionar)
- **Sin UI web para editar `config_riesgo`:** los parámetros de política (`tope_maximo_cliente`, `max_prestamos_activos`, `dias_mora_bloqueo`, `tope_cliente:<id>`, etc.) ya se leen desde la tabla `config_riesgo`, pero todavía no hay un formulario en `/riesgo` o `/admin` para ajustarlos desde el navegador (hoy solo por SQL o valores por defecto).
- **`/clientes/{name}/detalle` (`analysis.html`) aún no muestra el desglose v2 ni el cupo:** el nuevo panel de 5 pilares + penalizaciones + cupo detallado se añadió en `/clientes/{name}` (`detail.html`), pero `/clientes/{name}/detalle` todavía no lo incluye.
- **Falta test HTTP de integración para la vista del desglose v2:** los 496+ tests pasan (incluidos tests unitarios en `scoring.rs`, `risk_service.rs` y `tests/risk.rs`), pero falta un test en `crates/web/tests/http.rs` que verifique que `/clientes/{name}` renderiza el desglose de pilares y bloqueos de cupo.
- **No fusionada ni desplegada a propósito:** espera al cierre de la ventana estable (29 dic) para desplegarse en `main` junto con `loan-cli risk recalc` en el VPS.
- **Pendiente revisión manual de `loan-cli risk simulate` con nombres reales por el propietario:** en la simulación anonimizada los 32 clientes quedaron bien distribuidos, pero conviene revisarlo con nombres reales en local para confirmar si algún cliente puntual necesita ajuste de peso o tope individual.

### 2. Migración Python → Rust y limpieza del repositorio
- **Ventana estable solo-Rust (día 9 de 14–30):** iniciada el 13 dic; confirmar purga automática `> 15 días` en Dropbox (`/backups/rust`) el **28–29 de diciembre**.
- **Retiro del árbol Python:** pendiente crear tag `archive/python-final`, rama `legacy/python-freeze` y eliminar archivos Python en PR dedicado tras el 29 dic (junto con cerrar las entradas históricas de `rust/BUG_REGISTER.md` que correspondían a Python).
- **Ramas viejas ya fusionadas:** `feat/backup-dropbox-5h-15d` (local y remota) y `origin/fix/closure-findings` siguen existiendo y se pueden limpiar cuando quieras.
- **Carpeta local sin rastrear `.kiro/`:** sigue sin commitear en el workspace local (decidir si ignorarla en `.gitignore` o borrarla).

### 3. Producción (VPS) — ya verificado hoy (22 dic)
- `TRUSTED_PROXIES=127.0.0.1,::1` funcionando: `security_logs` ya registra IPs reales de clientes (21 y 22 dic).
- Auditoría de negocio funcionando: `logs` ya registró `PRESTAMO_CREADO` el 21 dic.
- Backups automáticos: 108 copias locales, subiendo cada 5 h a Dropbox (aún `0` eliminados porque las primeras copias del 13 dic cumplen 15 días el 28–29 dic).
- Nota operativa pendiente de revisar en el VPS cuando hagamos Fase 2: hoy el cron de mantenimiento solo ejecuta backup y limpieza; al desplegar Fase 1 también empezará a recalcular puntajes automáticamente cada 5 horas.
