from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from unittest.mock import MagicMock
from app.calendar.availability import find_available_slots_supabase

BUSINESS_HOURS = {0: (time(9, 0), time(19, 0))}  # lunes 09:00-19:00
TZ = ZoneInfo("America/Santiago")


def aware(y, m, d, hh, mm=0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=TZ)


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
            requested_date=requested_date, duration_minutes=45, tz=TZ,
            requested_time=time(10, 0),
        )
        assert len(result) == 1
        assert result[0] == aware(2026, 8, 3, 10)

    def test_requested_slot_occupied_returns_alternatives(self):
        # Supabase devuelve timestamptz con offset: 13:00Z == 09:00 en Santiago
        db = make_db_with_appointments([
            {"starts_at": "2026-08-03T14:00:00+00:00", "duration_minutes": 45},
        ])
        requested_date = date(2026, 8, 3)
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=requested_date, duration_minutes=45, tz=TZ,
            requested_time=time(10, 0),
        )
        assert aware(2026, 8, 3, 10) not in result
        assert len(result) > 0

    def test_no_hours_for_requested_day_looks_ahead_to_next_available_day(self):
        db = make_db_with_appointments([])
        requested_date = date(2026, 8, 2)  # domingo, no está en BUSINESS_HOURS (solo lunes=0)
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=requested_date, duration_minutes=45, tz=TZ,
        )
        # No hay horario el domingo, pero sí el lunes siguiente (2026-08-03) -> debe sugerir esos slots
        assert len(result) > 0
        assert all(slot.date() == date(2026, 8, 3) for slot in result)

    def test_overlapping_appointment_blocks_slot(self):
        # cita 09:30-10:15 hora local (13:30Z) debe bloquear el slot pedido de 10:00
        db = make_db_with_appointments([
            {"starts_at": "2026-08-03T13:30:00+00:00", "duration_minutes": 45},
        ])
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=date(2026, 8, 3), duration_minutes=45, tz=TZ,
            requested_time=time(10, 0),
        )
        assert aware(2026, 8, 3, 10) not in result

    def test_all_returned_slots_are_timezone_aware(self):
        db = make_db_with_appointments([
            {"starts_at": "2026-08-03T13:00:00+00:00", "duration_minutes": 60},
        ])
        result = find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=date(2026, 8, 3), duration_minutes=45, tz=TZ,
        )
        assert result
        assert all(slot.tzinfo is not None for slot in result)

    def test_day_window_query_uses_offset_aware_bounds(self):
        db = make_db_with_appointments([])
        find_available_slots_supabase(
            db, BUSINESS_HOURS, staff_id="staff-1",
            requested_date=date(2026, 8, 3), duration_minutes=45, tz=TZ,
            requested_time=time(10, 0),
        )
        gte = db.table.return_value.select.return_value.eq.return_value.neq.return_value.gte
        lte = gte.return_value.lte
        start_arg = gte.call_args[0][1]
        end_arg = lte.call_args[0][1]
        # Debe llevar offset explícito (no un literal naive interpretado en UTC)
        assert datetime.fromisoformat(start_arg).utcoffset() is not None
        assert datetime.fromisoformat(end_arg).utcoffset() is not None
        assert datetime.fromisoformat(start_arg).hour == 0
