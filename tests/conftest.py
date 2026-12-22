import pytest
from cryptography.fernet import Fernet

TEST_FERNET_KEY = Fernet.generate_key().decode()

TEST_ENV = {
    "WHATSAPP_BUSINESS_ID": "test-business-uuid",
    "WHATSAPP_ACCESS_TOKEN": "test_wa_token",
    "WHATSAPP_PHONE_NUMBER_ID": "test_phone_number_id",
    "WHATSAPP_APP_SECRET": "test_app_secret",
    "WHATSAPP_VERIFY_TOKEN": "test_verify_token",
    "SUPABASE_URL": "https://test.supabase.co",
    "SUPABASE_KEY": "test_service_role_key",
    "FERNET_ENCRYPTION_KEY": TEST_FERNET_KEY,
    "PHONE_HASH_KEY": "clave-de-prueba-no-real",
    "NGROK_AUTH_TOKEN": "",
    "TELEGRAM_BOT_TOKEN": "",
    "TELEGRAM_SECRET_TOKEN": "",
    "OLLAMA_BASE_URL": "http://localhost:11434",
    "OLLAMA_MODEL": "llama3.2",
    "GROQ_API_KEY": "test_groq_key",
    "GROQ_MODEL": "llama-3.3-70b-versatile",
    "RATE_LIMIT_PER_MINUTE": "10",
    "BUSINESS_RATE_LIMIT_PER_MINUTE": "20",
}


@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    for key, value in TEST_ENV.items():
        monkeypatch.setenv(key, value)
