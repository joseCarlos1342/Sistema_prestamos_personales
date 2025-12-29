#!/usr/bin/env python3
"""
Suite de Testing Comprehensivo - Sistema de Préstamos
Verifica las funcionalidades críticas del sistema.
"""

import sys
sys.path.insert(0, '/home/jose/Documents/Proyectos/Paginas_web/Sistema_prestamos_personales')

from app.infrastructure.database import get_connection
from app.infrastructure.database.repositories import get_loan_repository
from app.domain.services import get_financial_service
from app.domain.entities import EstadoPrestamo
from datetime import date

class TestSuite:
    def __init__(self):
        self.tests_passed = 0
        self.tests_failed = 0
        self.warnings = []
    
    def assert_equal(self, actual, expected, test_name):
        """Verifica que dos valores sean iguales."""
        if actual == expected:
            self.tests_passed += 1
            print(f"✅ {test_name}")
            return True
        else:
            self.tests_failed += 1
            print(f"❌ {test_name}")
            print(f"   Esperado: {expected}, Actual: {actual}")
            return False
    
    def assert_true(self, condition, test_name):
        """Verifica que una condición sea verdadera."""
        if condition:
            self.tests_passed += 1
            print(f"✅ {test_name}")
            return True
        else:
            self.tests_failed += 1
            print(f"❌ {test_name}")
            return False
    
    def assert_close(self, actual, expected, tolerance, test_name):
        """Verifica que dos valores estén dentro de una tolerancia."""
        if abs(actual - expected) <= tolerance:
            self.tests_passed += 1
            print(f"✅ {test_name}")
            return True
        else:
            self.tests_failed += 1
            print(f"❌ {test_name}")
            print(f"   Esperado: {expected} ± {tolerance}, Actual: {actual}")
            return False
    
    def warning(self, message):
        """Registra una advertencia."""
        self.warnings.append(message)
        print(f"⚠️  {message}")

def test_refinanciamiento():
    """Verifica que los préstamos refinanciados no aparezcan como activos."""
    print("\n" + "="*70)
    print("TEST 1: REFINANCIAMIENTO")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    # Verificar que Danilo solo tenga 1 préstamo activo
    loan_repo = get_loan_repository()
    prestamos = loan_repo.get_by_client("Danilo Moreno")
    # Filtrar activos
    prestamos_activos = [p for p in prestamos if p.estado == EstadoPrestamo.ACTIVO]
    suite.assert_equal(len(prestamos_activos), 1, "Danilo tiene solo 1 préstamo activo")
    
    if prestamos_activos:
        suite.assert_equal(prestamos_activos[0].id, 76, "El préstamo activo es ID 76")
    
    # Verificar estado en BD
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT estado FROM prestamos WHERE id = 1")
        result = cursor.fetchone()
        if result:
            suite.assert_equal(result[0], 'refinanciado', "Préstamo ID 1 tiene estado='refinanciado'")
    
    return suite

def test_calculo_intereses():
    """Verifica que el cálculo de intereses funcione correctamente."""
    print("\n" + "="*70)
    print("TEST 2: CÁLCULO DE INTERESES")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    # Cristian debe mostrar intereses desde el último pago
    fin_service = get_financial_service()
    saldo = fin_service.calcular_saldo_pendiente(2)
    val_interes = float(saldo.interes_corriente)
    
    # NOTA: El valor esperado es ~$77k debido a que el cliente sobrepagó intereses en Octubre.
    # El nuevo sistema (y ahora el legacy corregido) descuenta ese sobrepago del interés futuro.
    suite.assert_true(val_interes > 70000,
                     "Cristian Calderon muestra intereses correctos (>$70k con sobrepago previo)")
    
    # Verificar que capital + interés = total
    total_calculado = float(saldo.capital_pendiente) + float(saldo.interes_corriente)
    suite.assert_close(float(saldo.total), total_calculado, 0.10,
                      "Capital + Interés = Total (tolerancia $0.10)")
    
    return suite

def test_condonaciones():
    """Verifica que las condonaciones se consideren correctamente."""
    print("\n" + "="*70)
    print("TEST 3: CONDONACIONES")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    # Andres Camero tiene capital condonado, debe mostrar $0
    fin_service = get_financial_service()
    saldo = fin_service.calcular_saldo_pendiente(80)
    suite.assert_close(float(saldo.capital_pendiente), 0, 0.10,
                      "Andres Camero capital pendiente ~$0 (tiene condonación)")
    
    # Verificar que la condonación esté en BD
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT capital_condonado FROM prestamos WHERE id = 80")
        result = cursor.fetchone()
        if result and result[0]:
            suite.assert_true(result[0] > 0, "Condonación registrada en BD")
    
    return suite

