# Cancelación real de citas vía respuesta a recordatorio

Fecha: 2026-09-09
Rama: `whatsapp-agent`

## Contexto y problema

Hoy `Intent.CANCEL_APPOINTMENT` existe en el clasificador y el estado
`"cancelled"` tiene prompts definidos en `app/agent/state.py`, pero **no hay
ningún código que efectivamente cancele una cita**: nada actualiza
`appointments.status`, nada transiciona la conversación a `"cancelled"`.

Un bug relacionado (ya corregido en esta rama, ver `CLOSE_KEYWORDS` en
`app/agent/core.py`) hacía que un cliente con una cita agendada que
escribía "cancelar" recibiera una despedida falsa de cierre de
conversación — el fix detuvo el engaño, pero no implementó la
cancelación real.

Este documento define cómo el cliente puede cancelar (o confirmar) una
cita de verdad, y específicamente **solo como respuesta directa a un
recordatorio** (24h o 2h antes de la cita) — no como un "cancelar"
suelto en cualquier punto de la conversación.

## Decisiones de diseño (de la sesión de brainstorming)

1. **Detección del contexto**: `ReminderScheduler.tick()` marca la
   conversación del cliente al enviar el recordatorio, agregando
   `pending_cancel_appointment_id` a `context_json` — **sin tocar
   `state`**, para no pisar un flujo activo si el cliente está a mitad
   de otra interacción (ej. agendando una segunda cita) cuando el
   recordatorio dispara.
2. **Los templates de recordatorio piden explícitamente la respuesta**:
   "Responde *CONFIRMAR* o *CANCELAR*", en vez de dejarlo implícito.
3. **Respuesta ambigua** (ni confirmar ni cancelar): el bot re-pregunta
   insistiendo en las dos opciones válidas, reusando el patrón de
   reintentos que ya existe (`MAX_RETRIES_BEFORE_ESCALATION = 3`) y
   escala a un humano si se agotan los intentos.
4. **Palabras clave separadas por contexto**: se introducen
   `REMINDER_CONFIRM_KEYWORDS` / `REMINDER_CANCEL_KEYWORDS`, distintas
   de `CONFIRM_KEYWORDS`/`DENY_KEYWORDS` (que quedan acotadas al paso
   `"confirming"` de agendar una cita nueva) y de `CLOSE_KEYWORDS` (el
   cierre de conversación tras `"scheduled"`/`"cancelled"`). Cada
   contexto conversacional tiene su propio set de palabras — la misma
   lección aplicada en el fix de `CLOSE_KEYWORDS`, para no repetir el
   bug de una constante compartida entre dos significados distintos.

## Diseño

### 1. Marcado del contexto al enviar el recordatorio

En `app/notifications/scheduler.py`, `ReminderScheduler._send_reminder()`
ya resuelve `appointment` (con `business_id` y `client_id`) y envía el
mensaje. Después de un envío exitoso, se agrega:

```python
async def _send_reminder(self, reminder: dict) -> None:
    appt_result = ...
    appointment = appt_result.data[0]
    ...
    await messenger.send_message(int(phone), reminder["message_template"])
    self._mark_pending_cancel(appointment["business_id"], appointment["client_id"], appointment["id"])

def _mark_pending_cancel(self, business_id: str, client_id: str, appointment_id: str) -> None:
    """Deja pending_cancel_appointment_id en el context_json de la
    conversación del cliente, sin tocar `state` — así no se pisa un
    flujo en curso si el cliente está a mitad de otra interacción
    cuando el recordatorio dispara."""
    conv_result = (
        self._db.table("conversations").select("*")
        .eq("business_id", business_id).eq("client_id", client_id).execute()
    )
    if not conv_result.data:
        logger.warning(f"Sin conversación para client={client_id}, no se puede marcar pending_cancel")
        return
    conversation = conv_result.data[0]
    context = dict(conversation.get("context_json") or {})
    context["pending_cancel_appointment_id"] = appointment_id
    self._db.table("conversations").update({"context_json": context}).eq("id", conversation["id"]).execute()
```

Si esto falla o no encuentra conversación, no bloquea el envío del
recordatorio (ya se mandó el WhatsApp); solo se pierde la posibilidad
de cancelar por esa vía puntual — el cliente puede escalar a humano
igual.

### 2. Templates de recordatorio piden la respuesta explícita

En `TEMPLATE_24H` y `TEMPLATE_2H`, agregar al final:

```
"\n\nResponde *CONFIRMAR* para mantenerla, o *CANCELAR* si ya no puedes asistir."
```

### 3. Nuevo bloque en `AgentCore.handle()`

Se agrega justo después de cargar `context` (tras limpiar
`SENSITIVE_FIELDS`) y **antes** del chequeo de estado terminal /
`CLOSE_KEYWORDS` y antes de clasificar intención con el LLM — es
puramente determinístico sobre palabras clave, sin depender de que el
LLM interprete bien un "cancelar" corto.

