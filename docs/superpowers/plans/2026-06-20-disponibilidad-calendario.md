# Verificación de Disponibilidad con Google Calendar — Plan de Implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cuando el cliente da una fecha/hora de cita, el bot verifica disponibilidad real contra Google Calendar y, si no hay cupo en esa hora exacta, sugiere automáticamente 2-3 horarios libres (mismo día u otro día cercano).

**Architecture:** Dos módulos nuevos y puros (`business_hours.py`, `availability.py`) sin dependencias de Supabase ni Telegram, fáciles de testear de forma aislada. `AgentCore` los integra en el guard existente de `collecting_datetime`, llamando al provider `GoogleCalendarProvider` ya existente vía `asyncio.to_thread()` (porque su `check_availability` es síncrono).

**Tech Stack:** Python 3.11+, `app/calendar/google.py` (ya existe), pytest + pytest-asyncio, `unittest.mock`.

---

## Mapa de archivos

- **Crear** `app/calendar/business_hours.py` — parsea `"Lun-Vie 09:00-19:00"` a un dict de horarios por día.
- **Crear** `app/calendar/availability.py` — dado un provider de calendario, encuentra slots libres.
- **Crear** `tests/test_business_hours.py`
- **Crear** `tests/test_availability.py`
- **Modificar** `app/agent/core.py` — integra la verificación en el guard de `collecting_datetime`.
- **Modificar** `tests/test_core.py` — agrega tests de integración para el nuevo comportamiento.
- **Modificar** `scripts/add_demo_tenant.py` — agrega `calendar_credentials_json` de ejemplo (comentado/opcional) y documenta el campo.

---

### Task 1: `parse_business_hours`

**Files:**
- Create: `app/calendar/business_hours.py`
- Test: `tests/test_business_hours.py`

- [ ] **Step 1: Escribir el test que falla**

```python
# tests/test_business_hours.py
import pytest
from datetime import time
from app.calendar.business_hours import parse_business_hours


def test_parses_weekday_range():
    result = parse_business_hours("Lun-Vie 09:00-19:00")
    assert result[0] == (time(9, 0), time(19, 0))   # lunes
    assert result[4] == (time(9, 0), time(19, 0))   # viernes
    assert 5 not in result   # sábado no incluido
    assert 6 not in result   # domingo no incluido


def test_parses_full_week_range():
    result = parse_business_hours("Lun-Dom 10:00-20:00")
    assert len(result) == 7
    assert result[6] == (time(10, 0), time(20, 0))   # domingo


def test_invalid_format_raises_value_error():
    with pytest.raises(ValueError, match="formato"):
        parse_business_hours("Lunes a Viernes 9 a 19")


def test_empty_string_raises_value_error():
    with pytest.raises(ValueError, match="formato"):
        parse_business_hours("")
```

- [ ] **Step 2: Correr el test para verificar que falla**

Run: `python -m pytest tests/test_business_hours.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.calendar.business_hours'`

- [ ] **Step 3: Implementación mínima**

```python
# app/calendar/business_hours.py
import re
from datetime import time

_DAY_ORDER = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
_DAY_INDEX = {name: idx for idx, name in enumerate(_DAY_ORDER)}

_PATTERN = re.compile(
    r"^(Lun|Mar|Mié|Jue|Vie|Sáb|Dom)-(Lun|Mar|Mié|Jue|Vie|Sáb|Dom) "
    r"(\d{2}):(\d{2})-(\d{2}):(\d{2})$"
)


def parse_business_hours(text: str) -> dict[int, tuple[time, time]]:
    """Parsea el formato fijo 'Lun-Vie 09:00-19:00' a un dict {dia_indice: (hora_inicio, hora_fin)}.

    dia_indice: 0=lunes ... 6=domingo. Lanza ValueError si el texto no matchea
    exactamente el formato esperado.
    """
    match = _PATTERN.match(text.strip()) if text else None
    if not match:
        raise ValueError(
            f"'{text}' no respeta el formato esperado 'Lun-Vie 09:00-19:00' "
            f"(días abreviados Lun/Mar/Mié/Jue/Vie/Sáb/Dom, hora 24h)"
        )

    start_day, end_day, h1, m1, h2, m2 = match.groups()
    start_idx = _DAY_INDEX[start_day]
    end_idx = _DAY_INDEX[end_day]
    if end_idx < start_idx:
        raise ValueError(f"'{text}': el día final no puede ser anterior al día inicial")

    open_time = time(int(h1), int(m1))
    close_time = time(int(h2), int(m2))
    if close_time <= open_time:
        raise ValueError(f"'{text}': la hora de cierre debe ser posterior a la de apertura")

    return {day_idx: (open_time, close_time) for day_idx in range(start_idx, end_idx + 1)}
```

