# Rendimiento y tamaños de archivo

## Arquitectura de concurrencia

- **Runtime compartido (`OnceLock`)**: la librería estándar de Typst 0.15, el
  `FontBook` (`Onest-Variable.ttf` + `ChivoMono-Variable.ttf`) y las 16
  plantillas preparseadas se inicializan una sola vez por proceso (~2,5 ms).
- **No bloqueo de Tokio**: toda compilación y exportación PDF se ejecuta en
  `tokio::task::spawn_blocking`, después de liberar el candado de SQLite.
- **Subsetting automático de fuentes**: `typst-pdf` embebe únicamente los
  glifos usados en cada documento, manteniendo archivos ligeros para WhatsApp
  y correo electrónico.

## Mediciones reales (perfil `debug`, sin optimizaciones)

| Documento | Páginas | Tamaño PDF |
|---|---|---|
| `01-estado-cuenta.pdf` | 1 | 67,6 KB |
| `02-comprobante-ultimo.pdf` | 1 | 51,8 KB |
| `03-comprobante-historico.pdf` | 1 | 50,5 KB |
| `04-cliente-externo.pdf` | 1 | 73,1 KB |
| `05-cliente-interno.pdf` | 2 | 77,5 KB |
| `06-cartera.pdf` | 2 | 93,3 KB |
| `07-informe-ejecutivo.pdf` | 2 | 88,7 KB |
| `08-informe-economico.pdf` | 2 | 88,4 KB |
| `09-calendario.pdf` | 2 | 71,7 KB |
| `10-simulacion-lineal.pdf` (12 cuotas) | 2 | 81,2 KB |
| `11-simulacion-frances.pdf` (18 cuotas) | 2 | 91,1 KB |
| `12-cartera-filtrada.pdf` | 2 | 81,5 KB |
| `13-actividad-financiera.pdf` | 1 | 76,5 KB |
| `14-informe-riesgo.pdf` | 1 | 65,7 KB |
| `15-propuesta-refinanciamiento.pdf` | 1 | 52,8 KB |
| `16-propuesta-consolidacion.pdf` | 1 | 59,1 KB |
| `17-comprobante-consolidacion.pdf` | 1 | 50,5 KB |

- Suite HTTP completa (creación de BD sintética + 5 préstamos + 5 abonos +
  consolidación + generación y parseo de **17 PDFs**): **2,75 s** totales en
  modo `debug` (~160 ms/PDF promedio; en `--release` < 30 ms/PDF).
- Simulación extrema de **360 cuotas** (11 páginas): ~1,1 s en `debug`,
  paginación determinista sin errores de memoria.
- Cartera grande: recorrido por lotes de 500 préstamos liberando abonos entre
  lotes y límite explícito de 50.000 obligaciones (`400 Bad Request` si se
  excede; nunca truncamiento silencioso).
