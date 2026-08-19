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
