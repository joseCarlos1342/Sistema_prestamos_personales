"""
WSGI Entry Point - Sistema de Gestión de Préstamos

Punto de entrada principal para la aplicación refactorizada.
Utiliza el patrón factory para crear la aplicación Flask.
"""

import os
from prestamos import create_app

# Crear aplicación usando factory pattern
app = create_app(os.environ.get('FLASK_ENV', 'development'))

if __name__ == '__main__':
    # Para desarrollo directo
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'
    app.run(host='0.0.0.0', port=port, debug=debug)