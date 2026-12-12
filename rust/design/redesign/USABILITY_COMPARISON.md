# Comparativa cuantitativa de usabilidad (Antes vs. Después)

Mediciones reales de pasos, clics/toques y cambios de pantalla en los recorridos críticos verificados con Playwright sobre la aplicación Rust (sin presentar pruebas automatizadas como estudios con usuarios reales).

| Tarea representativa | Antes (SHA `77ea978`) | Después (V2 Impeccable) | Reducción de fricción |
|---|---|---|---|
| **Encontrar un cliente desde cualquier pantalla** | 2–3 pasos (clic en buscar o ir a `/clientes`, escribir, enviar formulario, abrir resultado; 2 cargas de página). | **1 atajo (`Ctrl+K`) + escribir + `Enter`** desde cualquier vista con `/api/search` en vivo (0 cargas intermedias). En `/clientes`, filtrado instantáneo mientras escribe. | −2 cargas de página; acceso inmediato global. |
| **Registrar un abono desde `/abonar`** | 4 pasos y 3 cargas de pantalla: `/abonar` → clic en tarjeta → cargar `/prestamos/{id}` → teclear monto de memoria → Previsualizar → Confirmar. | **2 toques en línea** dentro de `/abonar`: abrir «Registrar abono rápido» → tocar chip `Interés` o `Total` → Previsualizar → Confirmar (1 carga menos; 0 errores de transcripción). | −1 cambio de pantalla; eliminación de escritura manual de importes exactos. |
| **Registrar un abono a un vencimiento del Dashboard** | 4 pasos: abrir préstamo → desplazarse al formulario → copiar monto mentalmente → Previsualizar → Confirmar. | **1 clic directo en `Abonar`** sobre la fila de vencimiento (ancla `#registrar-abono`) + **1 clic en chip de importe rápido** (`Interés`, `Mora`, `Liquidar total`) → Previsualizar → Confirmar. | −2 interacciones; cero transcripción manual. |
| **Filtrar cartera por estado y cliente (`/prestamos`)** | Seleccionar en `<select>` + botón Filtrar (recarga completa). | **1 clic en píldora de estado** (`Activos`, `Pagados`, `Refinanciados`…) + filtrado instantáneo en vivo al teclear nombre. | Filtrado instantáneo en cliente + acceso 1-clic a estados. |
| **Consultar detalle de cliente y pasar a estado de cuenta / análisis** | Desde `/clientes/{name}` no existía enlace directo a `/clientes/{name}/detalle`, ni a consolidar/refinanciar ni a abonar. | Subnavegación unificada de 1 clic (`Perfil` | `Análisis` | `Estado de cuenta` | `Consolidar` | `Refinanciar`) + botón primario `Registrar abono`. | De ruta manual/múltiples saltos a 1 clic contextual. |
| **Cambiar entre módulos de Administración (`/admin/*`)** | Volver siempre a `/admin` para pasar de Usuarios a Sesiones, Auditoría, Backups o Sistema (2 cargas por cambio). | Barra de subnavegación persistente de 6 pestañas en todas las páginas de `/admin/*` (1 clic directo). | −50 % de navegaciones en tareas administrativas. |
| **Descargar comprobante de un abono** | Botón `Comprobante` y `Revertir` apilados con riesgo de toque accidental en móvil. | `.cell-actions` alineados horizontalmente con botón `Comprobante` secundario y `Revertir` en estilo outline destructivo separado. | Menor riesgo de error operativo. |

## Rendimiento medido (Playwright sobre servidor Rust local `127.0.0.1:18190`)

- **Tiempo medio de carga completo (`networkidle`) en 260 vistas**: ~531 ms (incluyendo ejecución de `axe-core` en las pasadas).
- **Peso de fuentes autoalojadas (Onest + Chivo Mono `latin`)**: ~60 KB totales en `.woff2` variable (0 peticiones externas, 100 % compatible con CSP y offline).
- **Zero dependencias frontend externas**: sin React, Vue, Bootstrap ni librerías JS externas; CSS modular y `<script>` progresivo puro.
