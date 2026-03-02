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

### Clientes

#### `GET /clientes/api/lista`

Lista paginada de clientes con filtros y ordenamiento.

| Parámetro  | Tipo   | Default      | Descripción                                     |
| ---------- | ------ | ------------ | ----------------------------------------------- |
| `page`     | int    | 1            | Número de página                                |
| `per_page` | int    | 15           | Resultados por página (máx. 50)                 |
| `search`   | string | ""           | Búsqueda por nombre                             |
| `category` | string | "all"        | Filtro: all, bajo, medio-bajo, medio-alto, alto |
| `sort`     | string | "score_desc" | Ordenamiento: score_desc, score_asc, name       |

**Response:**

```json
{
  "clientes": [
    {
      "id": 1,
      "nombre": "Jorge Reyes",
      "puntaje": 792,
      "categoria": "BAJO",
      "activos": 1,
      "finalizados": 1,
      "total_abonado": 3601755,
      "promedio_dias": 16.7,
      "ultimo_prestamo": "2026-01-21"
    }
  ],
  "total": 27,
  "page": 1,
  "pages": 2,
  "per_page": 15
}
```

#### `GET /clientes/api/recomendaciones/<nombre>`

Recomendaciones de riesgo para un cliente específico (lazy load).

| Parámetro | Tipo   | Descripción        |
| --------- | ------ | ------------------ |
| `nombre`  | string | Nombre del cliente |

**Response:**

```json
{
  "recomendaciones": [
    {
      "tipo": "RESTRICCIÓN",
      "icono": "🚫",
      "mensaje": "CAPACIDAD EXCEDIDA: Detener nuevos créditos"
    }
  ]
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
