import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch, call
from cryptography.fernet import Fernet


class TestReminderScheduler:
    def _make_scheduler(self, mock_db, access_token="test_wa_token", cipher=None):
        from app.notifications.scheduler import ReminderScheduler
        from app.security.middleware import FernetCipher
        cipher = cipher or FernetCipher(key=Fernet.generate_key().decode())
        scheduler = ReminderScheduler(db=mock_db, cipher=cipher, whatsapp_access_token=access_token)
        return scheduler, cipher

    def test_schedule_creates_two_reminders(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler, _ = self._make_scheduler(mock_db)
        cita = datetime(2026, 6, 20, 15, 0, tzinfo=timezone.utc)

        scheduler.schedule(
            business_id="biz-123",
            appointment_id="appt-456",
            client_id="client-789",
            datetime_start=cita,
            business_name="Barbería Demo",
            service="Corte clásico",
            entity_name=None,
        )

        assert mock_db.table.return_value.insert.call_count == 2

    def test_schedule_24h_reminder_is_before_appointment(self):
        mock_db = MagicMock()
        inserted_rows = []
        mock_db.table.return_value.insert.side_effect = lambda row: inserted_rows.append(row) or MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler, _ = self._make_scheduler(mock_db)
        cita = datetime(2026, 6, 20, 15, 0, tzinfo=timezone.utc)

        scheduler.schedule(
            business_id="biz-123",
            appointment_id="appt-456",
            client_id="client-789",
            datetime_start=cita,
            business_name="Barbería Demo",
            service="Corte clásico",
            entity_name=None,
        )

        calls_args = [c.args[0] for c in mock_db.table.return_value.insert.call_args_list]
        send_at_values = [row["send_at"] for row in calls_args]

        expected_24h = (cita - timedelta(hours=24)).isoformat()
        expected_2h = (cita - timedelta(hours=2)).isoformat()

        assert expected_24h in send_at_values
        assert expected_2h in send_at_values

    def test_schedule_reminders_have_sent_false(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler, _ = self._make_scheduler(mock_db)
        cita = datetime(2026, 6, 20, 15, 0, tzinfo=timezone.utc)

        scheduler.schedule(
            business_id="biz", appointment_id="appt", client_id="client",
            datetime_start=cita, business_name="Shop", service="Corte", entity_name=None,
        )

        calls_args = [c.args[0] for c in mock_db.table.return_value.insert.call_args_list]
        for row in calls_args:
            assert row["sent"] is False

    def test_schedule_inserts_business_id_not_tenant_id(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler, _ = self._make_scheduler(mock_db)
        cita = datetime(2026, 6, 20, 15, 0, tzinfo=timezone.utc)

        scheduler.schedule(
            business_id="biz-uuid-123", appointment_id="appt", client_id="client",
            datetime_start=cita, business_name="Shop", service="Corte",
        )

        calls_args = [c.args[0] for c in mock_db.table.return_value.insert.call_args_list]
        for row in calls_args:
            assert row["business_id"] == "biz-uuid-123"
            assert "tenant_id" not in row
            assert "client_telegram_id" not in row

    def test_reminder_message_contains_business_name(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler, _ = self._make_scheduler(mock_db)
        cita = datetime(2026, 6, 20, 15, 0, tzinfo=timezone.utc)

        scheduler.schedule(
            business_id="biz", appointment_id="appt", client_id="client",
            datetime_start=cita, business_name="Barbería Feliz",
            service="Corte", entity_name="Juan",
        )

        calls_args = [c.args[0] for c in mock_db.table.return_value.insert.call_args_list]
        for row in calls_args:
            assert "Barbería Feliz" in row["message_template"]
            assert "Juan" in row["message_template"]


def _router(tables: dict):
    """db.table(name) devuelve un MagicMock distinto por nombre de tabla,
    para poder encadenar .select().eq().execute() de forma independiente
    por tabla (reminders, appointments, clients, businesses)."""
    def table(name):
        return tables[name]
    router = MagicMock(side_effect=table)
    return router


class TestReminderSchedulerTick:
    def _make_scheduler(self, mock_db, access_token="test_wa_token", cipher=None):
        from app.notifications.scheduler import ReminderScheduler
        from app.security.middleware import FernetCipher
        cipher = cipher or FernetCipher(key=Fernet.generate_key().decode())
        scheduler = ReminderScheduler(db=mock_db, cipher=cipher, whatsapp_access_token=access_token)
        return scheduler, cipher

    def _setup_pending_reminder(self, tables, cipher, phone="56911112222"):
        tables["reminders"].select.return_value.eq.return_value.lte.return_value.execute.return_value = MagicMock(
            data=[{
                "id": "rem-1",
                "business_id": "biz-1",
                "appointment_id": "appt-1",
                "message_template": "Recordatorio de cita",
                "sent": False,
            }]
        )
        tables["appointments"].select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"id": "appt-1", "client_id": "client-1", "business_id": "biz-1", "status": "confirmed"}]
        )
        tables["clients"].select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"id": "client-1", "phone_encrypted": cipher.encrypt(phone)}]
        )
        tables["businesses"].select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"id": "biz-1", "whatsapp_phone_number_id": "phone-negocio-1"}]
        )

    @pytest.mark.asyncio
    async def test_tick_resends_whatsapp_to_client_via_business_phone_number(self):
        tables = {name: MagicMock() for name in ("reminders", "appointments", "clients", "businesses")}
        mock_db = MagicMock()
        mock_db.table = _router(tables)

        scheduler, cipher = self._make_scheduler(mock_db, access_token="tok-abc")
        self._setup_pending_reminder(tables, cipher, phone="56911112222")

        with patch("app.notifications.scheduler.WhatsAppMessenger") as MockMessenger:
            mock_messenger = AsyncMock()
            MockMessenger.return_value = mock_messenger

            await scheduler.tick()

            MockMessenger.assert_called_once_with(access_token="tok-abc", phone_number_id="phone-negocio-1")
            mock_messenger.send_message.assert_called_once_with(56911112222, "Recordatorio de cita")

    @pytest.mark.asyncio
    async def test_tick_marks_reminder_as_sent_after_sending(self):
        tables = {name: MagicMock() for name in ("reminders", "appointments", "clients", "businesses")}
        mock_db = MagicMock()
        mock_db.table = _router(tables)

        scheduler, cipher = self._make_scheduler(mock_db)
        self._setup_pending_reminder(tables, cipher)

        with patch("app.notifications.scheduler.WhatsAppMessenger") as MockMessenger:
            MockMessenger.return_value = AsyncMock()

            await scheduler.tick()

            tables["reminders"].update.assert_called_once_with({"sent": True})
            tables["reminders"].update.return_value.eq.assert_called_once_with("id", "rem-1")

    @pytest.mark.asyncio
    async def test_tick_does_nothing_when_no_pending_reminders(self):
        tables = {name: MagicMock() for name in ("reminders", "appointments", "clients", "businesses")}
        mock_db = MagicMock()
        mock_db.table = _router(tables)
        tables["reminders"].select.return_value.eq.return_value.lte.return_value.execute.return_value = MagicMock(data=[])

        scheduler, _ = self._make_scheduler(mock_db)

        with patch("app.notifications.scheduler.WhatsAppMessenger") as MockMessenger:
            await scheduler.tick()
            MockMessenger.assert_not_called()
        tables["reminders"].update.assert_not_called()

    @pytest.mark.asyncio
    async def test_tick_continues_batch_when_one_reminder_fails_to_decrypt(self):
        """Un fallo al descifrar el telefono de un cliente (dato corrupto,
        key rotada) no debe bloquear el resto del batch de recordatorios."""
        tables = {name: MagicMock() for name in ("reminders", "appointments", "clients", "businesses")}
        mock_db = MagicMock()
        mock_db.table = _router(tables)

        scheduler, cipher = self._make_scheduler(mock_db)

        tables["reminders"].select.return_value.eq.return_value.lte.return_value.execute.return_value = MagicMock(
            data=[
                {"id": "rem-broken", "business_id": "biz-1", "appointment_id": "appt-broken", "message_template": "R1", "sent": False},
                {"id": "rem-ok", "business_id": "biz-1", "appointment_id": "appt-1", "message_template": "R2", "sent": False},
            ]
        )

        def appointments_lookup(field, appointment_id):
            data = {"appt-broken": {"id": "appt-broken", "client_id": "client-broken", "business_id": "biz-1", "status": "confirmed"},
                    "appt-1": {"id": "appt-1", "client_id": "client-1", "business_id": "biz-1", "status": "confirmed"}}[appointment_id]
            return MagicMock(execute=MagicMock(return_value=MagicMock(data=[data])))
        tables["appointments"].select.return_value.eq.side_effect = appointments_lookup

        def clients_lookup(field, client_id):
            data = {"client-broken": {"id": "client-broken", "phone_encrypted": "dato-corrupto-no-descifrable"},
                    "client-1": {"id": "client-1", "phone_encrypted": cipher.encrypt("56911112222")}}[client_id]
            return MagicMock(execute=MagicMock(return_value=MagicMock(data=[data])))
        tables["clients"].select.return_value.eq.side_effect = clients_lookup

        tables["businesses"].select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"id": "biz-1", "whatsapp_phone_number_id": "phone-negocio-1"}]
        )

        with patch("app.notifications.scheduler.WhatsAppMessenger") as MockMessenger:
            mock_messenger = AsyncMock()
            MockMessenger.return_value = mock_messenger

            await scheduler.tick()

            # El recordatorio válido se envía igual, pese al fallo del otro
            mock_messenger.send_message.assert_called_once_with(56911112222, "R2")
            tables["reminders"].update.return_value.eq.assert_called_once_with("id", "rem-ok")


    @pytest.mark.asyncio
    async def test_tick_does_not_remind_an_appointment_that_is_no_longer_confirmed(self):
        """La cita se cancelo (desde la app, el panel o el agente) despues de
        programar el recordatorio: no se le escribe al cliente y el
        recordatorio se borra para que no se reintente."""
        tables = {name: MagicMock() for name in ("reminders", "appointments", "clients", "businesses")}
        mock_db = MagicMock()
        mock_db.table = _router(tables)

        scheduler, cipher = self._make_scheduler(mock_db)
        self._setup_pending_reminder(tables, cipher)
        tables["appointments"].select.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[{"id": "appt-1", "client_id": "client-1", "business_id": "biz-1", "status": "cancelled"}]
        )

        with patch("app.notifications.scheduler.WhatsAppMessenger") as MockMessenger:
            MockMessenger.return_value = AsyncMock()

            await scheduler.tick()

            MockMessenger.return_value.send_message.assert_not_called()
        tables["reminders"].delete.return_value.eq.assert_called_once_with("id", "rem-1")
        tables["reminders"].update.assert_not_called()