- [ ] **Step 4: Correr el test para verificar que pasa**

Run: `python -m pytest tests/test_business_hours.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add app/calendar/business_hours.py tests/test_business_hours.py
git commit -m "feat: agregar parser de horario laboral en formato fijo"
```

---

### Task 2: `find_available_slots` — slot exacto pedido

**Files:**
- Create: `app/calendar/availability.py`
- Test: `tests/test_availability.py`

- [ ] **Step 1: Escribir el test que falla**

```python
# tests/test_availability.py
import pytest
from datetime import date, time, datetime
from unittest.mock import MagicMock
from app.calendar.availability import find_available_slots
from app.calendar.base import TimeSlot

BUSINESS_HOURS = {
    0: (time(9, 0), time(19, 0)),
    1: (time(9, 0), time(19, 0)),
    2: (time(9, 0), time(19, 0)),
    3: (time(9, 0), time(19, 0)),
    4: (time(9, 0), time(19, 0)),
}


def make_provider(available_ranges: list[tuple[datetime, datetime]]):
    """Provider falso: check_availability devuelve available=True solo si
    el rango pedido coincide exactamente con uno de los rangos libres dados."""
    provider = MagicMock()

    def check_availability(start, end):
        is_free = any(start == s and end == e for s, e in available_ranges)
        return TimeSlot(start=start, end=end, available=is_free)

    provider.check_availability.side_effect = check_availability
    return provider


@pytest.mark.asyncio
async def test_requested_time_available_returns_single_slot():
    requested_date = date(2026, 6, 25)   # jueves
    requested_time = time(10, 0)
    start = datetime(2026, 6, 25, 10, 0)
    end = datetime(2026, 6, 25, 10, 45)

    provider = make_provider([(start, end)])

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=45,
        requested_time=requested_time,
    )

    assert len(slots) == 1
    assert slots[0].start == start
    assert slots[0].available is True
```

- [ ] **Step 2: Correr el test para verificar que falla**

Run: `python -m pytest tests/test_availability.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.calendar.availability'`

- [ ] **Step 3: Implementación mínima (solo cubre el caso de slot exacto libre)**

```python
# app/calendar/availability.py
import asyncio
from datetime import date, datetime, time, timedelta
from app.calendar.base import BaseCalendar, TimeSlot

SLOT_GRANULARITY_MINUTES = 30


async def _check(provider: BaseCalendar, start: datetime, end: datetime) -> TimeSlot:
    """Invoca check_availability del provider en un thread (es síncrono)."""
    return await asyncio.to_thread(provider.check_availability, start, end)


async def find_available_slots(
    provider: BaseCalendar,
    business_hours: dict[int, tuple[time, time]],
    requested_date: date,
    duration_minutes: int,
    requested_time: time | None = None,
    max_days_ahead: int = 7,
    max_suggestions: int = 3,
) -> list[TimeSlot]:
    """Encuentra horarios disponibles para una cita.

    Si requested_time viene y está libre, devuelve solo ese slot.
    En cualquier otro caso, devuelve hasta max_suggestions slots libres
    (ver Task 3 y Task 4 para la lógica completa)."""
    duration = timedelta(minutes=duration_minutes)
    day_hours = business_hours.get(requested_date.weekday())

    if requested_time is not None and day_hours is not None:
        open_time, close_time = day_hours
        if open_time <= requested_time and \
           (datetime.combine(date.min, requested_time) + duration).time() <= close_time:
            start = datetime.combine(requested_date, requested_time)
            end = start + duration
            slot = await _check(provider, start, end)
            if slot.available:
                return [slot]

    return []
```

