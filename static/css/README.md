# Sistema de Diseño - PWA Gestión de Préstamos

## Arquitectura ITCSS + BEM

Este sistema de diseño implementa la metodología **ITCSS (Inverted Triangle CSS)** combinada con **BEM (Block Element Modifier)** para crear un sistema escalable y mantenible.

### 🏗️ Estructura de Carpetas

```
static/css/
├── app.css                 # Entry point principal
├── core/                   # Settings + Tools + Generic + Elements
│   ├── _variables.css      # Tokens de diseño
│   ├── _themes.css         # Sistema de temas + crisis states
│   ├── _reset.css          # Reset moderno
│   ├── _typography.css     # Sistema tipográfico
│   ├── _layout.css         # Objetos de layout
│   ├── _utilities.css      # Clases atómicas
│   └── _motion.css         # Transiciones y animaciones
├── components/             # Componentes UI
│   ├── buttons.css
│   ├── inputs.css
│   ├── forms.css
│   ├── cards.css
│   ├── tables.css
│   ├── alerts.css
│   ├── modals.css
│   ├── nav.css
│   ├── charts.css
│   └── badges.css
└── pages/                  # Estilos específicos por página
    └── index/
        └── index.css
```

## 🎨 Tokens de Diseño

### Colores Base
```css
--color-bg: #fff / #0e0f12 (dark)
--color-fg: #121216 / #f5f7fb (dark)
--color-surface: #f6f7fb / #17181c (dark)
--color-border: #e2e8f0 / #2a2d36 (dark)
```

### Crisis States (Sistema de Estados de Crisis)
- **Low** (`data-crisis="low"`): Estado normal - azul primario
- **Medium** (`data-crisis="medium"`): Precaución - naranja warning
- **High** (`data-crisis="high"`): Crítico - rojo danger

### Breakpoints Fluidos
- **sm**: 480px
- **md**: 768px  
- **lg**: 1024px
- **xl**: 1280px
- **2xl**: 1536px

### Tipografía Fluida
```css
--fs-300: clamp(0.875rem, 0.8rem + 0.3vw, 0.95rem)
--fs-400: clamp(1rem, 0.9rem + 0.4vw, 1.125rem)
--fs-700: clamp(1.5rem, 1.2rem + 1vw, 2rem)
```

## 🌓 Sistema de Temas

### Light/Dark Mode
```html
<html data-theme="light|dark">
```

### Crisis States
```html
<html data-crisis="low|medium|high">
```

### Auto-detección
```css
@media (prefers-color-scheme: dark) {
  :root:not([data-theme]) { /* dark defaults */ }
}
```

## 🧱 Metodología BEM

### Nomenclatura
- **Block**: `.component`
- **Element**: `.component__element`  
- **Modifier**: `.component--modifier`

### Ejemplos
```css
.btn { /* Block */ }
.btn__icon { /* Element */ }
.btn--primary { /* Modifier */ }
.btn--primary.btn--loading { /* Multiple modifiers */ }
```

## 📱 Responsive Design

### Mobile-First
```css
/* Base: móvil */
.component { }

/* Tablet+ */
@media (min-width: 768px) {
  .component { }
}

/* Desktop+ */
@media (min-width: 1024px) {
  .component { }
}
```

### Utilidades Responsive
```css
.mobile-hidden    /* display: none en móvil */
.desktop-hidden   /* display: none en desktop */
.md\:grid-2       /* grid-template-columns: repeat(2, 1fr) en md+ */
```

## ♿ Accesibilidad WCAG 2.2 AA

### Focus Management
```css
:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 2px;
}
```

### Touch Targets
- Mínimo 44px para elementos interactivos
- Espaciado adecuado entre elementos táctiles

### Color y Contraste
- Contraste AA+ en todos los temas
- No dependencia solo de color para información crítica

### Motion
```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
```

## ⚡ Performance

### CSS Crítico
- `app.css` contiene solo estilos críticos inline
- Páginas específicas cargan bajo demanda

### Bundle Strategy
```html
<!-- Crítico -->
<link rel="stylesheet" href="/static/css/app.css">

<!-- Por página -->
{% block page_css %}
<link rel="stylesheet" href="/static/css/pages/index/index.css">
{% endblock %}
```

### Tree Shaking
- Utilities solo incluyen lo necesario
- Componentes modulares