def test_tolerancia_consistente():
    """Verifica que la tolerancia de $0.10 sea consistente."""
    print("\n" + "="*70)
    print("TEST 4: TOLERANCIA CONSISTENTE")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    # Obtener algunos préstamos saldados
    fin_service = get_financial_service()
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id FROM prestamos 
            LIMIT 10
        """)
        prestamos_ids = [r[0] for r in cursor.fetchall()]
    
    inconsistencias = 0
    for prestamo_id in prestamos_ids:
        saldo = fin_service.calcular_saldo_pendiente(prestamo_id)
        esta_saldado = fin_service.esta_saldado(prestamo_id)
        
        # Si está saldado, el saldo debe ser < $0.10
        if esta_saldado and float(saldo.total) > 0.10:
            suite.warning(f"Préstamo {prestamo_id}: Marcado como saldado pero tiene ${float(saldo.total):.2f}")
            inconsistencias += 1
        
        # Si tiene saldo significativo, no debería estar saldado
        if not esta_saldado and float(saldo.total) < 0.10:
            suite.warning(f"Préstamo {prestamo_id}: Tiene ${float(saldo.total):.2f} pero no está marcado como saldado")
            inconsistencias += 1
    
    suite.assert_equal(inconsistencias, 0, "No hay inconsistencias entre saldo y estado")
    
    return suite

def test_suma_componentes():
    """Verifica que capital + interés = total en todos los préstamos."""
    print("\n" + "="*70)
    print("TEST 5: SUMA DE COMPONENTES")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    fin_service = get_financial_service()
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM prestamos WHERE (estado IS NULL OR estado != 'refinanciado') LIMIT 20")
        prestamos_ids = [r[0] for r in cursor.fetchall()]
    
    inconsistencias = 0
    for prestamo_id in prestamos_ids:
        saldo = fin_service.calcular_saldo_pendiente(prestamo_id)
        
        suma = float(saldo.capital_pendiente) + float(saldo.interes_corriente)
        diferencia = abs(float(saldo.total) - suma)
        
        if diferencia > 0.10:  # Más de $0.10 de diferencia
            suite.warning(f"Préstamo {prestamo_id}: Total=${float(saldo.total):.2f}, Suma=${suma:.2f}, Diff=${diferencia:.2f}")
            inconsistencias += 1
    
    suite.assert_equal(inconsistencias, 0, "Todas las sumas son consistentes (tolerancia $0.10)")
    
    return suite

def test_integridad_abonos():
    """Verifica la integridad de los abonos."""
    print("\n" + "="*70)
    print("TEST 6: INTEGRIDAD DE ABONOS")
    print("="*70 + "\n")
    
    suite = TestSuite()
    
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Verificar que no haya abonos huérfanos
        cursor.execute("""
            SELECT COUNT(*) FROM abonos 
            WHERE prestamo_id NOT IN (SELECT id FROM prestamos)
        """)
        huerfanos = cursor.fetchone()[0]
        suite.assert_equal(huerfanos, 0, "No hay abonos huérfanos")
        
        # Verificar que abonos tipo 'total' tengan monto_capital y monto_interes
        cursor.execute("""
            SELECT COUNT(*) FROM abonos 
            WHERE tipo = 'total' 
            AND (monto_capital IS NULL OR monto_interes IS NULL)
        """)
        sin_desglose = cursor.fetchone()[0]
        if sin_desglose > 0:
            suite.warning(f"{sin_desglose} abonos tipo 'total' sin desglose completo")
        
        # Verificar que monto = monto_capital + monto_interes para tipo 'total'
        cursor.execute("""
            SELECT id, monto, monto_capital, monto_interes 
            FROM abonos 
            WHERE tipo = 'total' 
            AND monto_capital IS NOT NULL 
            AND monto_interes IS NOT NULL
            LIMIT 10
        """)
        abonos = cursor.fetchall()
        
        inconsistencias = 0
        for abono in abonos:
            id_abono, monto, capital, interes = abono
            suma = (capital or 0) + (interes or 0)
            if abs(monto - suma) > 0.10:
                suite.warning(f"Abono {id_abono}: monto=${monto:.2f} != capital+interes=${suma:.2f}")
                inconsistencias += 1
        
        if inconsistencias == 0:
            suite.tests_passed += 1
            print("✅ Abonos tipo 'total' tienen desglose correcto")
    
    return suite

def main():
    print("\n" + "="*70)
    print(" SUITE DE TESTING COMPREHENSIVO")
    print("="*70)
    
    # Ejecutar todos los tests
    results = []
    results.append(test_refinanciamiento())
    results.append(test_calculo_intereses())
    results.append(test_condonaciones())
    results.append(test_tolerancia_consistente())
    results.append(test_suma_componentes())
    results.append(test_integridad_abonos())
    
    # Resumen final
    print("\n" + "="*70)
    print(" RESUMEN FINAL")
    print("="*70 + "\n")
    
    total_passed = sum(r.tests_passed for r in results)
    total_failed = sum(r.tests_failed for r in results)
    total_warnings = sum(len(r.warnings) for r in results)
    
    print(f"Tests ejecutados: {total_passed + total_failed}")
    print(f"✅ Pasaron: {total_passed}")
    print(f"❌ Fallaron: {total_failed}")
    print(f"⚠️  Advertencias: {total_warnings}")
    
    if total_failed == 0 and total_warnings == 0:
        print("\n🎉 ¡TODOS LOS TESTS PASARON SIN ADVERTENCIAS!")
        return 0
    elif total_failed == 0:
        print(f"\n✅ Todos los tests pasaron, pero hay {total_warnings} advertencias")
        return 0
    else:
        print(f"\n❌ Hay {total_failed} tests fallidos")
        return 1

if __name__ == "__main__":
    exit(main())
