---
name: Sistema de Gestión de Préstamos
description: Centro de control financiero para operar una cartera de préstamos personales.
colors:
  primary: "#2b6cb0"
  primary-hover: "#2c5aa0"
  accent: "#8b5cf6"
  success: "#10b981"
  warning: "#f59e0b"
  danger: "#ef4444"
  info: "#3b82f6"
  white: "#ffffff"
  ink: "#121216"
  surface: "#f6f7fb"
  border: "#e2e8f0"
  muted: "#64748b"
  dark-bg: "#0a0b0d"
  dark-surface: "#1a1d23"
  dark-ink: "#e4e6ea"
  dark-primary: "#60a5fa"
  dark-accent: "#a78bfa"
typography:
  display:
    fontFamily: "Space Grotesk, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(1.75rem, 1.3rem + 1.5vw, 2.5rem)"
    fontWeight: 700
    lineHeight: 1.2
  headline:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(1.5rem, 1.2rem + 1vw, 2rem)"
    fontWeight: 800
    lineHeight: 1.2
  title:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(1.25rem, 1.1rem + 0.6vw, 1.5rem)"
    fontWeight: 600
    lineHeight: 1.2
  body:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "clamp(1rem, 0.9rem + 0.4vw, 1.125rem)"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(0.875rem, 0.8rem + 0.3vw, 0.95rem)"
    fontWeight: 500
    lineHeight: 1.2
  mono:
    fontFamily: "ui-monospace, Menlo, Monaco, Cascadia Code, monospace"
    fontSize: "clamp(1.125rem, 1rem + 0.5vw, 1.25rem)"
    fontWeight: 700
    lineHeight: 1
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "16px"
  2xl: "20px"
  full: "9999px"
spacing:
  unit: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.success}"
    textColor: "{colors.white}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "12px 20px"
    height: "44px"
  button-secondary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "12px 20px"
    height: "44px"
  input:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "12px"
    height: "44px"
  card:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "20px 24px"
  navigation:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "16px 24px"
---

# Design System: Sistema de Gestión de Préstamos

## Overview

**Creative North Star: "Centro de control financiero"**

La interfaz existente está construida para operar una cartera, no para presentar una campaña. Su lenguaje visual combina una base clara y funcional con un modo oscuro equivalente, usando color y profundidad para hacer visibles las acciones, los estados de riesgo y los resultados financieros.

El tono es preciso y operativo. Las superficies, tarjetas, formularios y navegación crean una consola modular; los gradientes, sombras y microinteracciones aportan acabado sin cambiar la prioridad de los datos. La identidad se adapta al contexto mediante temas claro/oscuro y estados de crisis bajo, medio y alto.

**Key Characteristics:**
- Azul de confianza para la operación principal.
- Violeta como acento de énfasis y métricas destacadas.
- Verde, ámbar, rojo y azul para estados semánticos.
- Controles táctiles, redondeados y con estados de foco visibles.
- Navegación lateral en escritorio y navegación compacta en móvil.

## Colors

La paleta combina azules confiables con acentos violetas y señales semánticas; los neutros mantienen legibles los datos en los dos temas.

### Primary
- **Azul de operación** (`{colors.primary}`): Acción principal, enlaces activos y elementos de navegación.
- **Azul de interacción** (`{colors.primary-hover}`): Estado hover y variación profunda del azul operativo.

### Secondary
- **Violeta de énfasis** (`{colors.accent}`): KPIs, foco contextual y acciones de acento.

### Tertiary
- **Verde de resultado** (`{colors.success}`): Confirmaciones, pagos y acciones de registro.
- **Ámbar de advertencia** (`{colors.warning}`): Precaución, vencimientos y atención intermedia.
- **Rojo de riesgo** (`{colors.danger}`): Errores, estados críticos y acciones destructivas.
- **Azul informativo** (`{colors.info}`): Ayuda, información y atención de baja urgencia.