## 🔧 Uso del Sistema

### Crear Nueva Página

1. **Crear carpeta de página**:
```bash
mkdir static/css/pages/nueva-pagina/
```

2. **Crear archivo CSS**:
```css
/* static/css/pages/nueva-pagina/nueva-pagina.css */
.page-nueva-pagina {
  /* Scope para overrides específicos */
}
```

3. **Incluir en template**:
```html
{% extends "base.html" %}
{% block page_css %}
<link rel="stylesheet" href="{{ url_for('static', filename='css/pages/nueva-pagina/nueva-pagina.css') }}">
{% endblock %}
```

### Crear Componente

1. **Crear archivo en components/**
2. **Usar metodología BEM**
3. **Incluir variantes y estados**
4. **Agregar al app.css**

### Tokens Personalizados
```css
:root {
  --mi-token-custom: value;
}

.mi-componente {
  property: var(--mi-token-custom);
}
```

## 🎯 Convenciones

### Naming
- **Variables CSS**: `--prefix-property-variant`
- **Classes BEM**: `block__element--modifier`
- **Utilities**: `u-property-value` o directos como `flex`
- **JavaScript hooks**: `js-action` o `data-js="action"`

### File Organization
- Un componente = un archivo
- Imports ordenados según ITCSS
- Comentarios estructurados con `/* === */`

### Spacing Scale
```css
--space-1: 0.25rem;  /* 4px */
--space-2: 0.5rem;   /* 8px */
--space-3: 0.75rem;  /* 12px */
--space-4: 1rem;     /* 16px */
--space-6: 1.5rem;   /* 24px */
--space-8: 2rem;     /* 32px */
```

## 📊 Estados de Componentes

### Loading
```css
.component--loading {
  opacity: 0.6;
  pointer-events: none;
}
```

### Error
```css
.component--error {
  border-color: var(--color-danger);
  background-color: var(--color-danger-bg);
}
```

### Success  
```css
.component--success {
  border-color: var(--color-success);
  background-color: var(--color-success-bg);
}
```

## 🚀 PWA Integration

### Service Worker
- Cache del `app.css` en App Shell
- Estrategias diferenciadas por tipo de recurso
- Versionado automático de cache

### Manifest
- Colores alineados con tokens del sistema
- Shortcuts a funcionalidades críticas
- Iconos adaptativos y maskables

## 🔍 Debugging

### CSS Custom Properties Inspector
```js
// Console browser
getComputedStyle(document.documentElement).getPropertyValue('--color-primary')
```

### Theme Switcher (Debug)
```js
// Cambiar tema
document.documentElement.setAttribute('data-theme', 'dark');

// Cambiar crisis state  
document.documentElement.setAttribute('data-crisis', 'high');
```

### Responsive Testing
```css
.debug-grid {
  background-image: 
    linear-gradient(to right, rgba(255,0,0,0.1) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,0,0,0.1) 1px, transparent 1px);
  background-size: 20px 20px;
}
```

## 📈 Métricas y Lighthouse

### Objetivos
- **Performance**: ≥90
- **Accessibility**: ≥95  
- **Best Practices**: ≥90
- **SEO**: ≥90
- **PWA**: Installable

### CSS Performance
- **Critical path**: <14KB CSS crítico
- **Unused CSS**: <10%
- **Load time**: <200ms primer render

## 🔄 Migración y Compatibilidad

### Clases Legacy Soportadas
```css
/* Compatibilidad temporal */
.alerta-base { /* → .alert */ }
.card-info { /* → .card con variantes */ }
.tabla-prestamos { /* → .table */ }
```

### Breaking Changes
- Documentados en `CHANGELOG.md`
- Aliases temporales durante transición
- Scripts de migración automatizada

---

## 📝 Quick Reference

### Classes Más Usadas
```css
/* Layout */
.container, .grid, .flex, .stack

/* Spacing */  
.m-4, .p-6, .gap-4, .space-y-3

/* Typography */
.text-lg, .font-semibold, .text-muted

/* Components */
.btn, .btn--primary, .card, .alert--success

/* Utilities */
.sr-only, .truncate, .shadow-2, .rounded-lg
```

### Data Attributes
```html
data-theme="light|dark"
data-crisis="low|medium|high"  
data-js="action-name"
aria-expanded="true|false"
```

¡Sistema de diseño listo para escalar! 🎨✨