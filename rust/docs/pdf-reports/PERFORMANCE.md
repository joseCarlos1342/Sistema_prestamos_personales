# Rendimiento

Mediciones en este entorno (Linux, perfil debug, datos sintéticos). No se
declaran números que no se hayan medido.

## Tamaño de los documentos

| Documento | Tamaño | Páginas |
|---|---|---|
| Estado de cuenta | 15,3 KB | 1 |
| Comprobante (último) | 8,9 KB | 1 |
| Comprobante (histórico) | 8,9 KB | 1 |
| Resumen de cliente | 14,6 KB | 1 |
| Informe interno de cliente | 17,5 KB | 1 |
| Cartera (5 obligaciones) | 24,0 KB | 2 |
| Ejecutivo | 25,7 KB | 2 |
| Económico | 29,7 KB | 2 |
| Calendario | 14,5 KB | 1 |
| Simulación (12 cuotas) | 28,0 KB | 2 |

Fuentes estándar de PDF (sin incrustar), sin imágenes y sin perfil ICC: el
tamaño depende casi solo del texto y los gráficos vectoriales.

## Tiempo

- Generación de los 10 documentos por HTTP (incluye base de datos en memoria,
  login, siembra y dos pasadas de maquetación de cada PDF): **0,28 s**.
- Simulación con 360 cuotas (máximo permitido), dos pasadas completas de
  maquetación: **0,25 s** de ejecución del binario de pruebas en debug.

## Estrategia para volúmenes grandes

- **Cartera**: recorrido por lotes de 500 préstamos; los abonos de cada lote se
  cargan, se usan para calcular saldos y se liberan antes del lote siguiente.
  Máximo 50.000 obligaciones con error explícito por encima (no se trunca).
- **Informe de cliente**: paginación completa del cliente (500 por página),
  sin tope silencioso.
- **Consultas de abonos**: `entries_for_loans` consulta por bloques de 900
  identificadores para respetar el límite de variables de SQLite.
- La composición PDF se hace en memoria y en `spawn_blocking`
  (`with_db`), sin retener el lock de la base durante más de lo necesario:
  los modelos se construyen dentro del cierre y el PDF se renderiza después,
  fuera del lock.

## No medido

- Cartera de 50.000 obligaciones (RSS, tiempo, tamaño del PDF). El diseño está
  preparado (procesado por lotes y límite explícito) pero no se ejecutó a esa
  escala.
- Concurrencia bajo múltiples descargas simultáneas.
