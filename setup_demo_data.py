#!/usr/bin/env python3
"""
Script de inicialización de datos de demostración para Codespaces
Crea base de datos con datos de ejemplo para desarrollo y testing
"""

import os
import sqlite3
from datetime import datetime, date, timedelta
from db import crear_base_datos
from auth import get_auth_manager
import bcrypt

def crear_datos_demo():
    """Crea datos de demostración para el desarrollo"""
    print("🚀 Inicializando base de datos con datos de demostración...")
    
    # Crear estructura de base de datos
    crear_base_datos()
    
    # Conexión a la base de datos
    conn = sqlite3.connect('database.sqlite')
    cursor = conn.cursor()
    
    try:
        # 1. Crear usuario administrador demo
        print("👤 Creando usuario administrador demo...")
        auth_manager = get_auth_manager()
        
        # Usuario: admin, Password: demo123
        password_hash = bcrypt.hashpw('demo123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        cursor.execute("""
            INSERT OR REPLACE INTO usuarios (id, username, password_hash, activo, fecha_creacion)
            VALUES (1, 'admin', ?, 1, ?)
        """, (password_hash, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        
        # 2. Crear clientes de ejemplo
        print("👥 Creando clientes de ejemplo...")
        clientes_demo = [
            ("Juan Pérez", "555-0001", "Av. Principal 123", "juan@email.com", 750, "Comerciante"),
            ("María García", "555-0002", "Calle Comercio 456", "maria@email.com", 680, "Empleada"),
            ("Carlos López", "555-0003", "Plaza Central 789", "carlos@email.com", 720, "Profesional"),
            ("Ana Rodríguez", "555-0004", "Barrio Norte 321", "ana@email.com", 650, "Estudiante"),
            ("Luis Martínez", "555-0005", "Zona Industrial 654", "luis@email.com", 700, "Técnico")
        ]
        
        for i, (nombre, telefono, direccion, email, puntaje, ocupacion) in enumerate(clientes_demo, 1):
            cursor.execute("""
                INSERT OR REPLACE INTO clientes 
                (id, nombre, telefono, direccion, email, puntaje_riesgo, ocupacion, fecha_registro)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (i, nombre, telefono, direccion, email, puntaje, ocupacion, 
                  (datetime.now() - timedelta(days=30-i*5)).strftime('%Y-%m-%d')))
        
        # 3. Crear préstamos de ejemplo
        print("💰 Creando préstamos de ejemplo...")
        prestamos_demo = [
            (1, 50000, 15.0, "mensual", "activo", 12, "2024-01-15"),
            (2, 30000, 18.0, "quincenal", "activo", 6, "2024-02-01"),
            (3, 75000, 12.0, "mensual", "activo", 18, "2024-01-20"),
            (1, 25000, 20.0, "20dias", "pagado", 8, "2023-10-15"),
            (4, 40000, 16.0, "mensual", "activo", 10, "2024-02-15")
        ]
        
        for i, (cliente_id, monto, tasa, frecuencia, estado, plazo, fecha) in enumerate(prestamos_demo, 1):
            fecha_obj = datetime.strptime(fecha, '%Y-%m-%d').date()
            cursor.execute("""
                INSERT OR REPLACE INTO prestamos 
                (id, cliente_id, monto_prestado, tasa_interes, frecuencia_pago, estado, 
                 plazo_meses, fecha_inicio, fecha_vencimiento, saldo_pendiente, interes_generado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (i, cliente_id, monto, tasa, frecuencia, estado, plazo, fecha,
                  (fecha_obj + timedelta(days=plazo*30)).strftime('%Y-%m-%d'),
                  monto if estado == "activo" else 0,
                  monto * (tasa/100) * (plazo/12)))
        
        # 4. Crear algunos abonos de ejemplo
        print("💳 Creando historial de pagos...")
        abonos_demo = [
            (1, 8000, "mixto", "2024-02-15"),
            (1, 7500, "mixto", "2024-03-15"),
            (2, 12000, "capital", "2024-02-15"),
            (3, 15000, "mixto", "2024-02-20"),
            (4, 25000, "capital", "2023-12-15")  # Pago final del préstamo pagado
        ]
        
        for prestamo_id, monto, tipo, fecha in abonos_demo:
            cursor.execute("""
                INSERT INTO abonos 
                (prestamo_id, monto_abono, tipo_abono, fecha_abono, aplicado_capital, aplicado_interes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (prestamo_id, monto, tipo, fecha, 
                  monto * 0.7 if tipo == "mixto" else (monto if tipo == "capital" else 0),
                  monto * 0.3 if tipo == "mixto" else (monto if tipo == "interes" else 0)))
        
        # 5. Crear datos de análisis de riesgo
        print("📊 Configurando análisis de riesgo...")
        for cliente_id in range(1, 6):
            puntaje = clientes_demo[cliente_id-1][4]  # puntaje del cliente
            cursor.execute("""
                INSERT OR REPLACE INTO prestamos_riesgo 
                (cliente_id, puntaje_riesgo, factores_riesgo, fecha_evaluacion)
                VALUES (?, ?, ?, ?)
            """, (cliente_id, puntaje, 
                  f"Evaluación automática: puntaje {puntaje}/1000",
                  datetime.now().strftime('%Y-%m-%d')))
        
        # 6. Configurar alertas de ejemplo
        print("🔔 Creando sistema de alertas...")
        cursor.execute("""
            INSERT OR REPLACE INTO alertas_flujo 
            (tipo, mensaje, fecha_creacion, activa)
            VALUES 
            ('vencimiento', 'Préstamo #1 vence en 3 días', ?, 1),
            ('mora', 'Cliente Juan Pérez tiene pago pendiente', ?, 1),
            ('riesgo', 'Cliente Ana Rodríguez requiere evaluación', ?, 1)
        """, (datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
              datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
              datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        
        # 7. Configurar parámetros del sistema
        print("⚙️ Configurando parámetros del sistema...")
        cursor.execute("""
            INSERT OR REPLACE INTO configuracion_flujo 
            (parametro, valor, descripcion)
            VALUES 
            ('dias_alerta_vencimiento', '3', 'Días antes del vencimiento para alertar'),
            ('tasa_mora_diaria', '0.1', 'Tasa de mora diaria en porcentaje'),
            ('puntaje_riesgo_alto', '600', 'Puntaje mínimo considerado riesgo alto'),
            ('monto_maximo_sin_aval', '50000', 'Monto máximo sin requerir aval')
        """)
        
        conn.commit()
        print("✅ Base de datos inicializada correctamente con datos de demostración")
        print("\n📋 Credenciales de acceso:")
        print("   Usuario: admin")
        print("   Contraseña: demo123")
        print("\n🎯 Datos creados:")
        print(f"   👥 {len(clientes_demo)} clientes de ejemplo")
        print(f"   💰 {len(prestamos_demo)} préstamos con diferentes estados")
        print(f"   💳 {len(abonos_demo)} registros de pagos")
        print("   📊 Sistema de análisis de riesgo configurado")
        print("   🔔 Alertas y notificaciones activas")
        
    except Exception as e:
        print(f"❌ Error al crear datos de demostración: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()

def verificar_entorno():
    """Verifica que estamos en un entorno de desarrollo seguro"""
    if os.path.exists('.env') and 'FLASK_ENV=production' in open('.env', 'r').read():
        raise Exception("⚠️ No se pueden crear datos demo en entorno de producción")
    
    # Crear archivo .env para desarrollo si no existe
    if not os.path.exists('.env'):
        with open('.env', 'w') as f:
            f.write("""# Configuración de desarrollo para Codespaces
FLASK_ENV=development
DEBUG=True
SECRET_KEY=codespaces-demo-key-not-for-production
DATABASE_PATH=database.sqlite
DIAS_ALERTA=3
""")
        print("📄 Archivo .env creado para desarrollo")

if __name__ == "__main__":
    print("🏗️ Configurando entorno de desarrollo para GitHub Codespaces...")
    
    try:
        verificar_entorno()
        crear_datos_demo()
        
        print("\n🚀 ¡Entorno listo!")
        print("   Ejecuta: python app.py")
        print("   Accede a: http://localhost:5000")
        print("   O usa el puerto forwarding de Codespaces")
        
    except Exception as e:
        print(f"💥 Error: {e}")
        exit(1)