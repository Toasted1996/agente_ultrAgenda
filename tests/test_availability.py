from datetime import date, datetime, time
from unittest.mock import MagicMock
from app.calendar.availability import find_available_slots_supabase

BUSINESS_HOURS = {0: (time(9, 0), time(19, 0))}  # lunes 09:00-19:00


def make_db_with_appointments(appointments: list[dict]) -> MagicMock:
    db = MagicMock()
    db.table.return_value.select.return_value.eq.return_value.neq.return_value.gte.return_value.lte.return_value.execute.return_value = MagicMock(data=appointments)
    return db


class TestFindAvailableSlotsSupabase:
    def test_requested_slot_free_returns_that_slot(self):
        db = make_db_with_appointments([])
        requested_date = date(2026, 8, 3)  # un lunes
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=requested_date, duration_minutes=45,
            requested_time=time(10, 0),
        )
        assert len(result) == 1
        assert result[0] == datetime(2026, 8, 3, 10, 0)

    def test_requested_slot_occupied_returns_alternatives(self):
        db = make_db_with_appointments([
            {"starts_at": "2026-08-03T10:00:00", "duration_minutes": 45},
        ])
        requested_date = date(2026, 8, 3)
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=requested_date, duration_minutes=45,
            requested_time=time(10, 0),
        )
        assert datetime(2026, 8, 3, 10, 0) not in result
        assert len(result) > 0

    def test_no_hours_for_requested_day_looks_ahead_to_next_available_day(self):
        db = make_db_with_appointments([])
        requested_date = date(2026, 8, 2)  # domingo, no está en BUSINESS_HOURS (solo lunes=0)
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=requested_date, duration_minutes=45,
        )
        # No hay horario el domingo, pero sí el lunes siguiente (2026-08-03) -> debe sugerir esos slots
        assert len(result) > 0
        assert all(slot.date() == date(2026, 8, 3) for slot in result)

    def test_overlapping_appointment_blocks_slot(self):
        # cita 09:30-10:15 debe bloquear el slot pedido de 10:00
        db = make_db_with_appointments([
            {"starts_at": "2026-08-03T09:30:00", "duration_minutes": 45},
        ])
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=date(2026, 8, 3), duration_minutes=45,
            requested_time=time(10, 0),
        )
        assert datetime(2026, 8, 3, 10, 0) not in result
