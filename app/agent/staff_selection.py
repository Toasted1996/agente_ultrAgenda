_ANY_KEYWORDS = {
    "cualquiera", "cualquier", "no importa", "el que sea",
    "cualquiera esta bien", "cualquiera está bien", "me da lo mismo",
}


def match_staff(user_text: str | None, staff_list: list[dict]) -> dict | None:
    """Intenta matchear el texto del cliente contra el nombre de algún
    staff del negocio. Retorna None si el cliente pidió "cualquiera" o si
    no se encontró ningún nombre que coincida — en ambos casos, quien
    llama debe asignar automáticamente al primer staff disponible, no
    volver a preguntar (así lo especifica el diseño)."""
    if not user_text:
        return None

    normalized = user_text.strip().lower()
    if normalized in _ANY_KEYWORDS:
        return None

    for staff in staff_list:
        full_name = staff["full_name"].lower()
        first_name = full_name.split()[0] if full_name else ""
        if full_name in normalized or (first_name and first_name in normalized):
            return staff

    return None
