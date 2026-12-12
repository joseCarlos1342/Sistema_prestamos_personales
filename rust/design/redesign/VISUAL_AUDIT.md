# Auditoría visual inicial

Capturas base: `/tmp/opencode/ui-redesign/baseline-{light,dark}` (141 capturas
por tema, 31 pantallas, 320–1920 px, con datos sintéticos). Herramienta:
Puppeteer + Chromium real sobre el worktree de rediseño (puerto 18090).

## Hallazgos por severidad

### Alta

1. **Dashboard sin jerarquía.** Ocho tarjetas de métrica con el mismo peso;
   el saldo pendiente no domina y no hay acciones rápidas ni agrupación de
   «requiere atención». El `h1` es «Hola», no nombra la tarea.
2. **Acción principal enterrada en el detalle de préstamo.** En móvil,
   «Registrar abono» aparece después de los datos del préstamo; el usuario
   debe desplazarse para la operación más frecuente.
3. **Confirmación de abono sin previsualización visual.** La distribución
   (mora/interés/capital) es una lista de pares etiqueta-valor; no se
   entiende de un vistazo qué cambia ni cuál será el saldo resultante.
4. **Navegación de escritorio sobrecargada.** Siete enlaces + seis iconos en
   una sola barra; «Menú» duplica destinos ya visibles y la búsqueda vive
   dentro del menú.
5. **Historial de abonos con desbordamiento horizontal** en móvil: la tabla
   de 8 columnas solo deja ver 4 sin indicio de scroll.
6. **Operaciones destructivas con el mismo peso que las normales.** Anular y
   eliminar son botones rojos junto a formularios de consulta, sin separación
   de «operaciones excepcionales».

### Media

7. **Cartera como muro de tarjetas.** Importes sin alineación, estado «activo»
   en sello gris, sin acción por préstamo ni orden.
8. **Clientes en rejilla de baja densidad.** Tres columnas de tarjetas con
   cuatro datos; el riesgo «MEDIO» es un sello gris que no comunica.
9. **Login sin identidad.** Tarjeta aislada en una pantalla vacía, sin marca,
   sin contexto de seguridad y con mucho espacio muerto en móvil.
10. **Tipografía del sistema.** La pila depende del SO: jerarquía y cifras
    cambian entre dispositivos. Falta escala/ritmo de cifras tabulares.
11. **Estados vacíos planos.** Caja de texto sin icono ni acción siguiente.
12. **Filtros apilados a ancho completo** en móvil; el botón de envío ocupa
    una fila entera.

### Baja

13. **Hoja del menú móvil** como acordeón largo; sin accesos rápidos; el
    placeholder del buscador se corta a 375 px.
14. **Tema oscuro correcto pero plano**: mismo peso de superficies, sombras
    casi invisibles, acento teal muy saturado.
15. **Tablas** con cabecera sticky dentro del contenedor pero sin alineación
    numérica ni affordance de scroll.
16. **Página offline** reducida a una tarjeta genérica.

## Lo que se conserva

- Objetivos táctiles ≥ 44 px, foco visible, etiquetas y regiones ARIA.
- Navegación inferior móvil de cinco destinos y hoja de menú sin JS.
- Estructura semántica y formularios que funcionan sin JavaScript.
- Ambos temas derivados de tokens y persistencia de la preferencia.

Capturas antes/después por pantalla: `FINAL_REPORT.md`.
