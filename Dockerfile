# =============================================================================
# Dockerfile para Sistema de Gestión de Préstamos
# =============================================================================
# 
# Este archivo permite ejecutar la aplicación en cualquier servidor con Docker.
# No afecta el deployment actual en PythonAnywhere.
#
# Uso:
#   docker build -t prestamos-app .
#   docker run -p 5000:5000 prestamos-app
#
# =============================================================================

# Imagen base Python 3.11 (slim para menor tamaño)
FROM python:3.11-slim

# Variables de entorno
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    PORT=5000

# Instalar dependencias del sistema para WeasyPrint (PDFs)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# Crear directorio de trabajo
WORKDIR /app

# Copiar requirements primero (aprovecha Docker cache)
COPY requirements.txt .

# Instalar dependencias Python
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir gunicorn

# Copiar código de la aplicación
COPY . .

# Crear directorios necesarios
RUN mkdir -p logs secure_backups security_data

# Puerto expuesto
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:5000/ || exit 1

# Comando de inicio con Gunicorn (servidor de producción)
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "4", "app:app"]
