from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    telegram_bot_token: str = ""
    telegram_secret_token: str = ""
    whatsapp_business_id: str
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_app_secret: str
    whatsapp_verify_token: str
    whatsapp_escalation_template_name: str = "escalation_agent"
    whatsapp_escalation_template_lang: str = "es"
    supabase_url: str
    supabase_key: str
    fernet_encryption_key: str
    phone_hash_key: str
    ngrok_auth_token: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    rate_limit_per_minute: int = 10
    business_rate_limit_per_minute: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