- [ ] **Step 4: Correr el test para verificar que pasa**

Run: `python -m pytest tests/test_availability.py -v`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add app/calendar/availability.py tests/test_availability.py
git commit -m "feat: agregar chequeo de slot exacto en find_available_slots"
```

---

### Task 3: `find_available_slots` — sugerir alternativas el mismo día

**Files:**
- Modify: `app/calendar/availability.py`
- Test: `tests/test_availability.py`

- [ ] **Step 1: Agregar los tests que fallan**

```python
# Agregar a tests/test_availability.py

@pytest.mark.asyncio
async def test_requested_time_busy_suggests_same_day_alternatives():
    requested_date = date(2026, 6, 25)   # jueves
    requested_time = time(10, 0)   # ocupado

    # Libres: 10:30 y 11:00 (no 10:00, que es lo pedido)
    free_1030 = (datetime(2026, 6, 25, 10, 30), datetime(2026, 6, 25, 11, 15))
    free_1100 = (datetime(2026, 6, 25, 11, 0), datetime(2026, 6, 25, 11, 45))
    provider = make_provider([free_1030, free_1100])

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=45,
        requested_time=requested_time,
    )

    assert len(slots) == 2
    assert slots[0].start == datetime(2026, 6, 25, 10, 30)
    assert slots[1].start == datetime(2026, 6, 25, 11, 0)


@pytest.mark.asyncio
async def test_no_requested_time_suggests_same_day_alternatives():
    requested_date = date(2026, 6, 25)
    free_0900 = (datetime(2026, 6, 25, 9, 0), datetime(2026, 6, 25, 9, 30))
    provider = make_provider([free_0900])

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=30,
        requested_time=None,
    )

    assert len(slots) == 1
    assert slots[0].start == datetime(2026, 6, 25, 9, 0)


@pytest.mark.asyncio
async def test_caps_suggestions_at_max_suggestions():
    requested_date = date(2026, 6, 25)
    free_ranges = [
        (datetime(2026, 6, 25, 9, 0), datetime(2026, 6, 25, 9, 30)),
        (datetime(2026, 6, 25, 9, 30), datetime(2026, 6, 25, 10, 0)),
        (datetime(2026, 6, 25, 10, 0), datetime(2026, 6, 25, 10, 30)),
        (datetime(2026, 6, 25, 10, 30), datetime(2026, 6, 25, 11, 0)),
    ]
    provider = make_provider(free_ranges)

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=30,
        requested_time=None,
        max_suggestions=3,
    )

    assert len(slots) == 3
```

- [ ] **Step 2: Correr los tests para verificar que fallan**

Run: `python -m pytest tests/test_availability.py -v`
Expected: los 3 tests nuevos FAIL (la función actual devuelve `[]` cuando no hay match exacto)

- [ ] **Step 3: Implementar la búsqueda de candidatos cada 30 min**

```python
# app/calendar/availability.py — reemplazar el cuerpo de find_available_slots

async def _slots_for_day(
    provider: BaseCalendar,
    requested_date: date,
    day_hours: tuple[time, time],
    duration: timedelta,
    max_suggestions: int,
) -> list[TimeSlot]:
    open_time, close_time = day_hours
    candidate = datetime.combine(requested_date, open_time)
    day_close = datetime.combine(requested_date, close_time)

    found: list[TimeSlot] = []
    while candidate + duration <= day_close and len(found) < max_suggestions:
        slot = await _check(provider, candidate, candidate + duration)
        if slot.available:
            found.append(slot)
        candidate += timedelta(minutes=SLOT_GRANULARITY_MINUTES)

    return found


