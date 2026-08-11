import re
from datetime import time

_DAY_ORDER = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
_DAY_INDEX = {name: idx for idx, name in enumerate(_DAY_ORDER)}

_PATTERN = re.compile(
    r"^(Lun|Mar|Mié|Jue|Vie|Sáb|Dom)-(Lun|Mar|Mié|Jue|Vie|Sáb|Dom) "
    r"(\d{2}):(\d{2})-(\d{2}):(\d{2})$"
)


def parse_business_hours(text: str) -> dict[int, tuple[time, time]]:
    """Parsea el formato fijo 'Lun-Vie 09:00-19:00' a un dict {dia_indice: (hora_inicio, hora_fin)}.

    dia_indice: 0=lunes ... 6=domingo. Lanza ValueError si el texto no matchea
    exactamente el formato esperado.
    """
    match = _PATTERN.match(text.strip()) if text else None
    if not match:
        raise ValueError(
            f"'{text}' no respeta el formato esperado 'Lun-Vie 09:00-19:00' "
            f"(días abreviados Lun/Mar/Mié/Jue/Vie/Sáb/Dom, hora 24h)"
        )

    start_day, end_day, h1, m1, h2, m2 = match.groups()
    start_idx = _DAY_INDEX[start_day]
    end_idx = _DAY_INDEX[end_day]
    if end_idx < start_idx:
        raise ValueError(f"'{text}': el día final no puede ser anterior al día inicial")

    open_time = time(int(h1), int(m1))
    close_time = time(int(h2), int(m2))
    if close_time <= open_time:
        raise ValueError(f"'{text}': la hora de cierre debe ser posterior a la de apertura")

    return {day_idx: (open_time, close_time) for day_idx in range(start_idx, end_idx + 1)}
