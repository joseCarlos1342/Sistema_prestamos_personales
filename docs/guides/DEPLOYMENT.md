# 🚀 Guía de Despliegue - Sistema de Gestión de Préstamos

## 📑 Tabla de Contenidos

- [Prerrequisitos](#-prerrequisitos)
- [Despliegue Local](#-despliegue-local)
- [Despliegue en Heroku](#-despliegue-en-heroku)
- [Despliegue con Docker](#-despliegue-con-docker)
- [Despliegue en VPS/Servidor](#-despliegue-en-vpsservidor)
- [Despliegue en Cloud](#-despliegue-en-cloud)
- [Configuración de Base de Datos](#-configuración-de-base-de-datos)
- [Configuración de Seguridad](#-configuración-de-seguridad)
- [Monitoreo y Logs](#-monitoreo-y-logs)
- [Backup y Recuperación](#-backup-y-recuperación)
- [Troubleshooting](#-troubleshooting)
- [Checklist de Producción](#-checklist-de-producción)

## ✅ Prerrequisitos

### Requisitos Mínimos del Sistema

| Componente | Desarrollo | Producción |
|------------|------------|-------------|
| **Python** | 3.8+ | 3.10+ (recomendado) |
| **RAM** | 512 MB | 2 GB |
| **Almacenamiento** | 1 GB | 10 GB |
| **CPU** | 1 core | 2+ cores |
| **Ancho de banda** | N/A | 1 Mbps+ |
| **OS** | Windows/Linux/macOS | Linux (Ubuntu/CentOS) |

### Software Requerido

```bash
# Python 3.8+
python --version
# Python 3.10.5

# Git para clonado
git --version
# git version 2.34.1

# pip actualizado
pip --version
# pip 22.3.1

# Opcional: Supervisor para process management
sudo apt install supervisor  # Ubuntu
```

### Puertos Requeridos

| Puerto | Servicio | Descripción |
|--------|----------|-------------|
| **5000** | Flask App | Puerto principal de la aplicación |
| **80** | HTTP | Redirige a HTTPS en producción |
| **443** | HTTPS | Puerto seguro para producción |
| **22** | SSH | Administración del servidor |

## 💻 Despliegue Local

### Instalación Paso a Paso

#### 1. Preparación del Entorno

```bash
# 1. Clonar repositorio
git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# 2. Crear entorno virtual
python -m venv venv

# 3. Activar entorno virtual
# Windows (Command Prompt)
venv\Scripts\activate.bat
# Windows (PowerShell)
venv\Scripts\Activate.ps1
# Linux/macOS
source venv/bin/activate

# 4. Actualizar pip
python -m pip install --upgrade pip
```

#### 2. Instalación de Dependencias

```bash
# Instalar dependencias principales
pip install -r requirements.txt

# Verificar instalación
pip check
# ✅ No broken requirements found.

# Test de importación
python -c "import flask, bcrypt, reportlab; print('✅ Dependencias OK')"
```

#### 3. Configuración del Entorno

```bash
# Crear archivo de configuración
cp .env.example .env

# Editar configuración (usar tu editor favorito)
nano .env
```

**Configuración mínima para desarrollo** (`.env`):
```bash
FLASK_ENV=development
DEBUG=true
SECRET_KEY=your-secret-key-here-change-in-production
DATABASE_PATH=database.sqlite
PORT=5000
DIAS_ALERTA=3
```

#### 4. Inicialización de Base de Datos

```bash
# Inicializar base de datos (se hace automáticamente al iniciar la app)
# O manualmente:
python -c "from app.infrastructure.database.schema import init_database; init_database()"
# ✅ Base de datos inicializada correctamente

# Verificar tablas creadas
python -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
tables = conn.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()
print(f'✅ {len(tables)} tablas creadas:', [t[0] for t in tables])
conn.close()
"
```

#### 5. Ejecutar la Aplicación

```bash
# Método 1: Script directo
python app.py
# * Running on http://127.0.0.1:5000

# Método 2: Flask CLI (alternativo)
export FLASK_APP=app.py  # Linux/macOS
set FLASK_APP=app.py     # Windows
flask run --host=0.0.0.0 --port=5000

# Método 3: Script de Windows
# Editar ruta en gestion_de_creditos.bat y ejecutar
gestion_de_creditos.bat
```

#### 6. Verificación de la Instalación

```bash
# Test de conectividad
curl http://localhost:5000
# Debe devolver la página de login

# Test de health check (si está configurado)
curl http://localhost:5000/health
# {"status": "healthy", "timestamp": "2024-12-15T10:30:00Z"}

# Test de API (requiere autenticación)
curl -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "55118189"}'
```

### Acceso por Defecto

- **URL**: http://localhost:5000
- **Usuario**: `admin`
- **Contraseña**: `55118189`

⚠️ **CRÍTICO**: Cambiar credenciales inmediatamente tras primer login.

## 🌐 Despliegue en Heroku

### Preparación del Proyecto

```bash
# 1. Instalar Heroku CLI
# Windows: Descargar desde heroku.com
# macOS: brew install heroku/brew/heroku
# Linux: snap install heroku --classic

# 2. Login a Heroku
heroku login
# Abre browser para autenticación

# 3. Verificar archivos necesarios
ls -la
# Procfile ✅
# requirements.txt ✅
# runtime.txt (opcional)
```

### Configuración de Heroku

#### 1. Crear Aplicación

```bash
# Crear app con nombre único
heroku create sistema-prestamos-demo
# https://sistema-prestamos-demo.herokuapp.com/

# O dejar que Heroku genere nombre
heroku create
# https://mysterious-meadow-12345.herokuapp.com/
```

#### 2. Configurar Variables de Entorno

```bash
# Variables obligatorias
heroku config:set FLASK_ENV=production
heroku config:set SECRET_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
heroku config:set DATABASE_PATH=/tmp/database.sqlite
heroku config:set DIAS_ALERTA=3

# Variables opcionales
heroku config:set PORT=5000
heroku config:set BACKUP_DIR=/tmp/backups

# Verificar configuración
heroku config
```

#### 3. Procfile (ya incluido)

```procfile
web: python app.py
```

#### 4. Despliegue

```bash
# Agregar Heroku remote (si no está)
heroku git:remote -a sistema-prestamos-demo

# Deploy
git add .
git commit -m "Deploy: Configuración para producción Heroku"
git push heroku main

# Ver logs en tiempo real
heroku logs --tail

# Abrir aplicación
heroku open
```

### Post-Despliegue en Heroku

```bash
# Verificar salud de la aplicación
heroku ps:scale web=1
heroku ps

# Reiniciar si es necesario
heroku restart

# Ejecutar comandos en Heroku
heroku run python -c "from app.infrastructure.database.schema import init_database; init_database()"

# Acceder a shell
heroku run bash
```

### Consideraciones de Heroku

⚠️ **Limitaciones importantes**:

1. **Ephemeral filesystem**: SQLite se reinicia con cada deploy
2. **30 segundo timeout**: Para requests largos
3. **Sleep mode**: Apps gratuitas duermen tras 30 min inactividad
4. **Memoria limitada**: 512MB en plan gratuito

**Recomendaciones**:
- Usar PostgreSQL add-on para persistencia
- Implementar health checks
- Configurar New Relic para monitoreo
- Usar Redis para sesiones y caché

## 🐳 Despliegue con Docker

### Dockerfile Optimizado

```dockerfile
# Dockerfile
FROM python:3.11-slim

# Metadatos
LABEL maintainer="Sistema Prestamos <admin@prestamos.com>"
LABEL description="Sistema de Gestión de Préstamos PWA"
LABEL version="2.5.0"

# Variables de entorno
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    PORT=5000

# Crear usuario no-root para seguridad
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Directorio de trabajo
WORKDIR /app

# Instalar dependencias del sistema
RUN apt-get update && apt-get install -y \
    gcc \
    libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiar archivos de dependencias primero (cache layer)
COPY requirements.txt .

# Instalar dependencias Python
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copiar código de la aplicación
COPY . .

# Crear directorio de datos con permisos
RUN mkdir -p /app/data /app/backups /app/logs && \
    chown -R appuser:appuser /app

# Cambiar a usuario no-root
USER appuser

# Exponer puerto
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1

# Comando por defecto
CMD ["python", "app.py"]
```

### Docker Compose para Desarrollo

```yaml
# docker-compose.yml
version: '3.8'

services:
  prestamos-app:
    build: .
    ports:
      - "5000:5000"
    environment:
      - FLASK_ENV=development
      - SECRET_KEY=dev-secret-key-change-in-production
      - DATABASE_PATH=/app/data/database.sqlite
      - BACKUP_DIR=/app/backups
    volumes:
      - ./data:/app/data
      - ./backups:/app/backups
      - ./logs:/app/logs
    restart: unless-stopped

  # Opcional: PostgreSQL para producción
  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: prestamos_db
      POSTGRES_USER: prestamos_user
      POSTGRES_PASSWORD: secure_password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  # Opcional: Redis para caché
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    command: redis-server --appendonly yes
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### Comandos Docker

```bash
# Build de imagen
docker build -t prestamos-app:latest .

# Run simple
docker run -d -p 5000:5000 \
  --name prestamos-container \
  -e FLASK_ENV=production \
  -e SECRET_KEY=your-secret-key \
  -v $(pwd)/data:/app/data \
  prestamos-app:latest

# Docker Compose
docker-compose up -d

# Ver logs
docker-compose logs -f prestamos-app

# Ejecutar comandos dentro del container
docker exec -it prestamos-container python -c "from app.infrastructure.database.schema import init_database; init_database()"

# Backup de datos
docker exec prestamos-container tar czf - /app/data | cat > backup.tar.gz

# Parar servicios
docker-compose down
```

### Multi-stage Build para Producción

```dockerfile
# Dockerfile.production - Multi-stage optimizado
# Etapa 1: Builder
FROM python:3.11-slim as builder

WORKDIR /build
COPY requirements.txt .

# Instalar dependencias en virtual env
RUN python -m venv /venv
ENV PATH="/venv/bin:$PATH"
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Etapa 2: Producción
FROM python:3.11-slim

# Copiar venv desde builder
COPY --from=builder /venv /venv
ENV PATH="/venv/bin:$PATH"

# Resto de la configuración...
WORKDIR /app
COPY . .

USER appuser
EXPOSE 5000
CMD ["python", "app.py"]
```

## 🖥️ Despliegue en VPS/Servidor

### Preparación del Servidor

#### 1. Configuración Inicial (Ubuntu 20.04+)

```bash
# Actualizar sistema
sudo apt update && sudo apt upgrade -y

# Instalar dependencias del sistema
sudo apt install -y \
    python3 python3-pip python3-venv \
    nginx supervisor \
    git curl wget \
    sqlite3 \
    ufw fail2ban \
    htop

# Crear usuario para la aplicación
sudo adduser prestamos --disabled-password
sudo usermod -aG sudo prestamos

# Cambiar al usuario prestamos
sudo su - prestamos
```

#### 2. Instalación de la Aplicación

```bash
# Como usuario prestamos
cd /home/prestamos

# Clonar aplicación
git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# Crear entorno virtual
python3 -m venv venv
source venv/bin/activate

# Instalar dependencias
pip install --upgrade pip
pip install -r requirements.txt
pip install gunicorn  # WSGI server para producción
```

#### 3. Configuración de la Aplicación

```bash
# Crear configuración de producción
cp .env.example .env

# Editar configuración
nano .env
```

**Configuración de producción** (`.env`):
```bash
FLASK_ENV=production
DEBUG=false
SECRET_KEY=your-super-secure-secret-key-32-chars-minimum
DATABASE_PATH=/home/prestamos/data/database.sqlite
BACKUP_DIR=/home/prestamos/backups
PORT=5000
DIAS_ALERTA=3
```

```bash
# Crear directorios necesarios
mkdir -p /home/prestamos/{data,backups,logs}

# Inicializar base de datos
python -c "from app.infrastructure.database.schema import init_database; init_database()"

# Test de la aplicación
python app.py &
curl http://localhost:5000
kill %1  # Parar test
```

### Configuración de Nginx

#### 1. Configuración del Site

```nginx
# /etc/nginx/sites-available/prestamos
server {
    listen 80;
    server_name your-domain.com www.your-domain.com;

    # Redirección a HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com www.your-domain.com;

    # SSL Configuration
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # SSL Security
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512;
    ssl_prefer_server_ciphers off;

    # Security headers
    add_header Strict-Transport-Security "max-age=63072000" always;
    add_header X-Frame-Options SAMEORIGIN always;
    add_header X-Content-Type-Options nosniff always;

    # Static files
    location /static {
        alias /home/prestamos/Sistema_prestamos_personales/static;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # Aplicación principal
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Timeouts
        proxy_connect_timeout 30s;
        proxy_send_timeout 30s;
        proxy_read_timeout 30s;

        # Buffer settings
        proxy_buffering on;
        proxy_buffer_size 128k;
        proxy_buffers 4 256k;
        proxy_busy_buffers_size 256k;
    }

    # Gzip compression
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types
        text/plain
        text/css
        text/xml
        text/javascript
        application/javascript
        application/xml+rss
        application/json;

    # Access logs
    access_log /var/log/nginx/prestamos.access.log;
    error_log /var/log/nginx/prestamos.error.log;
}
```

#### 2. Activar Site

```bash
# Activar configuración
sudo ln -s /etc/nginx/sites-available/prestamos /etc/nginx/sites-enabled/

# Test configuración
sudo nginx -t

# Reiniciar nginx
sudo systemctl restart nginx
sudo systemctl enable nginx
```

### Configuración de Supervisor

```ini
# /etc/supervisor/conf.d/prestamos.conf
[program:prestamos]
command=/home/prestamos/Sistema_prestamos_personales/venv/bin/gunicorn --workers 4 --bind 127.0.0.1:5000 app:app
directory=/home/prestamos/Sistema_prestamos_personales
user=prestamos
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/home/prestamos/logs/gunicorn.log
stdout_logfile_maxbytes=50MB
stdout_logfile_backups=10
environment=PATH="/home/prestamos/Sistema_prestamos_personales/venv/bin"
```

```bash
# Activar supervisor
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start prestamos

# Verificar estado
sudo supervisorctl status prestamos
# prestamos RUNNING pid 12345, uptime 0:01:30

# Logs
sudo supervisorctl tail -f prestamos
```

### SSL con Let's Encrypt

```bash
# Instalar Certbot
sudo apt install certbot python3-certbot-nginx

# Obtener certificado
sudo certbot --nginx -d your-domain.com -d www.your-domain.com

# Test renovación automática
sudo certbot renew --dry-run

# Agregar a crontab para auto-renovación
sudo crontab -e
# 0 12 * * * /usr/bin/certbot renew --quiet
```

### Configuración de Firewall

```bash
# UFW - Uncomplicated Firewall
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow ssh
sudo ufw allow 'Nginx Full'
sudo ufw enable

# Verificar estado
sudo ufw status verbose
```

## ☁️ Despliegue en Cloud

### AWS EC2 + RDS

#### 1. Configuración EC2

```bash
# Launch Instance
# - AMI: Ubuntu Server 20.04 LTS
# - Instance Type: t3.micro (free tier) o t3.small
# - Security Group: HTTP (80), HTTPS (443), SSH (22)

# Conectar via SSH
ssh -i your-key.pem ubuntu@your-ec2-ip

# Seguir pasos de VPS deployment
```

#### 2. RDS PostgreSQL

```bash
# En lugar de SQLite, usar PostgreSQL
pip install psycopg2-binary

# Variables de entorno
export DATABASE_URL="postgresql://username:password@rds-endpoint:5432/dbname"
```

### Google Cloud Platform

```bash
# App Engine deployment
gcloud app deploy

# Cloud SQL para PostgreSQL
gcloud sql instances create prestamos-db --tier=db-f1-micro

# Cloud Storage para archivos estáticos
gsutil mb gs://prestamos-static-assets
```

### DigitalOcean Droplet

```bash
# Crear Droplet
# 1GB RAM, 25GB SSD, Ubuntu 20.04

# Usar marketplace apps
# - LAMP/LEMP stack pre-configurado
# - Seguir configuración VPS
```

## 💾 Configuración de Base de Datos

### SQLite (Default)

```bash
# Configuración para producción
sqlite3 database.sqlite "PRAGMA journal_mode=WAL;"
sqlite3 database.sqlite "PRAGMA synchronous=NORMAL;"
sqlite3 database.sqlite "PRAGMA cache_size=10000;"
sqlite3 database.sqlite "PRAGMA foreign_keys=ON;"

# Verificar configuración
sqlite3 database.sqlite "PRAGMA journal_mode; PRAGMA synchronous; PRAGMA cache_size;"
```

### Migración a PostgreSQL

#### 1. Instalación PostgreSQL

```bash
# Ubuntu/Debian
sudo apt install postgresql postgresql-contrib

# CentOS/RHEL
sudo yum install postgresql postgresql-server postgresql-contrib

# macOS
brew install postgresql
```

#### 2. Configuración inicial

```bash
# Crear usuario y base de datos
sudo -u postgres psql

CREATE USER prestamos_user WITH PASSWORD 'secure_password';
CREATE DATABASE prestamos_db OWNER prestamos_user;
GRANT ALL PRIVILEGES ON DATABASE prestamos_db TO prestamos_user;
\q
```

#### 3. Script de migración

```python
# migrate_to_postgresql.py
import sqlite3
import psycopg2
from psycopg2.extras import RealDictCursor

def migrate_sqlite_to_postgresql():
    # Conexiones
    sqlite_conn = sqlite3.connect('database.sqlite')
    sqlite_conn.row_factory = sqlite3.Row

    pg_conn = psycopg2.connect(
        host='localhost',
        database='prestamos_db',
        user='prestamos_user',
        password='secure_password'
    )

    # Obtener lista de tablas
    tables = sqlite_conn.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
    """).fetchall()

    for table in tables:
        table_name = table[0]
        print(f"Migrando tabla: {table_name}")

        # Obtener datos de SQLite
        rows = sqlite_conn.execute(f"SELECT * FROM {table_name}").fetchall()

        if rows:
            # Obtener columnas
            columns = [description[0] for description in sqlite_conn.execute(f"SELECT * FROM {table_name} LIMIT 1").description]

            # Insertar en PostgreSQL
            with pg_conn.cursor() as cur:
                placeholders = ','.join(['%s'] * len(columns))
                insert_sql = f"INSERT INTO {table_name} ({','.join(columns)}) VALUES ({placeholders})"

                for row in rows:
                    cur.execute(insert_sql, tuple(row))

    pg_conn.commit()
    sqlite_conn.close()
    pg_conn.close()
    print("✅ Migración completada")

if __name__ == '__main__':
    migrate_sqlite_to_postgresql()
```

## 🔐 Configuración de Seguridad

### Variables de Entorno Seguras

```bash
# Generar claves seguras
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"

# Configuración de producción segura
FLASK_ENV=production
DEBUG=false
SECRET_KEY=your-generated-secret-key-here
DATABASE_PATH=/secure/path/to/database.sqlite
BACKUP_DIR=/secure/path/to/backups
SESSION_COOKIE_SECURE=true
SESSION_COOKIE_HTTPONLY=true
SESSION_COOKIE_SAMESITE=Lax
```

### Configuración fail2ban

```ini
# /etc/fail2ban/jail.local
[DEFAULT]
bantime = 10m
findtime = 10m
maxretry = 5

[sshd]
enabled = true

[nginx-http-auth]
enabled = true
filter = nginx-http-auth
logpath = /var/log/nginx/error.log

[nginx-req-limit]
enabled = true
filter = nginx-req-limit
logpath = /var/log/nginx/error.log
maxretry = 10
```

### Hardening del Servidor

```bash
# Deshabilitar login root
sudo sed -i 's/#PermitRootLogin yes/PermitRootLogin no/' /etc/ssh/sshd_config
sudo systemctl restart sshd

# Configurar automatic security updates
sudo apt install unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades

# Configurar logrotate
sudo nano /etc/logrotate.d/prestamos
```

```
# /etc/logrotate.d/prestamos
/home/prestamos/logs/*.log {
    daily
    missingok
    rotate 52
    compress
    delaycompress
    notifempty
    create 644 prestamos prestamos
}
```

## 📊 Monitoreo y Logs

### Configuración de Logs

```python
# logging_config.py
import logging
import logging.handlers

def setup_logging():
    logger = logging.getLogger('prestamos')
    logger.setLevel(logging.INFO)

    # File handler con rotación
    file_handler = logging.handlers.RotatingFileHandler(
        'logs/prestamos.log',
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )

    # Console handler
    console_handler = logging.StreamHandler()

    # Formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
```

### Health Check Endpoint

```python
# Agregar a app.py
@app.route('/health')
def health_check():
    try:
        # Test database connection
        with get_db_connection() as conn:
            conn.execute('SELECT 1')

        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat(),
            'version': '2.0.0',
            'database': 'connected'
        }), 200
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'error': str(e),
            'timestamp': datetime.utcnow().isoformat()
        }), 500
```

### Monitoreo con Uptime Robot

```bash
# Configurar health check URL
# https://your-domain.com/health

# Configurar alertas por:
# - Email
# - SMS
# - Webhook
# - Slack/Discord
```

## 💾 Backup y Recuperación

### Script de Backup Automático

```bash
#!/bin/bash
# backup.sh - Script de backup completo

set -e

# Configuración
APP_DIR="/home/prestamos/Sistema_prestamos_personales"
BACKUP_DIR="/home/prestamos/backups"
DATE=$(date +"%Y%m%d_%H%M%S")
BACKUP_NAME="prestamos_backup_${DATE}"

# Crear directorio de backup
mkdir -p "${BACKUP_DIR}/${BACKUP_NAME}"

# Backup de base de datos
echo "🔄 Backing up database..."
cp "${APP_DIR}/database.sqlite" "${BACKUP_DIR}/${BACKUP_NAME}/"

# Backup de configuración
echo "🔄 Backing up configuration..."
cp "${APP_DIR}/.env" "${BACKUP_DIR}/${BACKUP_NAME}/"

# Backup de logs
echo "🔄 Backing up logs..."
cp -r "${APP_DIR}/logs" "${BACKUP_DIR}/${BACKUP_NAME}/"

# Comprimir backup
echo "🔄 Compressing backup..."
cd "${BACKUP_DIR}"
tar czf "${BACKUP_NAME}.tar.gz" "${BACKUP_NAME}"
rm -rf "${BACKUP_NAME}"

# Limpiar backups antiguos (mantener últimos 30)
echo "🔄 Cleaning old backups..."
ls -t prestamos_backup_*.tar.gz | tail -n +31 | xargs -r rm

echo "✅ Backup completed: ${BACKUP_NAME}.tar.gz"

# Opcional: Upload a cloud storage
# aws s3 cp "${BACKUP_NAME}.tar.gz" s3://your-backup-bucket/
# gsutil cp "${BACKUP_NAME}.tar.gz" gs://your-backup-bucket/
```

### Crontab para Backups Automáticos

```bash
# Editar crontab
crontab -e

# Backup diario a las 2:00 AM
0 2 * * * /home/prestamos/backup.sh >> /home/prestamos/logs/backup.log 2>&1

# Backup de la base de datos cada 6 horas
0 */6 * * * cp /home/prestamos/Sistema_prestamos_personales/database.sqlite /home/prestamos/backups/database_$(date +\%H).sqlite
```

### Script de Restauración

```bash
#!/bin/bash
# restore.sh - Script de restauración

if [ $# -ne 1 ]; then
    echo "Usage: $0 <backup_file.tar.gz>"
    exit 1
fi

BACKUP_FILE=$1
APP_DIR="/home/prestamos/Sistema_prestamos_personales"
RESTORE_DIR="/tmp/restore_$(date +%s)"

# Crear directorio temporal
mkdir -p "$RESTORE_DIR"

# Extraer backup
echo "🔄 Extracting backup..."
tar xzf "$BACKUP_FILE" -C "$RESTORE_DIR"

BACKUP_NAME=$(ls "$RESTORE_DIR")

# Parar aplicación
echo "🔄 Stopping application..."
sudo supervisorctl stop prestamos

# Backup actual antes de restaurar
echo "🔄 Creating safety backup..."
./backup.sh

# Restaurar base de datos
echo "🔄 Restoring database..."
cp "$RESTORE_DIR/$BACKUP_NAME/database.sqlite" "$APP_DIR/"

# Restaurar configuración
echo "🔄 Restoring configuration..."
cp "$RESTORE_DIR/$BACKUP_NAME/.env" "$APP_DIR/"

# Restaurar logs (opcional)
if [ -d "$RESTORE_DIR/$BACKUP_NAME/logs" ]; then
    echo "🔄 Restoring logs..."
    cp -r "$RESTORE_DIR/$BACKUP_NAME/logs" "$APP_DIR/"
fi

# Reiniciar aplicación
echo "🔄 Starting application..."
sudo supervisorctl start prestamos

# Limpiar temporal
rm -rf "$RESTORE_DIR"

echo "✅ Restoration completed"
```

## 🔧 Troubleshooting

### Problemas Comunes

#### 1. Error de Permisos

```bash
# Síntomas
PermissionError: [Errno 13] Permission denied

# Solución
sudo chown -R prestamos:prestamos /home/prestamos/Sistema_prestamos_personales
chmod +x /home/prestamos/Sistema_prestamos_personales/app.py
```

#### 2. Port Already in Use

```bash
# Encontrar proceso usando puerto 5000
lsof -i :5000
# COMMAND PID USER
# python  1234 prestamos

# Matar proceso
kill 1234

# O cambiar puerto en .env
PORT=5001
```

#### 3. Database Locked

```bash
# Síntomas
sqlite3.OperationalError: database is locked

# Soluciones
# 1. Verificar procesos usando DB
lsof database.sqlite

# 2. Reiniciar aplicación
sudo supervisorctl restart prestamos

# 3. Verificar WAL mode
sqlite3 database.sqlite "PRAGMA journal_mode;"
```

#### 4. SSL Certificate Issues

```bash
# Renovar certificado
sudo certbot renew

# Test configuración SSL
sudo nginx -t

# Verificar certificado
openssl x509 -in /etc/letsencrypt/live/your-domain.com/fullchain.pem -text -noout
```

### Logs de Diagnóstico

```bash
# Logs de aplicación
tail -f /home/prestamos/logs/prestamos.log

# Logs de Nginx
sudo tail -f /var/log/nginx/prestamos.error.log

# Logs de Supervisor
sudo supervisorctl tail -f prestamos

# Logs del sistema
sudo journalctl -u nginx -f
sudo journalctl -u supervisor -f
```

## ✅ Checklist de Producción

### Pre-Deployment

- [ ] **Configuración de seguridad**
  - [ ] SECRET_KEY generada criptográficamente
  - [ ] DEBUG=false en .env
  - [ ] Credenciales por defecto cambiadas
  - [ ] HTTPS configurado con SSL válido
  - [ ] Security headers configurados
  - [ ] Rate limiting activado

- [ ] **Base de datos**
  - [ ] WAL mode activado para SQLite
  - [ ] Backup inicial creado
  - [ ] Migraciones ejecutadas
  - [ ] Índices optimizados creados

- [ ] **Servidor**
  - [ ] Firewall configurado (UFW/iptables)
  - [ ] fail2ban configurado
  - [ ] SSH hardening aplicado
  - [ ] Automatic security updates habilitado
  - [ ] Supervisor/systemd configurado

- [ ] **Monitoreo**
  - [ ] Health check endpoint funcionando
  - [ ] Logs configurados con rotación
  - [ ] Uptime monitoring configurado
  - [ ] Alertas de error configuradas

### Post-Deployment

- [ ] **Testing funcional**
  - [ ] Login con nuevas credenciales
  - [ ] CRUD de préstamos funcionando
  - [ ] Generación de reportes PDF
  - [ ] Dashboard cargando correctamente
  - [ ] PWA funcionando offline

- [ ] **Performance**
  - [ ] Tiempo de respuesta < 2 segundos
  - [ ] Cache funcionando correctamente
  - [ ] Compresión gzip activada
  - [ ] Static assets servidos correctamente

- [ ] **Seguridad**
  - [ ] SSL Labs test grade A
  - [ ] Security headers test passed
  - [ ] No credenciales expuestas
  - [ ] Logs de seguridad funcionando

- [ ] **Backup y recuperación**
  - [ ] Backup automático configurado
  - [ ] Script de restauración probado
  - [ ] Documentación de recuperación disponible

### Maintenance

- [ ] **Rutinas periódicas**
  - [ ] Backup verification mensual
  - [ ] SSL certificate renewal check
  - [ ] Security updates installation
  - [ ] Performance monitoring review
  - [ ] Log analysis y cleanup

---

Esta guía debe adaptarse según tus necesidades específicas. Para dudas sobre el despliegue, consulta el [FAQ](../README.md#-faq) o abre un issue en GitHub.

**¡Tu sistema está listo para producción! 🎉**