# 🔄 Guía para Migrar Base de Datos Existente a PythonAnywhere

**Situación:** Ya tienes clientes y datos en tu base de datos local y quieres mantenerlos en PythonAnywhere.

**Tu base de datos actual:**
- 37 préstamos
- 22 clientes
- 67 abonos
- 19 tablas en total
- Tamaño: ~444 KB

---

## ⚠️ **IMPORTANTE: Antes de Empezar**

1. ✅ **Backup creado:** `backups/database_PRODUCCION_[timestamp].sqlite`
2. ✅ **Integridad verificada:** Base de datos en buen estado
3. ⚠️ **NO ejecutar `init_pythonanywhere.py`** - ese script crearía una base de datos vacía

---

## 🚀 **Opción 1: Migración Directa (Recomendada)**

### Paso 1: Preparar Base de Datos para Subir

**En tu computadora local (Windows):**

```bash
# Crear copia de la base de datos para subir
copy database.sqlite database_para_pythonanywhere.sqlite
```

### Paso 2: Subir Base de Datos a PythonAnywhere

Tienes **3 opciones** para subir el archivo:

#### **Opción A: Interfaz Web de PythonAnywhere (Más Fácil)**

1. **Ir a PythonAnywhere** → Pestaña **"Files"**
2. **Navegar a:** `/home/TU_USERNAME/Sistema_prestamos_personales/`
3. **Click en "Upload a file"**
4. **Seleccionar:** `database.sqlite` de tu computadora
5. **Esperar** a que termine la carga
6. **Renombrar** a `database.sqlite` si es necesario

#### **Opción B: SCP (Si tienes plan pago con SSH)**

```bash
# Desde tu computadora local
scp database.sqlite TU_USERNAME@ssh.pythonanywhere.com:~/Sistema_prestamos_personales/
```

#### **Opción C: Git (NO RECOMENDADO para base de datos)**

⚠️ **NO subir la base de datos a Git** - contiene información sensible de clientes.

### Paso 3: Clonar Código (Sin Base de Datos)

**En PythonAnywhere Bash Console:**

```bash
# Clonar repositorio
git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# Instalar dependencias
pip3.10 install --user -r requirements.txt
```

### Paso 4: Configurar Variables de Entorno

**Crear archivo .env:**

```bash
# Generar SECRET_KEY
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
# Copiar el resultado

# Crear .env
nano .env
```

**Contenido del .env:**

```bash
# Pegar SECRET_KEY generada arriba
SECRET_KEY=TU_SECRET_KEY_GENERADA

# Configuración de entorno
FLASK_ENV=production
DEBUG=false

# Base de datos (ajustar username)
DATABASE_PATH=/home/TU_USERNAME/Sistema_prestamos_personales/database.sqlite

# Alertas
DIAS_ALERTA=3

# Configuración inicial (dejar vacío porque ya tienes usuarios)
ADMIN_USERNAME=
ADMIN_PASSWORD=
FORCE_INITIAL_SETUP=false

# Servidor
PORT=5000
HOST=0.0.0.0
```

**Guardar:** `Ctrl+O`, `Enter`, `Ctrl+X`

### Paso 5: Verificar Base de Datos Subida

```bash
# Verificar que el archivo existe
ls -lh database.sqlite

# Deberías ver algo como:
# -rw-r--r-- 1 username username 444K Nov 05 23:34 database.sqlite

# Verificar datos
python3 -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
cursor = conn.cursor()
cursor.execute('SELECT COUNT(*) FROM prestamos')
print(f'Prestamos: {cursor.fetchone()[0]}')
cursor.execute('SELECT COUNT(*) FROM clientes')
print(f'Clientes: {cursor.fetchone()[0]}')
cursor.execute('SELECT COUNT(*) FROM abonos')
print(f'Abonos: {cursor.fetchone()[0]}')
conn.close()
"

# Debe mostrar:
# Prestamos: 37
# Clientes: 22
# Abonos: 67
```

### Paso 6: Verificar Permisos

```bash
# Asegurarse de que la base de datos tenga permisos correctos
chmod 664 database.sqlite

# Verificar
ls -l database.sqlite
```

