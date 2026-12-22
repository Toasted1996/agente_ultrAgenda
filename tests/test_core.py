import pytest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import AsyncMock, MagicMock, patch
from app.agent.core import AgentCore
from app.messaging.base import IncomingMessage
from app.llm.base import LLMResponse

FAKE_BUSINESS = {
    "id": "biz-uuid-123",
    "name": "Barbería Demo",
    "niche": "barbershop",
    "timezone": "America/Santiago",
    "config_json": {
        "escalation_contact": "56987654321",
        "hours": "Lun-Sáb 09:00-19:00",
        "services": [{"name": "corte clásico", "price": 8000, "duration_minutes": 45}],
    },
}

FAKE_CLIENT = {
    "id": "client-uuid-456",
    "business_id": "biz-uuid-123",
    "full_name": "María",
    "consent_accepted_at": "2026-06-14T10:00:00",
}

FAKE_CONVERSATION = {
    "id": "conv-uuid-789",
    "business_id": "biz-uuid-123",
    "client_id": "client-uuid-456",
    "state": "idle",
    "context_json": {},
}

FAKE_STAFF = [
    {"id": "staff-1", "full_name": "Carla Fuentes", "role": "owner"},
    {"id": "staff-2", "full_name": "Diego Soto", "role": "barber"},
]


def make_core_with_mocked_booking(llm, messenger, conversation_override=None):
    mock_booking = MagicMock()
    mock_booking.get_or_create_client.return_value = FAKE_CLIENT
    mock_booking.get_or_create_conversation.return_value = conversation_override or FAKE_CONVERSATION
    mock_booking.list_staff.return_value = FAKE_STAFF

    with patch("app.agent.core.BookingRepository", return_value=mock_booking):
        core = AgentCore(llm=llm, messenger=messenger, business=FAKE_BUSINESS)
    return core, mock_booking


@pytest.mark.asyncio
async def test_agent_sends_message_to_registered_client():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "GREETING"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="Hola", tenant_bot_token="")
    await core.handle(incoming)

    mock_messenger.send_message.assert_called_once()


@pytest.mark.asyncio
async def test_agent_escalates_via_notification_not_dedicated_table():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "HUMAN_ESCALATION"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="Quiero hablar con alguien", tenant_bot_token="")
    await core.handle(incoming)

    booking.create_escalation_notification.assert_called_once()
    call_kwargs = booking.create_escalation_notification.call_args
    assert call_kwargs[0][0] == "biz-uuid-123"  # business_id
    assert mock_messenger.send_message.call_count >= 1


@pytest.mark.asyncio
async def test_collecting_staff_state_matches_named_staff():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {**FAKE_CONVERSATION, "state": "collecting_staff", "context_json": {"service": "corte clásico"}}
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="Con Carla por favor", tenant_bot_token="")
    await core.handle(incoming)

    update_call = booking.update_conversation.call_args
    saved_context = update_call[0][2]
    assert saved_context["staff_id"] == "staff-1"


@pytest.mark.asyncio
async def test_collecting_staff_state_defaults_to_any_when_unmatched():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {**FAKE_CONVERSATION, "state": "collecting_staff", "context_json": {"service": "corte clásico"}}
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="cualquiera está bien", tenant_bot_token="")
    await core.handle(incoming)

    update_call = booking.update_conversation.call_args
    saved_context = update_call[0][2]
    assert saved_context["staff_id"] == "any"


@pytest.mark.asyncio
async def test_confirming_yes_creates_real_appointment():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "staff-2",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    booking.create_appointment.return_value = {"id": "appt-new", "status": "confirmed"}

    incoming = IncomingMessage(user_id=56912345678, text="sí", tenant_bot_token="")
    await core.handle(incoming)

    booking.create_appointment.assert_called_once()
    call_kwargs = booking.create_appointment.call_args.kwargs
    assert call_kwargs["business_id"] == "biz-uuid-123"
    assert call_kwargs["staff_id"] == "staff-2"
    assert call_kwargs["client_id"] == "client-uuid-456"
    assert call_kwargs["service_name"] == "corte clásico"
    assert call_kwargs["price"] == 8000
    assert call_kwargs["duration_minutes"] == 45
    expected_start = datetime(2026, 8, 3, 15, 0, tzinfo=ZoneInfo("America/Santiago"))
    assert call_kwargs["starts_at"] == expected_start


@pytest.mark.asyncio
async def test_confirming_yes_schedules_reminders_for_new_appointment():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "staff-2",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    booking.create_appointment.return_value = {"id": "appt-new", "status": "confirmed"}

    with patch("app.agent.core.ReminderScheduler") as MockScheduler:
        incoming = IncomingMessage(user_id=56912345678, text="sí", tenant_bot_token="")
        await core.handle(incoming)

        MockScheduler.assert_called_once_with(
            db=booking._db, cipher=booking._cipher, whatsapp_access_token="test_wa_token",
        )
        MockScheduler.return_value.schedule.assert_called_once()
        schedule_kwargs = MockScheduler.return_value.schedule.call_args.kwargs
        assert schedule_kwargs["business_id"] == "biz-uuid-123"
        assert schedule_kwargs["appointment_id"] == "appt-new"
        assert schedule_kwargs["client_id"] == "client-uuid-456"
        assert schedule_kwargs["business_name"] == "Barbería Demo"
        assert schedule_kwargs["service"] == "corte clásico"


