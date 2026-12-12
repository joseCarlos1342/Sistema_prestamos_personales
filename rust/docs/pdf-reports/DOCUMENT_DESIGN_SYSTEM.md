# Design System documental

Sistema visual propio de los PDF: no es una captura de la aplicación, sino una
composición editorial pensada para imprimir y compartir.

## Página y retícula

- **Tamaño**: carta (215,9 × 279,4 mm), contexto colombiano. Sin horizontal:
  ninguna tabla actual lo justifica.
- **Márgenes**: 16 mm lateral, 17 mm superior e inferior.
- **Área de contenido**: 183,9 mm de ancho.
- **Rejilla**: flujo vertical de una columna; tablas con anchos de columna
  fijos que suman exactamente el ancho útil.
- **Multipágina**: cabecera y pie se repiten; la tabla repite su cabecera en
  cada página; los totales no quedan aislados (se exige espacio para el total
  junto a la última fila de datos).

## Paleta

| Token | Hex | Uso |
|---|---|---|
| Brand | `#0F766E` | acento, cifras clave, barras de sección |
| Brand deep | `#0D4A45` | títulos de sección y totales |
| Ink | `#0F172A` | títulos y valores |
| Body | `#334155` | texto de cuerpo |
| Muted | `#64748B` | texto secundario, notas |
| Border | `#D6DDE6` | separadores y bordes de tarjetas |
| Surface | `#F6F8FA` | fondos suaves, filas alternas, notas |
| Header fill | `#EEF3F3` | cabecera de tabla |
| Success | `#157F4B` | positivo, pagado, recuperado |
| Warning | `#8A5300` | atención, interés, pendiente |
| Danger | `#B3261E` | mora, vencido, riesgo |
| Info | `#1D4ED8` | notas informativas |

Regla de accesibilidad: **el color nunca es la única señal**. Todo estado lleva
su etiqueta textual ("Vencido", "Al día", "Pagado"). Los documentos se
verifican en escala de grises.

## Tipografía

- Familia única: Helvetica estándar de PDF (Regular, Bold, Italic,
  BoldItalic), con métricas de medición de Liberation Sans embebida en el
  binario. Resultado: archivos pequeños, sin fuentes incrustadas y con
  cobertura completa del español (WinAnsi).
- Escala (pt): título 20 · subtítulo 10,5 · sección 11,5 · encabezado 9,5 ·
  cuerpo 9 · tabla 7,8 · pequeño 7,6 · micro 6,8 · KPI 14.
- Interlineado: 1,38 em en cuerpo; 1,28 em en tablas; 1,4 em en notas.
- Cifras monetarias alineadas a la derecha y con separadores es-CO
  (`$1.234.567,89`); nunca se parte un valor monetario entre líneas (anchos de
  columna dimensionados para el peor caso).

## Componentes

1. **Bloque de título**: kicker en mayúsculas, título, subtítulo, meta
   (fecha/corte/estado) y regla de acento de 1,2 mm.
2. **Sección numerada**: número en brand + título + regla fina; puede exigir
   espacio para el contenido siguiente (evita títulos huérfanos).
3. **Tarjetas KPI**: borde suave, barra de acento semántica, etiqueta en
   mayúsculas, valor grande y nota breve.
4. **Rejilla de definiciones**: pares etiqueta/valor en 2–3 columnas para
   condiciones del préstamo u operación.
5. **Tabla**: cabecera con fondo, filas alternas, fila de total con borde
   superior de acento, alineación por tipo, cabecera repetida por página.
6. **Nota**: bloque con barra de acento y título (informativa, advertencia,
   legal, éxito).
7. **Banda de total**: etiqueta, detalle y cifra destacada.
8. **Leyenda**: muestra de color + etiqueta.
9. **Líneas de firma**: dos columnas con etiqueta.
10. **Gráficos vectoriales**: barras horizontales con valor, línea de evolución
    con eje y etiquetas, barra de participación 100 % con leyenda.

## Cabecera y pie

- Cabecera: marca a la izquierda, nombre del documento a la derecha, regla.
- Pie: referencia + fecha de generación a la izquierda; `Página X de Y` a la
  derecha. El total se conoce por una primera pasada de maquetación.

## Reglas editoriales

- Sin portadas en documentos cortos; el bloque de título hace de portada.
- Sin decoración sin función; sin gráficos sin pregunta que responder.
- Fechas `dd/mm/aaaa` en tablas y `31 de enero de 2024` en portadas.
- Se distingue fecha de corte, fecha de operación y fecha de generación.
- Documentos externos sin datos internos (riesgo, puntaje, notas privadas).
- Nunca se presenta una cifra no disponible: se omite o se marca `—` con su
  explicación.
