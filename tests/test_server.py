import pytest
from unittest.mock import patch, MagicMock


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

    with patch("main.get_db_client"):
        response = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
        )
    assert response.status_code == 200