### Paso 7: Configurar Web App

Seguir la configuración normal de PythonAnywhere:

1. **Pestaña "Web"** → **"Add a new web app"**
2. **Manual configuration** → **Python 3.10**
3. **Source code:** `/home/TU_USERNAME/Sistema_prestamos_personales`
4. **Working directory:** `/home/TU_USERNAME/Sistema_prestamos_personales`
5. **WSGI file:** Copiar contenido de `pythonanywhere_wsgi.py`
6. **Static files:**
   - URL: `/static/`
   - Directory: `/home/TU_USERNAME/Sistema_prestamos_personales/static`

### Paso 8: Verificar y Probar

1. **Reload** la aplicación
2. **Visitar:** `https://TU_USERNAME.pythonanywhere.com`
3. **Login** con tus credenciales actuales
4. **Verificar** que veas tus clientes y préstamos existentes

---

## 🚀 **Opción 2: Migración por Código (Script Automatizado)**

Si prefieres un enfoque más técnico, puedes usar este script:

```bash
# En PythonAnywhere Bash Console
cd ~/Sistema_prestamos_personales
python3 migrate_database.py
```

*Nota: El script `migrate_database.py` se creará a continuación.*

---

## 🔒 **Seguridad de la Base de Datos**

### ⚠️ **CRÍTICO: NO Subir a Git**

Asegurarse de que `.gitignore` incluya:

```
database.sqlite
database*.sqlite
*.db
*.sqlite
backups/
```

### 🔐 **Backup Regular en PythonAnywhere**

**Crear script de backup:**

```bash
# En PythonAnywhere
cd ~/Sistema_prestamos_personales
nano backup.sh
```

**Contenido del script:**

```bash
#!/bin/bash
# Backup automático de base de datos

# Variables
DB_PATH="/home/TU_USERNAME/Sistema_prestamos_personales/database.sqlite"
BACKUP_DIR="/home/TU_USERNAME/Sistema_prestamos_personales/backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/database_backup_$TIMESTAMP.sqlite"

# Crear directorio de backups si no existe
mkdir -p $BACKUP_DIR

# Crear backup
cp $DB_PATH $BACKUP_FILE

# Comprimir (opcional)
gzip $BACKUP_FILE

# Limpiar backups antiguos (más de 30 días)
find $BACKUP_DIR -name "database_backup_*.sqlite.gz" -mtime +30 -delete

echo "Backup creado: $BACKUP_FILE.gz"
```

**Hacer ejecutable:**

```bash
chmod +x backup.sh
```

**Ejecutar manualmente:**

```bash
./backup.sh
```

**Automatizar (solo plan pago):**

En la pestaña **"Tasks"** de PythonAnywhere:
- **Command:** `/home/TU_USERNAME/Sistema_prestamos_personales/backup.sh`
- **Schedule:** Daily at 03:00 UTC

---

## 📊 **Verificación Post-Migración**

### Checklist de Verificación:

```bash
# 1. Verificar usuarios
python3 -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
cursor = conn.cursor()
cursor.execute('SELECT username FROM usuarios')
users = cursor.fetchall()
print('Usuarios:', [u[0] for u in users])
conn.close()
"

# 2. Verificar prestamos activos
python3 -c "
import sqlite3
from datetime import datetime
conn = sqlite3.connect('database.sqlite')
cursor = conn.cursor()
cursor.execute('SELECT COUNT(*) FROM prestamos WHERE estado = \"activo\"')
print(f'Prestamos activos: {cursor.fetchone()[0]}')
conn.close()
"

# 3. Verificar integridad completa
python3 -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
cursor = conn.cursor()
cursor.execute('PRAGMA integrity_check')
print(f'Integridad: {cursor.fetchone()[0]}')
conn.close()
"
```

### Verificación en la Aplicación Web:

- [ ] Login exitoso con credenciales existentes
- [ ] Dashboard muestra estadísticas correctas
- [ ] Lista de clientes visible y completa
- [ ] Préstamos activos se muestran correctamente
- [ ] Historial de abonos accesible
- [ ] Alertas funcionando
- [ ] Puedes crear nuevos préstamos
- [ ] Puedes registrar nuevos abonos

