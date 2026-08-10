import logging

from app.messaging.base import BaseMessenger
from app.booking import BookingRepository

logger = logging.getLogger(__name__)


class EscalationHandler:
    def __init__(self, messenger: BaseMessenger, booking: BookingRepository):
        self._messenger = messenger
        self._booking = booking

    async def escalate(
        self,
        business_id: str,
        client_user_id: int,
        escalation_contact: str,
        reason: str,
        conversation_summary: str,
    ) -> None:
        self._booking.create_escalation_notification(business_id, reason)

        await self._messenger.send_message(
            client_user_id,
            "Te voy a conectar con nuestro equipo 🙏 En breve alguien te contactará.",
        )

        if escalation_contact and escalation_contact.lstrip("+").isdigit():
            # WhatsApp rechaza texto libre fuera de la ventana de 24h. Si el DM
            # al dueño falla, la fila en `notifications` (creada arriba) sigue
            # siendo la fuente de verdad que muestra la app móvil: no se debe
            # romper el flujo del cliente ni provocar un reintento del webhook.
            try:
                await self._messenger.send_message(
                    int(escalation_contact.lstrip("+")),
                    f"⚠️ *Escalación requerida*\nMotivo: {reason}\n\n{conversation_summary}",
                )
            except Exception:
                logger.warning(
                    "No se pudo notificar por WhatsApp al contacto de escalación",
                    exc_info=True,
                )
