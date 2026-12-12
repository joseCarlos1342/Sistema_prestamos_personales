# Decisión del motor PDF

## Contexto

La versión Rust usaba `genpdf 0.2` (sobre `printpdf 0.3`) con un modelo muy
limitado: título, metadatos, filas etiqueta/valor y un total. No había tablas
con columnas reales, cabecera repetida, gráficos, bloques KPI ni control de
paginación. `printpdf 0.3` ya era dependencia directa del crate `app`.

## Candidatos evaluados

| Criterio | genpdf 0.2 | printpdf 0.3 | Typst |
|---|---|---|---|
| Composición editorial | Limitada (flujo lineal) | Manual, control total | Excelente |
| Tablas | `TableLayout` básico, sin estilos por celda | Primitivas vectoriales | Excelente |
| Cabecera repetida | No | Implementable por el compositor | Sí |
| Gráficos | No | Sí (líneas, formas) | Sí |
| Fuentes | Sí | Estándar + TTF embebidas | Sí |
| Documentos multipágina | Básico | Manual | Excelente |
| Dependencias | Pequeño | Pequeño (ya presente) | Muy grande (~centenares de crates) |
| Despliegue | Trivial | Trivial | Requiere fuentes y compilación pesada |
| Independencia de Python | Sí | Sí | Sí |
| Disponibilidad en este entorno | En caché | En caché | No en caché; red no garantizada |

## Evaluación

- **genpdf**: no permite alcanzar el nivel editorial pedido sin reimplementar
  tablas, cabeceras, gráficos y numeración; su capa añade una abstracción que
  habría que rodear constantemente.
- **Typst**: es la mejor herramienta pura de composición, pero implica una
  dependencia enorme, tiempos de compilación altos, gestión de fuentes en
  despliegue y no está disponible en el entorno sin red. El documento no
  necesita su potencia: necesita un lenguaje visual propio, consistente y
  testeable.
- **printpdf 0.3**: ya está en el árbol de dependencias, permite texto,
  formas, varias páginas, fuentes estándar o TTF, y da control exacto de la
  composición. La contrapartida es que el layout (flujo, saltos, tablas,
  cabeceras) lo construye el proyecto.

## Decisión

**Compositor propio sobre `printpdf 0.3`** en `loan-app::reports`, eliminando
`genpdf` y su servicio anterior.

Razones:

1. Es la única opción ligera que permite exactamente el diseño requerido:
   rejilla editorial, tablas con cabecera repetida, KPIs, gráficos vectoriales
   y numeración de páginas.
2. Cero dependencias nuevas de producción (solo `rusttype 0.8`, ya transitiva
   de printpdf, para medir texto).
3. Sin Python, sin Chromium y sin fuentes externas en despliegue.
4. El layout es código del proyecto: testeado con extracción de texto y
   ancho de línea verificado contra el PDF renderizado.
5. Archivos finales de 9–28 KB (frente a ~670 KB que producía la configuración
   por defecto de printpdf con el perfil ICC FOGRA39).

## Consecuencias

- El proyecto mantiene su propio motor de maquetación (`canvas.rs`,
  `components.rs`, `charts.rs`), cubierto por pruebas.
- `rusttype` se usa solo para medir texto con las métricas de Liberation Sans;
  el PDF usa fuentes estándar Helvetica con `WinAnsiEncoding`.
- Los caracteres fuera de WinAnsi se mapean a equivalentes seguros o `?`
  (`text::sanitize`): nunca se pierden en silencio sin aviso en el código.
