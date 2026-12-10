import re
import unicodedata
from datetime import date, timedelta
from typing import Optional

MESES_ES = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
    7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}

WEEKDAYS_ES = {
    "lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3,
    "viernes": 4, "sabado": 5, "domingo": 6,
}


def format_date_es(date_str: str) -> str:
    """Convierte 'YYYY-MM-DD' a formato legible en español, ej. '5 de agosto'."""
    d = date.fromisoformat(date_str)
    return f"{d.day} de {MESES_ES[d.month]}"


def _normalize(s: str) -> str:
    s = s.lower().strip()
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def resolve_relative_date_es(text: str, today: Optional[date] = None) -> Optional[str]:
    """Resuelve referencias de fecha relativa comunes en español ('mañana',
    'pasado mañana', 'el viernes', 'próximo lunes') a 'YYYY-MM-DD', de forma
    determinística. Los modelos LLM pequeños (ej. llama3.2 local) suelen fallar
    la aritmética de fechas relativas pese a que se les indica la fecha de hoy,
    así que esto sirve de respaldo confiable sin depender del LLM.
    Devuelve None si el texto no contiene ninguna referencia reconocida."""
    if not text:
        return None
    today = today or date.today()
    norm = _normalize(text)

    if "pasado manana" in norm:
        return (today + timedelta(days=2)).isoformat()
    if "manana" in norm:
        return (today + timedelta(days=1)).isoformat()
    if re.search(r"\bhoy\b", norm):
        return today.isoformat()

    for name, weekday in WEEKDAYS_ES.items():
        if re.search(rf"\b{name}\b", norm):
            days_ahead = (weekday - today.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7  # "el lunes" dicho un lunes se refiere al próximo
            return (today + timedelta(days=days_ahead)).isoformat()

    return None
