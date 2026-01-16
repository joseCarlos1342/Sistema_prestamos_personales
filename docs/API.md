# API Documentation

## Sistema de Gestión de Préstamos - REST API

Base URL: `/api`

---

## 🔐 Autenticación

Todas las rutas (excepto `/api/ping`) requieren autenticación con sesión activa.

---

## Endpoints

### Health Check

#### `GET /api/ping`

Verificar conexión al servidor.

**Response:**

```json
{
  "status": "ok",
  "timestamp": "2024-01-15T20:00:00Z"
}
```

---

### Búsqueda

#### `GET /api/search/clients`

Búsqueda de clientes en tiempo real.

| Parámetro | Tipo   | Descripción                             |
| --------- | ------ | --------------------------------------- |
| `q`       | string | Término de búsqueda (mín. 2 caracteres) |

**Response:**

```json
{
  "success": true,
  "clients": [
    { "nombre": "Juan Pérez", "telefono": "3001234567", "prestamos_activos": 2 }
  ]
}
```

#### `GET /api/search/loans`

Búsqueda de préstamos.

| Parámetro | Tipo   | Descripción         |
| --------- | ------ | ------------------- |
| `q`       | string | Término de búsqueda |

**Response:**

```json
{
  "success": true,
  "loans": [
    { "id": 1, "cliente": "Juan Pérez", "monto": 500000, "estado": "activo" }
  ]
}
```

---

### Lazy Loading (Paginación)

#### `GET /api/lazy/{data_type}`

Carga paginada de datos.

**data_type**: `loans`, `payments`, `clients`, `consolidations`, `cashflow`, `calendar`

| Parámetro | Tipo | Default | Descripción                      |
| --------- | ---- | ------- | -------------------------------- |
| `offset`  | int  | 0       | Registros a saltar               |
| `limit`   | int  | 20      | Registros por página             |
| `last_id` | int  | null    | Cursor para paginación eficiente |

**Response:**

```json
{
  "success": true,
  "data": [...],
  "has_more": true,
  "next_offset": 20,
  "last_id": 45
}
```

---

### Dashboard

#### `GET /api/dashboard/stats`

Estadísticas rápidas del dashboard.

**Response:**

```json
{
  "success": true,
  "stats": {
    "total_prestamos_activos": 25,
    "capital_en_calle": 15000000,
    "cobranza_hoy": 450000,
    "mora_porcentaje": 8.5
  }
}
```

#### `GET /api/cliente/{nombre}/tendencias`

Tendencias de pago de un cliente.

**Response:**

```json
{
  "success": true,
  "tendencias": {
    "promedio_pago": 150000,
    "frecuencia_dias": 15,
    "historial": [...]
  }
}
```

---

### Sincronización Offline (PWA)

#### `GET /api/offline/loans`

Préstamos activos para almacenamiento offline.

**Response:**

```json
{
  "success": true,
  "loans": [...],
  "version": "2024-01-15T20:00:00Z"
}
```

#### `GET /api/offline/clients`

Clientes con préstamos activos para consulta offline.

#### `GET /api/offline/sync/status`

Estado de sincronización.

**Response:**

```json
{
  "success": true,
  "server_version": "2024-01-15T20:00:00Z",
  "pending_sync": 0
}
```

#### `POST /api/offline/sync/loan`

Sincroniza préstamo creado offline.

**Request Body:**

```json
{
  "offline_id": "temp_123",
  "nombre_cliente": "Juan Pérez",
  "monto": 500000,
  "tasa": 10,
  "cuotas": 12
}
```

#### `POST /api/offline/sync/payment`

Sincroniza abono creado offline.

**Request Body:**

```json
{
  "offline_id": "temp_456",
  "prestamo_id": 1,
  "monto": 50000,
  "fecha": "2024-01-15"
}
```

---

## Códigos de Error

| Código | Descripción           |
| ------ | --------------------- |
| 200    | Éxito                 |
| 400    | Parámetros inválidos  |
| 401    | No autenticado        |
| 403    | Sin permisos          |
| 404    | Recurso no encontrado |
| 429    | Rate limit excedido   |
| 500    | Error interno         |

**Formato de error:**

```json
{
  "success": false,
  "error": "Descripción del error",
  "code": 400
}
```
