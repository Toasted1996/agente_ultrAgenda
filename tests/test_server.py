import pytest
from unittest.mock import patch, MagicMock, AsyncMock


@pytest.fixture
def client():
    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_business_id="biz-uuid-123",
            whatsapp_access_token="test_wa_token",
            whatsapp_phone_number_id="test_phone_number_id",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=10,
            fernet_encryption_key=TEST_FERNET_KEY,
            ollama_base_url="http://localhost:11434",
            ollama_model="llama3.2",
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True

        from main import app
        yield TestClient(app)


from fastapi.testclient import TestClient


def test_health_endpoint_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_whatsapp_verify_returns_challenge_with_correct_token(client):
    response = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test_verify_token",
            "hub.challenge": "1234567890",
        },
    )
    assert response.status_code == 200
    assert response.text == "1234567890"


def test_whatsapp_verify_rejects_wrong_token(client):
    response = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "1234567890",
        },
    )
    assert response.status_code == 403


def test_whatsapp_webhook_rejects_invalid_signature(client):
    response = client.post(
        "/webhook/whatsapp",
        content=b'{"entry": []}',
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": "sha256=firma_invalida",
        },
    )
    assert response.status_code == 403


def test_whatsapp_webhook_accepts_valid_signature(client):
    import hmac
    import hashlib

    body = b'{"entry": [{"changes": [{"value": {"statuses": [{"status": "delivered"}]}}]}]}'
    sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()

    response = client.post(
        "/webhook/whatsapp",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    )
    assert response.status_code == 200


def test_whatsapp_webhook_uses_groq_llm_for_real_message():
    import hmac
    import hashlib

    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler, \
         patch("main.BookingRepository") as MockBooking, \
         patch("main.GroqLLM") as MockGroqLLM, \
         patch("main.AgentCore") as MockAgentCore:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_business_id="biz-uuid-123",
            whatsapp_access_token="test_wa_token",
            whatsapp_phone_number_id="test_phone_number_id",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=10,
            fernet_encryption_key=TEST_FERNET_KEY,
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True
        MockBooking.return_value.get_business_by_phone_number_id.return_value = {"id": "biz-uuid-123", "name": "Demo"}
        MockAgentCore.return_value.handle = AsyncMock()

        from main import app
        client = TestClient(app)

        body = (
            b'{"entry": [{"changes": [{"value": {'
            b'"metadata": {"phone_number_id": "test_phone_number_id"},'
            b'"messages": [{"from": "56912345678", "text": {"body": "Hola"}}]'
            b'}}]}]}'
        )
        sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()

        response = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )

        assert response.status_code == 200
        MockGroqLLM.assert_called_once_with(api_key="test_groq_key", model="llama-3.3-70b-versatile")


def test_whatsapp_webhook_resolves_business_by_phone_number_id():
    """El negocio se resuelve por el phone_number_id del payload de Meta,
    no por un business_id fijo — soporte multi-tenant."""
    import hmac
    import hashlib

    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler, \
         patch("main.BookingRepository") as MockBooking, \
         patch("main.GroqLLM"), \
         patch("main.AgentCore") as MockAgentCore:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_access_token="test_wa_token",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=10,
            fernet_encryption_key=TEST_FERNET_KEY,
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True
        MockBooking.return_value.get_business_by_phone_number_id.return_value = {
            "id": "biz-negocio-2", "name": "Barbería B",
        }
        MockAgentCore.return_value.handle = AsyncMock()

        from main import app
        client = TestClient(app)

        body = (
            b'{"entry": [{"changes": [{"value": {'
            b'"metadata": {"phone_number_id": "phone-negocio-2"},'
            b'"messages": [{"from": "56912345678", "text": {"body": "Hola"}}]'
            b'}}]}]}'
        )
        sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()

        response = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )

        assert response.status_code == 200
        MockBooking.return_value.get_business_by_phone_number_id.assert_called_once_with("phone-negocio-2")
        assert MockAgentCore.call_args.kwargs["business"]["id"] == "biz-negocio-2"


def test_whatsapp_webhook_ignores_message_when_phone_number_id_has_no_business():
    """Si el phone_number_id no está registrado en `businesses`, responde 200
    (para que Meta no reintente) y no procesa el mensaje."""
    import hmac
    import hashlib

    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler, \
         patch("main.BookingRepository") as MockBooking, \
         patch("main.GroqLLM"), \
         patch("main.AgentCore") as MockAgentCore:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_access_token="test_wa_token",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=10,
            fernet_encryption_key=TEST_FERNET_KEY,
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True
        MockBooking.return_value.get_business_by_phone_number_id.return_value = None
        MockAgentCore.return_value.handle = AsyncMock()

        from main import app
        client = TestClient(app)

        body = (
            b'{"entry": [{"changes": [{"value": {'
            b'"metadata": {"phone_number_id": "phone-desconocido"},'
            b'"messages": [{"from": "56912345678", "text": {"body": "Hola"}}]'
            b'}}]}]}'
        )
        sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()

        response = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )

        assert response.status_code == 200
        MockAgentCore.return_value.handle.assert_not_called()