### Neutral
- **Blanco de superficie** (`{colors.white}`): Fondo de tarjetas, navegación y campos en tema claro.
- **Tinta principal** (`{colors.ink}`): Texto principal en tema claro.
- **Superficie fría** (`{colors.surface}`): Fondo alternativo y áreas de agrupación.
- **Borde pizarra** (`{colors.border}`): Separadores y contornos discretos.
- **Texto atenuado** (`{colors.muted}`): Metadatos, ayuda y contenido secundario.
- **Fondo nocturno** (`{colors.dark-bg}`): Fondo base del tema oscuro.
- **Superficie nocturna** (`{colors.dark-surface}`): Tarjetas y contenedores en tema oscuro.

### Named Rules
**The Semantic Signal Rule.** El color debe comunicar una acción, estado o prioridad financiera; no sustituir la jerarquía de contenido.

## Typography

**Display Font:** Space Grotesk (with `ui-sans-serif`, `system-ui` fallbacks)

**Body Font:** `ui-sans-serif`, `system-ui`, `-apple-system`, `Segoe UI`, Roboto

**Label/Mono Font:** La interfaz carga Material Symbols Outlined para iconos; los importes y números destacados usan una pila monoespaciada.

**Character:** La tipografía prioriza lectura rápida y densidad controlada. Space Grotesk aporta la firma visible de marca en encabezados y navegación; el cuerpo conserva una pila sans del sistema y algunas superficies existentes usan Inter como excepción local.

### Hierarchy
- **Display** (700, `clamp(1.75rem, 1.3rem + 1.5vw, 2.5rem)`, 1.2): Encabezados destacados y títulos de superficie.
- **Headline** (800, `clamp(1.5rem, 1.2rem + 1vw, 2rem)`, 1.2): Títulos principales de página.
- **Title** (600, `clamp(1.25rem, 1.1rem + 0.6vw, 1.5rem)`, 1.2): Títulos de tarjetas y secciones.
- **Body** (400, `clamp(1rem, 0.9rem + 0.4vw, 1.125rem)`, 1.5): Datos descriptivos y contenido de formularios.
- **Label** (500, `clamp(0.875rem, 0.8rem + 0.3vw, 0.95rem)`, 1.2): Labels, controles y metadatos.
- **Número destacado** (700, escala `fs-700`, 1): KPIs, saldos e importes financieros.

### Named Rules
**The Numeric Clarity Rule.** Los valores monetarios y KPIs deben conservar contraste, peso y alineación suficientes para escanearlos rápidamente.

## Layout

El sistema es mobile-first y usa un contenedor fluido con máximos de 640, 768, 1024, 1280 y 1536px. La unidad base de ritmo es 4px; los espacios recurrentes son 8, 12, 16, 20, 24, 32, 48 y 64px. Las composiciones usan CSS Grid y Flexbox con gaps del mismo ritmo.

Los breakpoints observados son 480px, 768px, 1024px, 1280px y 1536px. En escritorio (desde 1024px), la aplicación usa una sidebar de 280px que puede colapsar a 80px; en móvil, la sidebar se oculta y la navegación pasa a header y controles compactos. Los formularios de dos columnas se apilan debajo de 768px y las acciones pasan a una columna debajo de 480px.

## Elevation & Depth

La profundidad es híbrida: bordes y capas tonales estructuran la pantalla, mientras las sombras elevan tarjetas y estados interactivos. El tema oscuro incrementa la opacidad de las sombras y usa superficies escalonadas; los gradientes y brillos aparecen como tratamientos de navegación, acciones y fondos contextuales.

### Shadow Vocabulary
- **Base** (`0 1px 3px rgba(0, 0, 0, 0.1), 0 1px 2px rgba(0, 0, 0, 0.06)`): Tarjetas y controles en reposo.
- **Intermedia** (`0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06)`): Hover y elementos ligeramente elevados.
- **Alta** (`0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05)`): Navegación, tarjetas elevadas y overlays.
- **Interior** (`inset 0 2px 4px 0 rgba(0, 0, 0, 0.06)`): Profundidad interna de campos y superficies.