async def find_available_slots(
    provider: BaseCalendar,
    business_hours: dict[int, tuple[time, time]],
    requested_date: date,
    duration_minutes: int,
    requested_time: time | None = None,
    max_days_ahead: int = 7,
    max_suggestions: int = 3,
) -> list[TimeSlot]:
    """Encuentra horarios disponibles para una cita.

    1. Si requested_time viene y está libre -> devuelve solo ese slot.
    2. Si no, busca hasta max_suggestions candidatos libres cada
       SLOT_GRANULARITY_MINUTES dentro del horario laboral de requested_date.
    3. Si ese día no tiene cupos, repite el paso 2 avanzando día por día
       hasta max_days_ahead (ver Task 4)."""
    duration = timedelta(minutes=duration_minutes)
    day_hours = business_hours.get(requested_date.weekday())

    if requested_time is not None and day_hours is not None:
        open_time, close_time = day_hours
        if open_time <= requested_time and \
           (datetime.combine(date.min, requested_time) + duration).time() <= close_time:
            start = datetime.combine(requested_date, requested_time)
            end = start + duration
            slot = await _check(provider, start, end)
            if slot.available:
                return [slot]

    if day_hours is not None:
        same_day = await _slots_for_day(provider, requested_date, day_hours, duration, max_suggestions)
        if same_day:
            return same_day

    return []
```

- [ ] **Step 4: Correr los tests para verificar que pasan**

Run: `python -m pytest tests/test_availability.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add app/calendar/availability.py tests/test_availability.py
git commit -m "feat: sugerir horarios libres del mismo dia cuando el slot pedido esta ocupado"
```

---

### Task 4: `find_available_slots` — buscar en días siguientes

**Files:**
- Modify: `app/calendar/availability.py`
- Test: `tests/test_availability.py`

- [ ] **Step 1: Agregar los tests que fallan**

```python
# Agregar a tests/test_availability.py

@pytest.mark.asyncio
async def test_full_day_busy_searches_next_available_day():
    requested_date = date(2026, 6, 25)   # jueves, sin cupos
    # viernes 26 tiene un slot libre a las 9:00
    free_friday = (datetime(2026, 6, 26, 9, 0), datetime(2026, 6, 26, 9, 30))
    provider = make_provider([free_friday])

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=30,
        requested_time=None,
    )

    assert len(slots) == 1
    assert slots[0].start == datetime(2026, 6, 26, 9, 0)


@pytest.mark.asyncio
async def test_skips_days_not_in_business_hours():
    # sábado 27 no está en BUSINESS_HOURS (negocio cierra fin de semana)
    requested_date = date(2026, 6, 27)   # sábado
    # el próximo lunes (29) tiene un slot libre
    free_monday = (datetime(2026, 6, 29, 9, 0), datetime(2026, 6, 29, 9, 30))
    provider = make_provider([free_monday])

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=30,
        requested_time=None,
    )

    assert len(slots) == 1
    assert slots[0].start == datetime(2026, 6, 29, 9, 0)


@pytest.mark.asyncio
async def test_no_availability_within_max_days_ahead_returns_empty():
    requested_date = date(2026, 6, 25)
    provider = make_provider([])   # nada libre en ningún rango

    slots = await find_available_slots(
        provider=provider,
        business_hours=BUSINESS_HOURS,
        requested_date=requested_date,
        duration_minutes=30,
        requested_time=None,
        max_days_ahead=3,
    )

    assert slots == []
```

- [ ] **Step 2: Correr los tests para verificar que fallan**

Run: `python -m pytest tests/test_availability.py -v`
Expected: los 3 tests nuevos FAIL (hoy la función devuelve `[]` apenas el día pedido no tiene cupos, sin seguir buscando)

- [ ] **Step 3: Implementar la búsqueda hacia adelante**

```python
# app/calendar/availability.py — reemplazar el final de find_available_slots

    if day_hours is not None:
        same_day = await _slots_for_day(provider, requested_date, day_hours, duration, max_suggestions)
        if same_day:
            return same_day

    for offset in range(1, max_days_ahead + 1):
        next_date = requested_date + timedelta(days=offset)
        next_hours = business_hours.get(next_date.weekday())
        if next_hours is None:
            continue
        found = await _slots_for_day(provider, next_date, next_hours, duration, max_suggestions)
        if found:
            return found

    return []