---

## 🔄 **Sincronización Entre Local y PythonAnywhere**

Si quieres mantener ambas bases de datos sincronizadas:

### Opción 1: Desarrollo Local → Deploy a Producción

1. **Trabajar en local** con tu base de datos
2. **Cuando estés listo:** subir nueva versión a PythonAnywhere
3. **Nunca modificar** datos directamente en PythonAnywhere

### Opción 2: PythonAnywhere como Producción Única

1. **Migrar todo** a PythonAnywhere
2. **Usar PythonAnywhere** como sistema principal
3. **Descargar backups** regularmente para tener copia local

**Recomendación:** Opción 2 para evitar inconsistencias.

---

## 📥 **Descargar Backup desde PythonAnywhere**

Si necesitas traer datos de vuelta a local:

### Desde Interfaz Web:

1. **Files** → navegar a `backups/`
2. **Click en archivo** backup
3. **Download**

### Desde Bash (plan pago con SSH):

```bash
# En tu computadora local
scp TU_USERNAME@ssh.pythonanywhere.com:~/Sistema_prestamos_personales/database.sqlite ./database_from_pythonanywhere.sqlite
```

---

## 🐛 **Troubleshooting**

### Problema: "database is locked"

**Solución:**
```bash
# Cerrar todas las conexiones
python3 -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
conn.execute('PRAGMA journal_mode=WAL')
conn.close()
"
```

### Problema: "no such table"

**Solución:**
```bash
# Verificar que subiste el archivo correcto
ls -lh database.sqlite

# Verificar tablas
python3 -c "
import sqlite3
conn = sqlite3.connect('database.sqlite')
cursor = conn.cursor()
cursor.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")
print([t[0] for t in cursor.fetchall()])
conn.close()
"
```

### Problema: "permission denied"

**Solución:**
```bash
chmod 664 database.sqlite
chown TU_USERNAME:TU_USERNAME database.sqlite
```

### Problema: Base de datos corrupta

**Solución:**
```bash
# Verificar integridad
sqlite3 database.sqlite "PRAGMA integrity_check"

# Si está corrupta, restaurar desde backup
cp backups/database_backup_YYYYMMDD_HHMMSS.sqlite database.sqlite
```

---

## 📝 **Checklist Final**

Antes de considerar la migración completa:

- [ ] Backup de base de datos local creado
- [ ] Base de datos verificada (integrity_check = ok)
- [ ] Archivo database.sqlite subido a PythonAnywhere
- [ ] Permisos correctos (chmod 664)
- [ ] Variables de entorno configuradas (.env)
- [ ] Web App configurada y reloaded
- [ ] Login exitoso con usuarios existentes
- [ ] Todos los datos visibles en la aplicación
- [ ] Script de backup automatizado configurado
- [ ] Base de datos NO está en Git
- [ ] Backup descargado desde PythonAnywhere (verificación)

---

## 🎯 **Resumen de Comandos Clave**

```bash
# En PythonAnywhere Bash Console

# 1. Clonar código
git clone https://github.com/joseCarlos1342/Sistema_prestamos_personales.git
cd Sistema_prestamos_personales

# 2. Instalar dependencias
pip3.10 install --user -r requirements.txt

# 3. Configurar .env (ver contenido arriba)
nano .env

# 4. Verificar base de datos (después de subirla)
ls -lh database.sqlite
python3 -c "import sqlite3; conn = sqlite3.connect('database.sqlite'); print('OK')"

# 5. Configurar Web App desde interfaz web

# 6. Crear backup automatizado
./backup.sh
```

---

## ✅ **¡Listo!**

Tu base de datos con 37 préstamos, 22 clientes y 67 abonos estará funcionando en PythonAnywhere, manteniendo todos tus datos intactos.

**Próximo paso:** Subir `database.sqlite` usando la interfaz web de PythonAnywhere (pestaña "Files").

---

**Última actualización:** 2025-11-05
**Versión:** 1.0
