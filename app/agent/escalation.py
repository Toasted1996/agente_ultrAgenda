import logging

from app.messaging.base import BaseMessenger
from app.booking import BookingRepository

logger = logging.getLogger(__name__)


class EscalationHandler:
    def __init__(self, messenger: BaseMessenger, booking: BookingRepository, template_name: str, template_lang: str):
        self._messenger = messenger
        self._booking = booking
        self._template_name = template_name
        self._template_lang = template_lang

    async def escalate(
        self,
        business_id: str,
        client_user_id: int,
        escalation_contact: str,
        reason: str,
        conversation_summary: str,
        business_name: str,
    ) -> None:
        self._booking.create_escalation_notification(business_id, reason)

        await self._messenger.send_message(
            client_user_id,
            "Te voy a conectar con nuestro equipo 🙏 En breve alguien te contactará.",
        )

        if escalation_contact and escalation_contact.lstrip("+").isdigit():
            # WhatsApp rechaza texto libre fuera de la ventana de 24h. Se usa un
            # Message Template (aprobado en Meta Business Manager) para que el
            # aviso llegue siempre, sin importar si el dueño le escribió al bot
            # recientemente. Si el DM falla (template no aprobado aún, u otro
            # error de Meta), la fila en `notifications` (creada arriba) sigue
            # siendo la fuente de verdad que muestra la app móvil: no se debe
            # romper el flujo del cliente ni provocar un reintento del webhook.
            try:
                await self._messenger.send_template_message(
                    int(escalation_contact.lstrip("+")),
                    template_name=self._template_name,
                    language_code=self._template_lang,
                    params=[business_name, reason],
                )
            except Exception:
                logger.warning(
                    "No se pudo notificar por WhatsApp al contacto de escalación",
                    exc_info=True,
                )
