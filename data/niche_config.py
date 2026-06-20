import unicodedata
from typing import Optional


def _normalize_text(s: str) -> str:
    s = s.lower().strip()
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def match_service(text: str, services: list[dict]) -> Optional[str]:
    """Compara texto libre contra la lista de servicios del tenant.
    Devuelve el nombre canónico del servicio si hay una única coincidencia clara,
    o None si no hay match o es ambiguo."""
    if not text:
        return None

    norm_text = _normalize_text(text)

    # Prioridad 1: coincidencia exacta (evita ambigüedad por substrings,
    # ej. "Corte" vs "Baño + Corte")
    exact_matches = [s["name"] for s in services if _normalize_text(s["name"]) == norm_text]
    unique_exact = list(dict.fromkeys(exact_matches))
    if len(unique_exact) == 1:
        return unique_exact[0]

    # Prioridad 2: coincidencia parcial (texto libre que menciona el servicio)
    partial_matches = [
        s["name"] for s in services
        if _normalize_text(s["name"]) in norm_text or norm_text in _normalize_text(s["name"])
    ]
    unique_partial = list(dict.fromkeys(partial_matches))
    if len(unique_partial) == 1:
        return unique_partial[0]
    return None


NICHE_CONFIG: dict[str, dict] = {
    "grooming": {
        "display_name": "Peluquería Canina",
        "requires_entity": True,
        "entity_label": "mascota",
        "required_fields": ["service_type", "entity_name", "datetime"],
        "services": ["baño", "corte", "baño + corte", "spa canino"],
        "avg_duration_minutes": 120,
    },
    "veterinary": {
        "display_name": "Veterinaria",
        "requires_entity": True,
        "entity_label": "mascota",
        "required_fields": ["reason", "entity_name", "datetime"],
        "services": ["consulta general", "vacunación", "urgencia", "control"],
        "avg_duration_minutes": 30,
    },
    "boarding": {
        "display_name": "Guardería",
        "requires_entity": True,
        "entity_label": "mascota",
        "required_fields": ["checkin_date", "checkout_date", "entity_name"],
        "services": ["guardería día", "guardería noche", "fin de semana"],
        "avg_duration_minutes": None,
    },
    "barbershop": {
        "display_name": "Barbería",
        "requires_entity": False,
        "entity_label": None,
        "required_fields": ["service_type", "datetime"],
        "services": ["corte clásico", "corte + barba", "afeitado", "corte infantil"],
        "avg_duration_minutes": 45,
    },
    "cosmetics": {
        "display_name": "Centro de Estética",
        "requires_entity": False,
        "entity_label": None,
        "required_fields": ["service_type", "datetime"],
        "services": ["facial", "depilación", "manicure", "pedicure", "masaje"],
        "avg_duration_minutes": 60,
    },
    "dental": {
        "display_name": "Centro Odontológico",
        "requires_entity": False,
        "entity_label": None,
        "required_fields": ["reason", "datetime"],
        "services": ["limpieza dental", "consulta", "blanqueamiento", "urgencia", "ortodoncia"],
        "avg_duration_minutes": 45,
    },
    "salon": {
        "display_name": "Salón de Belleza",
        "requires_entity": False,
        "entity_label": None,
        "required_fields": ["service_type", "datetime"],
        "services": ["corte", "tinte", "peinado", "alisado", "keratina"],
        "avg_duration_minutes": 90,
    },
    "medical": {
        "display_name": "Centro Médico",
        "requires_entity": False,
        "entity_label": None,
        "required_fields": ["reason", "datetime"],
        "services": ["consulta general", "control", "urgencia", "examen"],
        "avg_duration_minutes": 30,
    },
}


def get_niche_config(niche: str) -> dict:
    if niche not in NICHE_CONFIG:
        raise ValueError(
            f"Nicho desconocido: '{niche}'. "
            f"Opciones válidas: {list(NICHE_CONFIG.keys())}"
        )
    return NICHE_CONFIG[niche]


def list_niches() -> list[str]:
    return list(NICHE_CONFIG.keys())


def get_effective_config(tenant: dict) -> dict:
    """Combina los defaults del nicho con la configuración propia del tenant.

    Los valores en tenant['config_json'] sobrescriben los defaults del nicho;
    si el tenant no define un campo, se usa el default del nicho.
    """
    niche_cfg = get_niche_config(tenant["niche"])
    overrides = tenant.get("config_json") or {}

    services = overrides.get("services") or [
        {"name": name, "price": None, "duration_minutes": niche_cfg["avg_duration_minutes"]}
        for name in niche_cfg["services"]
    ]

    return {
        **niche_cfg,
        "welcome_message": overrides.get("welcome_message"),
        "address": overrides.get("address"),
        "hours": overrides.get("hours"),
        "staff_in_charge": overrides.get("staff_in_charge"),
        "services": services,
        "products": overrides.get("products") or [],
    }
