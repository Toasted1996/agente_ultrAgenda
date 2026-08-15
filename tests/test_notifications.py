import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch, call


class TestReminderScheduler:
    def _make_scheduler(self, mock_db):
        from app.notifications.scheduler import ReminderScheduler
        return ReminderScheduler(db=mock_db)

    def test_schedule_creates_two_reminders(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler = self._make_scheduler(mock_db)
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

        scheduler = self._make_scheduler(mock_db)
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

        scheduler = self._make_scheduler(mock_db)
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

        scheduler = self._make_scheduler(mock_db)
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

    @pytest.mark.asyncio
    async def test_tick_marks_pending_reminders_as_sent(self):
        mock_db = MagicMock()

        pending = [
            {
                "id": "rem-1",
                "business_id": "biz-1",
                "message_template": "Recordatorio de cita",
                "sent": False,
            },
            {
                "id": "rem-2",
                "business_id": "biz-1",
                "message_template": "Recordatorio 2h",
                "sent": False,
            }
        ]
        mock_db.table.return_value.select.return_value.eq.return_value.lte.return_value.execute.return_value = MagicMock(data=pending)
        update_chain = MagicMock()
        mock_db.table.return_value.update.return_value.eq.return_value.execute.return_value = update_chain

        scheduler = self._make_scheduler(mock_db)
        await scheduler.tick()

        # Debe marcar ambos recordatorios como enviados
        assert mock_db.table.return_value.update.call_count == 2

    @pytest.mark.asyncio
    async def test_tick_does_nothing_when_no_pending_reminders(self):
        mock_db = MagicMock()

        mock_db.table.return_value.select.return_value.eq.return_value.lte.return_value.execute.return_value = MagicMock(data=[])

        scheduler = self._make_scheduler(mock_db)
        await scheduler.tick()

        mock_db.table.return_value.update.assert_not_called()

    def test_reminder_message_contains_business_name(self):
        mock_db = MagicMock()
        mock_db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        scheduler = self._make_scheduler(mock_db)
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
