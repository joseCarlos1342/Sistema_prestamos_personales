#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de corrección: Normalizar nombres de clientes en la base de datos.

Corrige variantes de nombre (espacios extra, acentos, mayúsculas inconsistentes)
para que todos los préstamos de un mismo cliente estén correctamente asociados.

Uso: python fix_client_names.py
"""

import sqlite3
import unicodedata
import re
import shutil
from pathlib import Path
from datetime import datetime


def normalize_client_name(name: str) -> str:
    """Normaliza un nombre: quita acentos, espacios extra, aplica Title Case."""
    if not name:
        return ""
    text = name.strip()
    # Eliminar acentos/diacríticos
    normalized = unicodedata.normalize("NFD", text)
    text = "".join(c for c in normalized if unicodedata.category(c) != "Mn")
    text = unicodedata.normalize("NFC", text)
    # Colapsar espacios múltiples y aplicar Title Case
    text = re.sub(r"\s+", " ", text).strip()
    return text.title()


def main():
    db_path = Path(__file__).parent / "database.sqlite"

    if not db_path.exists():
        print(f"❌ No se encontró la base de datos en: {db_path}")
        return

    # 1. Crear backup
    backup_name = f"database.sqlite.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    backup_path = db_path.parent / backup_name
    shutil.copy2(db_path, backup_path)
    print(f"✅ Backup creado: {backup_name}")

    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()

    # 2. Mostrar nombres con problemas ANTES
    print("\n📋 Buscando nombres con variantes...")
    cursor.execute("""
        SELECT LOWER(TRIM(nombre_cliente)) as norm, 
               COUNT(DISTINCT nombre_cliente) as variants,
               COUNT(*) as total_prestamos,
               GROUP_CONCAT(nombre_cliente, ' | ')
        FROM prestamos 
        GROUP BY norm
        HAVING variants > 1
        ORDER BY total_prestamos DESC
    """)
    problemas = cursor.fetchall()

    if not problemas:
        print("   ✅ No se encontraron variantes de nombres. La BD ya está limpia.")
    else:
        print(f"   ⚠️  Encontrados {len(problemas)} clientes con variantes:\n")
        for norm, variants, total, names in problemas:
            print(f"   • {names}  ({total} préstamos)")

    # 3. Obtener todos los nombres únicos
    cursor.execute("SELECT DISTINCT nombre_cliente FROM prestamos")
    nombres_originales = [row[0] for row in cursor.fetchall()]

    # 4. Calcular los cambios necesarios
    cambios = []
    for nombre in nombres_originales:
        normalizado = normalize_client_name(nombre)
        if normalizado != nombre:
            cambios.append((nombre, normalizado))

    if not cambios:
        print("\n✅ Todos los nombres ya están normalizados. No hay cambios necesarios.")
        conn.close()
        return

    print(f"\n🔧 Se van a normalizar {len(cambios)} nombres:\n")
    for original, nuevo in cambios:
        print(f"   '{original}' → '{nuevo}'")

    # 5. Aplicar cambios en prestamos
    total_actualizados = 0
    for original, nuevo in cambios:
        cursor.execute(
            "UPDATE prestamos SET nombre_cliente = ? WHERE nombre_cliente = ?",
            (nuevo, original)
        )
        total_actualizados += cursor.rowcount

    print(f"\n   📝 {total_actualizados} préstamos actualizados en tabla 'prestamos'")

    # 6. Aplicar cambios en clientes (si existe)
    try:
        cursor.execute("SELECT DISTINCT nombre FROM clientes")
        nombres_clientes = [row[0] for row in cursor.fetchall()]
        clientes_actualizados = 0
        for nombre in nombres_clientes:
            normalizado = normalize_client_name(nombre)
            if normalizado != nombre:
                cursor.execute(
                    "UPDATE clientes SET nombre = ? WHERE nombre = ?",
                    (normalizado, nombre)
                )
                clientes_actualizados += cursor.rowcount
        print(f"   📝 {clientes_actualizados} registros actualizados en tabla 'clientes'")
    except sqlite3.OperationalError:
        print("   ℹ️  Tabla 'clientes' no encontrada (omitida)")

    # 7. Confirmar cambios
    conn.commit()
    conn.close()

    # 8. Verificación final
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    cursor.execute("""
        SELECT LOWER(TRIM(nombre_cliente)) as norm, 
               COUNT(DISTINCT nombre_cliente) as variants
        FROM prestamos 
        GROUP BY norm
        HAVING variants > 1
    """)
    restantes = cursor.fetchall()
    conn.close()

    if not restantes:
        print("\n🎉 ¡Corrección completada! Todos los nombres están normalizados.")
    else:
        print(f"\n⚠️  Aún quedan {len(restantes)} nombres con variantes. Revisar manualmente.")

    print(f"\n💾 Backup disponible en: {backup_name}")
    print("   (Puedes eliminarlo cuando confirmes que todo funciona bien)\n")


if __name__ == "__main__":
    main()
