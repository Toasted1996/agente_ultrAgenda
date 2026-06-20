# Verificación de disponibilidad con Google Calendar

## Contexto

El bot ya captura `datetime_str` desde el texto libre del cliente (vía `EntityExtractor`) pero nunca lo valida contra ningún calendario real: el cliente puede "agendar" una hora que ya está ocupada. Los proveedores de calendario (`app/calendar/google.py`, `app/calendar/cal_com.py`) existen pero `AgentCore` no los usa.

## Objetivo

Cuando el cliente da una fecha/hora para su cita, el bot debe:
1. Verificar contra Google Calendar si esa hora está libre.
2. Si está ocupada, o si el cliente no dio una hora exacta, sugerir automáticamente 2-3 horarios libres de ese mismo día.
3. Si ese día no tiene ningún cupo, buscar hacia adelante (hasta 7 días) y sugerir horarios del primer día siguiente con disponibilidad.

Proveedor: **Google Calendar** (gratis, sin límite de eventos), usando `GoogleCalendarProvider` ya existente.

## Componentes

### `app/calendar/business_hours.py` (nuevo)

```python
def parse_business_hours(text: str) -> dict[int, tuple[time, time]]:
```
Parsea un formato fijo y estricto: `"Lun-Vie 09:00-19:00"` (días abreviados en español, rango de días con guion, rango horario 24h con guion). Devuelve un dict con claves `0`-`6` (lunes=0 ... domingo=6) y tuplas `(hora_inicio, hora_fin)`. Si el texto no matchea el formato exacto, lanza `ValueError` con mensaje indicando el formato esperado.

Este parser se ejecuta al construir `get_effective_config()` (o en un punto de validación de configuración del tenant), **no** en tiempo real frente al cliente — un tenant mal configurado debe fallar visiblemente al levantar/probar el bot, no a mitad de una conversación.

### `app/calendar/availability.py` (nuevo)

```python
async def find_available_slots(
    provider: BaseCalendar,
    business_hours: dict[int, tuple[time, time]],
    requested_date: date,
    duration_minutes: int,
    requested_time: Optional[time] = None,
    max_days_ahead: int = 7,
    max_suggestions: int = 3,
) -> list[TimeSlot]:
```

Lógica:
1. Si `requested_time` viene y cae dentro del horario laboral de `requested_date` → verifica ese slot exacto con `provider.check_availability(start, start+duration)`. Si está libre, devuelve `[ese_slot]` (lista de un elemento).
2. Si está ocupado, o `requested_time` es `None`: genera candidatos cada 30 minutos dentro del horario laboral de `requested_date`, comenzando en la hora de apertura. Para cada candidato, verifica disponibilidad usando el rango `(inicio, inicio + duration_minutes)`. Acumula hasta `max_suggestions` candidatos libres y los devuelve.
3. Si no se junta ningún candidato libre en `requested_date`: repite el paso 2 para los días siguientes (saltando los días que no están en `business_hours`, ej. domingo si el negocio no abre), hasta `max_days_ahead` días. Devuelve los primeros `max_suggestions` slots libres del primer día con cupos. Si tras `max_days_ahead` días no hay nada, devuelve lista vacía.

`provider.check_availability` (Google) es síncrono — se invoca con `asyncio.to_thread()` desde este módulo (que sí es async), para no bloquear el event loop de FastAPI.

### Integración en `app/agent/core.py`

- Nuevo campo de configuración del tenant: `config_json.calendar_credentials_json` (mismo formato que ya espera `GoogleCalendarProvider.__init__`). `AgentCore` instancia el provider de forma perezosa (solo si el tenant lo tiene configurado).
- En el guard existente de `REQUIRED_FIELD_BY_STATE` para `collecting_datetime`: una vez que `datetime_str` fue capturado y parseado, **antes** de avanzar de estado, se llama a `find_available_slots` con la duración del servicio ya elegido (`niche_cfg["services"]`, vía el `service` ya validado en contexto).
  - Si el slot exacto pedido está libre → sigue el flujo normal, avanza de estado como hoy.
  - Si no hay slot exacto disponible (ocupado, sin hora, o el día completo lleno) → **no avanza de estado**. Responde con los horarios sugeridos (ej. "Para el jueves no tengo esa hora libre, pero sí tengo: 10:00, 11:30, 15:00 ¿te sirve alguno?" o, si hubo que saltar de día, "El jueves no tengo espacio, pero el viernes tengo: ..."). Esto reutiliza el mecanismo de respuesta existente, pero **no cuenta como intento fallido de extracción** (`_retry_collecting_datetime` no se incrementa), porque el dato sí fue entendido — simplemente no había cupo.
  - Si un tenant no tiene calendario configurado (`calendar_credentials_json` ausente), se omite esta verificación por completo y el flujo sigue como hoy (sin chequeo de disponibilidad) — esto preserva compatibilidad con tenants existentes sin calendario conectado.

## Testing

- `tests/test_business_hours.py` (nuevo): formato válido típico, formato con rango de un solo día (`"Lun 09:00-13:00"` si se decide soportarlo — si no, fuera de scope), formato inválido lanza `ValueError`.
- `tests/test_availability.py` (nuevo): slot exacto pedido libre (un solo resultado), slot exacto ocupado → devuelve hasta 3 alternativas mismo día, día completo ocupado → busca y devuelve alternativas del día siguiente con cupos, ningún día con cupos en `max_days_ahead` → lista vacía.
- `tests/test_core.py`: nuevo test de integración mockeando `GoogleCalendarProvider.check_availability` para verificar que el guard de `collecting_datetime` no avanza de estado cuando no hay disponibilidad (y no incrementa el contador de reintentos), y que sí avanza cuando el slot pedido está libre. Test adicional verificando que un tenant sin `calendar_credentials_json` no dispara ninguna llamada al calendario.

## Fuera de alcance

- Cal.com como proveedor alternativo (se deja la interfaz `BaseCalendar` abierta para agregarlo después, pero no se implementa en este trabajo).
- UI/flujo de configuración para que el tenant conecte su Google Calendar vía OAuth (se asume que `calendar_credentials_json` ya viene cargado manualmente en `config_json`, igual que el resto de la config del tenant hoy).
- Horarios laborales distintos por servicio (un solo horario laboral por tenant, tomado de `hours`).
