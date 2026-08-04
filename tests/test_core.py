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
async def test_agent_anonymizes_on_delete_data_intent():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(content='{"intent": "DELETE_MY_DATA"}', raw={}))
    mock_messenger = AsyncMock()

    core, booking = make_core_with_mocked_booking(mock_llm, mock_messenger)
    incoming = IncomingMessage(user_id=56912345678, text="Elimina mis datos", tenant_bot_token="")
    await core.handle(incoming)

    booking.anonymize_client.assert_called_once_with("client-uuid-456")
