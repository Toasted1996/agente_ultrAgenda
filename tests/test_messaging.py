import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.messaging.base import IncomingMessage


class TestIncomingMessage:
    def test_creates_with_required_fields(self):
        msg = IncomingMessage(
            user_id=123456,
            text="Hola",
            tenant_bot_token="bot_token_abc",
            username="juan_perez",
        )
        assert msg.user_id == 123456
        assert msg.text == "Hola"
        assert msg.tenant_bot_token == "bot_token_abc"

    def test_username_is_optional(self):
        msg = IncomingMessage(user_id=1, text="test", tenant_bot_token="tok")
        assert msg.username is None


class TestTelegramMessenger:
    @pytest.mark.asyncio
    async def test_send_message_calls_bot(self):
        with patch("app.messaging.telegram.Bot") as MockBot:
            mock_bot = AsyncMock()
            MockBot.return_value = mock_bot

            from app.messaging.telegram import TelegramMessenger
            messenger = TelegramMessenger(bot_token="fake_token")
            await messenger.send_message(user_id=123, text="Test mensaje")

            mock_bot.send_message.assert_called_once_with(
                chat_id=123, text="Test mensaje"
            )

    def test_extract_message_from_update(self):
        with patch("app.messaging.telegram.Bot"):
            from app.messaging.telegram import TelegramMessenger
            messenger = TelegramMessenger(bot_token="fake_token")

            fake_update = {
                "message": {
                    "from": {"id": 789, "username": "maria"},
                    "text": "Quiero agendar",
                    "chat": {"id": 789},
                }
            }
            msg = messenger.extract_message(fake_update, bot_token="tok123")
            assert msg.user_id == 789
            assert msg.text == "Quiero agendar"
            assert msg.tenant_bot_token == "tok123"
            assert msg.username == "maria"

    def test_extract_message_without_username(self):
        with patch("app.messaging.telegram.Bot"):
            from app.messaging.telegram import TelegramMessenger
            messenger = TelegramMessenger(bot_token="fake_token")

            fake_update = {
                "message": {
                    "from": {"id": 111},
                    "text": "Hola",
                    "chat": {"id": 111},
                }
            }
            msg = messenger.extract_message(fake_update, bot_token="tok")
            assert msg.username is None


class TestWhatsAppMessenger:
    def test_extract_message_from_webhook_payload(self):
        from app.messaging.whatsapp import WhatsAppMessenger
        messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")

        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "from": "56912345678",
                            "text": {"body": "Quiero agendar"},
                        }],
                        "contacts": [{"profile": {"name": "María González"}}],
                    }
                }]
            }]
        }
        msg = messenger.extract_message(payload, bot_token="")
        assert msg.user_id == 56912345678
        assert msg.text == "Quiero agendar"
        assert msg.username == "María González"

    def test_extract_message_without_contact_name(self):
        from app.messaging.whatsapp import WhatsAppMessenger
        messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")

        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{"from": "56911112222", "text": {"body": "Hola"}}],
                    }
                }]
            }]
        }
        msg = messenger.extract_message(payload, bot_token="")
        assert msg.user_id == 56911112222
        assert msg.username is None

    def test_extract_message_returns_none_for_status_update_payload(self):
        # Meta también manda webhooks de "status" (entregado/leído) sin
        # "messages" — deben ignorarse, no son un mensaje del cliente.
        from app.messaging.whatsapp import WhatsAppMessenger
        messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")

        payload = {
            "entry": [{"changes": [{"value": {"statuses": [{"status": "delivered"}]}}]}]
        }
        assert messenger.extract_message(payload, bot_token="") is None

    @pytest.mark.asyncio
    async def test_send_message_calls_graph_api(self):
        from app.messaging.whatsapp import WhatsAppMessenger

        with patch("app.messaging.whatsapp.httpx.AsyncClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.post = AsyncMock(return_value=MagicMock(status_code=200, raise_for_status=MagicMock()))
            MockClient.return_value = mock_client

            messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")
            await messenger.send_message(user_id=56912345678, text="Hola, ¿en qué te ayudo?")

            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "123456/messages" in call_args[0][0]
            sent_json = call_args[1]["json"]
            assert sent_json["to"] == "56912345678"
            assert sent_json["text"]["body"] == "Hola, ¿en qué te ayudo?"

    @pytest.mark.asyncio
    async def test_send_template_message_calls_graph_api_with_template_payload(self):
        from app.messaging.whatsapp import WhatsAppMessenger

        with patch("app.messaging.whatsapp.httpx.AsyncClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.post = AsyncMock(return_value=MagicMock(status_code=200, raise_for_status=MagicMock()))
            MockClient.return_value = mock_client

            messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")
            await messenger.send_template_message(
                user_id=56987654321,
                template_name="escalacion_agente",
                language_code="es",
                params=["Barbería Demo", "El cliente solicitó hablar con una persona"],
            )

            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "123456/messages" in call_args[0][0]
            sent_json = call_args[1]["json"]
            assert sent_json["to"] == "56987654321"
            assert sent_json["type"] == "template"
            assert sent_json["template"]["name"] == "escalacion_agente"
            assert sent_json["template"]["language"]["code"] == "es"
            component = sent_json["template"]["components"][0]
            assert component["type"] == "body"
            assert component["parameters"] == [
                {"type": "text", "text": "Barbería Demo"},
                {"type": "text", "text": "El cliente solicitó hablar con una persona"},
            ]