@pytest.mark.asyncio
async def test_confirming_yes_appointment_creation_failure_does_not_crash():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "staff-2",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    booking.create_appointment.side_effect = Exception("db timeout")

    incoming = IncomingMessage(user_id=56912345678, text="sí", tenant_bot_token="")
    await core.handle(incoming)  # no debe lanzar

    mock_messenger.send_message.assert_called_once()
    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "problema" in sent_text.lower()


@pytest.mark.asyncio
async def test_confirming_with_any_staff_does_not_double_book_taken_slot():
    """staff_id == 'any' resuelto recién al confirmar: el slot debe revalidarse
    antes de insertar, si no queda libre no se crea la cita."""
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "any",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    with patch("app.agent.core.find_available_slots_supabase", return_value=[]):
        incoming = IncomingMessage(user_id=56912345678, text="sí", tenant_bot_token="")
        await core.handle(incoming)

    booking.create_appointment.assert_not_called()
    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "horario" in sent_text.lower()
    assert booking.update_conversation.call_args[0][1] == "collecting_datetime"


@pytest.mark.asyncio
async def test_sensitive_fields_never_persisted_in_plaintext():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}),
        LLMResponse(
            content='{"date_str": null, "time_str": null, "service": null, "pet_name": null,'
                    ' "rut": "12.345.678-5", "phone": "+56911112222",'
                    ' "email": "maria@example.com", "name": null, "reason": null}',
            raw={},
        ),
    ])
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "collecting_rut",
        "context_json": {"service": "corte clásico", "staff_id": "staff-2", "datetime_str": "2026-08-03 15:00"},
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    core._booking._cipher.encrypt = lambda value: f"enc::{value}"

    incoming = IncomingMessage(user_id=56912345678, text="Mi RUT es 12.345.678-5", tenant_bot_token="")
    await core.handle(incoming)

    saved_context = booking.update_conversation.call_args[0][2]
    for field in ("rut", "phone", "email"):
        assert field not in saved_context
        assert saved_context[f"{field}_encrypted"].startswith("enc::")


@pytest.mark.asyncio
async def test_invalid_business_config_does_not_crash_handler():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "GREETING"}', raw={}))
    mock_messenger = AsyncMock()

    broken_business = {**FAKE_BUSINESS, "niche": None}
    mock_booking = MagicMock()
    with patch("app.agent.core.BookingRepository", return_value=mock_booking):
        core = AgentCore(llm=mock_llm, messenger=mock_messenger, business=broken_business)

    incoming = IncomingMessage(user_id=56912345678, text="Hola", tenant_bot_token="")
    await core.handle(incoming)  # no debe lanzar

    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "configuración" in sent_text.lower()
    mock_booking.update_conversation.assert_not_called()


@pytest.mark.asyncio
async def test_agent_anonymizes_on_delete_data_intent():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "DELETE_MY_DATA"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="Elimina mis datos", tenant_bot_token="")
    await core.handle(incoming)

    booking.anonymize_client.assert_called_once_with("client-uuid-456")


@pytest.mark.asyncio
async def test_faq_question_during_collecting_service_still_extracts_service():
    """Regresión del bug real: 'necesito cortarme el pelo estilo clásico, qué
    me recomiendas' no debe interrumpir el flujo con la ficha de FAQ — debe
    capturar el servicio y avanzar de estado."""
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "FAQ_QUERY"}', raw={}),
        LLMResponse(
            content='{"date_str": null, "time_str": null, "service": "corte clásico", "pet_name": null, "rut": null, "phone": null, "email": null, "name": null, "reason": null}',
            raw={},
        ),
    ])
    mock_messenger = AsyncMock()

    conv = {**FAKE_CONVERSATION, "state": "collecting_service", "context_json": {}}
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(
        user_id=56912345678,
        text="Necesito cortarme el pelo en un estilo clásico que me recomiendas",
        tenant_bot_token="",
    )
    await core.handle(incoming)

    update_call = booking.update_conversation.call_args
    saved_state = update_call[0][1]
    saved_context = update_call[0][2]
    assert saved_context["service"] == "corte clásico"
    assert saved_state != "collecting_service"


@pytest.mark.asyncio
async def test_faq_question_during_collecting_service_falls_back_when_extraction_fails():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "FAQ_QUERY"}', raw={}),
        LLMResponse(
            content='{"date_str": null, "time_str": null, "service": null, "pet_name": null, "rut": null, "phone": null, "email": null, "name": null, "reason": null}',
            raw={},
        ),
    ])
    mock_messenger = AsyncMock()

    conv = {**FAKE_CONVERSATION, "state": "collecting_service", "context_json": {}}
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="¿Cuánto cuesta?", tenant_bot_token="")
    await core.handle(incoming)

    mock_messenger.send_message.assert_called_once()
    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "ℹ️ Información" in sent_text


