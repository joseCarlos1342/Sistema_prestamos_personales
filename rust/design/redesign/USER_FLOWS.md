# Mapa de tareas y recorridos del usuario (V2)

## 1. Clasificación de operaciones

| Frecuencia | Operación | Riesgo | Dispositivo principal | Acceso en V2 |
|---|---|---|---|---|
| **Diaria (alta)** | Registrar abono | Alto (financiero) | Móvil y escritorio | Centro de barra inferior móvil, CTA superior del riel lateral, botón `Abonar` directo en Dashboard/Cartera/Alertas/Calendario/Cliente, formulario en línea en `/abonar` + chips de importe rápido. |
| **Diaria (alta)** | Buscar cliente o saldo | Bajo | Móvil y escritorio | Paleta `Ctrl+K` con `/api/search` en vivo, filtrado instantáneo progresivo en `/prestamos`, `/clientes` y `/abonar`. |
| **Diaria (alta)** | Revisar vencimientos y mora | Medio | Móvil y escritorio | Bloque prioritario en Dashboard con CTA `Abonar`, Centro de Alertas y Calendario. |
| **Frecuente** | Registrar nuevo préstamo | Alto (financiero) | Escritorio y móvil | Botón `+` en riel lateral, cabecera de Cartera, hoja móvil, cola offline segura. |
| **Frecuente** | Descargar estado de cuenta / comprobante PDF | Bajo | Móvil y escritorio | Acceso directo en cabecera de préstamo, historial de abonos y perfil de cliente. |
| **Periódica** | Simular cuotas / analizar flujo de caja / riesgo | Medio | Escritorio | Subnavegación integrada en Flujo de caja y acceso rápido desde Dashboard. |
| **Excepcional** | Consolidar / refinanciar / condonar / anular | Muy alto | Escritorio | Comparativa «Actual vs. Proyectado» obligatoria; zona sensible plegada con confirmación explícita. |
| **Administrativa** | Usuarios, sesiones, auditoría, backups, 2FA, passkeys | Crítico | Escritorio | Subnavegación unificada de 6 pestañas en `/admin` y 3 pestañas en `/cuenta/*`. |

## 2. Arquitectura de navegación

- **Escritorio (≥1024 px)**: Riel lateral Midnight Indigo (`256px`) con CTA primario (`Registrar abono` + `+`), 5 grupos funcionales con iconos uniformes, y pie con usuario/tema/salida. Barra superior fija (`56px`) con disparador `Ctrl+K`, alertas y tema. Subnavegación por pestañas en módulos compuestos.
- **Móvil (<1024 px)**: Cabecera compacta (`56px`) con marca, búsqueda rápida, alertas y tema. Barra inferior táctil de 5 destinos (`Inicio`, `Cartera`, **`Abonar`** destacado en cobalto al centro del pulgar, `Clientes`, `Menú`). Hoja inferior nativa (`<details>`) con búsqueda, alta rápida y navegación agrupada.
