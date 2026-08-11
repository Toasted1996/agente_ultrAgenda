import re
from typing import Optional


def normalize_rut(text: Optional[str]) -> Optional[str]:
    """Valida y normaliza un RUT chileno a formato 12.345.678-9.
    Devuelve None si el texto no es un RUT válido (dígito verificador incorrecto)."""
    if not text:
        return None

    cleaned = re.sub(r"[.\s]", "", text).upper().replace("-", "")
    if len(cleaned) < 2:
        return None

    number, verifier = cleaned[:-1], cleaned[-1]
    if not number.isdigit():
        return None

    total = 0
    multiplier = 2
    for digit in reversed(number):
        total += int(digit) * multiplier
        multiplier = multiplier + 1 if multiplier < 7 else 2

    remainder = 11 - (total % 11)
    if remainder == 11:
        expected = "0"
    elif remainder == 10:
        expected = "K"
    else:
        expected = str(remainder)

    if expected != verifier:
        return None

    reversed_number = number[::-1]
    groups = [reversed_number[i:i + 3][::-1] for i in range(0, len(reversed_number), 3)]
    formatted_number = ".".join(reversed(groups))
    return f"{formatted_number}-{expected}"
