from datetime import date

MESES_ES = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
    7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}


def format_date_es(date_str: str) -> str:
    """Convierte 'YYYY-MM-DD' a formato legible en español, ej. '5 de agosto'."""
    d = date.fromisoformat(date_str)
    return f"{d.day} de {MESES_ES[d.month]}"
