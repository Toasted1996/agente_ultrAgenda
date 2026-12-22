import hmac
import hashlib
from cryptography.fernet import Fernet
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class FernetCipher:
    def __init__(self, key: str):
        self._fernet = Fernet(key.encode() if isinstance(key, str) else key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: Optional[str]) -> Optional[str]:
        if ciphertext is None:
            return None
        return self._fernet.decrypt(ciphertext.encode()).decode()


class WebhookValidator:
    def __init__(self, secret_token: str):
        # Telegram envía el secret_token tal cual en el header
        # X-Telegram-Bot-Api-Secret-Token (no es un HMAC del body)
        self._secret_token = secret_token

    def is_valid(self, body: bytes, signature: str) -> bool:
        return hmac.compare_digest(self._secret_token, signature)


class WhatsAppWebhookValidator:
    def __init__(self, app_secret: str):
        # Meta firma cada webhook con HMAC-SHA256 del body usando el App
        # Secret, en el header X-Hub-Signature-256 con formato "sha256=<hex>"
        self._app_secret = app_secret

    def is_valid(self, body: bytes, signature_header: str) -> bool:
        if not signature_header.startswith("sha256="):
            return False
        received_hash = signature_header[len("sha256="):]
        expected_hash = hmac.new(self._app_secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_hash, received_hash)


class IdempotencyGuard:
    """Evita reprocesar el mismo mensaje si Meta reintenta el webhook (no
    responder rápido, timeout, etc.) — sin esto, un reintento podría
    duplicar una cita o un recordatorio."""

    def __init__(self, ttl_hours: int = 24):
        self._ttl = timedelta(hours=ttl_hours)
        self._seen: dict[str, datetime] = {}

    def already_processed(self, message_id: str) -> bool:
        now = datetime.now(timezone.utc)
        self._seen = {k: v for k, v in self._seen.items() if now - v < self._ttl}
        if message_id in self._seen:
            return True
        self._seen[message_id] = now
        return False


class SupabaseRateStore:
    """Conteo de mensajes en la tabla rate_limits (funcion rate_limit_hit): vive
    en la base, asi que no se pierde al reiniciar ni depende de la instancia."""

    def __init__(self, db_provider):
        self._db_provider = db_provider

    def hit(self, bucket: str, max_hits: int) -> bool:
        result = self._db_provider().rpc("rate_limit_hit", {"p_bucket": bucket, "p_max": max_hits}).execute()
        return bool(result.data)


class RateLimiter:
    """Limite de mensajes por minuto. Con `store` el conteo es compartido y
    persistente; sin `store`, o si la base falla, se cuenta en memoria para que
    el limite nunca desaparezca del todo."""

    def __init__(self, max_per_minute: int, name: str = "", store=None):
        self._max = max_per_minute
        self._name = name
        self._store = store
        self._counts: dict[str, list[datetime]] = defaultdict(list)

    def allow(self, user_id: str) -> bool:
        if self._store is not None:
            # El telefono no se guarda en claro: el cubo lleva solo un hash.
            digest = hashlib.sha256(str(user_id).encode()).hexdigest()[:32]
            try:
                return self._store.hit(f"{self._name}:{digest}", self._max)
            except Exception as e:
                logger.warning(f"Rate limit en base no disponible, uso memoria: {e}")
        return self._allow_in_memory(user_id)

    def _allow_in_memory(self, user_id: str) -> bool:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=1)
        self._counts[user_id] = [t for t in self._counts[user_id] if t > cutoff]
        if len(self._counts[user_id]) >= self._max:
            return False
        self._counts[user_id].append(now)
        return True
