import hashlib
from unittest.mock import MagicMock, patch, call
from app.booking import BookingRepository, hash_whatsapp_phone


def test_hash_whatsapp_phone_is_deterministic():
    assert hash_whatsapp_phone("56912345678", business_id="biz-1") == hash_whatsapp_phone("56912345678", business_id="biz-1")


def test_hash_whatsapp_phone_differs_by_business():
    """Mismo numero, dos negocios distintos: los hashes deben ser distintos
    para que no se pueda correlacionar la identidad del cliente entre
    negocios a partir del hash guardado."""
    hash_biz_1 = hash_whatsapp_phone("56912345678", business_id="biz-1")
    hash_biz_2 = hash_whatsapp_phone("56912345678", business_id="biz-2")
    assert hash_biz_1 != hash_biz_2


def test_hash_whatsapp_phone_is_not_plain_sha256():
    plain_sha256 = hashlib.sha256("56912345678".encode()).hexdigest()
    assert hash_whatsapp_phone("56912345678", business_id="biz-1") != plain_sha256


def make_repo(mock_db, mock_settings):
    from tests.conftest import TEST_FERNET_KEY
    mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
    db = MagicMock()
    mock_db.return_value = db
    return BookingRepository(), db


class TestGetBusinessByPhoneNumberId:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_returns_business_matching_phone_number_id(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        business = {"id": "biz-1", "name": "Barbería A", "whatsapp_phone_number_id": "phone-111"}
        db.table.return_value.select.return_value.eq.return_value.execute.return_value = MagicMock(data=[business])

        result = repo.get_business_by_phone_number_id("phone-111")

        assert result == business
        db.table.return_value.select.return_value.eq.assert_called_with("whatsapp_phone_number_id", "phone-111")

    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_returns_none_when_no_business_matches(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.select.return_value.eq.return_value.execute.return_value = MagicMock(data=[])

        result = repo.get_business_by_phone_number_id("phone-desconocido")

        assert result is None

    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_isolates_two_businesses_with_different_phone_number_ids(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        business_b = {"id": "biz-2", "name": "Barbería B", "whatsapp_phone_number_id": "phone-222"}
        db.table.return_value.select.return_value.eq.return_value.execute.return_value = MagicMock(data=[business_b])

        result = repo.get_business_by_phone_number_id("phone-222")

        assert result["id"] == "biz-2"
        assert result["id"] != "biz-1"


class TestGetOrCreateClient:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_returns_existing_client_by_phone_hash(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        existing = {"id": "client-1", "full_name": "María"}
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[existing])

        result = repo.get_or_create_client("biz-1", whatsapp_phone="56912345678", display_name="María")

        assert result == existing
        db.table.return_value.insert.assert_not_called()

    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_creates_new_client_with_hash_and_encrypted_phone(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[])
        created = {"id": "client-new", "full_name": "Cliente WhatsApp"}
        db.table.return_value.insert.return_value.execute.return_value = MagicMock(data=[created])

        result = repo.get_or_create_client("biz-1", whatsapp_phone="56912345678")

        assert result == created
        insert_call = db.table.return_value.insert.call_args[0][0]
        assert insert_call["business_id"] == "biz-1"
        assert insert_call["whatsapp_phone_hash"] == hash_whatsapp_phone("56912345678", business_id="biz-1")
        assert insert_call["phone_encrypted"] != "56912345678"  # está cifrado, no en texto plano
        assert insert_call["full_name"] == "Cliente WhatsApp"


class TestPersistIdentity:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_never_touches_whatsapp_phone_hash(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        repo.persist_identity("client-1", name="Juan Pérez", phone_encrypted="otra_cosa_cifrada")

        update_call = db.table.return_value.update.call_args[0][0]
        assert "whatsapp_phone_hash" not in update_call
        assert update_call["name"] if "name" in update_call else update_call.get("full_name") == "Juan Pérez"


class TestCreateAppointment:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_inserts_confirmed_appointment(self, mock_db, mock_settings):
        from datetime import datetime, timezone
        repo, db = make_repo(mock_db, mock_settings)
        created = {"id": "appt-1", "status": "confirmed"}
        db.table.return_value.insert.return_value.execute.return_value = MagicMock(data=[created])

        result = repo.create_appointment(
            business_id="biz-1",
            staff_id="staff-1",
            client_id="client-1",
            service_name="corte clásico",
            price=8000,
            starts_at=datetime(2026, 8, 1, 15, 0, tzinfo=timezone.utc),
            duration_minutes=45,
        )

        assert result == created
        insert_call = db.table.return_value.insert.call_args[0][0]
        assert insert_call["status"] == "confirmed"
        assert insert_call["business_id"] == "biz-1"
        assert insert_call["staff_id"] == "staff-1"
        assert insert_call["duration_minutes"] == 45


class TestCreateEscalationNotification:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_inserts_notification_with_escalation_type(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        repo.create_escalation_notification("biz-1", "El cliente solicitó hablar con una persona")

        insert_call = db.table.return_value.insert.call_args[0][0]
        assert insert_call["type"] == "escalation"
        assert insert_call["business_id"] == "biz-1"


class TestCancelAppointment:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_updates_status_to_cancelled(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        repo.cancel_appointment("appt-1")

        db.table.assert_any_call("appointments")
        update_call = db.table.return_value.update.call_args[0][0]
        assert update_call == {"status": "cancelled"}
        db.table.return_value.update.return_value.eq.assert_called_with("id", "appt-1")


class TestCancelPendingReminders:
    @patch("app.booking.get_settings")
    @patch("app.booking.get_db_client")
    def test_deletes_only_unsent_reminders_for_appointment(self, mock_db, mock_settings):
        repo, db = make_repo(mock_db, mock_settings)
        db.table.return_value.delete.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        repo.cancel_pending_reminders("appt-1")

        db.table.assert_any_call("reminders")
        eq_calls = db.table.return_value.delete.return_value.eq.call_args_list
        assert eq_calls[0] == call("appointment_id", "appt-1")
        second_eq = db.table.return_value.delete.return_value.eq.return_value.eq
        second_eq.assert_called_with("sent", False)