@pytest.mark.asyncio
async def test_out_of_scope_in_idle_sends_redirect_and_does_not_advance_state():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="¿Qué opinas del clima hoy?", tenant_bot_token="")
    await core.handle(incoming)

    mock_messenger.send_message.assert_called_once()
    booking.update_conversation.assert_not_called()


@pytest.mark.asyncio
async def test_confirming_still_handles_deny_when_llm_misclassifies_as_out_of_scope():
    """El clasificador puede malinterpretar un "No" corto en `confirming` como
    OUT_OF_SCOPE (bug real observado). El estado `confirming` tiene su propio
    manejo de sí/no y no debe dejarse interrumpir por ese corte."""
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "staff-2",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="No", tenant_bot_token="")
    await core.handle(incoming)

    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "no se agendó" in sent_text.lower()
    assert booking.update_conversation.call_args[0][1] == "collecting_service"
    booking.create_appointment.assert_not_called()


@pytest.mark.asyncio
async def test_collecting_staff_still_handles_reply_when_llm_misclassifies_as_out_of_scope():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {**FAKE_CONVERSATION, "state": "collecting_staff", "context_json": {"service": "corte clásico"}}
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="Con Carla por favor", tenant_bot_token="")
    await core.handle(incoming)

    update_call = booking.update_conversation.call_args
    saved_context = update_call[0][2]
    assert saved_context["staff_id"] == "staff-1"


@pytest.mark.asyncio
async def test_collecting_datetime_with_date_only_asks_for_time():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}),
        LLMResponse(
            content='{"date_str": "2026-08-05", "time_str": null, "service": null, "pet_name": null, "rut": null, "phone": null, "email": null, "name": null, "reason": null}',
            raw={},
        ),
    ])
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "collecting_datetime",
        "context_json": {"service": "corte clásico", "staff_id": "any"},
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)

    incoming = IncomingMessage(user_id=56912345678, text="Para el 5 de agosto", tenant_bot_token="")
    await core.handle(incoming)

    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "5 de agosto" in sent_text
    update_call = booking.update_conversation.call_args
    assert update_call[0][1] == "collecting_datetime"
    assert update_call[0][2]["date_str"] == "2026-08-05"


@pytest.mark.asyncio
async def test_collecting_datetime_date_then_time_combines_into_datetime_str():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}),
        LLMResponse(
            content='{"date_str": null, "time_str": "10:00", "service": null, "pet_name": null, "rut": null, "phone": null, "email": null, "name": null, "reason": null}',
            raw={},
        ),
    ])
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "collecting_datetime",
        "context_json": {"service": "corte clásico", "staff_id": "any", "date_str": "2026-08-05"},
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    with patch("app.agent.core.find_available_slots_supabase", return_value=[]):
        incoming = IncomingMessage(user_id=56912345678, text="A las 10", tenant_bot_token="")
        await core.handle(incoming)

    update_call = booking.update_conversation.call_args
    saved_context = update_call[0][2]
    assert saved_context["datetime_str"] == "2026-08-05 10:00"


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
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}),
        LLMResponse(
            content='{"date_str": "2026-08-10", "time_str": "10:00", "service": null, "pet_name": null, "rut": null, "phone": null, "email": null, "name": null, "reason": null}',
            raw={},
        ),
    ])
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


@pytest.mark.asyncio
async def test_confirming_when_database_rejects_overlap_offers_another_time_without_reminders():
    """Dos clientes confirman a la vez: la base rechaza al segundo (solape). El
    cliente recibe 'justo tomaron ese horario', vuelve a elegir fecha y no se
    programan recordatorios. No debe caer en el mensaje de error generico."""
    from app.booking import SlotTakenError

    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "SCHEDULE_APPOINTMENT"}', raw={}))
    mock_messenger = AsyncMock()

    conv = {
        **FAKE_CONVERSATION,
        "state": "confirming",
        "context_json": {
            "service": "corte clásico",
            "staff_id": "staff-2",
            "datetime_str": "2026-08-03 15:00",
        },
    }
    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger, conversation_override=conv)
    booking.create_appointment.side_effect = SlotTakenError()

    with patch("app.agent.core.ReminderScheduler") as MockScheduler:
        incoming = IncomingMessage(user_id=56912345678, text="sí", tenant_bot_token="")
        await core.handle(incoming)

        MockScheduler.return_value.schedule.assert_not_called()

    mock_messenger.send_message.assert_called_once()
    sent_text = mock_messenger.send_message.call_args[0][1]
    assert "tomaron ese horario" in sent_text.lower()
    assert "problema" not in sent_text.lower()
    assert booking.update_conversation.call_args[0][1] == "collecting_datetime"
