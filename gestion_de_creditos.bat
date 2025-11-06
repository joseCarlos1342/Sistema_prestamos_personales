@echo off
REM Obtener el directorio donde está ubicado este archivo .bat
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

echo Iniciando sistema de prestamos...
echo Directorio de trabajo: %SCRIPT_DIR%

REM Verificar si existe el entorno virtual
if exist "venv\Scripts\activate.bat" (
    echo Activando entorno virtual...
    call venv\Scripts\activate.bat
) else (
    echo ADVERTENCIA: No se encontro entorno virtual en venv\Scripts\activate.bat
    echo Ejecutando con Python del sistema...
)

REM Verificar si existe app.py
if exist "app.py" (
    echo Ejecutando aplicacion...
    python app.py
) else (
    echo ERROR: No se encontro app.py en el directorio actual
    echo Verifique que este archivo .bat este en la carpeta correcta del proyecto
    pause
    exit /b 1
)

pause
