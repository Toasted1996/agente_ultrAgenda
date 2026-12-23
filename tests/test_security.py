import hmac
import hashlib
import pytest
from app.security.middleware import FernetCipher, WebhookValidator, RateLimiter


class TestFernetCipher:
    def test_encrypt_decrypt_roundtrip(self):
        from tests.conftest import TEST_FERNET_KEY
        cipher = FernetCipher(key=TEST_FERNET_KEY)
        original = "12.345.678-9"
        encrypted = cipher.encrypt(original)
        assert encrypted != original
        assert cipher.decrypt(encrypted) == original

    def test_encrypt_returns_string(self):
        from tests.conftest import TEST_FERNET_KEY
        cipher = FernetCipher(key=TEST_FERNET_KEY)
        result = cipher.encrypt("test@email.com")
        assert isinstance(result, str)

    def test_decrypt_none_returns_none(self):
        from tests.conftest import TEST_FERNET_KEY
        cipher = FernetCipher(key=TEST_FERNET_KEY)
        assert cipher.decrypt(None) is None


class TestWebhookValidator:
    def test_valid_signature_passes(self):
        # Telegram envía el secret_token tal cual en el header
        # X-Telegram-Bot-Api-Secret-Token (no es un HMAC del body)
        secret = "my_secret_token"
        body = b'{"message": "test"}'
        validator = WebhookValidator(secret_token=secret)
        assert validator.is_valid(body, secret) is True

    def test_invalid_signature_fails(self):
        validator = WebhookValidator(secret_token="real_secret")
        assert validator.is_valid(b"body", "firma_falsa") is False


class TestRateLimiter:
    def test_allows_requests_under_limit(self):
        limiter = RateLimiter(max_per_minute=5)
        for _ in range(5):
            assert limiter.allow("user_123") is True

    def test_blocks_requests_over_limit(self):
        limiter = RateLimiter(max_per_minute=2)
        limiter.allow("user_456")
        limiter.allow("user_456")
        assert limiter.allow("user_456") is False

    def test_different_users_have_independent_limits(self):
        limiter = RateLimiter(max_per_minute=1)
        limiter.allow("user_A")
        assert limiter.allow("user_B") is True


class TestIdempotencyGuard:
    def test_first_time_message_id_is_not_a_duplicate(self):
        from app.security.middleware import IdempotencyGuard
        guard = IdempotencyGuard()
        assert guard.already_processed("wamid.abc123") is False

    def test_same_message_id_twice_is_a_duplicate(self):
        from app.security.middleware import IdempotencyGuard
        guard = IdempotencyGuard()
        guard.already_processed("wamid.abc123")
        assert guard.already_processed("wamid.abc123") is True

    def test_different_message_ids_are_independent(self):
        from app.security.middleware import IdempotencyGuard
        guard = IdempotencyGuard()
        guard.already_processed("wamid.abc123")
        assert guard.already_processed("wamid.xyz789") is False


class TestWhatsAppWebhookValidator:
    def test_valid_signature_passes(self):
        import hmac
        import hashlib
        from app.security.middleware import WhatsAppWebhookValidator

        secret = "my_app_secret"
        body = b'{"entry": []}'
        expected_sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

        validator = WhatsAppWebhookValidator(app_secret=secret)
        assert validator.is_valid(body, expected_sig) is True

    def test_invalid_signature_fails(self):
        from app.security.middleware import WhatsAppWebhookValidator

        validator = WhatsAppWebhookValidator(app_secret="real_secret")
        assert validator.is_valid(b'{"entry": []}', "sha256=firma_falsa") is False

    def test_tampered_body_fails(self):
        import hmac
        import hashlib
        from app.security.middleware import WhatsAppWebhookValidator

        secret = "my_app_secret"
        original_body = b'{"entry": []}'
        sig_for_original = "sha256=" + hmac.new(secret.encode(), original_body, hashlib.sha256).hexdigest()

        validator = WhatsAppWebhookValidator(app_secret=secret)
        tampered_body = b'{"entry": [1]}'
        assert validator.is_valid(tampered_body, sig_for_original) is False

    def test_missing_sha256_prefix_fails(self):
        from app.security.middleware import WhatsAppWebhookValidator

        validator = WhatsAppWebhookValidator(app_secret="secret")
        assert validator.is_valid(b"body", "no_tiene_prefijo") is False


class FakeRateStore:
    """Doble de la tabla rate_limits: un solo conteo compartido, como la base."""

    def __init__(self):
        self.hits: dict[str, int] = {}
        self.buckets_seen: list[str] = []

    def hit(self, bucket: str, max_hits: int) -> bool:
        self.buckets_seen.append(bucket)
        self.hits[bucket] = self.hits.get(bucket, 0) + 1
        return self.hits[bucket] <= max_hits


class TestPersistentRateLimiter:
    def test_limit_comes_from_the_shared_store(self):
        store = FakeRateStore()
        limiter = RateLimiter(max_per_minute=2, name="user", store=store)
        assert [limiter.allow("56911112222") for _ in range(3)] == [True, True, False]

    def test_count_survives_a_restart_or_another_instance(self):
        """Un limitador nuevo (proceso reiniciado u otra instancia) sigue con el
        mismo conteo porque vive en la base, no en su memoria."""
        store = FakeRateStore()
        RateLimiter(max_per_minute=2, name="user", store=store).allow("56911112222")
        RateLimiter(max_per_minute=2, name="user", store=store).allow("56911112222")

        after_restart = RateLimiter(max_per_minute=2, name="user", store=store)
        assert after_restart.allow("56911112222") is False

    def test_each_limiter_name_counts_separately(self):
        store = FakeRateStore()
        per_user = RateLimiter(max_per_minute=1, name="user", store=store)
        per_business = RateLimiter(max_per_minute=1, name="business", store=store)
        assert per_user.allow("x") is True
        assert per_business.allow("x") is True

    def test_phone_number_is_never_written_to_the_store_in_plain_text(self):
        store = FakeRateStore()
        RateLimiter(max_per_minute=5, name="user", store=store).allow("56911112222")
        assert store.buckets_seen
        assert all("56911112222" not in bucket for bucket in store.buckets_seen)

    def test_falls_back_to_memory_limit_when_the_store_fails(self):
        """Si la base no responde, el limite no desaparece: se sigue aplicando en memoria."""
        class BrokenStore:
            def hit(self, bucket, max_hits):
                raise ConnectionError("supabase caido")

        limiter = RateLimiter(max_per_minute=2, name="user", store=BrokenStore())
        assert [limiter.allow("u") for _ in range(3)] == [True, True, False]


class TestSupabaseRateStore:
    def test_calls_the_rate_limit_hit_function_and_returns_its_answer(self):
        from unittest.mock import MagicMock
        from app.security.middleware import SupabaseRateStore

        db = MagicMock()
        db.rpc.return_value.execute.return_value = MagicMock(data=False)
        store = SupabaseRateStore(lambda: db)

        assert store.hit("user:abc", 10) is False
        db.rpc.assert_called_once_with("rate_limit_hit", {"p_bucket": "user:abc", "p_max": 10})
