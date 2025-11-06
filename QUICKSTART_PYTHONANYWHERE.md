# 🚀 Guía Rápida - Deploy en PythonAnywhere

**⏱️ Tiempo estimado:** 15-20 minutos
**💰 Costo:** Gratis (o $5/mes para plan Hacker)

---

## 📦 **Opción 1: Deploy Automático (Recomendado)**

### En PythonAnywhere Bash Console:

```bash
# 1. Clonar proyecto
git clone https://github.com/TU_USUARIO/Negocio-Prestamos.git
cd Negocio-Prestamos

# 2. Instalar dependencias
pip3.10 install --user -r requirements.txt

# 3. Ejecutar script de inicialización automática
python3 init_pythonanywhere.py

# 4. Seguir instrucciones en pantalla
```

**¡Eso es todo!** El script hace todo lo demás automáticamente.

---

## 📦 **Opción 2: Deploy Manual (Paso a Paso)**

### Comandos a ejecutar en orden:

```bash
# 1. Clonar/subir proyecto
git clone https://github.com/TU_USUARIO/Negocio-Prestamos.git
cd ~/Negocio-Prestamos

# 2. Instalar dependencias
pip3.10 install --user -r requirements.txt

# 3. Generar SECRET_KEY
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
# ⚠️ COPIAR EL RESULTADO

# 4. Crear archivo .env
cp .env.example .env
nano .env
# Pegar SECRET_KEY generada, guardar con Ctrl+O, Ctrl+X

# 5. Editar .env y configurar DATABASE_PATH
# Cambiar: DATABASE_PATH=database.sqlite
# Por: DATABASE_PATH=/home/TU_USERNAME/Negocio-Prestamos/database.sqlite

# 6. Crear base de datos
python3 -c "from db import crear_base_datos; crear_base_datos()"

# 7. Verificar que se creó
ls -lh database.sqlite
```

### Configurar Web App:

1. **Pestaña "Web"** → **"Add a new web app"**
2. **Manual configuration** → **Python 3.10**
3. **Configurar rutas:**
   - Source: `/home/TU_USERNAME/Negocio-Prestamos`
   - Working: `/home/TU_USERNAME/Negocio-Prestamos`
4. **Static files:**
   - URL: `/static/`
   - Directory: `/home/TU_USERNAME/Negocio-Prestamos/static`
5. **WSGI file:** Copiar contenido de `pythonanywhere_wsgi.py`
6. **Reload** → Visitar `https://TU_USERNAME.pythonanywhere.com`

---

## 🎯 **Checklist Ultra-Rápido**

```
[ ] Código en ~/Negocio-Prestamos
[ ] pip install -r requirements.txt
[ ] .env creado con SECRET_KEY
[ ] database.sqlite creado
[ ] Web App configurada
[ ] WSGI file actualizado
[ ] Static files configurados
[ ] Reload de la app
[ ] Login exitoso
[ ] Password cambiado
```

---

## 🔐 **Login por Defecto**

```
URL: https://TU_USERNAME.pythonanywhere.com
Usuario: admin
Password: 55118189
```

**⚠️ CRÍTICO:** Cambiar password inmediatamente.

---

## 🐛 **Troubleshooting Rápido**

| Problema | Solución |
|----------|----------|
| "Something went wrong" | Ver Error log en pestaña Web |
| Sin CSS | Verificar static files config |
| Error de DB | `python3 -c "from db import crear_base_datos; crear_base_datos()"` |
| Error SECRET_KEY | Generar nueva en .env |
| CPU Limit | Esperar día siguiente o upgrade |

**Error log:** Pestaña "Web" → Link rojo "Error log"

---

## 📚 **Documentación Completa**

- **Guía detallada:** `DEPLOY_PYTHONANYWHERE.md`
- **Configuración app:** `CLAUDE.md`
- **Variables de entorno:** `.env.example`

---

## 💡 **Comandos Útiles**

```bash
# Ver logs en tiempo real
tail -f /var/log/TU_USERNAME.pythonanywhere.com.error.log

# Backup de base de datos
cp database.sqlite database-backup-$(date +%Y%m%d).sqlite

# Actualizar desde Git
cd ~/Negocio-Prestamos && git pull origin main

# Reinstalar dependencias
pip3.10 install --user -r requirements.txt

# Verificar instalación
python3 -c "import app; print('✅ App OK')"
```

---

## 🆘 **Ayuda**

**¿Problemas?** Consulta `DEPLOY_PYTHONANYWHERE.md` para guía detallada.

**¿Errores?** Revisa el Error log en pestaña "Web" de PythonAnywhere.

---

**Última actualización:** 2025-11-05
**Versión:** 1.0
