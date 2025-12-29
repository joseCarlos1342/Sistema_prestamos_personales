# -*- coding: utf-8 -*-
"""
Sistema de Gestión de Préstamos - Entry Point
==============================================
Punto de entrada de la aplicación que utiliza el patrón Factory.
"""

import os
from app import create_app

# Crear la instancia de la aplicación
app = create_app()

if __name__ == "__main__":
    # Configuración de ejecución
    port = int(os.environ.get('PORT', 5000))
    host = os.environ.get('HOST', '0.0.0.0')
    debug = app.config.get('DEBUG', False)
    
    print(f"🚀 Iniciando servidor en http://{host}:{port} (Debug: {debug})")
    
    app.run(
        host=host,
        port=port,
        debug=debug
    )