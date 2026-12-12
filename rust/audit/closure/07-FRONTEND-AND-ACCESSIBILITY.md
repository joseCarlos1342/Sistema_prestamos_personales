# 07 · Frontend, PWA, mobile-first y accesibilidad

**Método:** inspección de `rust/crates/web/templates` (47 archivos), `static` (25 archivos: 1.679 líneas CSS, 515 JS propio, 86 del service worker), ejecución del arnés `ui_check.mjs` con el binario ya compilado en light y dark (sin recompilar), y lectura del ciclo de vida de la cola offline.

## 1. Inventario real

| Elemento | Documentado | Real |
|---|---:|---:|
| Plantillas MiniJinja | 31 | **47** (42 páginas + base + 2 parciales + 2 componentes) |
| Estáticos | — | 25 |
| CSS propio | tokens + componentes | 1.679 líneas |
| JS propio | mínimo | 515 líneas (`app.js`, `pwa.js`, `passkeys.js`, `onesignal.js`) |
| Service worker | 570 líneas en Python | 86 líneas |

## 2. Lo verificado

- **Mobile-first:** CSS por contenido, sin `min-width` forzado en tablas, `viewport-fit=cover`, hojas inferiores con asa y backdrop, objetivos táctiles en su mayoría correctos, `prefers-reduced-motion` respetado en las animaciones propias.
- **Arnés visual:** 31 páginas (6 a 11 anchos 320–1920 + 25 a 375/768/1440) × 2 temas = **282 capturas**, 0 desbordamientos horizontales, 0 controles sin nombre accesible, 0 páginas con más de un `h1`, 0 errores de consola en la ejecución válida, y cola offline 1→0 sincronizada en ambos temas.
- **PWA:** service worker que solo precachea el shell estático y **nunca datos financieros**; manifest propio; página offline; registro progresivo. La cola de operaciones offline usa idempotencia por `offline_id` en el servidor.
- **Temas:** claro/oscuro con tokens, persistencia y `prefers-color-scheme`.

## 3. Límites de la evidencia

- **axe-core no está instalado** en `node_modules`; el arnés lo omite con un aviso. La afirmación "0 violaciones axe-core (114 análisis)" **no es reproducible** en este entorno.
- Solo se prueba **Chromium headless**; sin Firefox, WebKit, dispositivo físico ni lector de pantalla.
- `ui_check.mjs` **siempre sale con código 0** (no hay `process.exit`), y en una pasada con el servidor caído generó un informe "0 problemas" con 140 errores de consola. Puede dar falsos positivos.
- Sin pruebas de teclado, zoom 200 %, reflow, contraste medido por herramienta ni estados de carga/error.

## 4. Hallazgos

| ID | Sev | Hallazgo | Evidencia | Criterio de aceptación |
|---|---|---|---|---|
| OFF-01 | **P1** | La cola offline puede descartar una operación financiera sin confirmación: si la sesión expiró, el POST acaba en la página de login (200) y el cliente la borra como "confirmada"; si está bloqueada (401) o da 4xx, también se descarta. | `static/js/app.js:135-166`, `middleware.rs:43-86` | Solo descartar con confirmación explícita del servidor (JSON de éxito o conflicto de negocio); 401/redirect conserva el item y pide re-login |
| OFF-02 | P2 | La cola (nombres, montos, notas) vive en `localStorage` sin caducidad, sin vínculo al usuario y no se borra al cerrar sesión; puede sincronizarse bajo otra cuenta. | `app.js:82-98`; sin `removeItem` en el logout | Caducidad, borrado al cerrar sesión y clave ligada al usuario |
| OFF-03 | P2 | Errores internos de `/offline/sync/*` se devuelven como 400 y el cliente descarta la operación. | `routes/api.rs`, `app.js:151-155` | 5xx para errores internos; el cliente reintenta |
| A11Y-01 | P2 | Errores de formulario no asociados al campo: 0 `aria-invalid`, 1 `aria-describedby`. | Templates | `aria-invalid` + `aria-describedby` en todos los formularios |
| A11Y-02 | P2 | En `/bloqueo` el enlace "Cerrar sesión" es GET y `/logout` solo acepta POST → 405. | `templates/lock.html:42` vs `routes/mod.rs:268` | Formulario POST (o ruta GET segura) |
| A11Y-03 | P3 | Tablas sin `caption`/`scope`, algunos objetivos < 44 px, hoja inferior con `vh` (no `dvh`), flash de tema, botón de tema sin `aria-pressed`, versión del SW a mano, clases CSS no definidas. | Templates/CSS | Correcciones del design system |
| UI-01 | P3 | Arnés de UI sin código de salida, axe opcional y falsos positivos; documentación desactualizada (210 vs 282 capturas). | `scripts/ui_check.mjs` | Arnés que falle, axe obligatorio y cifras regeneradas |

## 5. Dictamen

El rediseño es **real y de calidad profesional**: mobile-first validado en lo esencial, design system consistente, PWA correctamente acotada y accesibilidad estática sólida con 282 capturas sin problemas detectables por el arnés. **No** puede declararse WCAG 2.2 AA cumplido: axe no es reproducible, faltan validaciones manuales (teclado, lector, zoom, dispositivo) y hay defectos concretos de asociación de errores y del ciclo de vida de la cola offline (OFF-01 P1). La validación en dispositivo físico y con lector de pantalla queda como intervención humana.
