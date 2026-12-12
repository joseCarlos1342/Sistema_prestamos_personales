# 09 · Preparación para producción: infraestructura, backups, rollback y recuperación

## 1. Independencia del runtime de Python

| Evidencia | Resultado |
|---|---|
| Enlace dinámico (`ldd`) de `loan-web`/`loan-cli` | Solo libc, libssl, libcrypto, libgcc, libm, libz, libzstd: **ninguna librería de Python** |
| Subprocesos en el código de producción | **Ninguno** (`Command::new`/`process::Command` no aparecen en `crates/*/src`) |
| Imagen Docker de runtime | `debian:bookworm-slim` sin Python |
| Scripts de arranque/despliegue | systemd ejecuta binarios Rust; Caddy hace el TLS |
| `FLASK_ENV` | Solo se lee como compatibilidad de configuración; no es dependencia |

**Veredicto:** no hay dependencia de Python en el runtime de producción. **Límite:** no se construyó ni ejecutó en una máquina sin Python instalado (el entorno de auditoría lo tiene); la evidencia es estática y de empaquetado. El código Python histórico permanece en el repo como referencia (correcto mientras no se certifique la sustitución).

## 2. Despliegue y operación

- **Despliegue real:** `https://vps30781.cubepath.net/login` responde **200** y sirve el frontend Rust con versión `v0.3.3` (verificado externamente). El registro de despliegue del 2026-12-11 documenta binario, hash, migración 0008 y configuración de WebAuthn.
- **Plataforma:** `DEPLOYMENT.md` describe un VPS **CubePath** (157.254.174.232); `BLOCKERS.md` registra la decisión como **Oracle Cloud VPS**. Contradicción de documentación (DOC-01); la evidencia externa corresponde al dominio de CubePath.
- **Unidades systemd:** `Restart=on-failure`, `TimeoutStopSec=30`, SIGTERM, `NoNewPrivileges`, `ProtectSystem=strict`, `PrivateTmp`, `MemoryDenyWriteExecute`, `ReadWritePaths` acotado a BD/backups. Temporizadores de mantenimiento (03:00) y notificaciones (14:00 Bogotá) con zona explícita. Bien endurecidos.
- **Secrets:** `/etc/loan/loan.env` 0600; backups y `.backup_key` 0600. La BD no fuerza permisos (SEC-05).
- **Health check:** `/api/ping` verifica la BD; `loan-cli db check` como chequeo operativo.
- **Observabilidad:** logs por `tracing` a journald; sin métricas, alertas ni dashboards. Aceptable para el tamaño actual, insuficiente para detectar degradación financiera.
- **Estado interno del VPS:** no auditable sin acceso; no se tocó producción.

## 3. Backups y restauración

Verificado en esta auditoría sobre una copia aislada:

1. `loan-cli backup create` → backup cifrado + metadatos 0600.
2. `backup verify` → integridad ok, 31 tablas, 1.560 registros.
3. `backup restore --target` → integridad ok y **volcado SQL idéntico** al de la BD de origen (`diff` vacío).

Retención y limpieza en el plan de mantenimiento; formato compatible con el histórico (Fernet+gzip+API de backup de SQLite). **No verificado:** restauración de un backup histórico real (no había clave legítima disponible) y Dropbox real (solo se probó contra un servidor HTTP local). Restaurar exige el servicio detenido (documentado, REV-M9).

## 4. Rollback y recuperación ante desastres

**Probado:** la BD migrada es operable por ambos runtimes. Python arrancó y navegó sobre una copia que ya contenía las 8 migraciones Rust (mismo archivo, `/api/ping` 200, páginas de clientes 200) y Rust opera sobre el mismo archivo. Las migraciones son aditivas (tablas y columnas nuevas).

**No probado / riesgos (RB-01, P1):**

- El rollback se ha ensayado como arranque bidireccional, **no** con el ciclo completo de 13 pasos del plan (operaciones financieras representativas en Rust, incidencia simulada, rollback y verificación de saldos).
- **Datos escritos solo por Rust que Python no interpreta correctamente:** abonos y condonaciones de mora (`monto_interes_mora`, `interes_mora_condonado`), passkeys, claves de idempotencia, notificaciones y `active_sessions.expires_at/unlocked_until`. Ejemplo demostrado: un abono de mora no reduce el saldo en ninguno de los dos motores; una condonación de mora reduce el saldo en Rust y no en Python.
- **RPO/RTO no están definidos.** Con backup diario a las 03:00, el RPO implícito es de hasta 24 h (salvo WAL/snapshots adicionales); el RTO no se ha medido.
- No hay procedimiento documentado de reconciliación tras el rollback (qué hacer con las filas nuevas).
- La migración 0005 eleva a admin a todos los usuarios existentes; los usuarios creados luego en Python no tendrían el rol en Rust.

## 5. Dictamen

La infraestructura está **preparada y operativa**: unidades endurecidas, TLS por proxy, backups cifrados verificados y restaurables, servicio desplegado y respondiendo. La **recuperación ante desastres no está certificada**: falta el ensayo de rollback con preservación de datos, RPO/RTO explícitos y reconciliación de datos escritos solo por Rust. Por ello la condición "rollback con preservación de datos probado" del cierre sigue **NO cumplida**.
