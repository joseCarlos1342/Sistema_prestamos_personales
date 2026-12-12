# Dirección de diseño

## Concepto

**Norte creativo: «El libro mayor, hecho pantalla».**

La interfaz no es un dashboard administrativo genérico: es la consola de
operación diaria de un prestamista. La identidad viene de un libro mayor
contable: líneas finas, columnas alineadas, cifras tabulares, sellos de estado
y tinta sobre papel. Cada pantalla debe leerse como un estado financiero
correcto, no como una pila de tarjetas.

## Principios

1. **La cifra manda.** Importes en cifra tabular, alineados a la derecha,
   con jerarquía tipográfica clara; etiqueta arriba, valor abajo.
2. **Un solo acento.** Verde tinta para acción y estado activo; ámbar, rojo y
   azul solo con significado (mora, riesgo, información).
3. **Reglas antes que sombras.** La estructura se dibuja con hairlines y
   superficies, no con elevación decorativa.
4. **El estado se sella.** Estados como «sellos» tipográficos (texto + color +
   forma), nunca solo color.
5. **Móvil primero de verdad.** La operación frecuente (abonar, cobrar,
   consultar saldo) debe quedar a un pulgar de distancia.
6. **Denso pero legible.** Sin espacio desperdiciado ni tarjetas gigantes
   con cuatro datos.

## Referentes (principios, no copias)

- **Mercury / Stripe Dashboard**: jerarquía dinero-primero, tablas precisas,
  color funcional contenido.
- **Linear**: densidad disciplinada, navegación estable, microinteracciones
  rápidas y discretas.
- **Actual Budget / Firefly III**: lenguaje de libro contable, filas de
  movimiento, estados de cuenta.
- **Monarch Money**: resumen de cartera accionable y móvil.
- **Geist / Vercel Dashboard**: tipografía de sistema, bordes hairline,
  estados vacíos bien resueltos.

## Paleta

Estrategia contenida: neutros cálidos + un acento verde tinta.

- Claro: papel `#F4F3EF`, superficie `#FFFFFF`, tinta `#1A1D1B`,
  acento `#0E5B44`.
- Oscuro: fondo `#101312`, superficie `#171B19`, texto `#E8EBE9`,
  acento `#5ED4A8`.
- Semánticos: éxito verde, advertencia ámbar, peligro rojo, información azul.
- Barra lateral clara en tema claro y de tinta en oscuro; el bloque de saldo
  usa verde papel en claro y tinta en oscuro.

## Tipografía

- **Public Sans** (OFL, autoalojada, variable 100–900) para toda la interfaz.
- Cifras tabulares (`font-variant-numeric: tabular-nums`) en importes.
- Micro-etiquetas en mayúsculas con tracking amplio para encabezados de
  sección y sellos.
- Mono del sistema solo para códigos de respaldo y datos técnicos.

## Forma y movimiento

- Radios contenidos: 6/10/16 px; sin cápsulas salvo sellos pequeños.
- Sombras solo para capas flotantes (hoja del menú, diálogos).
- Movimiento 120–200 ms, respetando `prefers-reduced-motion`.
- Sin gradientes decorativos, sin glassmorphism, sin exceso de tarjetas.

## Shell

- **Escritorio (≥1024 px)**: barra lateral fija de 264 px con marca, búsqueda,
  navegación agrupada y cuenta; contenido en un panel de papel.
- **Móvil**: cabecera compacta + barra inferior de 5 destinos (Inicio,
  Cartera, Clientes, Abonar, Menú) y hoja inferior con búsqueda y accesos.

## Direction contract

Semilla de dirección: `4e3796ed` (modo operate, candidato asignado 6).

- **THESIS**: una consola de cartera que se lee como un estado financiero
  correcto; rechaza el muro de tarjetas de dashboard genérico.
- **OWN-WORLD**: papel cálido, tinta verde, hairlines, cifras tabulares,
  sellos tipográficos y barra lateral de tinta.
- **STORY**: el prestamista entiende su cartera, ve qué exige atención y
  registra un abono sin buscar entre menús.
- **FIRST VIEWPORT** (móvil): título de página y acciones en una franja;
  bloque de tinta con el saldo pendiente como cifra dominante; dos chips de
  estado; rejilla 2×2 de acciones rápidas; libro de cartera debajo.
- **FORM**: libro mayor operativo; posición 6 de 7 en la lista arraigada;
  la rejilla de dos columnas y la densidad contenida son su firma.
- **FINISH**: no revisado ni documentado es inacabado; el cierre incluye la
  revisión final, el veredicto, `DESIGN_SYSTEM.md` y las capturas reales.

