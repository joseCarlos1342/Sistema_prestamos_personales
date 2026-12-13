# Decisión técnica del motor PDF

## Contexto y diagnóstico

La primera iteración en Rust reemplazó `genpdf` por un compositor manual sobre
`printpdf 0.3` + `rusttype 0.8` (~2.400 líneas de aritmética de coordenadas).
La auditoría visual sobre las muestras base evidenció límites estructurales:

- Tipografía limitada a Helvetica estándar de PDF (sin fuentes corporativas
  `Onest` / `Chivo Mono` ni números tabulares `tnum`).
- Desalineación entre cabeceras y columnas numéricas y franjas grises sobrantes
  cuando la suma manual de anchos no cubría el margen útil.
- Sin bordes redondeados, tarjetas con altura sincronizada, píldoras de estado
  ni gráficos vectoriales ricos con texto nativo.
- `printpdf 0.3` arrastraba `lopdf` al binario de producción (`RUSTSEC-2026-0187`).

## Comparativa evaluada

| Criterio | `printpdf 0.3` manual | `typst 0.15` + `typst-pdf 0.15` | Chromium / WeasyPrint |
|---|---|---|---|
| Calidad editorial y tipográfica | Básica (coordenadas manuales) | Excelente (layout declarativo, `tnum`, kerning) | Buena, pero orientado a web |
| Tablas multipágina y totales | Complejo y propenso a desbordes | Nativo (`table.header(repeat: true)`, `sticky`) | Frágil en saltos de página |
| Fuentes embebidas (`Onest` + `Chivo Mono`) | Manual / binarios grandes | Automático con subsetting (~50–93 KB/PDF) | Pesado |
| Gráficos vectoriales | Primitivas rudimentarias | Vectoriales nativos con tipografía real | Requiere JS/SVG externo |
| Independencia de Python y navegador | Sí | **Sí (100 % Rust nativo)** | No |
| Seguridad | Arrastraba `RUSTSEC-2026-0187` | Sandboxed sin FS/red; entrada JSON pura | Superficie enorme |
| Licencias (`cargo deny`) | Compatibles | **100 % compatibles (MIT/Apache-2.0/BSD)** | N/A |

## Decisión adoptada

Se adopta **`typst 0.15` + `typst-layout 0.15` + `typst-pdf 0.15`** como motor
documental único en `crates/app`:

1. **Sandboxed**: `DocumentWorld` solo resuelve plantillas estáticas embebidas
   en el binario (`include_str!`) y un único archivo virtual `/data.json`.
   Nunca accede a disco ni red.
2. **Cero inyección de marcado**: los datos de usuario se serializan con
   `serde_json` y se leen con `json("/data.json")`, nunca se interpolan como
   código Typst.
3. **Runtime compartido (`OnceLock`)**: la librería estándar, fuentes y
   plantillas se inicializan una sola vez; la generación corre en
   `tokio::task::spawn_blocking` tras liberar el candado de SQLite.
4. **Seguridad (`deny.toml`)**: se elimina `printpdf 0.3` (`RUSTSEC-2026-0187`
   desaparece del binario). Los avisos transitivos `RUSTSEC-2026-0194` y
   `RUSTSEC-2026-0195` (`quick-xml 0.38`) se documentan explícitamente porque
   el motor nunca parsea XML/SVG externo.
