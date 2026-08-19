from config.settings import Settings


def test_settings_loads_from_env():
    s = Settings()
    assert s.supabase_url == "https://test.supabase.co"
    assert s.ollama_model == "llama3.2"
    assert s.rate_limit_per_minute == 10


def test_settings_defaults():
    s = Settings()
    assert s.ollama_base_url == "http://localhost:11434"
    assert s.ngrok_auth_token == ""
    assert s.telegram_bot_token == ""
    assert s.telegram_secret_token == ""


def test_settings_has_whatsapp_config():
    s = Settings()
    assert s.whatsapp_business_id == "test-business-uuid"
    assert s.whatsapp_access_token == "test_wa_token"
    assert s.whatsapp_phone_number_id == "test_phone_number_id"
    assert s.whatsapp_app_secret == "test_app_secret"
    assert s.whatsapp_verify_token == "test_verify_token"


def test_settings_has_escalation_template_defaults():
    s = Settings()
    assert s.whatsapp_escalation_template_name == "escalation_agent"
    assert s.whatsapp_escalation_template_lang == "es"


def test_settings_has_groq_config():
    s = Settings()
    assert s.groq_api_key == "test_groq_key"
    assert s.groq_model == "llama-3.3-70b-versatile"


def test_settings_has_business_rate_limit_default():
    s = Settings()
    assert s.business_rate_limit_per_minute == 20