```python
REMINDER_CONFIRM_KEYWORDS = {"confirmar", "confirmo", "sí", "si", "s"}
REMINDER_CANCEL_KEYWORDS = {"cancelar", "cancela", "cancelo"}
```

Lógica (nombres de método ilustrativos, se ajustan al escribir el
código):

- Si `context.get("pending_cancel_appointment_id")` está presente:
  - Si el texto normalizado ∈ `REMINDER_CANCEL_KEYWORDS`:
    - `self._booking.cancel_appointment(appointment_id)`
    - `self._booking.cancel_pending_reminders(appointment_id)` (evita
      que el recordatorio de 2h se envíe si ya canceló al responder el
      de 24h)
    - Limpia `pending_cancel_appointment_id` y cualquier
      `_retry_pending_cancel` del contexto.
    - Envía el prompt `"cancelled"` ya existente en `state.py`.
    - `update_conversation(conversation_id, "cancelled", context)`.
    - `return`.
  - Si el texto normalizado ∈ `REMINDER_CONFIRM_KEYWORDS`:
    - Limpia el marcador y los contadores de reintento.
    - Envía un acuse breve (ej. "¡Perfecto, tu cita sigue en pie! 👍").
    - `update_conversation(conversation_id, current_state, context)`
      — mantiene el estado que ya tenía (no lo fuerza a `"idle"`).
    - `return`.
  - Si no coincide con ninguna de las dos:
    - Incrementa `context["_retry_pending_cancel"]`.
    - Si llega a `MAX_RETRIES_BEFORE_ESCALATION` (3): escala a humano
      vía `self._escalation.escalate(...)` (mismo patrón que el resto
      de escalaciones por reintentos agotados), limpia el marcador,
      `update_conversation(conversation_id, "escalated", context)`,
      `return`.
    - Si no: guarda el contador, envía "No logré entender tu
      respuesta 🙏 Responde *CONFIRMAR* o *CANCELAR*.",
      `update_conversation(conversation_id, current_state, context)`,
      `return`.

Este bloque nunca llama al LLM ni pasa por `IntentClassifier`.

### 4. Nuevos métodos en `BookingRepository`

```python
def cancel_appointment(self, appointment_id: str) -> None:
    self._db.table("appointments").update({"status": "cancelled"}).eq("id", appointment_id).execute()

def cancel_pending_reminders(self, appointment_id: str) -> None:
    self._db.table("reminders").delete().eq("appointment_id", appointment_id).eq("sent", False).execute()
```

### 5. Manejo de errores

- Si `_mark_pending_cancel` no encuentra conversación: se loguea un
  warning, el recordatorio se considera igualmente enviado (no se
  reintenta por esto).
- Si el cliente responde "cancelar" pero la cita ya no existe (fue
  cancelada por otra vía, o el `appointment_id` del marcador quedó
  huérfano): `cancel_appointment` sobre un id inexistente no falla (el
  `.eq("id", ...)` de Supabase simplemente no actualiza filas); se
  limpia el marcador igual y se envía el prompt de "cancelled" — no es
  necesario un chequeo previo de existencia para este caso, dado que
  el resultado visible para el cliente es el mismo (su cita ya no está
  activa).

### 6. Testing

- **`tests/test_notifications.py`**: `tick()` marca
  `pending_cancel_appointment_id` en `context_json` de la conversación
  del cliente tras enviar el recordatorio, sin tocar `state`; no
  bloquea el envío si no hay conversación para ese cliente.
- **`tests/test_core.py`**:
  - Responder `REMINDER_CANCEL_KEYWORDS` con el marcador presente →
    cancela la cita, borra reminders pendientes, estado final
    `"cancelled"`.
  - Responder `REMINDER_CONFIRM_KEYWORDS` → mensaje de acuse, la cita
    no se toca, el estado no cambia a `"cancelled"` ni a `"idle"`.
  - Respuesta ambigua → re-pregunta, incrementa el contador de
    reintento, no cancela ni confirma.
  - 3 respuestas ambiguas seguidas → escala a humano.
  - Un mensaje sin `pending_cancel_appointment_id` en el contexto no
    activa nada de este bloque (comportamiento sin cambios).
- **`tests/test_booking.py`**: `cancel_appointment` actualiza
  `status`; `cancel_pending_reminders` borra solo los reminders con
  `sent=False` de ese `appointment_id` (no toca los ya enviados).

## Fuera de alcance

- Cancelar una cita fuera del contexto de un recordatorio (ej.
  escribir "cancelar" espontáneamente en cualquier momento) sigue sin
  estar soportado — el cliente debe esperar el recordatorio o pedir
  hablar con un humano (`Intent.HUMAN_ESCALATION`, ya funcional).
- Reagendar una cita cancelada en el mismo flujo (el cliente puede
  iniciar un agendamiento nuevo por separado).
- Políticas de negocio sobre ventanas de cancelación (ej. "no se puede
  cancelar con menos de X horas de anticipación") — no se pidieron y
  no se agregan (YAGNI).