def test_whatsapp_webhook_ignores_duplicate_message_id_on_meta_retry():
    """Meta reintenta el webhook si no respondemos rápido; el mismo
    message_id no debe procesarse dos veces (evita duplicar la cita)."""
    import hmac
    import hashlib

    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler, \
         patch("main.BookingRepository") as MockBooking, \
         patch("main.GroqLLM"), \
         patch("main.AgentCore") as MockAgentCore:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_access_token="test_wa_token",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=1000,
            business_rate_limit_per_minute=1000,
            fernet_encryption_key=TEST_FERNET_KEY,
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True
        MockBooking.return_value.get_business_by_phone_number_id.return_value = {
            "id": "biz-idempotencia", "name": "Barbería",
        }
        MockAgentCore.return_value.handle = AsyncMock()

        from main import app
        client = TestClient(app)

        body = (
            b'{"entry": [{"changes": [{"value": {'
            b'"metadata": {"phone_number_id": "phone-idempotencia"},'
            b'"messages": [{"id": "wamid.mismo-mensaje", "from": "56912345678", "text": {"body": "Hola"}}]'
            b'}}]}]}'
        )
        sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()

        first = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )
        second = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )

        assert first.status_code == 200
        assert second.status_code == 200
        MockAgentCore.return_value.handle.assert_called_once()


def test_whatsapp_webhook_enforces_rate_limit_per_business():
    """Groq free tier es una cuota compartida entre negocios; sin un limite
    por negocio, uno solo con trafico alto agota la cuota de los demas."""
    import hmac
    import hashlib
    from app.security.middleware import RateLimiter

    with patch("main.get_settings") as mock_settings, \
         patch("main._apscheduler") as mock_scheduler, \
         patch("main.BookingRepository") as MockBooking, \
         patch("main.GroqLLM"), \
         patch("main.AgentCore") as MockAgentCore, \
         patch("main.business_rate_limiter", RateLimiter(max_per_minute=2)), \
         patch("app.messaging.whatsapp.httpx.AsyncClient") as MockHttpClient:

        mock_http_client = AsyncMock()
        mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
        mock_http_client.__aexit__ = AsyncMock(return_value=False)
        mock_http_client.post = AsyncMock(return_value=MagicMock(raise_for_status=MagicMock()))
        MockHttpClient.return_value = mock_http_client

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(
            whatsapp_access_token="test_wa_token",
            whatsapp_app_secret="test_app_secret",
            whatsapp_verify_token="test_verify_token",
            rate_limit_per_minute=1000,
            business_rate_limit_per_minute=2,
            fernet_encryption_key=TEST_FERNET_KEY,
            groq_api_key="test_groq_key",
            groq_model="llama-3.3-70b-versatile",
        )
        mock_scheduler.running = True
        MockBooking.return_value.get_business_by_phone_number_id.return_value = {
            "id": "biz-rate-limit-test", "name": "Barbería Ocupada",
        }
        MockAgentCore.return_value.handle = AsyncMock()

        from main import app
        client = TestClient(app)

        def send(user_id: int):
            body = (
                b'{"entry": [{"changes": [{"value": {'
                b'"metadata": {"phone_number_id": "phone-rate-limit-test"},'
                b'"messages": [{"from": "%d", "text": {"body": "Hola"}}]'
                b'}}]}]}' % user_id
            )
            sig = "sha256=" + hmac.new(b"test_app_secret", body, hashlib.sha256).hexdigest()
            return client.post(
                "/webhook/whatsapp",
                content=body,
                headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
            )

        for user_id in range(56900000001, 56900000003):  # 2 usuarios distintos, dentro del límite
            response = send(user_id)
            assert response.status_code == 200

        assert MockAgentCore.return_value.handle.call_count == 2

        # Un tercer usuario del mismo negocio excede el límite de 2/min del negocio
        response = send(56900000003)
        assert response.status_code == 200
        assert MockAgentCore.return_value.handle.call_count == 2  # no se procesó


def test_webhook_rate_limiters_use_the_persistent_store():
    """Los limites por cliente y por negocio cuentan en la base (rate_limits), no
    solo en memoria, para que no se pierdan al reiniciar o escalar."""
    import main
    from app.security.middleware import SupabaseRateStore

    assert isinstance(main.rate_limiter._store, SupabaseRateStore)
    assert isinstance(main.business_rate_limiter._store, SupabaseRateStore)
    assert main.rate_limiter._name != main.business_rate_limiter._name
