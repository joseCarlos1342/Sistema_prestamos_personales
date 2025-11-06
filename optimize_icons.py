#!/usr/bin/env python3
"""
Optimizador de Iconos PWA
Reduce el tamaño de los iconos de shortcuts manteniendo calidad visual
"""

import os
from PIL import Image
import shutil


def optimize_image(input_path, output_path=None, quality=85, max_size=None):
    """
    Optimiza una imagen PNG reduciendo su tamaño.

    Args:
        input_path: Ruta de la imagen original
        output_path: Ruta de salida (si None, sobrescribe original)
        quality: Calidad de compresión (1-100)
        max_size: Tupla (ancho, alto) para redimensionar si es necesario

    Returns:
        Tupla (tamaño_original, tamaño_nuevo, porcentaje_reduccion)
    """
    # Obtener tamaño original
    original_size = os.path.getsize(input_path)

    # Abrir imagen
    with Image.open(input_path) as img:
        # Convertir a RGB si es necesario (para optimizar mejor)
        if img.mode in ('RGBA', 'LA'):
            # Mantener transparencia
            background = Image.new('RGBA', img.size, (255, 255, 255, 0))
            background.paste(img, mask=img.split()[-1] if 'A' in img.mode else None)
            img = background

        # Redimensionar si se especifica
        if max_size and (img.width > max_size[0] or img.height > max_size[1]):
            img.thumbnail(max_size, Image.Resampling.LANCZOS)

        # Guardar optimizada
        if output_path is None:
            output_path = input_path

        # Guardar con optimización
        img.save(
            output_path,
            'PNG',
            optimize=True,
            quality=quality,
            compress_level=9  # Máxima compresión PNG
        )

    # Obtener nuevo tamaño
    new_size = os.path.getsize(output_path)
    reduction = ((original_size - new_size) / original_size) * 100

    return original_size, new_size, reduction


def backup_icons(icons_dir):
    """Crea respaldo de iconos originales."""
    backup_dir = os.path.join(icons_dir, 'originals_backup')
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
        print(f"[BACKUP] Respaldo creado en: {backup_dir}")
    return backup_dir


def optimize_shortcuts():
    """Optimiza los iconos de shortcuts PWA."""
    icons_dir = 'static/icons'
    backup_dir = backup_icons(icons_dir)

    shortcuts = [
        'shortcut-alerts.png',
        'shortcut-dashboard.png',
        'shortcut-new.png',
        'shortcut-payment.png'
    ]

    print("Optimizador de Iconos PWA")
    print("=" * 60)
    print()

    total_original = 0
    total_optimized = 0

    for filename in shortcuts:
        filepath = os.path.join(icons_dir, filename)
        backup_path = os.path.join(backup_dir, filename)

        if not os.path.exists(filepath):
            print(f"[WARNING] No encontrado: {filename}")
            continue

        # Hacer respaldo si no existe
        if not os.path.exists(backup_path):
            shutil.copy2(filepath, backup_path)
            print(f"[BACKUP] Respaldo: {filename}")

        # Optimizar
        print(f"[OPTIMIZANDO] {filename}...", end=' ')

        original_size, new_size, reduction = optimize_image(
            filepath,
            quality=85,
            max_size=(512, 512)  # Máximo 512x512 para shortcuts
        )

        total_original += original_size
        total_optimized += new_size

        print(f"OK {format_size(original_size)} -> {format_size(new_size)} "
              f"({reduction:.1f}% reduccion)")

    print()
    print("=" * 60)
    print(f"RESUMEN:")
    print(f"   Tamaño original total: {format_size(total_original)}")
    print(f"   Tamaño optimizado total: {format_size(total_optimized)}")
    print(f"   Reduccion total: {format_size(total_original - total_optimized)} "
          f"({((total_original - total_optimized) / total_original * 100):.1f}%)")
    print()
    print(f"Respaldos guardados en: {backup_dir}")
    print("   Para restaurar: copiar archivos desde backup a static/icons/")


def format_size(bytes):
    """Formatea bytes a formato legible."""
    for unit in ['B', 'KB', 'MB']:
        if bytes < 1024.0:
            return f"{bytes:.1f} {unit}"
        bytes /= 1024.0
    return f"{bytes:.1f} GB"


if __name__ == '__main__':
    try:
        optimize_shortcuts()
        print("\n[OK] Optimizacion completada con exito!")
    except Exception as e:
        print(f"\n[ERROR] Error durante la optimizacion: {e}")
        import traceback
        traceback.print_exc()
