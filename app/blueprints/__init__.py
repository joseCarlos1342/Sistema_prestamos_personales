# -*- coding: utf-8 -*-
"""
Blueprints - Módulos de Rutas Flask
===================================
Organización modular de rutas por dominio funcional.

Blueprints ACTIVOS (rutas finales):
- api: Endpoints REST API → /api
- consolidation: Consolidación de deudas → /consolidacion  
- refinancing: Refinanciamiento → /refinanciamiento
- cashflow: Flujo de caja → /flujo_caja
- clients: Gestión de clientes → /clientes
- payments: Gestión de abonos (sin prefijo, rutas directas)
- loans: Gestión de préstamos → /prestamos
- dashboard: Panel principal (sin prefijo, rutas directas)
- admin: Administración → /admin
- auth: Autenticación → /auth
"""

def register_blueprints(app):
    """
    Registra todos los blueprints con sus prefijos FINALES.
    Las rutas de los blueprints ahora tienen prioridad sobre app.py.
    """
    from app.blueprints.api import bp as api_bp
    from app.blueprints.consolidation import bp as consolidation_bp
    from app.blueprints.refinancing import bp as refinancing_bp
    from app.blueprints.cashflow import bp as cashflow_bp
    from app.blueprints.clients import bp as clients_bp
    from app.blueprints.payments import bp as payments_bp
    from app.blueprints.loans import bp as loans_bp
    from app.blueprints.dashboard import bp as dashboard_bp
    from app.blueprints.admin import bp as admin_bp
    from app.blueprints.auth import bp as auth_bp
    from app.blueprints.pwa import bp as pwa_bp
    
    # ===== RUTAS FINALES (sin /v2) =====
    # Los blueprints ahora manejan las rutas principales
    
    # API endpoints
    app.register_blueprint(api_bp, url_prefix='/api')
    
    # Módulos de negocio
    app.register_blueprint(consolidation_bp, url_prefix='/consolidacion')
    app.register_blueprint(refinancing_bp, url_prefix='/refinanciamiento')
    app.register_blueprint(cashflow_bp, url_prefix='/flujo_caja')
    
    # Gestión de entidades
    app.register_blueprint(clients_bp, url_prefix='/clientes')
    app.register_blueprint(loans_bp, url_prefix='/prestamos')
    
    # Rutas directas (sin prefijo adicional)
    app.register_blueprint(payments_bp)  # /abonar, /registrar_abono, etc.
    app.register_blueprint(dashboard_bp)  # /, /alertas, /calendario, /buscar
    
    # Administración y autenticación
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(pwa_bp)
    
    print("[INFO] 10 Blueprints registrados con rutas FINALES")
    
    return app
