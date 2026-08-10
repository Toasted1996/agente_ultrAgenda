import random
from enum import Enum


class ConversationState(str, Enum):
    IDLE = "idle"
    COLLECTING_CONSENT = "collecting_consent"
    COLLECTING_NAME = "collecting_name"
    COLLECTING_RUT = "collecting_rut"
    COLLECTING_PHONE = "collecting_phone"
    COLLECTING_EMAIL = "collecting_email"
    COLLECTING_SERVICE = "collecting_service"
    COLLECTING_ENTITY = "collecting_entity"
    COLLECTING_STAFF = "collecting_staff"
    COLLECTING_DATETIME = "collecting_datetime"
    CONFIRMING = "confirming"
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"
    ESCALATED = "escalated"


STATE_PROMPTS: dict[str, list[str]] = {
    "collecting_consent": [
        (
            "{welcome_message}\n\n"
            "Antes de continuar, necesito tu autorización para guardar tus datos "
            "personales (nombre, RUT, teléfono, correo) con el único fin de gestionar "
            "tus citas.\n\n"
            "Tus datos se almacenan cifrados y no se comparten con terceros.\n\n"
            "¿Aceptas los términos? Responde *SÍ* para continuar."
        ),
    ],
    "collecting_service": [
        "Ok, entiendo que quieres agendar 🐾 ¿Qué servicio necesitas?\n{services}",
        "¡Vamos con tu cita! 💈 ¿Qué te gustaría hacerte?\n{services}",
        "Perfecto, empecemos 🙌 ¿Cuál de estos servicios buscas?\n{services}",
        "Dale, veamos qué te hacemos 💈 ¿Cuál de estos te acomoda?\n{services}",
    ],
    "collecting_entity": [
        "Perfecto ✅ ¿Cuál es el nombre de tu {entity_label}?",
        "Genial 🐾 Cuéntame, ¿cómo se llama tu {entity_label}?",
        "Bacán 🐾 ¿Cómo se llama tu {entity_label}?",
        "Al tiro, ¿cómo se llama tu {entity_label}?",
    ],
    "collecting_staff": [
        (
            "¿Con quién prefieres tu cita? {staff_options}\n"
            "(Puedes responder \"cualquiera\" si no tienes preferencia)"
        ),
        (
            "¿Tienes preferencia de quién te atienda? {staff_options}\n"
            "(Si te da lo mismo, responde \"cualquiera\")"
        ),
        (
            "¿Con quién te acomoda? {staff_options}\n"
            "(Si es lo mismo para ti, dime \"cualquiera\")"
        ),
        (
            "¿Alguna preferencia de quién te atienda? {staff_options}\n"
            "(\"cualquiera\" si te da lo mismo, sin problema)"
        ),
    ],
    "collecting_datetime": [
        "Genial 🙌 ¿Para qué fecha y hora te gustaría la cita?\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "¡Ya casi! 📅 ¿Qué día y hora te acomoda?\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "Dale, ¿para cuándo la quieres? 📅\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "Bueno, ¿qué día y hora te queda mejor? 🙌\n(Ejemplo: viernes 20 de junio a las 15:00)",
    ],
    "collecting_datetime_missing_time": [
        "Anotado, {date_display} 📅 ¿A qué hora te gustaría?",
        "Perfecto, {date_display} 🙌 ¿Como a qué hora?",
        "Dale, {date_display} ¿a qué hora te acomoda?",
        "Ya, {date_display} 📅 ¿y a qué hora?",
    ],
    "collecting_datetime_missing_date": [
        "Anotado, a las {time_display} 🕒 ¿Y para qué día?",
        "Perfecto, a las {time_display} 🙌 ¿Qué día te acomoda?",
        "Dale, a las {time_display} ¿pero qué día?",
        "Ya, a las {time_display} 🕒 ¿para cuándo?",
    ],
    "collecting_name": [
        "Ya casi terminamos 📋 ¿Cuál es tu nombre completo?",
        "Un último tramo antes de confirmar ✍️ ¿Cuál es tu nombre completo?",
        "Ya para terminar, ¿me dices tu nombre completo? 📋",
        "Nos falta poco 🙌 ¿Cuál es tu nombre completo?",
    ],
    "collecting_rut": [
        "¿Cuál es tu RUT? (formato: 12.345.678-9)",
        "Necesito tu RUT para dejar todo listo (formato: 12.345.678-9)",
        "Pásame tu RUT porfa (formato: 12.345.678-9)",
        "¿Me compartes tu RUT? (formato: 12.345.678-9)",
    ],
    "collecting_phone": [
        "¿Cuál es tu número de teléfono?",
        "¿A qué número de teléfono te podemos contactar?",
        "¿Me pasas tu número de teléfono?",
        "¿Cuál es tu celular de contacto?",
    ],
    "collecting_email": [
        "Por último, ¿cuál es tu correo electrónico?",
        "Ya casi, ¿me pasas tu correo electrónico?",
        "Última cosa, ¿cuál es tu correo?",
        "Y para cerrar, ¿tu correo electrónico?",
    ],
    "confirming": [
        (
            "Perfecto, voy a agendar lo siguiente:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Confirmas? Responde *SÍ* o *NO*."
        ),
        (
            "Antes de dejarlo agendado, revisa que esté todo bien:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Todo correcto? Responde *SÍ* o *NO*."
        ),
        (
            "Dale, esto quedaría así:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Lo dejamos así? Responde *SÍ* o *NO*."
        ),
        (
            "Ya, así quedaría tu cita:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Confirmamos? *SÍ* o *NO*."
        ),
    ],
    "scheduled": [
        "✅ ¡Tu cita está agendada! ¿Hay algo más en que pueda ayudarte?",
        "✅ ¡Listo, quedaste agendado! ¿Necesitas algo más?",
        "✅ ¡Todo listo, te esperamos! ¿Te ayudo en algo más?",
        "✅ Quedó agendado, bacán 🙌 ¿Algo más?",
    ],
    "cancelled": [
        "Tu cita ha sido cancelada. Si deseas agendar una nueva, escríbeme cuando quieras.",
        "Listo, cancelamos tu cita. Cuando quieras agendar otra, aquí estoy.",
        "Ya, quedó cancelada. Cuando quieras agendar de nuevo, me escribes.",
        "Cancelado sin problema. Aquí estoy cuando quieras agendar otra vez.",
    ],
    "out_of_scope": [
        "Solo puedo ayudarte con turnos y consultas de {tenant_name} 🙏 ¿Quieres agendar una cita o tienes una pregunta sobre nuestros servicios?",
        "Ando enfocado solo en agendamiento y consultas de {tenant_name} 😅 ¿Te ayudo a reservar o tienes una duda sobre el negocio?",
        "Eso se me escapa un poco 😅 solo manejo turnos y consultas de {tenant_name}. ¿Agendamos algo?",
        "Por acá solo agendamiento y consultas de {tenant_name} 🙏 ¿Te ayudo a reservar?",
    ],
    "config_error": [
        "Hay un problema de configuración de mi lado 🙏 Por favor contacta directamente al negocio.",
        "Tengo un problema de configuración ahora mismo 😅 Mejor contacta directo al negocio.",
        "Algo falló en mi configuración 🙏 Contacta directamente al negocio, porfa.",
    ],
    "faq_intro": [
        "ℹ️ Información de {tenant_name}\n",
        "ℹ️ Información de {tenant_name}, para que tengas todo a mano\n",
        "ℹ️ Información de {tenant_name} 🙌\n",
    ],
    "no_slots": [
        "No encontré horarios disponibles cercanos a esa fecha 😕 ¿Quieres intentar con otro día?",
        "Por esos días no tengo espacio 😕 ¿Probamos con otra fecha?",
        "No hay cupos cerca de esa fecha 😕 ¿Te acomoda otro día?",
    ],
}