```

- [ ] **Step 4: Correr todos los tests de disponibilidad para verificar que pasan**

Run: `python -m pytest tests/test_availability.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add app/calendar/availability.py tests/test_availability.py
git commit -m "feat: buscar disponibilidad en dias siguientes cuando el dia pedido esta completo"
```

---

### Task 5: Integrar en `AgentCore` el guard de `collecting_datetime`

**Files:**
- Modify: `app/agent/core.py`
- Test: `tests/test_core.py`

Contexto necesario para quien implemente esto: `AgentCore.handle()` ya tiene un guard genérico (líneas ~133-157 de `app/agent/core.py`) que revisa `REQUIRED_FIELD_BY_STATE.get(current_state)` y, si el campo requerido no está en `context`, incrementa un contador de reintentos y vuelve a pedirlo (o escala tras 3 intentos). Para `collecting_datetime`, el campo requerido es `datetime_str`. Hoy ese guard solo verifica que `datetime_str` no esté vacío — no consulta ningún calendario. Esta tarea agrega, **después** de que `datetime_str` ya fue capturado exitosamente (pasó el guard genérico) pero **antes** de avanzar de estado, un chequeo adicional específico de `collecting_datetime`.

El tenant declara su calendario en `tenant["config_json"]["calendar_credentials_json"]` (mismo JSON que ya espera `GoogleCalendarProvider.__init__`, ver `app/calendar/google.py:11-20`). Si el tenant no tiene ese campo, no se hace ningún chequeo (comportamiento actual sin cambios).

`datetime_str` se captura como texto libre del LLM (ej. `"2026-06-25 10:00"` — ver `EntityExtractor`); para esta tarea se asume que viene en formato parseable por `datetime.fromisoformat()`. Si no se puede parsear, se trata igual que "no hay disponibilidad" (se vuelve a pedir la fecha, sin intentar parchear el formato — eso es un problema de extracción, no de disponibilidad, y queda fuera de este plan).

- [ ] **Step 1: Escribir el test de integración que falla — slot ocupado, sugiere alternativas**

```python
# Agregar a tests/test_core.py

@pytest.mark.asyncio
async def test_collecting_datetime_suggests_alternatives_when_slot_busy():
    from app.calendar.base import TimeSlot
    from datetime import datetime as dt

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}),
        LLMResponse(content='{"datetime_str": "2026-06-25 10:00", "service": null, '
                            '"pet_name": null, "rut": null, "phone": null, "email": null, '
                            '"name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    tenant_with_calendar = dict(FAKE_TENANT)
    tenant_with_calendar["config_json"] = {
        "calendar_credentials_json": '{"token": "t", "refresh_token": "r", '
            '"token_uri": "https://oauth2.googleapis.com/token", '
            '"client_id": "c", "client_secret": "s"}',
        "services": [{"name": "Baño", "price": 12000, "duration_minutes": 45}],
    }

    conversation_collecting_datetime = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "collecting_datetime",
        "context_json": {"consent": True, "service": "Baño", "pet_name": "Luna"},
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings, \
         patch("app.agent.core.GoogleCalendarProvider") as mock_provider_cls:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[conversation_collecting_datetime]),
        ]

        mock_provider = MagicMock()
        mock_provider_cls.return_value = mock_provider
        # 10:00 ocupado, 10:30 libre
        free_slot = TimeSlot(
            start=dt(2026, 6, 25, 10, 30), end=dt(2026, 6, 25, 11, 15), available=True
        )

        with patch("app.agent.core.find_available_slots", new=AsyncMock(return_value=[free_slot])):
            core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=tenant_with_calendar)
            incoming = IncomingMessage(user_id=111222, text="el jueves 25 a las 10", tenant_bot_token="fake_token")
            await core.handle(incoming)

        # No debe avanzar a collecting_name: sigue en collecting_datetime
        update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "state" in c.args[0]
        ]
        assert update_calls[-1].args[0]["state"] == "collecting_datetime"
        # No debe contar como reintento de extracción fallida
        assert "_retry_collecting_datetime" not in update_calls[-1].args[0]["context_json"]

        mock_messenger.send_message.assert_called_once()
        msg = mock_messenger.send_message.call_args.args[1]
        assert "10:30" in msg


