import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from app.messaging.base import BaseMessenger

logger = logging.getLogger(__name__)

TEMPLATE_24H = (
    "🔔 Recordatorio de cita\n\n"
    "Hola, te recordamos que mañana tienes una cita en *{tenant_name}*.\n"
    "📋 Servicio: {service}\n"
    "{entity_line}"
    "📅 Hora: {time}\n\n"
    "Si necesitas cancelar o reagendar, escríbenos."
)

TEMPLATE_2H = (
    "⏰ Tu cita es en 2 horas\n\n"
    "Hola, tu cita en *{tenant_name}* comienza pronto.\n"
    "📋 Servicio: {service}\n"
    "{entity_line}"
    "📅 Hora: {time}\n\n"
    "¡Te esperamos!"
)


class ReminderScheduler:
    def __init__(self, db):
        self._db = db

    def schedule(
        self,
        business_id: str,
        appointment_id: str,
        client_id: str,
        datetime_start: datetime,
        business_name: str,
        service: str,
        entity_name: Optional[str] = None,
    ) -> None:
        """Crear filas en tabla `reminders` para recordatorios 24h y 2h antes.
        La app móvil escucha Realtime y maneja notificaciones automáticamente."""
        time_str = datetime_start.strftime("%H:%M")
        entity_line = f"🐾 {entity_name}\n" if entity_name else ""

        reminders = [
            {
                "offset": timedelta(hours=24),
                "template": TEMPLATE_24H,
            },
            {
                "offset": timedelta(hours=2),
                "template": TEMPLATE_2H,
            },
        ]

        for reminder in reminders:
            send_at = (datetime_start - reminder["offset"]).isoformat()
            message = reminder["template"].format(
                tenant_name=business_name,
                service=service,
                entity_line=entity_line,
                time=time_str,
            )
            self._db.table("reminders").insert({
                "business_id": business_id,
                "appointment_id": appointment_id,
                "send_at": send_at,
                "sent": False,
                "message_template": message,
            }).execute()

        logger.info(f"Scheduled 2 reminders for appointment {appointment_id}")

    async def tick(self) -> None:
        """Marcar recordatorios como enviados cuyo send_at ya llegó.
        La app móvil observa cambios en `sent` via Realtime."""
        now = datetime.now(timezone.utc).isoformat()
        result = (
            self._db.table("reminders")
            .select("*")
            .eq("sent", False)
            .lte("send_at", now)
            .execute()
        )

        for reminder in result.data:
            try:
                self._db.table("reminders").update({"sent": True}).eq(
                    "id", reminder["id"]
                ).execute()
                logger.info(f"Reminder marked as sent: {reminder['id']}")
            except Exception as e:
                logger.error(f"Failed to mark reminder {reminder['id']}: {e}")
