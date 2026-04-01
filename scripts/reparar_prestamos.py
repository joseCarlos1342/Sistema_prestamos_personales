#!/usr/bin/env python3
"""
Script de Reparación de Préstamos
==================================
Escanea todos los préstamos con estado 'pagado' y reactiva aquellos
que aún tienen saldo pendiente.

Diseñado para ejecutar directamente desde la consola de PythonAnywhere:

    cd /home/TU_USUARIO/Sistema_prestamos_personales
    python scripts/reparar_prestamos.py

O también funciona con:

    python scripts/reparar_prestamos.py --dry-run

para ver qué préstamos se repararían SIN hacer cambios.
"""

import os
import sys

# ── Configurar rutas ────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# Asegurar que el proyecto esté en el path para poder importar 'app'
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── Imports del proyecto ────────────────────────────────────────────
try:
    from app.core.config import get_config
    from app.infrastructure.database.pool import initialize_db_pool, get_pooled_connection
    from app.infrastructure.database.repositories import (
        get_loan_repository,
        get_log_repository,
    )
    from app.domain.services import get_financial_service
    from app.domain.entities import EstadoPrestamo
except ImportError as e:
    print(f"❌ Error importando módulos del proyecto: {e}")
    print("   Asegúrate de ejecutar este script desde el directorio raíz del proyecto:")
    print("   cd /home/TU_USUARIO/Sistema_prestamos_personales")
    print("   python scripts/reparar_prestamos.py")
    sys.exit(1)


def reparar_prestamos(dry_run=False):
    """
    Escanea préstamos marcados como 'pagado' y reactiva los que
    aún tienen saldo pendiente.

    Args:
        dry_run: Si es True, solo muestra lo que haría sin hacer cambios.
    """
    print("=" * 60)
    print("  REPARACIÓN DE PRÉSTAMOS")
    if dry_run:
        print("  ⚠️  MODO SIMULACIÓN (--dry-run) — No se harán cambios")
    print("=" * 60)
    print()

    # 1. Inicializar conexión a la base de datos
    config = get_config()
    db_path = config.DATABASE_PATH
    print(f"📂 Base de datos: {db_path}")

    initialize_db_pool(db_path)

    # 2. Obtener repositorios y servicios
    loan_repo = get_loan_repository()
    financial_svc = get_financial_service()

    # 3. Buscar préstamos marcados como 'pagado'
    prestamos_pagados = loan_repo.get_by_status(EstadoPrestamo.PAGADO)
    print(f"🔍 Préstamos con estado 'pagado': {len(prestamos_pagados)}")
    print()

    if not prestamos_pagados:
        print("✅ No hay préstamos con estado 'pagado'. Nada que revisar.")
        return

    # 4. Verificar cuáles tienen saldo pendiente
    reactivados = []
    correctos = []

    from decimal import Decimal

    for prestamo in prestamos_pagados:
        saldo = financial_svc.calcular_saldo_total(prestamo.id)
        saldado = saldo.total < Decimal("0.10")

        if not saldado:
            # Tiene saldo pendiente — debería estar activo
            info = (
                f"  🔴 {prestamo.nombre_cliente} (ID: {prestamo.id}) "
                f"— Saldo pendiente: ${saldo.total:,.2f}"
            )
            print(info)

            if not dry_run:
                with get_pooled_connection() as conn:
                    conn.execute(
                        "UPDATE prestamos SET estado = ? WHERE id = ?",
                        ("activo", prestamo.id),
                    )
                print(f"     ✅ Reactivado correctamente")

            reactivados.append(
                f"{prestamo.nombre_cliente} (ID: {prestamo.id})"
            )
        else:
            correctos.append(prestamo)

    # 5. Resumen
    print()
    print("-" * 60)
    print(f"📊 RESUMEN:")
    print(f"   Préstamos revisados:  {len(prestamos_pagados)}")
    print(f"   Correctos (pagados):  {len(correctos)}")
    print(f"   Con saldo pendiente:  {len(reactivados)}")

    if reactivados:
        if dry_run:
            print()
            print("⚠️  Para aplicar los cambios, ejecuta sin --dry-run:")
            print("   python scripts/reparar_prestamos.py")
        else:
            # Registrar en el log de auditoría
            try:
                log_repo = get_log_repository()
                detalle = ", ".join(reactivados)
                log_repo.registrar(
                    "REPARAR_PRESTAMOS",
                    f"Reactivados desde consola: {len(reactivados)} — {detalle}",
                )
                print()
                print("📝 Cambios registrados en el log de auditoría.")
            except Exception as e:
                print(f"⚠️  No se pudo registrar en el log: {e}")

            print()
            print(f"✅ Se reactivaron {len(reactivados)} préstamo(s).")
    else:
        print()
        print("✅ Todos los préstamos marcados como 'pagado' están correctos.")

    print()


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    try:
        reparar_prestamos(dry_run=dry_run)
    except Exception as e:
        print(f"\n❌ Error inesperado: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
