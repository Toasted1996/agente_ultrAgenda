# Precios, Agenda semanal, Gestión de servicios y Escalación por template — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close four gaps found during end-to-end WhatsApp testing: bot replies feel repetitive/formal, the business owner has no WhatsApp Cloud API-compliant way to be notified of an escalation, the owner cannot manage service prices from the app (today only fixable via a raw Supabase update), and the mobile Agenda screen only shows today's appointments.

**Architecture:** Four independent pieces, no shared code between them. Two touch `Full_mascotas_demo` (the Python agent): expanding `STATE_PROMPTS` template variants and adding WhatsApp Message Template support for escalation DMs. Two touch `ultrAgenda_App` (the Expo mobile app): a new owner-only services/pricing screen, and generalizing the Agenda's today-only data hook to support a week range.

**Tech Stack:** Python 3.11+ / FastAPI / pytest (agent repo); Expo / React Native / TypeScript / Supabase-js (mobile repo).

## Global Constraints

- All new/changed bot copy is in Spanish, chileno-coloquial and warm in tone, without falling into caricature (spec: "dale", "al tiro", "bacán" used sparingly) — applies to Task 1 only.
- The LLM never generates free text sent directly to a client — all copy is pre-written template variants selected with `random.choice`, never live-generated (existing constraint, preserved by Task 1).
- No per-business tone/services-screen configuration is introduced — still a single seed business (YAGNI).
- Tests follow each repo's existing conventions: `Full_mascotas_demo` uses pytest + pytest-asyncio, class-based grouping, `unittest.mock`; `ultrAgenda_App` has no existing automated test suite — its tasks are verified manually, documented as such in each task's Step.
- Task 2's WhatsApp Message Template (`escalacion_agente`) must be created and submitted for approval in Meta Business Manager by the user before it will actually deliver — this is a manual step outside the codebase, called out explicitly in Task 2.

---

## Task 1: Personalidad — más variantes, tono chileno-cálido, y mensajes fijos convertidos a variantes

**Repo:** `Full_mascotas_demo`

**Files:**
- Modify: `app/agent/state.py`
- Modify: `app/agent/core.py`
- Test: `tests/test_state.py`
- Test: `tests/test_core.py`

**Interfaces:**
- Produces: three new `STATE_PROMPTS` keys — `"config_error"` (kwargs: `tenant_name`), `"faq_intro"` (kwargs: `tenant_name`), `"no_slots"` (no kwargs). Every existing `STATE_PROMPTS` key now has 4 variants instead of 1-3.
- Consumes: `ConversationStateMachine.get_prompt(state, **kwargs)` (unchanged signature) — Task's own code is the only caller of the three new keys.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_state.py (agregar al final del archivo existente)

