from app.messaging.base import BaseMessenger
from app.booking import BookingRepository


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
            await self._messenger.send_message(
                int(escalation_contact.lstrip("+")),
                f"⚠️ *Escalación requerida*\nMotivo: {reason}\n\n{conversation_summary}",
            )
