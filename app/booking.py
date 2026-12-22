import hashlib
import hmac
from datetime import datetime, timezone
from postgrest.exceptions import APIError
from app.db import get_db_client
from app.security.middleware import FernetCipher
from config.settings import get_settings


EXCLUSION_VIOLATION = "23P01"


class SlotTakenError(Exception):
    """La base rechazo la cita porque el staff ya tiene otra en ese horario
    (restriccion appointments_no_overlap). Es una carrera normal entre dos
    clientes, no un fallo: se le ofrece otro horario."""


def hash_whatsapp_phone(phone: str, business_id: str) -> str:
    """HMAC-SHA256 del telefono con la clave secreta PHONE_HASH_KEY. El
    business_id entra en el mensaje, asi el mismo numero da hashes distintos
    en negocios distintos (no se puede cruzar la identidad entre negocios).
    La clave no vive en la base: con solo un volcado de la tabla no se pueden
    recalcular los hashes probando telefonos. No cambiarla una vez en uso."""
    key = get_settings().phone_hash_key.encode()
    return hmac.new(key, f"{business_id}:{phone}".encode(), hashlib.sha256).hexdigest()


def _previous_phone_hashes(phone: str, business_id: str) -> list[str]:
    """Hashes que se usaron antes de PHONE_HASH_KEY, del mas nuevo al mas
    antiguo: HMAC con el business_id como llave (PR #2) y SHA-256 simple.
    Solo sirven para reconocer clientes ya guardados y migrarlos."""
    return [
        hmac.new(business_id.encode(), phone.encode(), hashlib.sha256).hexdigest(),
        hashlib.sha256(phone.encode()).hexdigest(),
    ]


class BookingRepository:
    def __init__(self):
        self._db = get_db_client()
        settings = get_settings()
        self._cipher = FernetCipher(key=settings.fernet_encryption_key)

    def get_business(self, business_id: str) -> dict:
        result = self._db.table("businesses").select("*").eq("id", business_id).execute()
        return result.data[0] if result.data else None

    def get_business_by_phone_number_id(self, phone_number_id: str) -> dict | None:
        result = (
            self._db.table("businesses")
            .select("*")
            .eq("whatsapp_phone_number_id", phone_number_id)
            .execute()
        )
        return result.data[0] if result.data else None

    def list_staff(self, business_id: str) -> list[dict]:
        result = self._db.table("staff").select("*").eq("business_id", business_id).execute()
        return result.data

    def _find_client_by_hash(self, business_id: str, phone_hash: str) -> dict | None:
        result = (
            self._db.table("clients").select("*")
            .eq("business_id", business_id)
            .eq("whatsapp_phone_hash", phone_hash)
            .execute()
        )
        return result.data[0] if result.data else None

    def get_or_create_client(self, business_id: str, whatsapp_phone: str, display_name: str = "") -> dict:
        phone_hash = hash_whatsapp_phone(whatsapp_phone, business_id=business_id)
        found = self._find_client_by_hash(business_id, phone_hash)
        if found:
            return found

        # Clientes guardados con un hash anterior: se pasan al hash nuevo en el
        # primer contacto, sin crear un cliente duplicado.
        for old_hash in _previous_phone_hashes(whatsapp_phone, business_id):
            legacy = self._find_client_by_hash(business_id, old_hash)
            if legacy:
                self._db.table("clients").update({"whatsapp_phone_hash": phone_hash}).eq("id", legacy["id"]).execute()
                return {**legacy, "whatsapp_phone_hash": phone_hash}

        new_client = {
            "business_id": business_id,
            "full_name": display_name or "Cliente WhatsApp",
            "whatsapp_phone_hash": phone_hash,
            "phone_encrypted": self._cipher.encrypt(whatsapp_phone),
        }
        return self._db.table("clients").insert(new_client).execute().data[0]

    def register_consent(self, client_id: str) -> None:
        self._db.table("clients").update({
            "consent_accepted_at": datetime.now(timezone.utc).isoformat(),
            "consent_version": "1.0",
        }).eq("id", client_id).execute()

    def persist_identity(
        self,
        client_id: str,
        *,
        name: str | None = None,
        rut_encrypted: str | None = None,
        phone_encrypted: str | None = None,
        email_encrypted: str | None = None,
    ) -> None:
        """Actualiza los datos de identidad del cliente. Nunca toca
        whatsapp_phone_hash — esa columna es la llave de reconocimiento
        del cliente y solo se fija una vez, en get_or_create_client."""
        updates = {}
        if name:
            updates["full_name"] = name
        if rut_encrypted:
            updates["rut_encrypted"] = rut_encrypted
        if phone_encrypted:
            updates["phone_encrypted"] = phone_encrypted
        if email_encrypted:
            updates["email_encrypted"] = email_encrypted
        if updates:
            self._db.table("clients").update(updates).eq("id", client_id).execute()

    def anonymize_client(self, client_id: str) -> None:
        self._db.table("clients").update({
            "full_name": "ANONIMIZADO",
            "rut_encrypted": None,
            "phone_encrypted": None,
            "email_encrypted": None,
        }).eq("id", client_id).execute()

    def get_or_create_conversation(self, business_id: str, client_id: str) -> dict:
        result = (
            self._db.table("conversations").select("*")
            .eq("business_id", business_id)
            .eq("client_id", client_id)
            .execute()
        )
        if result.data:
            return result.data[0]
        new_conv = {
            "business_id": business_id,
            "client_id": client_id,
            "state": "idle",
            "context_json": {},
        }
        return self._db.table("conversations").insert(new_conv).execute().data[0]

    def update_conversation(self, conversation_id: str, state: str, context: dict) -> None:
        self._db.table("conversations").update({
            "state": state,
            "context_json": context,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("id", conversation_id).execute()

    def create_appointment(
        self,
        *,
        business_id: str,
        staff_id: str,
        client_id: str,
        service_name: str,
        price: int,
        starts_at: datetime,
        duration_minutes: int,
    ) -> dict:
        new_appointment = {
            "business_id": business_id,
            "staff_id": staff_id,
            "client_id": client_id,
            "service_name": service_name,
            "price": price,
            "starts_at": starts_at.isoformat(),
            "duration_minutes": duration_minutes,
            "status": "confirmed",
        }
        try:
            return self._db.table("appointments").insert(new_appointment).execute().data[0]
        except APIError as e:
            if e.code == EXCLUSION_VIOLATION:
                raise SlotTakenError() from e
            raise

    def create_escalation_notification(self, business_id: str, message: str, appointment_id: str | None = None) -> None:
        self._db.table("notifications").insert({
            "business_id": business_id,
            "appointment_id": appointment_id,
            "type": "escalation",
            "message": message,
        }).execute()

    def cancel_appointment(self, appointment_id: str) -> bool:
        """Cancela una cita confirmada y borra sus recordatorios pendientes.
        Devuelve False si no habia nada que cancelar (ya cancelada, completada
        o inexistente): nunca reabre ni pisa una cita ya atendida."""
        result = (
            self._db.table("appointments")
            .update({"status": "cancelled"})
            .eq("id", appointment_id)
            .eq("status", "confirmed")
            .execute()
        )
        if not result.data:
            return False
        self.cancel_pending_reminders(appointment_id)
        return True

    def cancel_pending_reminders(self, appointment_id: str) -> None:
        """Borra los recordatorios que aún no se enviaron para esta cita —
        evita que el de 2h llegue si el cliente ya canceló al responder
        el de 24h."""
        self._db.table("reminders").delete().eq("appointment_id", appointment_id).eq("sent", False).execute()