### Named Rules
**The Layered Surface Rule.** La elevación debe reforzar la relación entre contexto, contenido y acción; no convertir cada bloque en una isla.

## Shapes

La forma es redondeada y accesible al tacto. Los botones principales son cápsulas (`9999px`); los inputs usan radios contenidos (`8px`), las tarjetas radios medios (`12px`) y los contenedores premium pueden subir a 16 o 20px. Los bordes son finos y pizarra en claro, con equivalentes de baja opacidad en oscuro. Avatares, indicadores y botones de icono usan círculos.

## Components

### Buttons
- **Character:** Táctiles y directos, con una acción visualmente inequívoca.
- **Shape:** Cápsula completa (`9999px`) en acciones principales y secundarias; filtros pueden usar `8px`.
- **Primary:** Verde semántico con gradiente de `#10b981` a `#059669`, texto blanco, peso 700, padding 12px 20px y altura mínima de 44px.
- **Secondary:** Azul de operación con gradiente de `var(--color-primary)` a `var(--color-primary-hover)`, texto blanco y altura mínima de 44px.
- **Hover / Focus:** Elevación leve de 1px, sombra de color controlada y anillo `2px` con offset `2px` en `:focus-visible`.

### Cards / Containers
- **Character:** Módulos de información con separación interna generosa y jerarquía visible.
- **Corner Style:** `12px` por defecto; `8px` en la variante compacta y hasta `16px` en superficies grandes.
- **Background:** Blanco y superficies frías en claro; superficies `#1a1d23` y `#242830` en oscuro.
- **Shadow Strategy:** `shadow-1` en reposo, `shadow-2` en hover y `shadow-3`/`shadow-4` para variantes elevadas.
- **Border:** `1px solid var(--color-border)`; variante bordered usa `2px`.
- **Internal Padding:** 20px en bloques compactos, 24px en cuerpo y 32px en variantes grandes.

### Inputs / Fields
- **Style:** Fondo de input del tema, borde de 1px, radio `8px`, padding de 12px y altura mínima de 44px.
- **Focus:** Sin outline nativo; borde de acento y anillo de `3px` con `var(--color-focus-ring)`.
- **Error / Disabled:** Rojo semántico y fondo de error para errores; opacidad reducida y superficie alternativa para disabled/readonly.

### Navigation
- **Style:** Header móvil con superficie translúcida y barra inferior de acento; sidebar de 280px en escritorio que colapsa a 80px.
- **Typography:** Labels de peso 500; marca en Space Grotesk de peso 700.
- **Default / Hover / Active:** Texto de tinta, fondo hover sutil, y acento con fondo semántico para la página activa.
- **Mobile treatment:** Controles circulares de 40px, header compacto y navegación inferior cuando está disponible.

## Do's and Don'ts

### Do:
- **Do** usar los roles semánticos azul, violeta, verde, ámbar, rojo e informativo según su función existente.
- **Do** conservar los modos `data-theme="light"` y `data-theme="dark"` como dos expresiones del mismo sistema.
- **Do** mantener controles interactivos con objetivos mínimos cercanos a 44px.
- **Do** respetar `prefers-reduced-motion` y eliminar desplazamientos o transiciones innecesarias cuando el usuario lo solicita.
- **Do** mantener el ritmo basado en múltiplos de 4px y las adaptaciones bajo 768px y 480px.

### Don't:
- **Don't** introducir colores decorativos que contradigan los estados financieros semánticos.
- **Don't** reemplazar la jerarquía de datos por gradientes, brillos o sombras más intensos.
- **Don't** crear una tercera familia tipográfica sin justificar su relación con Space Grotesk y la pila sans existente.
- **Don't** perder la navegación móvil, la legibilidad de importes o los estados de foco al ajustar una superficie.
