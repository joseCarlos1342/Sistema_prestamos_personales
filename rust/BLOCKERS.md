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
| BLK-CI | ~~Ejecutar el CI en GitHub~~ **hecho**: workflow Rust verde en el HEAD (run 48898202519); quedan gates obligatorios (umbral, E2E, a11y, rust-anything) | Configurar gates y protección de rama | Usuario/Agente |
| BLK-DEPLOY | ~~Despliegue real~~ **hecho**: servicio Rust operativo en `https://vps30781.cubepath.net` (v0.3.3). Falta el ensayo de rollback con preservación de datos y RPO/RTO | Copia de datos y ventana autorizada | Usuario |
| BLK-A11Y | Revisión manual de accesibilidad | Lector de pantalla / dispositivo físico (persona) | Usuario |
| BLK-COV | Cobertura al 100 % | 95,25 % líneas / 95,51 % funciones / 0 ramas medidas (2026-12-12); el residual se concentra en passkeys, `notify` y rutas de error (`COVERAGE.md`) | Agente (lotes) |

## Requieren decisión humana (no bloquean el resto)

| ID | Decisión | Opciones | Impacto |
|----|----------|----------|---------|
| BUG-04 | Días por período para frecuencia semanal/diaria. | **Decidido: (b) 7 y 1 días reales.** | Implementado; solo afecta a datos históricos con esas frecuencias. |
| Categorías de riesgo | Cortes del puntaje del cliente. | El original usa 750/650/500 (4 niveles) en clientes y 650/450 en préstamos. | Cambia la etiqueta de riesgo mostrada. |
| Despliegue | Plataforma destino (sustituye PythonAnywhere). | **Decidido: VPS CubePath** con systemd + Caddy (el registro previo decía Oracle Cloud; la evidencia de despliegue es CubePath). | `DEPLOYMENT.md` cubre systemd + reverse proxy TLS. |
| Mora | ¿Debe devengarse interés de mora y sobre qué base? | **Decidido (e implementado):** ARCH-15 + ADR-016. La mora se clasifica dentro del interés, el abono la acredita, solo se condona el interés completo y se capitaliza al consolidar/refinanciar como Python. | Sin cambios pendientes. |
