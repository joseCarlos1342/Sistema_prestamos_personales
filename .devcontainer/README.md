# 🚀 Desarrollo con GitHub Codespaces

Este repositorio está configurado para funcionar perfectamente con GitHub Codespaces, proporcionando un entorno de desarrollo completo en la nube.

## ⚡ Inicio Rápido

1. **Abrir en Codespaces:**
   - Ve al repositorio en GitHub
   - Clic en **"Code"** → **"Codespaces"** → **"Create codespace on main"**

2. **Configuración automática:**
   - Se instalarán todas las dependencias automáticamente
   - Se creará una base de datos con datos de demostración
   - El puerto 5000 se expondrá automáticamente

3. **Ejecutar la aplicación:**
   ```bash
   python app.py
   ```

4. **Acceder:**
   - Usuario: `admin`
   - Contraseña: `demo123`

## 📦 ¿Qué incluye el entorno?

### 🛠️ Herramientas preinstaladas:
- **Python 3.11** con todas las dependencias
- **Zsh + Oh My Zsh** para terminal mejorada
- **Git** y **GitHub CLI**
- **Extensiones VS Code** optimizadas para Flask

### 📊 Datos de demostración:
- **5 clientes** de ejemplo con diferentes perfiles
- **5 préstamos** en varios estados (activo, pagado)
- **Historial de pagos** realista
- **Sistema de alertas** configurado
- **Análisis de riesgo** con datos ejemplo

### 🔧 Configuración incluida:
- **Variables de entorno** para desarrollo
- **Formateo automático** con Black
- **Linting** con Flake8
- **Port forwarding** del puerto 5000
- **Autoguardado** y configuraciones optimizadas

## 🎯 Datos de ejemplo incluidos

### 👥 Clientes:
1. **Juan Pérez** - Comerciante (Score: 750)
2. **María García** - Empleada (Score: 680)  
3. **Carlos López** - Profesional (Score: 720)
4. **Ana Rodríguez** - Estudiante (Score: 650)
5. **Luis Martínez** - Técnico (Score: 700)

### 💰 Préstamos activos:
- Préstamo #1: $50,000 - Juan Pérez (Mensual, 15%)
- Préstamo #2: $30,000 - María García (Quincenal, 18%)
- Préstamo #3: $75,000 - Carlos López (Mensual, 12%)
- Préstamo #5: $40,000 - Ana Rodríguez (Mensual, 16%)

### 📈 Funcionalidades habilitadas:
- ✅ Dashboard con métricas reales
- ✅ Sistema de alertas activo
- ✅ Análisis de riesgo configurado
- ✅ Generación de reportes PDF
- ✅ Calculadora de préstamos
- ✅ Funcionalidad PWA offline

## 🔄 Comandos útiles

```bash
# Reiniciar datos de demostración
python setup_demo_data.py

# Optimizar base de datos
python db_optimizer.py

# Validar seguridad
python security_validator.py

# Verificar dependencias
pip check

# Ejecutar aplicación
python app.py
```

## 🌐 Acceso desde fuera

Codespaces automáticamente expone el puerto 5000. Puedes:

1. **Usar la URL proporcionada** por Codespaces
2. **Acceder desde el panel de puertos** en VS Code
3. **Compartir el link** para colaboración (configurable)

## 📝 Notas importantes

- **Datos seguros:** Solo datos de demostración, sin información real
- **Entorno aislado:** Cada Codespace es independiente
- **Persistencia:** Los datos se mantienen mientras el Codespace existe
- **Variables de entorno:** Configuradas automáticamente para desarrollo

## 🔒 Seguridad

- ✅ Credenciales de demo únicamente
- ✅ Base de datos con datos ficticios
- ✅ Variables de entorno seguras
- ✅ Sin secretos reales expuestos

## 🆘 Solución de problemas

### La aplicación no inicia:
```bash
# Verificar dependencias
pip install -r requirements.txt

# Recrear base de datos
python setup_demo_data.py
```

### Puerto no disponible:
- Verifica en el panel de "Ports" de VS Code
- El puerto 5000 debe aparecer como "forwarded"

### Datos perdidos:
```bash
# Restaurar datos de demostración
python setup_demo_data.py
```

---

¡Tu entorno de desarrollo está listo para trabajar! 🎉