class ConversationStateMachine:
    def next_state(
        self,
        current: str,
        client_registered: bool,
        context: dict,
        requires_entity: bool = False,
    ) -> str:
        if current == "idle":
            return "collecting_service" if client_registered else "collecting_consent"

        if current == "collecting_consent":
            return "collecting_service" if context.get("consent") else "collecting_consent"

        if current == "collecting_service":
            return "collecting_entity" if requires_entity else "collecting_staff"

        if current == "collecting_entity":
            return "collecting_staff"

        if current == "collecting_staff":
            return "collecting_datetime"

        if current == "collecting_datetime":
            # Clientes ya registrados no vuelven a dar su identidad
            return "confirming" if client_registered else "collecting_name"

        transitions = {
            "collecting_name": "collecting_rut",
            "collecting_rut": "collecting_phone",
            "collecting_phone": "collecting_email",
            "collecting_email": "confirming",
        }
        return transitions.get(current, "idle")

    def get_prompt(
        self,
        state: str,
        tenant_name: str = "",
        services: str = "",
        entity_label: str = "mascota",
        entity_line: str = "",
        service: str = "",
        datetime_str: str = "",
        welcome_message: str = "",
        staff_options: str = "",
        staff_name: str = "",
        **kwargs,
    ) -> str:
        variants = STATE_PROMPTS.get(state, ["¿En qué más puedo ayudarte?"])
        template = random.choice(variants)
        welcome_message = welcome_message or f"Hola, soy el asistente virtual de {tenant_name} 👋"
        return template.format(
            tenant_name=tenant_name,
            services=services,
            entity_label=entity_label,
            entity_line=entity_line,
            service=service,
            datetime_str=datetime_str,
            welcome_message=welcome_message,
            staff_options=staff_options,
            staff_name=staff_name,
            **kwargs,
        )
