# Guía de Solución de Problemas - Sistema de Gestión de Préstamos

Esta guía contiene soluciones a los problemas más comunes que pueden surgir durante la instalación, configuración y uso del Sistema de Gestión de Préstamos.

## 📋 Tabla de Contenidos

- [Problemas de Instalación](#problemas-de-instalación)
- [Problemas de Base de Datos](#problemas-de-base-de-datos)
- [Problemas de Autenticación](#problemas-de-autenticación)
- [Problemas de Performance](#problemas-de-performance)
- [Problemas de PWA](#problemas-de-pwa)
- [Problemas de Seguridad](#problemas-de-seguridad)
- [Problemas Comunes de Usuario](#problemas-comunes-de-usuario)
- [Errores de Cálculos](#errores-de-cálculos)
- [Problemas de Despliegue](#problemas-de-despliegue)
- [Herramientas de Diagnóstico](#herramientas-de-diagnóstico)
- [FAQ Técnico](#faq-técnico)

## 🔧 Problemas de Instalación

### Error: `ModuleNotFoundError: No module named 'flask'`

**Síntomas:**
```bash
Traceback (most recent call last):
  File "app.py", line 1, in <module>
    from flask import Flask, render_template, request
ModuleNotFoundError: No module named 'flask'
```

**Causa:** Las dependencias no están instaladas correctamente.

**Solución:**
```bash
# Verificar que el entorno virtual está activado
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

# Instalar dependencias
pip install -r requirements.txt

# Verificar instalación
pip list | findstr flask    # Windows
pip list | grep flask       # Linux/Mac
```

**Prevención:**
- Siempre activar el entorno virtual antes de trabajar
- Usar `pip freeze > requirements.txt` para actualizar dependencias

### Error: `Permission denied` al crear entorno virtual

**Síntomas:**
```bash
PermissionError: [WinError 5] Access is denied
```

**Causa:** Permisos insuficientes o políticas de ejecución de PowerShell.

**Solución Windows:**
```powershell
# Ejecutar PowerShell como administrador
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# Crear entorno virtual
python -m venv venv

# O usar --without-pip si hay problemas
python -m venv venv --without-pip
```

**Solución Linux/Mac:**
```bash
# Verificar permisos del directorio
ls -la

# Cambiar permisos si es necesario
chmod 755 .

# Usar sudo solo si es absolutamente necesario
sudo python -m venv venv
sudo chown -R $USER:$USER venv
```

### Error: `ImportError: cannot import name 'escape' from 'jinja2'`

**Síntomas:**
```bash
ImportError: cannot import name 'escape' from 'jinja2'
```

**Causa:** Versión incompatible de Jinja2 con Flask.

**Solución:**
```bash
# Actualizar Flask y Jinja2 a versiones compatibles
pip install --upgrade Flask>=2.3.0 Jinja2>=3.1.0

# O instalar versiones específicas
pip install Flask==2.3.3 Jinja2==3.1.2

# Verificar compatibilidad
pip check
```

### Error: `sqlite3.OperationalError: unable to open database file`

**Síntomas:**
```bash
sqlite3.OperationalError: unable to open database file "database.sqlite"
```

**Causa:** Archivo de base de datos no existe o permisos incorrectos.

**Solución:**
```bash
# Inicializar base de datos (Nueva Arquitectura)
python -c "from app.infrastructure.database.schema import init_database; init_database()"

# Verificar permisos del archivo
ls -la database.sqlite

# Corregir permisos si es necesario (Linux/Mac)
chmod 644 database.sqlite

# Windows: Click derecho > Propiedades > Seguridad > Editar permisos
```

## 🗄️ Problemas de Base de Datos

### Error: `FOREIGN KEY constraint failed`

**Síntomas:**
```bash
sqlite3.IntegrityError: FOREIGN KEY constraint failed
```

**Causa:** Intento de insertar registro con clave foránea inexistente.

**Solución:**
```python
# Verificar que el cliente existe antes de crear préstamo
def crear_prestamo_seguro(datos_prestamo):
    with obtener_conexion_db() as conn:
        cursor = conn.cursor()

        # Verificar cliente existe
        cursor.execute("""
            SELECT id FROM clientes
            WHERE id = ? AND activo = 1
        """, (datos_prestamo['cliente_id'],))

        if not cursor.fetchone():
            raise ValueError("Cliente no existe o está inactivo")

        # Continuar con creación del préstamo
```

**Prevención:**
- Siempre validar claves foráneas antes de insertar
- Usar transacciones para operaciones relacionadas

### Base de datos corrupta

**Síntomas:**
```bash
sqlite3.DatabaseError: database disk image is malformed
```

**Causa:** Archivo de base de datos corrupto por cierre inesperado.

**Solución:**
```bash
# 1. Hacer backup del archivo corrupto
cp database.sqlite database_corrupted_backup.sqlite

# 2. Intentar reparar con sqlite3
sqlite3 database.sqlite ".recover" > recovery.sql

# 3. Crear nueva base de datos
mv database.sqlite database_old.sqlite
python -c "from app.infrastructure.database.schema import init_database; init_database()"

# 4. Importar datos recuperados
sqlite3 database.sqlite < recovery.sql

# 5. Verificar integridad
sqlite3 database.sqlite "PRAGMA integrity_check;"
```

**Prevención:**
- Implementar respaldos automáticos regulares
- Usar transacciones apropiadamente
- Cerrar conexiones correctamente

### Bloqueos de base de datos

**Síntomas:**
```bash
sqlite3.OperationalError: database is locked
```

**Causa:** Múltiples procesos accediendo la BD simultáneamente.

**Solución Inmediata:**
```bash
# Verificar procesos usando la BD
lsof database.sqlite  # Linux/Mac
# Windows: Usar Process Explorer

# Terminar procesos si es seguro
pkill -f "python.*app.py"

# Reiniciar la aplicación
python app.py
```

**Solución Permanente:**
```python
# En db.py - Implementar timeout y reintentos
def obtener_conexion_db():
    """Obtiene conexión con manejo de locks."""
    max_intentos = 3
    for intento in range(max_intentos):
        try:
            conn = sqlite3.connect(
                DATABASE_PATH,
                timeout=30.0,  # 30 segundos timeout
                check_same_thread=False
            )
            conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging
            return conn
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and intento < max_intentos - 1:
                time.sleep(1)  # Esperar 1 segundo
                continue
            raise
```

### Performance lenta en consultas

**Síntomas:** Consultas toman más de 3 segundos en completarse.

**Diagnóstico:**
```python
# Agregar logging de tiempo en db.py
import time
import logging

def ejecutar_consulta_con_tiempo(query, params=None):
    inicio = time.time()
    try:
        with obtener_conexion_db() as conn:
            cursor = conn.cursor()
            if params:
                resultado = cursor.execute(query, params).fetchall()
            else:
                resultado = cursor.execute(query).fetchall()
    finally:
        tiempo_total = time.time() - inicio
        if tiempo_total > 1.0:  # Log consultas lentas
            logging.warning(f"Consulta lenta: {tiempo_total:.2f}s - {query[:100]}")

    return resultado
```

**Solución:**
```bash
# Ejecutar optimizador de BD
python db_optimizer.py

# Verificar índices existentes
sqlite3 database.sqlite ".schema" | grep INDEX

# Analizar estadísticas de consultas
sqlite3 database.sqlite "ANALYZE;"
```

## 🔐 Problemas de Autenticación

### No puedo iniciar sesión con credenciales por defecto

**Síntomas:** Login falla con username: `admin`, password: `55118189`

**Causa:** Credenciales cambiadas o base de datos no inicializada.

**Solución:**
```python
# Si no existe, crear usuario admin mediante el script de setup inicial
python initial_setup.py
```

### Error: `bcrypt._exceptions.InvalidHashError`

**Síntomas:**
```bash
bcrypt._exceptions.InvalidHashError: Invalid salt
```

**Causa:** Hash de password corrupto en la base de datos.

**Solución:**
```python
# Resetear password del usuario afectado
from auth import hash_password

# Conectar a BD y actualizar
with obtener_conexion_db() as conn:
    cursor = conn.cursor()
    nuevo_hash = hash_password('nueva_password_temporal')
    cursor.execute("""
        UPDATE usuarios
        SET password_hash = ?
        WHERE username = ?
    """, (nuevo_hash, 'username_afectado'))
    conn.commit()
```

### Sesión expira muy rápido

**Síntomas:** Usuario debe hacer login cada pocos minutos.

**Causa:** Configuración de sesión muy restrictiva.

**Solución:**
```python
# En config.py - Ajustar tiempo de sesión
from datetime import timedelta

class Config:
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)  # 8 horas en lugar de 30 min
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = False  # Solo True en HTTPS
    SESSION_COOKIE_SAMESITE = 'Lax'

# En app.py - Configurar sesión
@app.before_request
def make_session_permanent():
    session.permanent = True
```

### Error: `csrf token missing`

**Síntomas:** Formularios fallan con error CSRF.

**Causa:** Token CSRF no incluido o expirado.

**Solución:**
```html
<!-- En todos los formularios HTML -->
<form method="POST">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}"/>
    <!-- Resto del formulario -->
</form>
```

```python
# En app.py - Configurar CSRF
from flask_wtf.csrf import CSRFProtect

csrf = CSRFProtect(app)

# Excluir endpoints específicos si es necesario
@app.route('/api/webhook', methods=['POST'])
@csrf.exempt
def webhook():
    pass
```

## ⚡ Problemas de Performance

### Aplicación muy lenta

**Síntomas:** Páginas tardan más de 5 segundos en cargar.

**Diagnóstico:**
```python
# Agregar profiling en app.py
import time
from functools import wraps

def monitor_tiempo(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        inicio = time.time()
        resultado = f(*args, **kwargs)
        tiempo_total = time.time() - inicio
        if tiempo_total > 2.0:
            print(f"⚠️  Función lenta: {f.__name__} - {tiempo_total:.2f}s")
        return resultado
    return decorated_function

# Aplicar a rutas lentas
@app.route('/dashboard')
@monitor_tiempo
def dashboard():
    # código existente
```

**Solución:**
```python
# 1. Optimizar consultas de base de datos
# En lugar de N+1 queries:
def obtener_prestamos_con_clientes_lento():
    prestamos = obtener_prestamos()
    for prestamo in prestamos:
        prestamo['cliente'] = obtener_cliente(prestamo['cliente_id'])
    return prestamos

# Usar JOIN:
def obtener_prestamos_con_clientes_rapido():
    with obtener_conexion_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.*, c.nombre, c.cedula, c.telefono
            FROM prestamos p
            JOIN clientes c ON p.cliente_id = c.id
            WHERE p.activo = 1
            ORDER BY p.fecha_creacion DESC
        """)
        return cursor.fetchall()

# 2. Implementar caché
from functools import lru_cache

@lru_cache(maxsize=128)
def calcular_estadisticas_dashboard():
    # Cálculos costosos aquí
    pass

# 3. Paginación
@app.route('/prestamos')
def prestamos():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page

    with obtener_conexion_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM prestamos
            LIMIT ? OFFSET ?
        """, (per_page, offset))
        prestamos = cursor.fetchall()
```

### Alto uso de memoria

**Síntomas:** Proceso Python consume más de 500MB RAM.

**Diagnóstico:**
```python
import psutil
import os

def monitorear_memoria():
    proceso = psutil.Process(os.getpid())
    memoria_mb = proceso.memory_info().rss / 1024 / 1024
    print(f"Memoria usada: {memoria_mb:.1f} MB")
    return memoria_mb

# Ejecutar en rutas críticas
@app.route('/dashboard')
def dashboard():
    memoria_inicial = monitorear_memoria()
    # ... lógica del dashboard ...
    memoria_final = monitorear_memoria()
    if memoria_final - memoria_inicial > 50:  # +50MB
        print(f"⚠️  Posible leak de memoria: +{memoria_final - memoria_inicial:.1f}MB")
```

**Solución:**
```python
# 1. Cerrar conexiones apropiadamente
def obtener_datos_con_cleanup():
    conn = None
    try:
        conn = obtener_conexion_db()
        # ... operaciones ...
        return datos
    finally:
        if conn:
            conn.close()

# 2. Limitar tamaño de caché
from functools import lru_cache

@lru_cache(maxsize=64)  # Reducir de 128 a 64
def funcion_con_cache():
    pass

# 3. Procesar datos en chunks
def procesar_grandes_datasets(datos):
    chunk_size = 1000
    for i in range(0, len(datos), chunk_size):
        chunk = datos[i:i + chunk_size]
        procesar_chunk(chunk)
        # Liberar memoria del chunk
        del chunk
```

## 📱 Problemas de PWA

### Service Worker no actualiza

**Síntomas:** Cambios en la aplicación no se reflejan en dispositivos móviles.

**Causa:** Service Worker cachea versión anterior.

**Solución:**
```javascript
// En static/sw.js - Incrementar versión
const CACHE_NAME = 'prestamos-v1.1.1';  // Cambiar versión

// Forzar actualización del SW
self.addEventListener('message', event => {
    if (event.data && event.data.type === 'SKIP_WAITING') {
        self.skipWaiting();
    }
});

// En plantillas HTML - Forzar actualización
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/static/sw.js').then(registration => {
        // Verificar actualizaciones cada 30 segundos
        setInterval(() => {
            registration.update();
        }, 30000);
    });
}
```

### PWA no se puede instalar

**Síntomas:** Navegador no muestra opción "Instalar App".

**Causa:** Manifest.json incorrecto o HTTPS requerido.

**Verificación:**
```bash
# Verificar manifest.json
curl -s http://localhost:5000/static/manifest.json | python -m json.tool

# En DevTools > Application > Manifest
# Verificar todos los campos requeridos
```

**Solución:**
```json
{
  "name": "Sistema de Gestión de Préstamos",
  "short_name": "Préstamos",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#ffffff",
  "theme_color": "#2563eb",
  "icons": [
    {
      "src": "static/icons/icon-192x192.png",
      "sizes": "192x192",
      "type": "image/png"
    },
    {
      "src": "static/icons/icon-512x512.png",
      "sizes": "512x512",
      "type": "image/png"
    }
  ]
}
```

### Notificaciones push no funcionan

**Síntomas:** `registration.showNotification()` falla.

**Causa:** Permisos no otorgados o contexto HTTP.

**Solución:**
```javascript
// Solicitar permisos apropiadamente
async function solicitarPermisoNotificaciones() {
    if (!('Notification' in window)) {
        console.log('Este navegador no soporta notificaciones');
        return false;
    }

    if (Notification.permission === 'granted') {
        return true;
    }

    if (Notification.permission !== 'denied') {
        const permission = await Notification.requestPermission();
        return permission === 'granted';
    }

    return false;
}

// Verificar contexto seguro
if (!window.isSecureContext) {
    console.log('Notificaciones requieren contexto seguro (HTTPS)');
}
```

## 🛡️ Problemas de Seguridad

### Olvidé mi contraseña y mis preguntas de seguridad

**Síntomas:** No puedo acceder y no recuerdo las respuestas de seguridad.

**Solución:**
Usa tu **Clave de Recuperación Maestra** (si la generaste previamente):
1. Ve a `/forgot_password`.
2. Introduce tu nombre de usuario.
3. Si el sistema detecta que tienes una clave generada, te permitirá introducirla.
5. Sigue las instrucciones para establecer una nueva contraseña.

**Prevención:**
- Genera siempre tu clave de recuperación en **Panel Admin > Seguridad > Clave de Recuperación**.
- Guarda la clave en un gestor de contraseñas u offline.

### Error: `Rate limit exceeded`

**Síntomas:** Usuario no puede hacer login después de varios intentos.

**Causa:** Rate limiting activado por intentos fallidos.

**Solución:**
```python
# Verificar logs de seguridad
with open('security_logs.json', 'r') as f:
    import json
    logs = json.load(f)
    for log in logs[-10:]:  # Últimos 10 logs
        print(f"{log['timestamp']}: {log['event']} - {log['details']}")

# Limpiar rate limits para IP específica
def limpiar_rate_limit_ip(ip_address):
    # Implementar según tu sistema de rate limiting
    # Ejemplo: eliminar de Redis/memoria
    pass

# Reset manual en login_counter.json
import json
with open('login_counter.json', 'r+') as f:
    data = json.load(f)
    # Eliminar IP específica
    if 'IP_ESPECIFICA' in data:
        del data['IP_ESPECIFICA']
    f.seek(0)
    json.dump(data, f)
    f.truncate()
```

### Headers de seguridad faltantes

**Síntomas:** Escáneres de seguridad reportan headers faltantes.

**Verificación:**
```bash
# Verificar headers con curl
curl -I http://localhost:5000/

# Usar herramientas online
# https://securityheaders.com/
```

**Solución:**
```python
# En security_middleware.py
@app.after_request
def set_security_headers(response):
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self' 'unsafe-inline'"
    return response
```

### Logs de seguridad muy grandes

**Síntomas:** Archivo security_logs.json crece indefinidamente.

**Solución:**
```python
# Implementar rotación de logs
import json
import os
from datetime import datetime, timedelta

def rotar_logs_seguridad():
    archivo_logs = 'security_logs.json'
    if not os.path.exists(archivo_logs):
        return

    with open(archivo_logs, 'r') as f:
        logs = json.load(f)

    # Mantener solo últimos 30 días
    fecha_limite = datetime.now() - timedelta(days=30)
    logs_filtrados = [
        log for log in logs
        if datetime.fromisoformat(log['timestamp'].replace('Z', '+00:00')) > fecha_limite
    ]

    # Backup si se eliminan muchos logs
    if len(logs) - len(logs_filtrados) > 100:
        backup_name = f'security_logs_backup_{datetime.now().strftime("%Y%m%d")}.json'
        with open(backup_name, 'w') as f:
            json.dump(logs, f, indent=2)

    # Escribir logs filtrados
    with open(archivo_logs, 'w') as f:
        json.dump(logs_filtrados, f, indent=2)

# Ejecutar rotación semanalmente
import schedule
schedule.every().week.do(rotar_logs_seguridad)
```

## 👥 Problemas Comunes de Usuario

### No puedo crear un nuevo préstamo

**Síntomas:** Formulario de nuevo préstamo muestra errores de validación.

**Verificaciones:**
```python
# Verificar validaciones en el frontend
def debug_validacion_prestamo(datos):
    errores = []

    # Monto
    try:
        monto = float(datos.get('monto', 0))
        if monto < 10000:
            errores.append("Monto mínimo: $10,000")
        elif monto > 500000:
            errores.append("Monto máximo: $500,000")
    except (ValueError, TypeError):
        errores.append("Monto debe ser numérico")

    # Tasa de interés
    try:
        tasa = float(datos.get('tasa_interes', 0))
        if tasa < 0 or tasa > 100:
            errores.append("Tasa de interés debe estar entre 0% y 100%")
    except (ValueError, TypeError):
        errores.append("Tasa debe ser numérica")

    # Cliente
    cliente_id = datos.get('cliente_id')
    if not cliente_id:
        errores.append("Debe seleccionar un cliente")

    return errores

# Usar en el endpoint
@app.route('/nuevo', methods=['POST'])
def crear_prestamo():
    errores = debug_validacion_prestamo(request.form)
    if errores:
        for error in errores:
            flash(error, 'error')
        return redirect(url_for('nuevo'))
```

### Los cálculos no coinciden con mi calculadora

**Síntomas:** Cuotas calculadas difieren de calculadoras externas.

**Verificación:**
```python
# Función de debug para cálculos
def debug_calculo_cuota(monto, tasa_anual, num_cuotas):
    print(f"Parámetros de entrada:")
    print(f"  Monto: ${monto:,.2f}")
    print(f"  Tasa anual: {tasa_anual:.2%}")
    print(f"  Número de cuotas: {num_cuotas}")

    tasa_mensual = tasa_anual / 12
    print(f"  Tasa mensual: {tasa_mensual:.6f}")

    if tasa_mensual == 0:
        cuota = monto / num_cuotas
        print(f"  Cálculo sin interés: ${cuota:.2f}")
    else:
        factor = (1 + tasa_mensual) ** num_cuotas
        print(f"  Factor: {factor:.6f}")

        cuota = monto * (tasa_mensual * factor) / (factor - 1)
        print(f"  Cuota calculada: ${cuota:.2f}")

    return cuota

# Ejemplo de uso
debug_calculo_cuota(100000, 0.15, 12)
```

### Reportes no se generan

**Síntomas:** Click en "Generar Reporte" no produce PDF.

**Diagnóstico:**
```python
# Verificar ReportLab
try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import letter
    print("✅ ReportLab disponible")

    # Probar generación básica
    c = canvas.Canvas("test.pdf", pagesize=letter)
    c.drawString(100, 750, "Test PDF")
    c.save()
    print("✅ PDF de prueba creado")

except ImportError as e:
    print(f"❌ Error con ReportLab: {e}")
    print("Solución: pip install reportlab")

except Exception as e:
    print(f"❌ Error generando PDF: {e}")
```

**Solución:**
```bash
# Reinstalar ReportLab
pip uninstall reportlab
pip install reportlab

# Verificar permisos de escritura
touch test_file.pdf
ls -la test_file.pdf
rm test_file.pdf

# En Windows, verificar que el directorio es escribible
```

### Búsqueda no encuentra resultados

**Síntomas:** La búsqueda no devuelve clientes que deberían existir.

**Diagnóstico:**
```python
# Debug de búsqueda
def debug_busqueda(termino):
    with obtener_conexion_db() as conn:
        cursor = conn.cursor()

        # Búsqueda exacta
        cursor.execute("SELECT * FROM clientes WHERE nombre = ?", (termino,))
        exactos = cursor.fetchall()
        print(f"Resultados exactos: {len(exactos)}")

        # Búsqueda LIKE
        cursor.execute("SELECT * FROM clientes WHERE nombre LIKE ?", (f'%{termino}%',))
        similares = cursor.fetchall()
        print(f"Resultados similares: {len(similares)}")

        # Ver todos los nombres para comparar
        cursor.execute("SELECT nombre FROM clientes LIMIT 10")
        nombres = cursor.fetchall()
        print("Nombres en BD:", [n[0] for n in nombres])

debug_busqueda("Juan")
```

## 🧮 Errores de Cálculos

### Interés compuesto vs. simple

**Problema:** Confusión entre tipos de interés.

**Solución:**
```python
def calcular_interes_simple(capital, tasa_anual, tiempo_años):
    """Interés simple: I = C * r * t"""
    interes = capital * tasa_anual * tiempo_años
    monto_final = capital + interes
    return interes, monto_final

def calcular_interes_compuesto(capital, tasa_anual, tiempo_años, capitalizacion_anual=12):
    """Interés compuesto: M = C(1 + r/n)^(nt)"""
    import math
    tasa_periodo = tasa_anual / capitalizacion_anual
    num_periodos = capitalizacion_anual * tiempo_años
    monto_final = capital * (1 + tasa_periodo) ** num_periodos
    interes = monto_final - capital
    return interes, monto_final

# Ejemplo de diferencias
capital = 100000
tasa = 0.15  # 15% anual
tiempo = 1    # 1 año

print("Interés Simple:")
i_simple, m_simple = calcular_interes_simple(capital, tasa, tiempo)
print(f"  Interés: ${i_simple:,.2f}")
print(f"  Monto final: ${m_simple:,.2f}")

print("Interés Compuesto (mensual):")
i_compuesto, m_compuesto = calcular_interes_compuesto(capital, tasa, tiempo, 12)
print(f"  Interés: ${i_compuesto:,.2f}")
print(f"  Monto final: ${m_compuesto:,.2f}")

print(f"Diferencia: ${m_compuesto - m_simple:,.2f}")
```

### Precisión decimal en cálculos

**Problema:** Errores de redondeo en cálculos financieros.

**Solución:**
```python
from decimal import Decimal, getcontext

# Configurar precisión alta
getcontext().prec = 10

def calcular_cuota_decimal(monto, tasa_mensual, num_cuotas):
    """Cálculo con precisión decimal."""
    monto_d = Decimal(str(monto))
    tasa_d = Decimal(str(tasa_mensual))
    num_cuotas_d = Decimal(str(num_cuotas))

    if tasa_d == 0:
        return float(monto_d / num_cuotas_d)

    factor = (1 + tasa_d) ** num_cuotas_d
    cuota = monto_d * (tasa_d * factor) / (factor - 1)

    return float(cuota.quantize(Decimal('0.01')))

# Comparar con cálculo float
monto = 100000
tasa_mensual = 0.15 / 12
cuotas = 12

cuota_float = calcular_cuota_mensual(monto, tasa_mensual, cuotas)
cuota_decimal = calcular_cuota_decimal(monto, tasa_mensual, cuotas)

print(f"Float:   ${cuota_float:.2f}")
print(f"Decimal: ${cuota_decimal:.2f}")
print(f"Diferencia: ${abs(cuota_float - cuota_decimal):.4f}")
```

## 🚀 Problemas de Despliegue

### Error en Heroku: `Application error`

**Síntomas:** App no inicia en Heroku, muestra página de error.

**Diagnóstico:**
```bash
# Ver logs de Heroku
heroku logs --tail

# Logs específicos del último deploy
heroku logs --source app --dyno web
```

**Soluciones Comunes:**

1. **Puerto incorrecto:**
```python
# En app.py
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
```

2. **Procfile incorrecto:**
```
# Procfile
web: python app.py
```

3. **Variables de entorno faltantes:**
```bash
# Configurar en Heroku
heroku config:set SECRET_KEY=tu_secret_key_aqui
heroku config:set FLASK_ENV=production
```

### Error: `ModuleNotFoundError` en producción

**Causa:** Dependencia no está en requirements.txt.

**Solución:**
```bash
# Generar requirements.txt actualizado
pip freeze > requirements.txt

# Verificar contenido
cat requirements.txt

# Push cambios
git add requirements.txt
git commit -m "Update requirements.txt"
git push heroku main
```

### Base de datos no persiste en Heroku

**Problema:** Datos se pierden al reiniciar dyno.

**Causa:** SQLite no es persistente en Heroku.

**Solución:**
```python
# Usar Heroku Postgres
# 1. Agregar addon
# heroku addons:create heroku-postgresql:hobby-dev

# 2. Instalar psycopg2
# pip install psycopg2-binary

# 3. Modificar config.py
import os

class ProductionConfig:
    DATABASE_URL = os.environ.get('DATABASE_URL', '').replace('postgres://', 'postgresql://')

    if DATABASE_URL:
        # PostgreSQL
        SQLALCHEMY_DATABASE_URI = DATABASE_URL
    else:
        # Fallback a SQLite
        SQLALCHEMY_DATABASE_URI = 'sqlite:///database.sqlite'
```

### SSL Certificate Error

**Síntomas:** HTTPS no funciona correctamente.

**Solución:**
```python
# Forzar HTTPS en producción
@app.before_request
def force_https():
    if not request.is_secure and app.env != 'development':
        return redirect(request.url.replace('http://', 'https://'))

# Headers de seguridad para HTTPS
@app.after_request
def set_secure_headers(response):
    if request.is_secure:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response
```

## 🔍 Herramientas de Diagnóstico

### Script de diagnóstico completo

```python
#!/usr/bin/env python3
"""
Script de diagnóstico del Sistema de Gestión de Préstamos
"""

import os
import sys
import sqlite3
import json
import psutil
from datetime import datetime

def diagnosticar_sistema():
    print("🔍 Diagnóstico del Sistema de Gestión de Préstamos")
    print("=" * 60)

    # 1. Información del sistema
    print("\n1. 📊 Información del Sistema:")
    print(f"   Python: {sys.version}")
    print(f"   OS: {os.name}")
    print(f"   Directorio actual: {os.getcwd()}")

    # 2. Verificar archivos críticos
    print("\n2. 📁 Archivos Críticos:")
    archivos_criticos = [
        'app.py', 'db.py', 'auth.py', 'config.py',
        'requirements.txt', '.env', 'database.sqlite'
    ]

    for archivo in archivos_criticos:
        exists = "✅" if os.path.exists(archivo) else "❌"
        print(f"   {exists} {archivo}")

        if archivo == 'database.sqlite' and os.path.exists(archivo):
            size = os.path.getsize(archivo) / 1024  # KB
            print(f"      Tamaño: {size:.1f} KB")

    # 3. Verificar dependencias
    print("\n3. 📦 Dependencias:")
    try:
        import flask
        print(f"   ✅ Flask: {flask.__version__}")
    except ImportError:
        print("   ❌ Flask: No instalado")

    try:
        import bcrypt
        print(f"   ✅ bcrypt: {bcrypt.__version__}")
    except ImportError:
        print("   ❌ bcrypt: No instalado")

    try:
        import reportlab
        print(f"   ✅ ReportLab: {reportlab.Version}")
    except ImportError:
        print("   ❌ ReportLab: No instalado")

    # 4. Verificar base de datos
    print("\n4. 🗄️ Base de Datos:")
    if os.path.exists('database.sqlite'):
        try:
            conn = sqlite3.connect('database.sqlite')
            cursor = conn.cursor()

            # Contar tablas
            cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
            num_tablas = cursor.fetchone()[0]
            print(f"   ✅ Tablas: {num_tablas}")

            # Contar registros principales
            tablas_principales = ['usuarios', 'clientes', 'prestamos', 'abonos']
            for tabla in tablas_principales:
                try:
                    cursor.execute(f"SELECT COUNT(*) FROM {tabla}")
                    count = cursor.fetchone()[0]
                    print(f"   📊 {tabla}: {count} registros")
                except sqlite3.OperationalError:
                    print(f"   ❌ {tabla}: Tabla no existe")

            conn.close()
        except Exception as e:
            print(f"   ❌ Error conectando: {e}")
    else:
        print("   ❌ Archivo de BD no existe")

    # 5. Verificar logs de seguridad
    print("\n5. 🔒 Logs de Seguridad:")
    if os.path.exists('security_logs.json'):
        try:
            with open('security_logs.json', 'r') as f:
                logs = json.load(f)
            print(f"   ✅ Eventos registrados: {len(logs)}")

            # Últimos 5 eventos
            if logs:
                print("   📝 Últimos eventos:")
                for log in logs[-5:]:
                    timestamp = log.get('timestamp', 'N/A')
                    event = log.get('event', 'N/A')
                    print(f"      {timestamp}: {event}")
        except Exception as e:
            print(f"   ❌ Error leyendo logs: {e}")
    else:
        print("   ⚠️  Archivo de logs no existe")

    # 6. Uso de recursos
    print("\n6. 💻 Recursos del Sistema:")
    try:
        # Memoria
        memoria = psutil.virtual_memory()
        print(f"   📊 RAM disponible: {memoria.available / (1024**3):.1f} GB / {memoria.total / (1024**3):.1f} GB")

        # Disco
        disco = psutil.disk_usage('.')
        print(f"   💾 Espacio libre: {disco.free / (1024**3):.1f} GB")

        # CPU
        cpu_percent = psutil.cpu_percent(interval=1)
        print(f"   ⚡ CPU: {cpu_percent}%")

    except ImportError:
        print("   ❌ psutil no disponible")

    # 7. Verificar configuración
    print("\n7. ⚙️ Configuración:")
    env_vars = ['SECRET_KEY', 'FLASK_ENV', 'DATABASE_PATH']
    for var in env_vars:
        value = os.environ.get(var, 'No configurado')
        if var == 'SECRET_KEY' and value != 'No configurado':
            value = '***' + value[-4:]  # Mostrar solo últimos 4 chars
        print(f"   📝 {var}: {value}")

    print("\n" + "=" * 60)
    print("✅ Diagnóstico completado")
    print("\nSi encuentras problemas, revisa la documentación en docs/TROUBLESHOOTING.md")

if __name__ == '__main__':
    diagnosticar_sistema()
```

### Script de verificación de dependencias

```bash
#!/bin/bash
# check_dependencies.sh

echo "🔍 Verificación de Dependencias"
echo "==============================="

# Verificar Python
python_version=$(python --version 2>&1)
echo "📍 $python_version"

# Verificar pip
pip_version=$(pip --version 2>&1)
echo "📦 $pip_version"

# Verificar entorno virtual
if [[ "$VIRTUAL_ENV" != "" ]]; then
    echo "✅ Entorno virtual activo: $VIRTUAL_ENV"
else
    echo "⚠️  Entorno virtual no activo"
fi

# Verificar dependencias principales
echo ""
echo "📋 Dependencias principales:"

dependencies=("flask" "bcrypt" "reportlab" "python-dateutil" "psutil" "Pillow")

for dep in "${dependencies[@]}"; do
    if pip show "$dep" >/dev/null 2>&1; then
        version=$(pip show "$dep" | grep Version | cut -d' ' -f2)
        echo "✅ $dep: $version"
    else
        echo "❌ $dep: No instalado"
    fi
done

# Verificar conflictos
echo ""
echo "🔍 Verificando conflictos..."
pip check

echo ""
echo "✅ Verificación completada"
```

## ❓ FAQ Técnico

### ¿Puedo cambiar de SQLite a PostgreSQL?

**Respuesta:** Sí, pero requiere modificaciones en el código.

```python
# 1. Instalar psycopg2
pip install psycopg2-binary

# 2. Modificar config.py
class Config:
    if os.environ.get('DATABASE_URL'):
        # PostgreSQL
        DATABASE_URL = os.environ.get('DATABASE_URL')
    else:
        # SQLite
        DATABASE_PATH = 'database.sqlite'

# 3. Adaptar funciones de DB
def obtener_conexion_db():
    if hasattr(app.config, 'DATABASE_URL'):
        import psycopg2
        return psycopg2.connect(app.config['DATABASE_URL'])
    else:
        import sqlite3
        return sqlite3.connect(app.config['DATABASE_PATH'])
```

### ¿Cómo hacer backup automático?

```python
# Script de backup automático
import shutil
import os
from datetime import datetime
import schedule

def hacer_backup():
    """Crear backup de la base de datos."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_name = f'backup_database_{timestamp}.sqlite'
    backup_dir = 'backups'

    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)

    backup_path = os.path.join(backup_dir, backup_name)
    shutil.copy2('database.sqlite', backup_path)

    print(f"✅ Backup creado: {backup_path}")

    # Limpiar backups antiguos (mantener últimos 7)
    backups = sorted([f for f in os.listdir(backup_dir) if f.startswith('backup_')])
    if len(backups) > 7:
        for old_backup in backups[:-7]:
            os.remove(os.path.join(backup_dir, old_backup))
            print(f"🗑️ Backup antiguo eliminado: {old_backup}")

# Programar backup diario
schedule.every().day.at("02:00").do(hacer_backup)

# Ejecutar en background
import threading
def run_scheduler():
    while True:
        schedule.run_pending()
        time.sleep(3600)  # Verificar cada hora

threading.Thread(target=run_scheduler, daemon=True).start()
```

### ¿Cómo monitorear el rendimiento?

```python
# Middleware de monitoreo
import time
from flask import g, request
import json

@app.before_request
def before_request():
    g.start_time = time.time()

@app.after_request
def after_request(response):
    duration = time.time() - g.start_time

    # Log requests lentos
    if duration > 2.0:  # >2 segundos
        log_data = {
            'timestamp': datetime.now().isoformat(),
            'method': request.method,
            'path': request.path,
            'duration': round(duration, 3),
            'status_code': response.status_code,
            'ip': request.remote_addr
        }

        with open('performance_logs.json', 'a') as f:
            f.write(json.dumps(log_data) + '\n')

    return response
```

### ¿Cómo implementar multi-tenancy?

```python
# Esquema básico de multi-tenancy
class TenantMiddleware:
    def __init__(self, app):
        self.app = app
        app.before_request(self.load_tenant)

    def load_tenant(self):
        # Obtener tenant del subdominio o header
        tenant = request.headers.get('X-Tenant-ID') or self.extract_tenant_from_host()
        g.tenant_id = tenant

        # Configurar conexión DB específica del tenant
        if tenant:
            g.db_name = f'database_{tenant}.sqlite'
        else:
            g.db_name = 'database.sqlite'

    def extract_tenant_from_host(self):
        host = request.host.split('.')[0]
        return host if host != 'www' else None

# Modificar funciones de DB para usar tenant
def obtener_conexion_db():
    db_name = getattr(g, 'db_name', 'database.sqlite')
    return sqlite3.connect(db_name)
```

---

## 📞 Soporte Adicional

Si los problemas persisten después de seguir esta guía:

1. **Consulta la documentación completa** en `docs/`
2. **Revisa los logs** del sistema y de seguridad
3. **Ejecuta el script de diagnóstico** incluido
4. **Busca en GitHub Issues** problemas similares
5. **Crea un nuevo issue** con toda la información de diagnóstico

### Información a incluir en reportes de bugs:

- Output del script de diagnóstico
- Logs de error completos
- Pasos para reproducir el problema
- Configuración del entorno (OS, Python version, etc.)
- Screenshots si es un problema visual

**Recuerda:** La mayoría de problemas tienen solución documentada. ¡Revisa cuidadosamente antes de reportar!

---

**Última actualización**: Enero 2024
**Versión del documento**: 1.0