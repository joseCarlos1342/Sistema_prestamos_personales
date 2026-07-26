#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de Utilidad: Reseteo de 2FA
==================================
Permite deshabilitar el 2FA de un usuario directamente en la base de datos.
Útil para recuperar acceso cuando los códigos TOTP fallan persistentemente.

Uso:
    python scripts/reset_2fa.py --username nombre_usuario
"""

import sqlite3
import argparse
import os


def reset_user_2fa(db_path, username):
    if not os.path.exists(db_path):
        print(f"Error: No se encontró la base de datos en {db_path}")
        return False

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Verificar si el usuario existe
        cursor.execute(
            "SELECT id, totp_enabled FROM usuarios WHERE username = ?",
            (username,),
        )
        user = cursor.fetchone()

        if not user:
            print(f"Error: El usuario '{username}' no existe.")
            return False

        if not user[1]:
            print(f"Aviso: El usuario '{username}' ya tiene el 2FA deshabilitado.")
            return True

        # Deshabilitar 2FA
        cursor.execute(
            """
            UPDATE usuarios
            SET totp_secret = NULL,
                totp_enabled = 0,
                totp_backup_codes = NULL,
                totp_verified_at = NULL,
                totp_last_used_at = NULL
            WHERE username = ?
        """,
            (username,),
        )

        conn.commit()
        print(f"✅ ÉXITO: Se ha deshabilitado el 2FA para el usuario '{username}'.")
        print(
            "Ahora puede iniciar sesión solo con su contraseña y volver a configurar el 2FA."  # noqa: E501
        )
        return True

    except Exception as e:
        print(f"Error al acceder a la base de datos: {e}")
        return False
    finally:
        if "conn" in locals():
            conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Resetea el 2FA de un usuario.")
    parser.add_argument(
        "--username", required=True, help="Nombre del usuario a resetear"
    )
    parser.add_argument(
        "--db",
        default="database.sqlite",
        help="Ruta a la base de datos (por defecto database.sqlite)",
    )

    args = parser.parse_args()

    # Intentar encontrar la base de datos si no existe en la ruta dada
    db_path = args.db
    if not os.path.isabs(db_path):
        # Buscar en el directorio raíz del proyecto
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        db_path = os.path.join(base_dir, args.db)

    reset_user_2fa(db_path, args.username)
