# 🎨 Plan de Refactorización CSS

> **Objetivo:** Eliminar duplicación, unificar componentes y reducir ~60% del CSS manteniendo los diseños actuales.  
> **Método:** Refactorización guiada con páginas piloto.  
> **Resultado esperado:** CSS más limpio, mantenible y con mejor rendimiento.  
> **Fuentes:** Análisis del proyecto, mejores prácticas CSS, Context7 ✅

---

## 📊 Diagnóstico Actual

### Estadísticas

| Métrica                  | Valor Actual | Objetivo         |
| ------------------------ | ------------ | ---------------- |
| Total líneas CSS         | 59,732       | ~20,000          |
| Tamaño total             | 1.5 MB       | ~400 KB          |
| Archivos en `/pages`     | 42           | 42 (más ligeros) |
| `display: flex` repetido | 718+ veces   | ~200             |
| Variables hardcodeadas   | Cientos      | 0                |

### Problema Principal

Cada página define sus propias variables y redefine componentes que ya existen en `/core` y `/components`.

| Página                  | Define                          | Ya existe en                   |
| ----------------------- | ------------------------------- | ------------------------------ |
| `index.css`             | `:root { --color-primary-new }` | `_variables.css`               |
| `index.css`             | `.btn`, `.btn-primary`          | `buttons.css`                  |
| `clientes_avanzado.css` | `:root { --premium-* }`         | `_variables.css`               |
| `clientes_avanzado.css` | `.stat-card`                    | Similar a `.summary-card`      |
| Múltiples páginas       | `.filters-container`            | Debería estar en `components/` |

### Modelo a Seguir ✅

`flujo_caja_inicio.css` **es el mejor ejemplo** - usa correctamente:

- Variables globales (`var(--space-4)`, `var(--color-fg)`)
- No redefine `:root`
- Clases específicas de página con prefijo (`cashflow-page__*`)
- Metodología BEM

---

## 🎯 Estrategia de Refactorización

### Fase 1: Crear Componentes Unificados

| Componente      | Archivo Nuevo                | Unifica                                        |
| --------------- | ---------------------------- | ---------------------------------------------- |
| **Page Header** | `components/page-header.css` | Headers de todas las páginas                   |
| **Stats Cards** | `components/stat-cards.css`  | `.summary-card`, `.stat-card`, `.cashflow-kpi` |
| **Filters**     | `components/filters.css`     | `.filters-container`, `.mobile-filters-drawer` |

### Fase 2: Mapeo de Variables

| Variable local             | →   | Variable global   |
| -------------------------- | --- | ----------------- |
| `--color-primary-new`      | →   | `--color-accent`  |
| `--premium-primary`        | →   | `--color-accent`  |
| `--premium-surface`        | →   | `--color-card-bg` |
| `--premium-border`         | →   | `--color-border`  |
| `--premium-text-main`      | →   | `--color-fg`      |
| `--premium-text-secondary` | →   | `--color-muted`   |
| `--card-radius`            | →   | `--radius-lg`     |

---

## 📝 Proposed Changes

### Component: Core CSS Infrastructure

#### [NEW] [page-header.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/components/page-header.css)

Componente unificado para headers de página con icono premium, título y subtítulo.

#### [NEW] [stat-cards.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/components/stat-cards.css)

Componente unificado para cards de estadísticas/resumen con indicadores semánticos.

#### [NEW] [filters.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/components/filters.css)

Componente unificado para secciones de filtros con soporte mobile.

---

### Component: App CSS Bundle

#### [MODIFY] [app.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/app.css)

Agregar imports de los nuevos componentes:

```css
@import "components/page-header.css";
@import "components/stat-cards.css";
@import "components/filters.css";
```

#### [DELETE] [app.bundle.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/app.bundle.css)

Archivo muerto de 312 KB - está comentado en `base.html`.

---

### Component: Page Pilot - Index

#### [MODIFY] [index.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/pages/index.css)

1. Eliminar bloque `:root { --color-primary-new, ... }`
2. Eliminar redefinición de `.btn`, `.btn-primary`, `.btn-secondary`
3. Migrar `.summary-card` → usar clase global `.stat-card`
4. Reemplazar valores hardcodeados por variables globales
5. Mantener solo estilos específicos de la página

**De ~2,646 líneas a ~800-1,000 líneas**

---

### Component: Page Pilot - Clientes Avanzado

#### [MODIFY] [clientes_avanzado.css](file:///home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales/static/css/pages/clientes_avanzado.css)

1. Eliminar bloque `:root { --premium-*, ... }`
2. Migrar `.stat-card` → usar componente global
3. Migrar `.filters-container` → usar componente global
4. Reemplazar `--premium-*` por variables globales
5. Mantener estilos específicos (tabla, scoring, etc.)

**De ~970 líneas a ~400-500 líneas**

---

## ✅ Verification Plan

### Pruebas Visuales Manuales

Después de cada modificación, verificar visualmente:

1. **Abrir página principal** (`/`)

   - Desktop: Header, cards de resumen, filtros, tabla
   - Mobile: Layout responsive, cards apiladas
   - Dark mode: Colores correctos

2. **Abrir gestión de clientes** (`/clientes`)

   - Desktop: Header, stats grid, filtros, tabla
   - Mobile: Cards transformadas de tabla
   - Dark mode: Colores correctos

3. **Abrir flujo de caja** (`/flujo-caja`)
   - Verificar que sigue funcionando igual (no debe cambiar)

### Comandos de Verificación

```bash
# Contar líneas totales de CSS
find static/css -name "*.css" -exec wc -l {} + | tail -1

# Verificar que no quedan variables --premium-* huérfanas
grep -rn "premium-" static/css/pages/ | wc -l
# Esperado: 0 después de refactorizar

# Verificar uso de variables globales aumentó
grep -rn "var(--color-" static/css/pages/ | wc -l
# Esperado: número mayor que antes

# Buscar colores hardcodeados (debería reducirse)
grep -rE "#[0-9a-fA-F]{6}" static/css/pages/ | grep -v "/\*" | wc -l
```

### Testing de Regresión Visual

Para cada página refactorizada:

- [ ] Desktop Light Mode - Se ve igual que antes
- [ ] Desktop Dark Mode - Se ve igual que antes
- [ ] Mobile Light Mode - Se ve igual que antes
- [ ] Mobile Dark Mode - Se ve igual que antes

---

## 📋 Cronograma

### Semana 1: Componentes Base

| Tarea                     | Tiempo |
| ------------------------- | ------ |
| Crear `page-header.css`   | 1 hora |
| Crear `stat-cards.css`    | 1 hora |
| Crear `filters.css`       | 1 hora |
| Actualizar `app.css`      | 30 min |
| Eliminar `app.bundle.css` | 5 min  |

### Semana 2: Páginas Piloto

| Tarea                                | Tiempo    |
| ------------------------------------ | --------- |
| Refactorizar `index.css`             | 3-4 horas |
| Refactorizar `clientes_avanzado.css` | 2 horas   |
| Testing visual completo              | 2 horas   |

### Semana 3-4: Propagación

Aplicar patrón a demás páginas por grupos.

---

## ⚠️ Notas Importantes

1. **NO cambiar diseños** - Solo reorganizar código
2. **Verificar visualmente** cada página después de modificar
3. **Commits frecuentes** - Un commit por archivo refactorizado
4. **Backup** - El control de versiones git ya lo maneja

---

_Plan creado: 2026-01-07_
