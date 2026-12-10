# BLOCKERS — Bloqueos y decisiones pendientes

> Estado global: **CONTINUE** (quedan tareas ejecutables).

## Bloqueos técnicos

Ninguno que impida avanzar. Registro de incidencias resueltas durante la sesión:

| Fecha | Incidencia | Resolución |
|-------|-----------|------------|
| 2026-12-08 | Disco al 99 % por artefactos de compilación. | `cargo clean` (3,5 GiB) + `CARGO_INCREMENTAL=0`. |
| 2026-12-08 | `tempfile` usado en código de producción del CLI. | Temporal propio con limpieza garantizada. |
| 2026-12-08 | Función SQL `NORMALIZE` ausente en Rust. | Normalización movida al dominio y registrada en la conexión. |

## Pendientes de acción del usuario (2026-12-09)

| ID | Tarea | Qué falta | Quién |
|----|-------|-----------|-------|
| BLK-CI | Ejecutar el CI en GitHub | Push de `migration/full-rust` (autorización) | Usuario |
| BLK-DEPLOY | Despliegue real en Oracle Cloud VPS | Acceso al VPS y autorización; rollback ya probado en local | Usuario |
| BLK-A11Y | Revisión manual de accesibilidad | Lector de pantalla / dispositivo físico (persona) | Usuario |
| BLK-COV | Cobertura al 100 % | 94,17 % medida; el residual son regiones de error de E/S/SQLite y ramas defensivas inalcanzables (`COVERAGE.md`) | Agente (lotes) |

## Requieren decisión humana (no bloquean el resto)

| ID | Decisión | Opciones | Impacto |
|----|----------|----------|---------|
| BUG-04 | Días por período para frecuencia semanal/diaria. | **Decidido: (b) 7 y 1 días reales.** | Implementado; solo afecta a datos históricos con esas frecuencias. |
| Categorías de riesgo | Cortes del puntaje del cliente. | El original usa 750/650/500 (4 niveles) en clientes y 650/450 en préstamos. | Cambia la etiqueta de riesgo mostrada. |
| Despliegue | Plataforma destino (sustituye PythonAnywhere). | **Decidido: Oracle Cloud VPS gratuito** con systemd + Caddy. | `DEPLOYMENT.md` cubre systemd + reverse proxy TLS. |
| Mora | ¿Debe devengarse interés de mora y sobre qué base? | **Sí, separada.** Propuesta: solo sobre capital vencido, tasa mensual configurable (= tasa del préstamo por defecto), prorrateo días/30 sin capitalizar. Pendiente de confirmar base y tasa. | Cambia reglas financieras. |
