from datetime import date, datetime, time, timedelta, tzinfo

SLOT_GRANULARITY_MINUTES = 30


def _aware(dt: datetime, tz: tzinfo) -> datetime:
    """Normaliza un datetime a la zona horaria del negocio.

    Si viene naive se asume que ya está en la hora local del negocio; si viene
    aware (lo normal desde Supabase, que devuelve `timestamptz` con offset) se
    convierte a esa zona. Así nunca se comparan naive contra aware."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def _combine(day: date, t: time, tz: tzinfo) -> datetime:
    return datetime.combine(day, t).replace(tzinfo=tz)


def _day_appointments(db, staff_id: str, day: date, tz: tzinfo) -> list[dict]:
    # Los límites del día se construyen con offset explícito: `starts_at` es
    # timestamptz y un literal naive sería interpretado en UTC, corriendo la
    # ventana varias horas respecto al día local del negocio.
    start = _combine(day, time.min, tz).isoformat()
    end = _combine(day, time.max, tz).isoformat()
    result = (
        db.table("appointments").select("starts_at,duration_minutes")
        .eq("staff_id", staff_id)
        .neq("status", "cancelled")
        .gte("starts_at", start)
        .lte("starts_at", end)
        .execute()
    )
    return result.data


def _is_slot_free(existing: list[dict], start: datetime, end: datetime, tz: tzinfo) -> bool:
    for appt in existing:
        appt_start = _aware(datetime.fromisoformat(appt["starts_at"]), tz)
        appt_end = appt_start + timedelta(minutes=appt["duration_minutes"])
        if start < appt_end and appt_start < end:
            return False
    return True


def _slots_for_day(
    db, staff_id: str, day: date, day_hours: tuple[time, time],
    duration: timedelta, max_suggestions: int, tz: tzinfo,
) -> list[datetime]:
    open_time, close_time = day_hours
    candidate = _combine(day, open_time, tz)
    day_close = _combine(day, close_time, tz)
    existing = _day_appointments(db, staff_id, day, tz)

    found: list[datetime] = []
    while candidate + duration <= day_close and len(found) < max_suggestions:
        if _is_slot_free(existing, candidate, candidate + duration, tz):
            found.append(candidate)
        candidate += timedelta(minutes=SLOT_GRANULARITY_MINUTES)
    return found


def find_available_slots_supabase(
    db,
    business_hours: dict[int, tuple[time, time]],
    staff_id: str,
    requested_date: date,
    duration_minutes: int,
    tz: tzinfo,
    requested_time: time | None = None,
    max_days_ahead: int = 7,
    max_suggestions: int = 3,
) -> list[datetime]:
    """Encuentra horarios disponibles para un staff específico, contra la
    tabla `appointments` de Supabase (reemplaza la versión que consultaba
    Google Calendar).

    Todos los datetime devueltos son timezone-aware en `tz` (la zona horaria
    del negocio).

    1. Si requested_time viene y está libre -> devuelve solo ese slot.
    2. Si no, busca hasta max_suggestions candidatos libres cada
       SLOT_GRANULARITY_MINUTES dentro del horario laboral de requested_date.
    3. Si ese día no tiene cupos, repite el paso 2 avanzando día por día
       hasta max_days_ahead."""
    duration = timedelta(minutes=duration_minutes)
    day_hours = business_hours.get(requested_date.weekday())

    if requested_time is not None and day_hours is not None:
        open_time, close_time = day_hours
        if open_time <= requested_time and \
           (datetime.combine(date.min, requested_time) + duration).time() <= close_time:
            start = _combine(requested_date, requested_time, tz)
            end = start + duration
            existing = _day_appointments(db, staff_id, requested_date, tz)
            if _is_slot_free(existing, start, end, tz):
                return [start]

    if day_hours is not None:
        same_day = _slots_for_day(
            db, staff_id, requested_date, day_hours, duration, max_suggestions, tz
        )
        if same_day:
            return same_day

    for offset in range(1, max_days_ahead + 1):
        next_date = requested_date + timedelta(days=offset)
        next_hours = business_hours.get(next_date.weekday())
        if next_hours is None:
            continue
        found = _slots_for_day(db, staff_id, next_date, next_hours, duration, max_suggestions, tz)
        if found:
            return found

    return []
