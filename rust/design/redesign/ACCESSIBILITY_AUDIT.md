# Auditoría de accesibilidad — WCAG 2.2 AA (V2)

## 1. Validación automatizada (`axe-core` sobre Chromium real)

- **Reglas ejecutadas**: `wcag2a`, `wcag2aa`, `wcag21aa`, `wcag22aa`.
- **Cobertura**: 33 rutas completas en escritorio (1440 px) y móvil (390 px), en ambos temas (`light` y `dark`).
- **Hallazgo detectado durante el desarrollo**: `nested-interactive` en `/abonar` (`<a>` dentro de `<summary>`). **Resuelto** moviendo el enlace `Ver detalle del préstamo` fuera de `<summary>`.
- **Resultado final**: **0 violaciones axe-core** en las 260 vistas evaluadas (claro + oscuro).

## 2. Comprobaciones estructurales y manuales

| Criterio WCAG 2.2 AA | Estado | Verificación aplicada |
|---|---|---|
| **Contraste (1.4.3 / 1.4.11)** | Cumplido | Texto principal >15:1, texto secundario >6.8:1, botón primario Cobalto `#1D4ED8` / `#2563EB` sobre blanco ≥5.1:1 en ambos temas (se eliminó el botón verde neón pastel en Dark Mode). |
| **Uso del color (1.4.1)** | Cumplido | Estados de mora, riesgo, vencimiento y alertas siempre combinan color + etiqueta explícita + indicador/icono. |
| **Navegación por teclado y foco (2.1.1 / 2.4.7)** | Cumplido | `:focus-visible` con anillo de `2px` de alto contraste, enlace «Saltar al contenido», paleta `Ctrl+K` navegable con `↑`/`↓`/`Enter`/`Esc`, hoja móvil cerrable con `Escape` y devolución de foco. |
| **Semántica y encabezados (1.3.1 / 2.4.6)** | Cumplido | Exactamente un `<h1>` por página (verificado automáticamente en 260 vistas), 0 IDs duplicados, 0 formularios anidados, 0 campos sin etiqueta, `<nav aria-label>` diferenciados y `<nav class="breadcrumb">` semántico. |
| **Gráficos accesibles (1.1.1)** | Cumplido | Todas las barras proporcionales SVG llevan `role="img"` + `aria-label` descriptivo y leyenda tabular textual paralela; barras de progreso nativas `<progress>` con `aria-label`. |
| **Movimiento reducido (2.3.3)** | Cumplido | `@media (prefers-reduced-motion: reduce)` desactiva transiciones y animaciones. |
| **Tamaño de objetivo (2.5.8)** | Cumplido | Objetivos ≥44 px en móvil y ≥34–40 px con separación en escritorio. |

## 3. Limitaciones honestas

- No se realizó prueba con usuarios reales con lectores de pantalla nativos (NVDA/VoiceOver/TalkBack); la verificación cubrió `axe-core` WCAG 2.2 AA, inspección manual de árbol semántico, atributos ARIA y navegación completa por teclado en Chromium.