@pytest.mark.asyncio
async def test_collecting_datetime_advances_when_slot_free():
    from app.calendar.base import TimeSlot
    from datetime import datetime as dt

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}),
        LLMResponse(content='{"datetime_str": "2026-06-25 10:00", "service": null, '
                            '"pet_name": null, "rut": null, "phone": null, "email": null, '
                            '"name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    tenant_with_calendar = dict(FAKE_TENANT)
    tenant_with_calendar["config_json"] = {
        "calendar_credentials_json": '{"token": "t", "refresh_token": "r", '
            '"token_uri": "https://oauth2.googleapis.com/token", '
            '"client_id": "c", "client_secret": "s"}',
        "services": [{"name": "Baño", "price": 12000, "duration_minutes": 45}],
    }

    conversation_collecting_datetime = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "collecting_datetime",
        "context_json": {"consent": True, "service": "Baño", "pet_name": "Luna"},
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings, \
         patch("app.agent.core.GoogleCalendarProvider") as mock_provider_cls:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[conversation_collecting_datetime]),
        ]

        mock_provider = MagicMock()
        mock_provider_cls.return_value = mock_provider
        requested_slot = TimeSlot(
            start=dt(2026, 6, 25, 10, 0), end=dt(2026, 6, 25, 10, 45), available=True
        )

        with patch("app.agent.core.find_available_slots", new=AsyncMock(return_value=[requested_slot])):
            core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=tenant_with_calendar)
            incoming = IncomingMessage(user_id=111222, text="el jueves 25 a las 10", tenant_bot_token="fake_token")
            await core.handle(incoming)

        update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "state" in c.args[0]
        ]
        # Cliente ya registrado (FAKE_CLIENT) -> avanza directo a confirming
        assert update_calls[-1].args[0]["state"] == "confirming"


@pytest.mark.asyncio
async def test_no_calendar_configured_skips_availability_check():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}),
        LLMResponse(content='{"datetime_str": "2026-06-25 10:00", "service": null, '
                            '"pet_name": null, "rut": null, "phone": null, "email": null, '
                            '"name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    conversation_collecting_datetime = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "collecting_datetime",
        "context_json": {"consent": True, "service": "Baño", "pet_name": "Luna"},
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings, \
         patch("app.agent.core.find_available_slots") as mock_find_slots:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[conversation_collecting_datetime]),
        ]

        # FAKE_TENANT no tiene config_json con calendar_credentials_json
        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="el jueves 25 a las 10", tenant_bot_token="fake_token")
        await core.handle(incoming)

        mock_find_slots.assert_not_called()
```

- [ ] **Step 2: Correr los tests para verificar que fallan**

Run: `python -m pytest tests/test_core.py -v -k "datetime or calendar"`
Expected: FAIL — `GoogleCalendarProvider` y `find_available_slots` aún no están importados/usados en `app.agent.core`

- [ ] **Step 3: Implementar la integración**

Modificar `app/agent/core.py`:

```python
# Agregar a los imports (junto a las otras importaciones de app.*)
from app.calendar.google import GoogleCalendarProvider
from app.calendar.availability import find_available_slots
from app.calendar.business_hours import parse_business_hours
from datetime import date as date_cls
```

```python
# Agregar después de la definición de REQUIRED_FIELD_BY_STATE
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
```

En `AgentCore.handle()`, inmediatamente después del bloque:

```python
        # Dato capturado con éxito: limpiar contadores de reintentos
        context = {k: v for k, v in context.items() if not k.startswith("_retry_")}
```

agregar:

```python
        # --- Verificación de disponibilidad de calendario (solo en collecting_datetime) ---
        if current_state == "collecting_datetime":
            availability_result = await self._check_calendar_availability(context, niche_cfg)
            if availability_result is not None:
                self._update_state(conversation["id"], "collecting_datetime", context)
                await self._messenger.send_message(incoming.user_id, availability_result)
                return