class TestExpandedVariantsAndNewKeys:
    def test_every_collecting_and_confirming_state_has_at_least_four_variants(self):
        multi_turn_states = [
            "collecting_service", "collecting_entity", "collecting_staff",
            "collecting_datetime", "collecting_datetime_missing_time",
            "collecting_datetime_missing_date", "collecting_name", "collecting_rut",
            "collecting_phone", "collecting_email", "confirming", "scheduled",
            "cancelled", "out_of_scope",
        ]
        for state in multi_turn_states:
            assert len(STATE_PROMPTS[state]) >= 4, f"{state} has fewer than 4 variants"

    def test_config_error_variants_all_mention_configuracion(self):
        assert len(STATE_PROMPTS["config_error"]) >= 3
        for variant in STATE_PROMPTS["config_error"]:
            assert "configuraci" in variant.lower()

    def test_faq_intro_variants_all_start_with_the_expected_anchor(self):
        assert len(STATE_PROMPTS["faq_intro"]) >= 3
        for variant in STATE_PROMPTS["faq_intro"]:
            assert "ℹ️ Información" in variant.format(tenant_name="Barbería Demo")

    def test_no_slots_has_variants(self):
        assert len(STATE_PROMPTS["no_slots"]) >= 3

    def test_get_prompt_config_error_formats_with_tenant_name(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("config_error", tenant_name="Barbería Demo")
        assert "configuraci" in prompt.lower()

    def test_get_prompt_faq_intro_formats_with_tenant_name(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("faq_intro", tenant_name="Barbería Demo")
        assert "Barbería Demo" in prompt

    def test_get_prompt_no_slots_needs_no_kwargs(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("no_slots")
        assert len(prompt) > 0
```

Make sure the file's imports include `STATE_PROMPTS` and `ConversationStateMachine` (already imported at the top of `tests/test_state.py` in the existing file — verify, don't duplicate the import line).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_state.py -v -k "TestExpandedVariantsAndNewKeys"`
Expected: FAIL — `KeyError: 'config_error'` (and the others), and the "at least four variants" tests fail against the current 1-3 variant lists.

- [ ] **Step 3: Rewrite `STATE_PROMPTS` in `app/agent/state.py`**

Replace the entire `STATE_PROMPTS` dict (lines 22-110 in the current file) with:

```python
STATE_PROMPTS: dict[str, list[str]] = {
    "collecting_consent": [
        (
            "{welcome_message}\n\n"
            "Antes de continuar, necesito tu autorización para guardar tus datos "
            "personales (nombre, RUT, teléfono, correo) con el único fin de gestionar "
            "tus citas.\n\n"
            "Tus datos se almacenan cifrados y no se comparten con terceros.\n\n"
            "¿Aceptas los términos? Responde *SÍ* para continuar."
        ),
    ],
    "collecting_service": [
        "Ok, entiendo que quieres agendar 🐾 ¿Qué servicio necesitas?\n{services}",
        "¡Vamos con tu cita! 💈 ¿Qué te gustaría hacerte?\n{services}",
        "Perfecto, empecemos 🙌 ¿Cuál de estos servicios buscas?\n{services}",
        "Dale, veamos qué te hacemos 💈 ¿Cuál de estos te acomoda?\n{services}",
    ],
    "collecting_entity": [
        "Perfecto ✅ ¿Cuál es el nombre de tu {entity_label}?",
        "Genial 🐾 Cuéntame, ¿cómo se llama tu {entity_label}?",
        "Bacán 🐾 ¿Cómo se llama tu {entity_label}?",
        "Al tiro, ¿cómo se llama tu {entity_label}?",
    ],
    "collecting_staff": [
        (
            "¿Con quién prefieres tu cita? {staff_options}\n"
            "(Puedes responder \"cualquiera\" si no tienes preferencia)"
        ),
        (
            "¿Tienes preferencia de quién te atienda? {staff_options}\n"
            "(Si te da lo mismo, responde \"cualquiera\")"
        ),
        (
            "¿Con quién te acomoda? {staff_options}\n"
            "(Si es lo mismo para ti, dime \"cualquiera\")"
        ),
        (
            "¿Alguna preferencia de quién te atienda? {staff_options}\n"
            "(\"cualquiera\" si te da lo mismo, sin problema)"
        ),
    ],
    "collecting_datetime": [
        "Genial 🙌 ¿Para qué fecha y hora te gustaría la cita?\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "¡Ya casi! 📅 ¿Qué día y hora te acomoda?\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "Dale, ¿para cuándo la quieres? 📅\n(Ejemplo: viernes 20 de junio a las 15:00)",
        "Bueno, ¿qué día y hora te queda mejor? 🙌\n(Ejemplo: viernes 20 de junio a las 15:00)",
    ],
    "collecting_datetime_missing_time": [
        "Anotado, {date_display} 📅 ¿A qué hora te gustaría?",
        "Perfecto, {date_display} 🙌 ¿Como a qué hora?",
        "Dale, {date_display} ¿a qué hora te acomoda?",
        "Ya, {date_display} 📅 ¿y a qué hora?",
    ],
    "collecting_datetime_missing_date": [
        "Anotado, a las {time_display} 🕒 ¿Y para qué día?",
        "Perfecto, a las {time_display} 🙌 ¿Qué día te acomoda?",
        "Dale, a las {time_display} ¿pero qué día?",
        "Ya, a las {time_display} 🕒 ¿para cuándo?",
    ],
    "collecting_name": [
        "Ya casi terminamos 📋 ¿Cuál es tu nombre completo?",
        "Un último tramo antes de confirmar ✍️ ¿Cuál es tu nombre completo?",
        "Ya para terminar, ¿me dices tu nombre completo? 📋",
        "Nos falta poco 🙌 ¿Cuál es tu nombre completo?",
    ],
    "collecting_rut": [
        "¿Cuál es tu RUT? (formato: 12.345.678-9)",
        "Necesito tu RUT para dejar todo listo (formato: 12.345.678-9)",
        "Pásame tu RUT porfa (formato: 12.345.678-9)",
        "¿Me compartes tu RUT? (formato: 12.345.678-9)",
    ],
    "collecting_phone": [
        "¿Cuál es tu número de teléfono?",
        "¿A qué número de teléfono te podemos contactar?",
        "¿Me pasas tu número de teléfono?",
        "¿Cuál es tu celular de contacto?",
    ],
    "collecting_email": [
        "Por último, ¿cuál es tu correo electrónico?",
        "Ya casi, ¿me pasas tu correo electrónico?",
        "Última cosa, ¿cuál es tu correo?",
        "Y para cerrar, ¿tu correo electrónico?",
    ],
    "confirming": [
        (
            "Perfecto, voy a agendar lo siguiente:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Confirmas? Responde *SÍ* o *NO*."
        ),
        (
            "Antes de dejarlo agendado, revisa que esté todo bien:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Todo correcto? Responde *SÍ* o *NO*."
        ),
        (
            "Dale, esto quedaría así:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Lo dejamos así? Responde *SÍ* o *NO*."
        ),
        (
            "Ya, así quedaría tu cita:\n\n"
            "📋 Servicio: {service}\n"
            "{entity_line}"
            "👤 Con: {staff_name}\n"
            "📅 Fecha y hora: {datetime_str}\n\n"
            "¿Confirmamos? *SÍ* o *NO*."
        ),
    ],
    "scheduled": [
        "✅ ¡Tu cita está agendada! ¿Hay algo más en que pueda ayudarte?",
        "✅ ¡Listo, quedaste agendado! ¿Necesitas algo más?",
        "✅ ¡Todo listo, te esperamos! ¿Te ayudo en algo más?",
        "✅ Quedó agendado, bacán 🙌 ¿Algo más?",
    ],
    "cancelled": [
        "Tu cita ha sido cancelada. Si deseas agendar una nueva, escríbeme cuando quieras.",
        "Listo, cancelamos tu cita. Cuando quieras agendar otra, aquí estoy.",
        "Ya, quedó cancelada. Cuando quieras agendar de nuevo, me escribes.",
        "Cancelado sin problema. Aquí estoy cuando quieras agendar otra vez.",
    ],
    "out_of_scope": [
        "Solo puedo ayudarte con turnos y consultas de {tenant_name} 🙏 ¿Quieres agendar una cita o tienes una pregunta sobre nuestros servicios?",
        "Ando enfocado solo en agendamiento y consultas de {tenant_name} 😅 ¿Te ayudo a reservar o tienes una duda sobre el negocio?",
        "Eso se me escapa un poco 😅 solo manejo turnos y consultas de {tenant_name}. ¿Agendamos algo?",
        "Por acá solo agendamiento y consultas de {tenant_name} 🙏 ¿Te ayudo a reservar?",
    ],
    "config_error": [
        "Hay un problema de configuración de mi lado 🙏 Por favor contacta directamente al negocio.",
        "Tengo un problema de configuración ahora mismo 😅 Mejor contacta directo al negocio.",
        "Algo falló en mi configuración 🙏 Contacta directamente al negocio, porfa.",
    ],
    "faq_intro": [
        "ℹ️ Información de {tenant_name}\n",
        "ℹ️ Información de {tenant_name}, para que tengas todo a mano\n",
        "ℹ️ Información de {tenant_name} 🙌\n",
    ],
    "no_slots": [
        "No encontré horarios disponibles cercanos a esa fecha 😕 ¿Quieres intentar con otro día?",
        "Por esos días no tengo espacio 😕 ¿Probamos con otra fecha?",
        "No hay cupos cerca de esa fecha 😕 ¿Te acomoda otro día?",
    ],
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_state.py -v`
Expected: PASS — all existing + new tests.

- [ ] **Step 5: Write the failing test for `core.py`'s use of the new keys**

```python
# tests/test_core.py (agregar al final del archivo existente)

@pytest.mark.asyncio
async def test_faq_response_uses_faq_intro_variant():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "FAQ_QUERY"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="¿Cuál es la dirección?", tenant_bot_token="")
    await core.handle(incoming)

    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "ℹ️ Información" in sent_text
    assert FAKE_BUSINESS["name"] in sent_text


@pytest.mark.asyncio
async def test_no_slots_message_comes_from_state_prompts_variants():
    from app.agent.state import STATE_PROMPTS

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "collecting_datetime",
        "context_json": {"service": "corte clásico", "staff_id": "any"},
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    with patch("app.agent.core.find_available_slots_supabase", return_value=[]):
        incoming = IncomingMessage(
            user_id=56912345678, text="2026-08-10 10:00", tenant_bot_token="",
        )
        await core.handle(incoming)

    sent_text = mock_messenger.send_message.call_args[0][1]
    assert sent_text in STATE_PROMPTS["no_slots"]
```

- [ ] **Step 6: Run to verify it fails**

Run: `pytest tests/test_core.py -v -k "faq_intro or no_slots_message"`
Expected: FAIL — `test_faq_response_uses_faq_intro_variant` fails because `_build_faq_response` still hardcodes `"ℹ️ Información de {name}\n"` directly (this happens to pass by coincidence today — the real failure to watch for is after Step 7, where `CONFIG_ERROR_MESSAGE` is removed and any leftover reference breaks import). Confirm `test_no_slots_message_comes_from_state_prompts_variants` FAILS: current `_check_availability` returns a fixed string, not one of `STATE_PROMPTS["no_slots"]`, so the `in` check only passes by coincidence if the fixed string equals `STATE_PROMPTS["no_slots"][0]` (it does, since Step 3 copied it verbatim) — to make this test meaningful, run it with `no_slots` first entry temporarily different, or trust the assertion as a forward-compatible check and proceed; the real regression coverage comes from `test_state.py`'s variant-count tests plus this test still passing once the source of truth becomes `get_prompt`.

- [ ] **Step 7: Update `app/agent/core.py` to use the three new keys**

Remove the module-level constant (currently near the top of the file):

```python
CONFIG_ERROR_MESSAGE = (
    "Hay un problema de configuración de mi lado 🙏 Por favor contacta "
    "directamente al negocio."
)
```

Replace both call sites that referenced `CONFIG_ERROR_MESSAGE`:

```python
# En el except de get_effective_config() dentro de handle():
await self._messenger.send_message(
    incoming.user_id, self._state_machine.get_prompt("config_error", tenant_name=self._business["name"]),
)
```

```python
# En el except de parse_business_hours() dentro de _check_availability():
return self._state_machine.get_prompt("config_error", tenant_name=self._business["name"])
```

In `_check_availability`, replace:

```python
return "No encontré horarios disponibles cercanos a esa fecha 😕 ¿Quieres intentar con otro día?"
```

with:

```python
return self._state_machine.get_prompt("no_slots")
```

In `_build_faq_response`, replace the first line:

```python
lines = [f"ℹ️ Información de {self._business['name']}\n"]
```

with:

```python
lines = [self._state_machine.get_prompt("faq_intro", tenant_name=self._business["name"])]
```

- [ ] **Step 8: Run the full suite to verify everything passes**

Run: `pytest -v`
Expected: PASS — all tests, including the two new ones from Step 5 and the pre-existing `test_invalid_business_config_does_not_crash_handler` (asserts `"configuración" in sent_text.lower()`, still true for every `config_error` variant) and `test_faq_response_returns_business_info` (asserts `"ℹ️ Información" in sent_text`, still true for every `faq_intro` variant).

- [ ] **Step 9: Commit**

```bash
git add app/agent/state.py app/agent/core.py tests/test_state.py tests/test_core.py
git commit -m "feat: expand reply personality variants, chileno-warm tone, and template-ify fixed messages"
```

---

## Task 2: `WhatsAppMessenger.send_template_message`

**Repo:** `Full_mascotas_demo`

**Files:**
- Modify: `app/messaging/whatsapp.py`
- Test: `tests/test_messaging.py`

**Interfaces:**
- Produces: `WhatsAppMessenger.send_template_message(user_id: int, template_name: str, language_code: str, params: list[str]) -> None`. Used by Task 4 (`EscalationHandler`).

**Manual step (do this before or in parallel with this task, it doesn't block writing/testing the code):** in Meta Business Manager → WhatsApp Manager → your WABA → Message Templates → Create Template:
- Name: `escalacion_agente`
- Category: `Utility`
- Language: `Spanish` (`es`)
- Body: `⚠️ Atención requerida en {{1}}. Motivo: {{2}}. Revisa la conversación en la app.`
- Submit for review. Approval can take minutes to a couple of days — until approved, calls to this template will fail with a Graph API error, which Task 4's `EscalationHandler` already handles without crashing (logs a warning, doesn't re-raise).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_messaging.py (agregar al final del archivo existente)

    @pytest.mark.asyncio
    async def test_send_template_message_calls_graph_api_with_template_payload(self):
        from app.messaging.whatsapp import WhatsAppMessenger

        with patch("app.messaging.whatsapp.httpx.AsyncClient") as MockClient:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.post = AsyncMock(return_value=MagicMock(status_code=200, raise_for_status=MagicMock()))
            MockClient.return_value = mock_client

            messenger = WhatsAppMessenger(access_token="fake_token", phone_number_id="123456")
            await messenger.send_template_message(
                user_id=56987654321,
                template_name="escalacion_agente",
                language_code="es",
                params=["Barbería Demo", "El cliente solicitó hablar con una persona"],
            )

            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "123456/messages" in call_args[0][0]
            sent_json = call_args[1]["json"]
            assert sent_json["to"] == "56987654321"
            assert sent_json["type"] == "template"
            assert sent_json["template"]["name"] == "escalacion_agente"
            assert sent_json["template"]["language"]["code"] == "es"
            component = sent_json["template"]["components"][0]
            assert component["type"] == "body"
            assert component["parameters"] == [
                {"type": "text", "text": "Barbería Demo"},
                {"type": "text", "text": "El cliente solicitó hablar con una persona"},
            ]
```

This new test method must be added inside the existing `class TestWhatsAppMessenger:` block (same indentation as the other `async def test_...` methods in that class) — do not create a new top-level class.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_messaging.py -v -k send_template_message`
Expected: FAIL — `AttributeError: 'WhatsAppMessenger' object has no attribute 'send_template_message'`.

- [ ] **Step 3: Implement `send_template_message`**

Add to `app/messaging/whatsapp.py`, inside the `WhatsAppMessenger` class, right after `send_message`:

```python
    async def send_template_message(
        self, user_id: int, template_name: str, language_code: str, params: list[str],
    ) -> None:
        """Envía un WhatsApp Message Template (HSM) — el único tipo de mensaje
        que Meta permite iniciar fuera de la ventana de 24h de sesión con el
        destinatario. `params` se mapean en orden a las variables {{1}}, {{2}}, ...
        del body del template, tal como fue aprobado en Meta Business Manager."""
        url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": str(user_id),
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in params],
                    }
                ],
            },
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_messaging.py -v`
Expected: PASS — all tests (Telegram + WhatsApp, including the new one).

- [ ] **Step 5: Commit**

```bash
git add app/messaging/whatsapp.py tests/test_messaging.py
git commit -m "feat: add WhatsApp Message Template support to WhatsAppMessenger"
```

---

## Task 3: Configuración del template de escalación

**Repo:** `Full_mascotas_demo`

**Files:**
- Modify: `config/settings.py`
- Modify: `.env.example`
- Modify: `tests/conftest.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Produces: `Settings.whatsapp_escalation_template_name: str = "escalacion_agente"`, `Settings.whatsapp_escalation_template_lang: str = "es"` (both with defaults — existing `.env` files without these vars keep working). Consumed by Task 4.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_settings.py (agregar al final del archivo existente)

def test_settings_has_escalation_template_defaults():
    s = Settings()
    assert s.whatsapp_escalation_template_name == "escalacion_agente"
    assert s.whatsapp_escalation_template_lang == "es"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_settings.py -v -k escalation_template`
Expected: FAIL — `AttributeError` or `ValidationError`, the fields don't exist yet.

- [ ] **Step 3: Add the fields to `config/settings.py`**

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    telegram_bot_token: str = ""
    telegram_secret_token: str = ""
    whatsapp_business_id: str
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_app_secret: str
    whatsapp_verify_token: str
    whatsapp_escalation_template_name: str = "escalacion_agente"
    whatsapp_escalation_template_lang: str = "es"
    supabase_url: str
    supabase_key: str
    fernet_encryption_key: str
    ngrok_auth_token: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    rate_limit_per_minute: int = 10
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_settings.py -v`
Expected: PASS.

- [ ] **Step 5: Document the new (optional) vars in `.env.example`**

Add these two lines to `.env.example`, near the other `WHATSAPP_*` entries:

```
WHATSAPP_ESCALATION_TEMPLATE_NAME=escalacion_agente
WHATSAPP_ESCALATION_TEMPLATE_LANG=es
```

- [ ] **Step 6: Commit**

```bash
git add config/settings.py .env.example tests/test_settings.py
git commit -m "feat: add configurable WhatsApp escalation template name/language"
```

---

## Task 4: `EscalationHandler` usa el template para el DM al dueño

**Repo:** `Full_mascotas_demo`

**Files:**
- Modify: `app/agent/escalation.py`
- Modify: `app/agent/core.py` (solo el punto donde se instancia `EscalationHandler`)
- Test: `tests/test_escalation.py` (nuevo)

**Interfaces:**
- Consumes: `WhatsAppMessenger.send_template_message(...)` (Task 2), `Settings.whatsapp_escalation_template_name`/`whatsapp_escalation_template_lang` (Task 3).
- Produces: `EscalationHandler.__init__` gains two new required constructor params — `template_name: str`, `template_lang: str`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_escalation.py
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from app.agent.escalation import EscalationHandler


def make_handler(messenger):
    booking = MagicMock()
    return EscalationHandler(
        messenger=messenger, booking=booking, template_name="escalacion_agente", template_lang="es",
    ), booking


class TestEscalationHandler:
    @pytest.mark.asyncio
    async def test_escalate_sends_template_to_owner_with_business_name_and_reason(self):
        mock_messenger = AsyncMock()
        handler, booking = make_handler(mock_messenger)

        await handler.escalate(
            business_id="biz-1",
            client_user_id=56912345678,
            escalation_contact="+56987654321",
            reason="El cliente solicitó hablar con una persona",
            conversation_summary="Estado: confirming\nContexto: {}",
            business_name="Barbería Demo",
        )

        mock_messenger.send_template_message.assert_called_once_with(
            56987654321,
            template_name="escalacion_agente",
            language_code="es",
            params=["Barbería Demo", "El cliente solicitó hablar con una persona"],
        )
        booking.create_escalation_notification.assert_called_once_with("biz-1", "El cliente solicitó hablar con una persona")

    @pytest.mark.asyncio
    async def test_escalate_still_notifies_client_even_if_no_escalation_contact(self):
        mock_messenger = AsyncMock()
        handler, booking = make_handler(mock_messenger)

        await handler.escalate(
            business_id="biz-1",
            client_user_id=56912345678,
            escalation_contact="",
            reason="motivo",
            conversation_summary="resumen",
            business_name="Barbería Demo",
        )

        mock_messenger.send_message.assert_called_once()
        mock_messenger.send_template_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_escalate_template_failure_does_not_raise_or_block_client_message(self):
        mock_messenger = AsyncMock()
        mock_messenger.send_template_message = AsyncMock(side_effect=Exception("template not approved yet"))
        handler, booking = make_handler(mock_messenger)

        await handler.escalate(
            business_id="biz-1",
            client_user_id=56912345678,
            escalation_contact="+56987654321",
            reason="motivo",
            conversation_summary="resumen",
            business_name="Barbería Demo",
        )  # no debe lanzar

        mock_messenger.send_message.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_escalation.py -v`
Expected: FAIL — `TypeError: EscalationHandler.__init__() got an unexpected keyword argument 'template_name'` (constructor doesn't accept it yet), and `escalate()` doesn't accept `business_name` yet.

- [ ] **Step 3: Rewrite `app/agent/escalation.py`**

```python
import logging

from app.messaging.base import BaseMessenger
from app.booking import BookingRepository

logger = logging.getLogger(__name__)


class EscalationHandler:
    def __init__(self, messenger: BaseMessenger, booking: BookingRepository, template_name: str, template_lang: str):
        self._messenger = messenger
        self._booking = booking
        self._template_name = template_name
        self._template_lang = template_lang

    async def escalate(
        self,
        business_id: str,
        client_user_id: int,
        escalation_contact: str,
        reason: str,
        conversation_summary: str,
        business_name: str,
    ) -> None:
        self._booking.create_escalation_notification(business_id, reason)

        await self._messenger.send_message(
            client_user_id,
            "Te voy a conectar con nuestro equipo 🙏 En breve alguien te contactará.",
        )

        if escalation_contact and escalation_contact.lstrip("+").isdigit():
            # WhatsApp rechaza texto libre fuera de la ventana de 24h. Se usa un
            # Message Template (aprobado en Meta Business Manager) para que el
            # aviso llegue siempre, sin importar si el dueño le escribió al bot
            # recientemente. Si el DM falla (template no aprobado aún, u otro
            # error de Meta), la fila en `notifications` (creada arriba) sigue
            # siendo la fuente de verdad que muestra la app móvil: no se debe
            # romper el flujo del cliente ni provocar un reintento del webhook.
            try:
                await self._messenger.send_template_message(
                    int(escalation_contact.lstrip("+")),
                    template_name=self._template_name,
                    language_code=self._template_lang,
                    params=[business_name, reason],
                )
            except Exception:
                logger.warning(
                    "No se pudo notificar por WhatsApp al contacto de escalación",
                    exc_info=True,
                )
```

- [ ] **Step 4: Update the two call sites in `app/agent/core.py`**

`EscalationHandler` is constructed once in `AgentCore.__init__`:

```python
self._escalation = EscalationHandler(messenger, self._booking)
```

replace with:

```python
settings = get_settings()
self._escalation = EscalationHandler(
    messenger, self._booking,
    template_name=settings.whatsapp_escalation_template_name,
    template_lang=settings.whatsapp_escalation_template_lang,
)
```

Add `from config.settings import get_settings` to the top of `app/agent/core.py` if not already imported (check the existing import block first — it is not imported there today).

Both call sites of `self._escalation.escalate(...)` inside `handle()` (one for `Intent.HUMAN_ESCALATION`, one in the retry-exhausted branch) pass keyword arguments already (`business_id=...`, `client_user_id=...`, etc.) — add `business_name=self._business["name"]` to both calls.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_escalation.py tests/test_core.py -v`
Expected: PASS. Check specifically that `test_agent_escalates_via_notification_not_dedicated_table` (existing test in `test_core.py`) still passes — it mocks `self._messenger` as a whole `AsyncMock`, so the new `send_template_message` call is auto-mocked and won't raise; only the assertion on `create_escalation_notification` needs to keep holding.

Run: `pytest -v` (full suite)
Expected: PASS — no regressions elsewhere.

- [ ] **Step 6: Commit**

```bash
git add app/agent/escalation.py app/agent/core.py tests/test_escalation.py
git commit -m "feat: use WhatsApp Message Template for owner escalation DM"
```

---

## Task 5: Migración — política RLS de `update` para `businesses`

**Repo:** `ultrAgenda_App`

**Files:**
- Create: `supabase/migrations/0009_businesses_owner_update.sql`

**Interfaces:**
- Produces: RLS policy `"owner updates own business"` on `businesses`, scoped to `role = 'owner'` staff of that business.

- [ ] **Step 1: Write the migration**

```sql
-- supabase/migrations/0009_businesses_owner_update.sql

-- Permite que el dueño (staff.role = 'owner') actualice los datos de su
-- propio negocio — necesario para que la pantalla de gestión de servicios
-- (config_json.services) pueda guardar cambios. Antes de esta migración
-- `businesses` solo tenía política de `select`.
create policy "owner updates own business" on businesses for update
  using (
    id = auth_business_id()
    and exists (
      select 1 from staff
      where staff.business_id = businesses.id
        and staff.user_id = auth.uid()
        and staff.role = 'owner'
    )
  );
```

- [ ] **Step 2: Aplicar la migración**

Run (mismo Personal Access Token de Supabase de tareas anteriores, project ref `stvdxvegdnqorhkhwefh`):
```bash
SUPABASE_ACCESS_TOKEN=<token> npx supabase db push
```
Expected: la migración `0009_businesses_owner_update.sql` se aplica sin errores.

- [ ] **Step 3: Verificar la política**

Run (vía Management API o `npx supabase db query --linked`):
```sql
select policyname, cmd, qual from pg_policies where tablename = 'businesses';
```
Expected: aparece `"owner updates own business"` con `cmd = 'UPDATE'`, junto a la política `"staff reads own business"` ya existente.

**Commit (pedir confirmación al usuario antes de ejecutar, indicando exactamente estos archivos y este mensaje):**
```bash
git add supabase/migrations/0009_businesses_owner_update.sql
git commit -m "feat: allow business owner to update their own business row (services/pricing screen)"
```

---

## Task 6: Pantalla de gestión de servicios y precios

**Repo:** `ultrAgenda_App`

**Files:**
- Create: `app/(tabs)/profile/services.tsx`
- Modify: `app/(tabs)/profile/index.tsx`

**Interfaces:**
- Consumes: `useCurrentStaff()` (`lib/staff.ts`, unchanged — returns `{ staff, loading }` with `staff.business_id`/`staff.role`), `supabase` client (`lib/supabase.ts`, unchanged).
- Produces: route `/(tabs)/profile/services`, navigated to from a new button in `profile/index.tsx` visible only when `staff.role === 'owner'`.

This repo has no automated test suite (confirmed: `ultrAgenda_App` has no `__tests__`/`*.test.tsx` files today) — this task is verified manually per its own Step, matching the rest of the codebase's practice.

- [ ] **Step 1: Add the "Servicios y precios" entry point to `profile/index.tsx`**

Current file:

```tsx
import { View, Text, Pressable } from 'react-native';
import { useAuth } from '../../../lib/auth-context';
import { useCurrentStaff } from '../../../lib/staff';

export default function ProfileScreen() {
  const { signOut } = useAuth();
  const { staff, loading } = useCurrentStaff();

  return (
    <View className="flex-1 pt-14 px-6 bg-white">
      <Text className="text-2xl font-bold mb-4">Perfil</Text>
      {!loading && staff && (
        <>
          <Text className="text-gray-700">{staff.full_name}</Text>
          <Text className="text-gray-400 mb-6">{staff.role === 'owner' ? 'Dueño' : 'Barbero'}</Text>
        </>
      )}
      <Pressable className="border border-red-500 rounded-lg py-3 items-center" onPress={signOut}>
        <Text className="text-red-500 font-semibold">Cerrar sesión</Text>
      </Pressable>
    </View>
  );
}
```

Replace with:

```tsx
import { View, Text, Pressable } from 'react-native';
import { router } from 'expo-router';
import { useAuth } from '../../../lib/auth-context';
import { useCurrentStaff } from '../../../lib/staff';

export default function ProfileScreen() {
  const { signOut } = useAuth();
  const { staff, loading } = useCurrentStaff();

  return (
    <View className="flex-1 pt-14 px-6 bg-white">
      <Text className="text-2xl font-bold mb-4">Perfil</Text>
      {!loading && staff && (
        <>
          <Text className="text-gray-700">{staff.full_name}</Text>
          <Text className="text-gray-400 mb-6">{staff.role === 'owner' ? 'Dueño' : 'Barbero'}</Text>
        </>
      )}
      {!loading && staff?.role === 'owner' && (
        <Pressable
          className="border border-gray-300 rounded-lg py-3 items-center mb-4"
          onPress={() => router.push('/(tabs)/profile/services')}
        >
          <Text className="text-gray-700 font-semibold">Servicios y precios</Text>
        </Pressable>
      )}
      <Pressable className="border border-red-500 rounded-lg py-3 items-center" onPress={signOut}>
        <Text className="text-red-500 font-semibold">Cerrar sesión</Text>
      </Pressable>
    </View>
  );
}
```

- [ ] **Step 2: Create `app/(tabs)/profile/services.tsx`**

```tsx
import { useEffect, useState } from 'react';
import { View, Text, TextInput, Pressable, FlatList, Alert } from 'react-native';
import { useCurrentStaff } from '../../../lib/staff';
import { supabase } from '../../../lib/supabase';

type Service = { name: string; price: number; duration_minutes: number };

export default function ServicesScreen() {
  const { staff, loading: staffLoading } = useCurrentStaff();
  const [services, setServices] = useState<Service[]>([]);
  const [configJson, setConfigJson] = useState<Record<string, unknown>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [newName, setNewName] = useState('');
  const [newPrice, setNewPrice] = useState('');
  const [newDuration, setNewDuration] = useState('');

  useEffect(() => {
    if (!staff?.business_id) return;
    setLoading(true);
    supabase
      .from('businesses')
      .select('config_json')
      .eq('id', staff.business_id)
      .single()
      .then(({ data }) => {
        const config = (data?.config_json as Record<string, unknown>) ?? {};
        setConfigJson(config);
        setServices((config.services as Service[]) ?? []);
        setLoading(false);
      });
  }, [staff?.business_id]);

  async function persist(nextServices: Service[]) {
    if (!staff?.business_id) return;
    setSaving(true);
    const nextConfig = { ...configJson, services: nextServices };
    const { error } = await supabase
      .from('businesses')
      .update({ config_json: nextConfig })
      .eq('id', staff.business_id);
    setSaving(false);
    if (error) {
      Alert.alert('Error', 'No se pudo guardar: ' + error.message);
      return;
    }
    setConfigJson(nextConfig);
    setServices(nextServices);
  }

  function updateField(index: number, field: keyof Service, value: string) {
    const next = [...services];
    if (field === 'name') {
      next[index] = { ...next[index], name: value };
    } else {
      const parsed = Number(value);
      next[index] = { ...next[index], [field]: Number.isFinite(parsed) ? parsed : 0 };
    }
    setServices(next);
  }

  function removeService(index: number) {
    persist(services.filter((_, i) => i !== index));
  }

  function addService() {
    const price = Number(newPrice);
    const duration = Number(newDuration);
    if (!newName.trim() || !Number.isFinite(price) || price <= 0 || !Number.isFinite(duration) || duration <= 0) {
      Alert.alert('Datos inválidos', 'Nombre, precio y duración deben ser válidos y mayores a cero.');
      return;
    }
    const next = [...services, { name: newName.trim(), price, duration_minutes: duration }];
    setNewName('');
    setNewPrice('');
    setNewDuration('');
    persist(next);
  }

  if (staffLoading || loading) {
    return (
      <View className="flex-1 pt-14 px-6 bg-white">
        <Text>Cargando...</Text>
      </View>
    );
  }

  return (
    <View className="flex-1 pt-14 px-6 bg-white">
      <Text className="text-2xl font-bold mb-4">Servicios y precios</Text>
      <FlatList
        data={services}
        keyExtractor={(item, index) => `${item.name}-${index}`}
        renderItem={({ item, index }) => (
          <View className="flex-row items-center mb-3 gap-2">
            <TextInput
              className="flex-1 border border-gray-300 rounded-lg px-3 py-2"
              value={item.name}
              onChangeText={(v) => updateField(index, 'name', v)}
              onEndEditing={() => persist(services)}
            />
            <TextInput
              className="w-20 border border-gray-300 rounded-lg px-3 py-2"
              value={String(item.price)}
              keyboardType="numeric"
              onChangeText={(v) => updateField(index, 'price', v)}
              onEndEditing={() => persist(services)}
            />
            <TextInput
              className="w-16 border border-gray-300 rounded-lg px-3 py-2"
              value={String(item.duration_minutes)}
              keyboardType="numeric"
              onChangeText={(v) => updateField(index, 'duration_minutes', v)}
              onEndEditing={() => persist(services)}
            />
            <Pressable onPress={() => removeService(index)}>
              <Text className="text-red-500 font-bold">✕</Text>
            </Pressable>
          </View>
        )}
        ListEmptyComponent={<Text className="text-gray-400 mb-4">Sin servicios configurados</Text>}
      />
      <View className="border-t border-gray-200 pt-4 mt-2">
        <Text className="text-gray-700 font-semibold mb-2">Agregar servicio</Text>
        <TextInput
          className="border border-gray-300 rounded-lg px-3 py-2 mb-2"
          placeholder="Nombre"
          value={newName}
          onChangeText={setNewName}
        />
        <View className="flex-row gap-2 mb-2">
          <TextInput
            className="flex-1 border border-gray-300 rounded-lg px-3 py-2"
            placeholder="Precio"
            keyboardType="numeric"
            value={newPrice}
            onChangeText={setNewPrice}
          />
          <TextInput
            className="flex-1 border border-gray-300 rounded-lg px-3 py-2"
            placeholder="Duración (min)"
            keyboardType="numeric"
            value={newDuration}
            onChangeText={setNewDuration}
          />
        </View>
        <Pressable
          className="bg-black rounded-lg py-3 items-center"
          onPress={addService}
          disabled={saving}
        >
          <Text className="text-white font-semibold">{saving ? 'Guardando...' : 'Agregar'}</Text>
        </Pressable>
      </View>
    </View>
  );
}
```

- [ ] **Step 3: Verificación manual**

Levantar la app (`npx expo start`), entrar con el usuario dueño (`testultragenda@ownerultra.com`, vinculado a Carla Fuentes), ir a Perfil → "Servicios y precios". Confirmar:
1. Los 4 servicios seedeados aparecen con sus precios/duraciones actuales.
2. Editar el precio de uno y confirmar (salir del campo) que se guarda — recargar la pantalla y verificar que persiste.
3. Agregar un servicio nuevo, confirmar que aparece en la lista y en Supabase Studio (`businesses.config_json.services`).
4. Eliminar un servicio, confirmar que desaparece y se refleja en Supabase.
5. Entrar con el usuario barbero (Diego, sin cuenta vinculada hoy — si no tiene login propio, omitir este caso y solo confirmar en código que el botón está condicionado a `staff.role === 'owner'`).
6. Agendar una cita nueva por WhatsApp con el precio recién editado y confirmar que el agente usa el precio actualizado (relee `businesses.config_json` en cada `handle()`, sin caché — no requiere reiniciar el agente).

**Commit (pedir confirmación al usuario antes de ejecutar, indicando exactamente estos archivos y este mensaje):**
```bash
git add "app/(tabs)/profile/services.tsx" "app/(tabs)/profile/index.tsx"
git commit -m "feat: add owner-only services and pricing management screen"
```

---

## Task 7: Generalizar `useAppointmentsToday` a `useAppointments(range, staffId?)`

**Repo:** `ultrAgenda_App`

**Files:**
- Modify: `lib/appointments.ts`

**Interfaces:**
- Produces: `useAppointments(range: 'today' | 'week', staffId?: string) -> { appointments: Appointment[], loading: boolean, refetch: () => void }`. Replaces `useAppointmentsToday` (renamed — Task 8 is its only caller in this codebase, updated in the same PR).
- Consumes: `supabase` client (unchanged), `Appointment` type (unchanged).

- [ ] **Step 1: Rewrite `lib/appointments.ts`**

```typescript
import { useCallback, useEffect, useState } from 'react';
import { supabase } from './supabase';

export type Appointment = {
  id: string;
  service_name: string;
  starts_at: string;
  status: 'confirmed' | 'cancelled' | 'completed' | 'no_show';
  client: { full_name: string };
  staff: { full_name: string };
};

export type AppointmentsRange = 'today' | 'week';

function rangeBounds(range: AppointmentsRange): { start: Date; end: Date } {
  const now = new Date();

  if (range === 'today') {
    const start = new Date(now);
    start.setHours(0, 0, 0, 0);
    const end = new Date(now);
    end.setHours(23, 59, 59, 999);
    return { start, end };
  }

  // 'week': lunes 00:00:00 a domingo 23:59:59.999, hora local del dispositivo.
  const dayOfWeek = now.getDay(); // 0 = domingo, 1 = lunes, ..., 6 = sábado
  const daysSinceMonday = dayOfWeek === 0 ? 6 : dayOfWeek - 1;

  const start = new Date(now);
  start.setDate(now.getDate() - daysSinceMonday);
  start.setHours(0, 0, 0, 0);

  const end = new Date(start);
  end.setDate(start.getDate() + 6);
  end.setHours(23, 59, 59, 999);

  return { start, end };
}

export function useAppointments(range: AppointmentsRange, staffId?: string) {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchAppointments = useCallback(async () => {
    setLoading(true);
    const { start, end } = rangeBounds(range);

    let query = supabase
      .from('appointments')
      .select('id, service_name, starts_at, status, client:clients(full_name), staff:staff(full_name)')
      .gte('starts_at', start.toISOString())
      .lte('starts_at', end.toISOString());

    if (staffId) query = query.eq('staff_id', staffId);

    const { data, error } = await query.order('starts_at', { ascending: true });
    if (!error && data) setAppointments(data as unknown as Appointment[]);
    setLoading(false);
  }, [range, staffId]);

  useEffect(() => {
    fetchAppointments();
  }, [fetchAppointments]);

  useEffect(() => {
    const channel = supabase
      .channel('appointments-changes')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'appointments' }, () => {
        fetchAppointments();
      })
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
    };
  }, [fetchAppointments]);

  return { appointments, loading, refetch: fetchAppointments };
}

export async function updateAppointmentStatus(id: string, status: Appointment['status']) {
  const { error } = await supabase.from('appointments').update({ status }).eq('id', id);
  return { error: error?.message ?? null };
}
```

- [ ] **Step 2: Verificación manual del cálculo de rango**

No hay suite de tests automatizada en este repo (confirmado: sin `__tests__`/`*.test.ts`). Verificar manualmente antes de continuar a la Task 8: agregar temporalmente un `console.log(rangeBounds('week'))` en un componente ya montado (o probar en un REPL de Node con las funciones copiadas), confirmar que para un `now` de miércoles, `start` cae en el lunes de esa semana a las 00:00:00.000 y `end` en el domingo a las 23:59:59.999. Quitar el `console.log` antes de continuar.

**Commit (pedir confirmación al usuario antes de ejecutar, indicando exactamente estos archivos y este mensaje):**
```bash
git add lib/appointments.ts
git commit -m "feat: generalize appointments hook to support a week range"
```

---

## Task 8: Selector Hoy/Semana en la Agenda

**Repo:** `ultrAgenda_App`

**Files:**
- Modify: `app/(tabs)/agenda/index.tsx`

**Interfaces:**
- Consumes: `useAppointments(range, staffId?)` (Task 7), `AppointmentCard` component (unchanged).

- [ ] **Step 1: Rewrite `app/(tabs)/agenda/index.tsx`**

```tsx
import { useMemo, useState } from 'react';
import { FlatList, Pressable, RefreshControl, Text, View } from 'react-native';
import { router } from 'expo-router';
import { useAppointments, type Appointment, type AppointmentsRange } from '../../../lib/appointments';
import { AppointmentCard } from '../../../components/AppointmentCard';

function dayLabel(isoDate: string): string {
  const date = new Date(isoDate);
  return date.toLocaleDateString('es-CL', { weekday: 'long', day: 'numeric', month: 'short' });
}

type ListRow = { type: 'header'; label: string } | { type: 'appointment'; appointment: Appointment };

function groupByDay(appointments: Appointment[]): ListRow[] {
  const rows: ListRow[] = [];
  let lastDay = '';
  for (const appointment of appointments) {
    const day = appointment.starts_at.slice(0, 10);
    if (day !== lastDay) {
      rows.push({ type: 'header', label: dayLabel(appointment.starts_at) });
      lastDay = day;
    }
    rows.push({ type: 'appointment', appointment });
  }
  return rows;
}

export default function AgendaScreen() {
  const [range, setRange] = useState<AppointmentsRange>('today');
  const { appointments, loading, refetch } = useAppointments(range);

  const rows = useMemo(
    () => (range === 'week' ? groupByDay(appointments) : appointments.map((a) => ({ type: 'appointment' as const, appointment: a }))),
    [range, appointments],
  );

  return (
    <View className="flex-1 pt-14 px-4 bg-white">
      <Text className="text-2xl font-bold mb-4">Agenda</Text>
      <View className="flex-row mb-4 gap-2">
        <Pressable
          className={`flex-1 rounded-lg py-2 items-center border ${range === 'today' ? 'bg-black border-black' : 'border-gray-300'}`}
          onPress={() => setRange('today')}
        >
          <Text className={range === 'today' ? 'text-white font-semibold' : 'text-gray-700'}>Hoy</Text>
        </Pressable>
        <Pressable
          className={`flex-1 rounded-lg py-2 items-center border ${range === 'week' ? 'bg-black border-black' : 'border-gray-300'}`}
          onPress={() => setRange('week')}
        >
          <Text className={range === 'week' ? 'text-white font-semibold' : 'text-gray-700'}>Semana</Text>
        </Pressable>
      </View>
      <FlatList
        data={rows}
        keyExtractor={(row, index) => (row.type === 'header' ? `header-${row.label}-${index}` : row.appointment.id)}
        refreshControl={<RefreshControl refreshing={loading} onRefresh={refetch} />}
        renderItem={({ item }) =>
          item.type === 'header' ? (
            <Text className="text-gray-500 font-semibold mt-4 mb-2 capitalize">{item.label}</Text>
          ) : (
            <Pressable onPress={() => router.push(`/(tabs)/agenda/${item.appointment.id}`)}>
              <AppointmentCard appointment={item.appointment} />
            </Pressable>
          )
        }
        ListEmptyComponent={
          !loading ? (
            <Text className="text-gray-400 text-center mt-8">
              {range === 'today' ? 'Sin citas hoy' : 'Sin citas esta semana'}
            </Text>
          ) : null
        }
      />
    </View>
  );
}
```

- [ ] **Step 2: Verificación manual**

Levantar la app, ir a la pestaña Agenda. Confirmar:
1. Con "Hoy" seleccionado (default), el comportamiento es idéntico al actual — mismas citas de hoy, sin encabezados de fecha.
2. Al tocar "Semana", aparecen las citas de la semana actual (lunes a domingo) agrupadas por día, con un encabezado legible en español (ej. "miércoles, 6 ago") antes de cada grupo.
3. Crear una cita de prueba por WhatsApp para un día distinto de hoy pero dentro de esta semana, confirmar que aparece en la vista "Semana" sin recargar la app (la suscripción realtime ya dispara `refetch`).
4. Tocar una cita en la vista semana navega al detalle igual que en "Hoy".

**Commit (pedir confirmación al usuario antes de ejecutar, indicando exactamente estos archivos y este mensaje):**
```bash
git add "app/(tabs)/agenda/index.tsx"
git commit -m "feat: add Today/Week selector to the Agenda screen"
```

---

## Verificación end-to-end (tras completar todas las tareas)

1. `Full_mascotas_demo`: `pytest -v` — toda la suite pasa (Tasks 1-4).
2. Confirmar en Meta Business Manager que el template `escalacion_agente` fue aprobado; si no, provocar una escalación de prueba y confirmar en los logs que falla silenciosamente (warning, sin 500) y que la fila en `notifications` sigue creándose.
3. Provocar una escalación real (mensaje "quiero hablar con una persona") y, con el template aprobado, confirmar que el DM llega al WhatsApp del dueño con el texto correcto.
4. Mandar 4-5 mensajes seguidos que toquen el mismo estado (ej. reiniciar el flujo varias veces y llegar a `collecting_service` cada vez) y confirmar variedad de tono perceptible, sin ISO ni formato robótico.
5. `ultrAgenda_App`: aplicar la migración 0009, confirmar en Supabase Studio que la política de `update` existe.
6. Entrar como dueño, editar un precio desde "Servicios y precios", agendar una cita de prueba por WhatsApp para ese servicio, confirmar que el precio en `appointments.price` coincide con el editado.
7. Confirmar la vista "Semana" de la Agenda muestra citas de otros días de la semana actual, agrupadas correctamente.
