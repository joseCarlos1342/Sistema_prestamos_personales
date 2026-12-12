# Auditoría visual

Método: se generaron muestras reales por HTTP con datos sintéticos
(`PDF_SAMPLE_DIR=/tmp/opencode/pdf-samples cargo test -p loan-web --test http
pdf_samples_are_valid`), se rasterizaron todas las páginas con
`pdftoppm -r 110` y se inspeccionaron una por una. Se verificaron también las
coordenadas reales del texto con `pdftotext -bbox` cuando hubo duda de
desbordes.

## Documentos inspeccionados

Los 10 documentos del sistema: estado de cuenta, comprobante (reciente e
histórico), resumen de cliente, informe interno de cliente, cartera, ejecutivo,
económico, calendario y simulación. Todas sus páginas fueron revisadas tras la
última corrección.

## Defectos encontrados y corregidos

| Documento | Defecto | Corrección |
|---|---|---|
| Todos | El texto desbordaba el margen derecho (~12 %) | `rusttype::Scale` se interpreta sobre la altura de píxel, no sobre el em: se corrige la escala con `(ascendente − descendente) / units_per_em`; prueba de regresión contra el ancho real del PDF |
| Todos | Secciones huérfanas al final de página (título sin su gráfico) | `section_keep`: la sección exige espacio para el bloque que la sigue |
| Todos | El PDF pesaba ~670 KB | Conformidad mínima de printpdf: sin perfil ICC FOGRA39 → 9–30 KB |
| Comprobante | El tipo de abono se superponía al valor grande | Reubicación del bloque y altura ajustada |
| Comprobante | Tres tarjetas KPI ocupaban solo 3/4 del ancho | La rejilla usa el número real de tarjetas |
| Estado de cuenta | Las notas se comprimían dentro de una columna estrecha, creando filas gigantes | Nuevo tipo de fila `Note` a todo el ancho |
| Estado de cuenta | Segunda página casi vacía con una nota sola | La nota explicativa se movió antes de la tabla |
| Estado de cuenta | Faltaban días de atraso | Añadidos a las condiciones |
| Cliente externo | La mora ($146.914,38) se partía en dos líneas | Anchos de columna dimensionados para el peor valor monetario |
| Cliente interno | El subtítulo de dos líneas se superponía con la línea meta | El bloque de título avanza según las líneas reales envueltas |
| Cliente interno | Justificación del límite truncada | Se muestra a todo el ancho como párrafo |
| Cliente interno | Nota final sola en la segunda página | La nota de confidencialidad va al inicio |
| Cartera | Importes y fechas partidos en dos líneas | Rebalanceo de columnas con anchos mínimos |
| Cartera | La barra de distribución usaba conteos y la tabla importes (porcentajes incoherentes) | Ambas usan saldo; si no hay saldo, conteos |
| Cartera | Cliente con saldo cero en concentración | Se filtran saldos no positivos |
| Cartera | "Al día" se pintaba en rojo en la antigüedad | Color semántico por rango (verde/ámbar/rojo) |
| Ejecutivo | Los meses del gráfico salían en orden inverso | Orden cronológico |
| Económico | Faltaban ingresos, egresos y flujo neto en la sección de flujo | Añadidos como KPIs |
| Calendario | La proyección semanal salía vacía con obligaciones vencidas | Lo vencido se agrega por obligación (cuotas, esperado, mora, saldo) y las semanas muestran solo el futuro |
| Calendario | La cabecera "Cuota" se partía | Columna ampliada |

## Iteraciones

Se realizaron cuatro ciclos completos generar → rasterizar → inspeccionar →
corregir → regenerar. Cada página del estado final fue revisada.

## Pendiente

- Documentos con cientos de páginas (cartera muy grande): no se inspeccionó a
  esa escala por falta de un conjunto de datos sintético masivo.
- Comparación lado a lado con los PDF históricos de Python: el sistema Python
  no se ejecutó en esta tarea (solo lectura del código y plantillas).