```

Y agregar el método nuevo (después de `_skip_collected_states`):

```python
    async def _check_calendar_availability(self, context: dict, niche_cfg: dict) -> str | None:
        """Verifica disponibilidad del datetime_str capturado contra Google Calendar.

        Devuelve None si el slot pedido está libre (o si el tenant no tiene
        calendario configurado: en ese caso no se chequea nada). Devuelve un
        mensaje de texto con horarios alternativos si el slot pedido está
        ocupado o no se pudo interpretar."""
        credentials_json = self._tenant.get("config_json", {}).get("calendar_credentials_json")
        if not credentials_json:
            return None

        try:
            requested = datetime.strptime(context["datetime_str"], DATETIME_FORMAT)
        except (ValueError, KeyError):
            return ("No logré interpretar esa fecha y hora 🙏 ¿Puedes escribirla así: "
                    "'2026-06-25 10:00'?")

        service_name = context.get("service")
        service = next(
            (s for s in niche_cfg.get("services", []) if s["name"] == service_name), None
        )
        duration_minutes = service["duration_minutes"] if service and service.get("duration_minutes") else 60

        business_hours = parse_business_hours(niche_cfg["hours"])
        provider = GoogleCalendarProvider(credentials_json=credentials_json)

        slots = await find_available_slots(
            provider=provider,
            business_hours=business_hours,
            requested_date=requested.date(),
            duration_minutes=duration_minutes,
            requested_time=requested.time(),
        )

        if not slots:
            return "No encontré horarios disponibles cercanos a esa fecha 😕 ¿Quieres intentar con otro día?"

        if len(slots) == 1 and slots[0].start == requested:
            return None

        suggestions = ", ".join(s.start.strftime("%d/%m %H:%M") for s in slots)
        return f"Para esa hora no tengo espacio, pero sí tengo disponible: {suggestions} ¿te sirve alguno?"
```

- [ ] **Step 4: Correr los tests para verificar que pasan**

Run: `python -m pytest tests/test_core.py -v -k "datetime or calendar"`
Expected: 3 passed

- [ ] **Step 5: Correr toda la suite para verificar que no hay regresiones**

Run: `python -m pytest tests/ -q`
Expected: todos los tests pasan (108 anteriores + los nuevos de esta feature)

- [ ] **Step 6: Commit**

```bash
git add app/agent/core.py tests/test_core.py
git commit -m "feat: verificar disponibilidad de Google Calendar antes de confirmar cita"
```

---

### Task 6: Documentar el campo `calendar_credentials_json` en el script de demo

**Files:**
- Modify: `scripts/add_demo_tenant.py`

- [ ] **Step 1: Agregar comentario documentando el campo opcional**

En `scripts/add_demo_tenant.py`, dentro del dict `config_json` (después de `"products": [...]`), agregar como comentario (no como valor activo, ya que requiere credenciales reales de OAuth):

```python
            # Para habilitar verificación de disponibilidad real contra Google Calendar,
            # agrega aquí calendar_credentials_json con el JSON de credenciales OAuth
            # (token, refresh_token, token_uri, client_id, client_secret) y asegúrate
            # de que "hours" respete el formato fijo "Lun-Vie 09:00-19:00".
```

- [ ] **Step 2: Commit**

```bash
git add scripts/add_demo_tenant.py
git commit -m "docs: documentar campo calendar_credentials_json en script de demo"
```

---

## Self-Review (completado durante la escritura del plan)

- **Cobertura de spec:** `parse_business_hours` (Task 1), slot exacto / mismo día / día siguiente / sin cupos en `find_available_slots` (Tasks 2-4), integración en el guard de `collecting_datetime` con mensajes de sugerencia y sin contar como reintento fallido (Task 5), tenant sin calendario configurado se omite (Task 5, tercer test). Documentación del campo nuevo (Task 6). Cal.com y OAuth de configuración quedan explícitamente fuera de alcance según el spec.
- **Placeholders:** ninguno — cada paso tiene código completo y ejecutable.
- **Consistencia de tipos:** `TimeSlot` (de `app/calendar/base.py`) se usa consistentemente como tipo de retorno en `find_available_slots`; `business_hours: dict[int, tuple[time, time]]` es el mismo tipo en `business_hours.py` y `availability.py`; `GoogleCalendarProvider` y `find_available_slots` se importan en `core.py` con los mismos nombres usados en los tests (`patch("app.agent.core.GoogleCalendarProvider")`, `patch("app.agent.core.find_available_slots")`).
