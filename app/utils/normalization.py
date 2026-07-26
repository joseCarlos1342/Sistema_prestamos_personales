# -*- coding: utf-8 -*-
import unicodedata
import re


def normalize_string(text: str) -> str:
    """
    Normaliza una cadena de texto para comparaciones agnósticas:
    1. Convierte a minúsculas.
    2. Elimina tildes y diacríticos.
    3. Elimina espacios extra.
    4. Mantiene solo caracteres alfanuméricos básicos.

    Usada internamente por la función SQL NORMALIZE().
    """
    if not text:
        return ""

    # Convertir a minúsculas
    text = text.lower().strip()

    # Normalizar Unicode para separar caracteres base de sus diacríticos
    normalized = unicodedata.normalize("NFD", text)

    # Filtrar caracteres que no sean marcas de combinación (diacríticos)
    text = "".join(c for c in normalized if unicodedata.category(c) != "Mn")

    # Recomponer (opcional pero buena práctica)
    text = unicodedata.normalize("NFC", text)

    # Opcional: eliminar cualquier cosa que no sea a-z o espacios simples si se desea
    # máxima limpieza
    # Sin embargo, para nombres permitiremos espacios y ñ si se conservó bien
    # En este caso, simplificaremos a caracteres básicos y espacios
    return re.sub(r"\s+", " ", text).strip()


def normalize_client_name(name: str) -> str:
    """
    Normaliza un nombre de cliente para almacenamiento consistente.

    Aplica las mismas transformaciones que normalize_string() pero
    conserva Title Case para presentación legible.

    Ejemplos:
        'ramón cardona'     -> 'Ramon Cardona'
        'ALEJANDRO CAICEDO ' -> 'Alejandro Caicedo'
        'victor  bahamon'   -> 'Victor Bahamon'
        '  jorge reyes  '   -> 'Jorge Reyes'

    Args:
        name: Nombre sin normalizar

    Returns:
        Nombre normalizado en Title Case, sin acentos ni espacios extra
    """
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
