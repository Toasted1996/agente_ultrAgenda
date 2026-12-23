import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from app.messaging.whatsapp import WhatsAppMessenger
from app.security.middleware import FernetCipher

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
    def __init__(self, db, cipher: FernetCipher, whatsapp_access_token: str):
        self._db = db
        self._cipher = cipher
        self._access_token = whatsapp_access_token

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
        """Crear filas en tabla `reminders` para recordatorios 24h y 2h antes."""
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
        """Reenvía por WhatsApp los recordatorios pendientes cuyo send_at ya
        llegó. Cada recordatorio se resuelve hasta el cliente y el negocio
        via su cita, para saber a qué número enviar y desde qué
        phone_number_id del negocio correspondiente."""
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
                if not await self._send_reminder(reminder):
                    logger.info(f"Reminder skipped (cita no confirmada): {reminder['id']}")
                    continue
                self._db.table("reminders").update({"sent": True}).eq(
                    "id", reminder["id"]
                ).execute()
                logger.info(f"Reminder sent: {reminder['id']}")
            except Exception as e:
                logger.error(f"Failed to send reminder {reminder['id']}: {e}")

    async def _send_reminder(self, reminder: dict) -> bool:
        """True si se envio el mensaje; False si se omitio porque la cita ya no esta confirmada."""
        appt_result = (
            self._db.table("appointments").select("*").eq("id", reminder["appointment_id"]).execute()
        )
        appointment = appt_result.data[0]

        # La cita se cancelo (o ya se atendio) despues de programar el
        # recordatorio: no se le escribe al cliente y se borra para que no se
        # reintente. Cubre cancelaciones hechas desde la app y el panel.
        if appointment.get("status") != "confirmed":
            self._db.table("reminders").delete().eq("id", reminder["id"]).execute()
            return False

        client_result = (
            self._db.table("clients").select("*").eq("id", appointment["client_id"]).execute()
        )
        client = client_result.data[0]
        phone = self._cipher.decrypt(client["phone_encrypted"])

        business_result = (
            self._db.table("businesses").select("*").eq("id", reminder["business_id"]).execute()
        )
        business = business_result.data[0]

        messenger = WhatsAppMessenger(
            access_token=self._access_token,
            phone_number_id=business["whatsapp_phone_number_id"],
        )
        await messenger.send_message(int(phone), reminder["message_template"])
        return True
