import httpx
from app.messaging.base import BaseMessenger, IncomingMessage

GRAPH_API_VERSION = "v21.0"


class WhatsAppMessenger(BaseMessenger):
    def __init__(self, access_token: str, phone_number_id: str):
        self._access_token = access_token
        self._phone_number_id = phone_number_id

    async def send_message(self, user_id: int, text: str) -> None:
        url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": str(user_id),
            "type": "text",
            "text": {"body": text},
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()

    async def send_template_message(
        self, user_id: int, template_name: str, language_code: str, params: list[str],
    ) -> None:
        """Envía un WhatsApp Message Template (HSM) — el único tipo de mensaje
        que Meta permite iniciar fuera de la ventana de 24h de sesión con el
        destinatario. `params` se mapean en orden a las variables {{1}}, {{2}}, ...
        del body del template, tal como fue aprobado en Meta Business Manager."""
        url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": str(user_id),
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in params],
                    }
                ],
            },
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()

    def extract_message(self, payload: dict, bot_token: str) -> IncomingMessage | None:
        try:
            value = payload["entry"][0]["changes"][0]["value"]
            messages = value.get("messages")
            if not messages:
                # Payload de "status" (entregado/leído), no un mensaje real
                return None

            message = messages[0]
            contacts = value.get("contacts", [])
            username = contacts[0]["profile"]["name"] if contacts else None

            return IncomingMessage(
                user_id=int(message["from"]),
                text=message.get("text", {}).get("body", ""),
                tenant_bot_token=bot_token,
                username=username,
            )
        except (KeyError, IndexError, ValueError):
            return None
