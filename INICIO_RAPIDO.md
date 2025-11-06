# 🚀 Inicio Rápido - VS Code

Guía ultra-rápida para ejecutar la aplicación desde VS Code en menos de 2 minutos.

## ⚡ Instalación en 1 Paso

### Opción 1: Desde el Editor (MÁS FÁCIL)

1. **Abre** `setup.py` en VS Code
2. **Click derecho** en el editor
3. **Selecciona** "Run Python File in Terminal"
4. **¡Listo!** Espera 2-3 minutos mientras se instala todo

### Opción 2: Desde la Terminal Integrada

1. **Abre la terminal** en VS Code (`Ctrl + Ñ` o `Ctrl + \``)
2. **Ejecuta:**
   ```bash
   python setup.py
   ```
3. **¡Listo!** Sigue las instrucciones en pantalla

## 🎯 ¿Qué hace el instalador automáticamente?

✅ Verifica que Python esté instalado
✅ Crea un entorno virtual
✅ Instala **todas** las dependencias (Flask, bcrypt, ReportLab, etc.)
✅ Genera una SECRET_KEY criptográficamente segura
✅ Crea el archivo de configuración `.env`
✅ Inicializa la base de datos SQLite
✅ Verifica que todo funcione correctamente

**No necesitas hacer NADA más** - el script lo hace todo por ti.

## 🌐 Iniciar la Aplicación

Después de instalar, hay **3 formas** de iniciar:

### Forma 1: Desde el instalador
Al finalizar la instalación, el script preguntará:
```
¿Desea iniciar la aplicación ahora? (S/n):
```
Presiona `Enter` o escribe `s` y ¡listo!

### Forma 2: Desde VS Code
1. Abre `app.py` en el editor
2. Click derecho → "Run Python File in Terminal"
3. O presiona `F5` para debug mode

### Forma 3: Desde la Terminal
```bash
python app.py
```

## 🔐 Primer Acceso

1. **Abre tu navegador** en: http://localhost:5000
2. **Inicia sesión** con:
   - Usuario: `admin`
   - Contraseña: `55118189`
3. **⚠️ IMPORTANTE:** Cambia la contraseña inmediatamente

## 🎨 Interfaz de VS Code

### Terminal Integrada
```
Ctrl + Ñ        Abrir/cerrar terminal
Ctrl + Shift + Ñ  Nueva terminal
```

### Ejecutar Scripts
```
F5              Ejecutar con debugger
Ctrl + F5       Ejecutar sin debugger
Click derecho   "Run Python File in Terminal"
```

### Detener el Servidor
```
Ctrl + C        En la terminal donde corre app.py
```

## 🔍 Verificar Instalación

Si algo no funciona, ejecuta el verificador:

```bash
python verify_installation.py
```

Te mostrará exactamente qué falta o qué está mal configurado.

## 📁 Estructura de Archivos

Después de instalar verás:

```
📁 Negocio-Prestamos/
├── 📄 setup.py                    ← EJECUTA ESTO PRIMERO
├── 📄 app.py                      ← Aplicación principal
├── 📄 verify_installation.py     ← Verificador
├── 📄 requirements.txt            ← Dependencias
├── 📄 .env                        ← Configuración (auto-generado)
├── 📁 venv/                       ← Entorno virtual (auto-generado)
├── 📄 database.sqlite             ← Base de datos (auto-generado)
├── 📁 templates/                  ← Plantillas HTML
├── 📁 static/                     ← CSS, JS, imágenes
└── ...
```

## 🆘 Solución de Problemas Comunes

### "Python no está instalado"
- Descarga Python desde: https://python.org/downloads/
- En Windows, marca "Add Python to PATH" durante instalación

### "No module named 'venv'"
```bash
# Ubuntu/Debian
sudo apt-get install python3-venv

# Ya tienes Python en Windows, solo reinicia VS Code
```

### "Puerto 5000 en uso"
Edita `.env` y cambia:
```ini
PORT=8000
```

### "Entorno virtual no se activa"
No necesitas activarlo manualmente, `setup.py` lo hace por ti.

## 💡 Consejos Pro

### Atajo para Reiniciar el Servidor
Crea una tarea en VS Code (`.vscode/tasks.json`):
```json
{
    "version": "2.0.0",
    "tasks": [
        {
            "label": "Run Prestamos App",
            "type": "shell",
            "command": "python app.py",
            "group": {
                "kind": "build",
                "isDefault": true
            }
        }
    ]
}
```
Luego presiona `Ctrl + Shift + B` para ejecutar.

### Extensiones Recomendadas de VS Code
- **Python** (Microsoft) - Esencial
- **Pylance** - IntelliSense mejorado
- **Python Debugger** - Debug integrado
- **SQLite Viewer** - Ver la base de datos
- **Better Comments** - Comentarios mejorados

### Debug Mode
1. Presiona `F5`
2. Selecciona "Python File"
3. Establece breakpoints haciendo click a la izquierda de los números de línea
4. Inspecciona variables en tiempo real

## 📖 Siguiente Paso

Una vez que la aplicación esté corriendo:

1. 🌐 Abre http://localhost:5000
2. 🔐 Login: `admin` / `55118189`
3. 🔄 Cambia la contraseña
4. 📊 Explora el dashboard
5. ➕ Crea tu primer préstamo
6. 📚 Lee la [documentación completa](DOCUMENTACION.md)

## 🎯 Comandos de Desarrollo Frecuentes

```bash
# Instalar/reinstalar todo
python setup.py

# Verificar instalación
python verify_installation.py

# Ejecutar aplicación
python app.py

# Ejecutar en puerto diferente
PORT=8000 python app.py

# Crear backup de base de datos (desde la app web)
# Ve a: Panel Admin → Respaldos Seguros
```

## 📞 ¿Necesitas Ayuda?

- 📚 [Documentación Completa](DOCUMENTACION.md)
- 🔧 [Guía de Instalación Detallada](INSTALACION.md)
- 🐛 [Reportar Problemas](../../issues)

---

**¿Listo?** Ejecuta `python setup.py` y en 2 minutos estarás trabajando. 🚀
