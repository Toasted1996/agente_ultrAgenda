import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.agent.core import AgentCore
from app.messaging.base import IncomingMessage
from app.llm.base import LLMResponse

FAKE_TENANT = {
    "id": "tenant-uuid-123",
    "name": "PetShop Demo",
    "niche": "grooming",
    "escalation_contact": "987654321",
    "telegram_bot_token": "fake_token",
}

FAKE_CLIENT = {
    "id": "client-uuid-456",
    "tenant_id": "tenant-uuid-123",
    "telegram_user_id": 111222,
    "name": "María",
    "consent_accepted_at": "2026-06-14T10:00:00",
}

FAKE_CONVERSATION = {
    "id": "conv-uuid-789",
    "tenant_id": "tenant-uuid-123",
    "client_id": "client-uuid-456",
    "state": "idle",
    "context_json": {},
}


def make_core(mock_db, mock_settings, llm, messenger):
    from tests.conftest import TEST_FERNET_KEY
    mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)

    db = MagicMock()
    mock_db.return_value = db

    # Cliente registrado existe
    db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CLIENT])
    # Conversación existe
    db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CONVERSATION])

    return AgentCore(llm=llm, messenger=messenger, tenant=FAKE_TENANT), db


@pytest.mark.asyncio
async def test_agent_sends_message_to_registered_client():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(
        content='{"intent": "GREETING"}', raw={}
    ))
    mock_messenger = AsyncMock()

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db

        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CLIENT])
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CONVERSATION])
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="Hola", tenant_bot_token="fake_token")
        await core.handle(incoming)

        mock_messenger.send_message.assert_called_once()


@pytest.mark.asyncio
async def test_agent_escalates_on_human_escalation_intent():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(
        content='{"intent": "HUMAN_ESCALATION"}', raw={}
    ))
    mock_messenger = AsyncMock()

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CLIENT])
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CONVERSATION])
        db.table.return_value.insert.return_value.execute.return_value = MagicMock()
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="Quiero hablar con alguien", tenant_bot_token="fake_token")
        await core.handle(incoming)

        # Debe enviar mensaje al cliente Y al operador
        assert mock_messenger.send_message.call_count >= 2


@pytest.mark.asyncio
async def test_agent_anonymizes_on_delete_data_intent():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(
        content='{"intent": "DELETE_MY_DATA"}', raw={}
    ))
    mock_messenger = AsyncMock()

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CLIENT])
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[FAKE_CONVERSATION])
        db.table.return_value.update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="Eliminen mis datos", tenant_bot_token="fake_token")
        await core.handle(incoming)

        mock_messenger.send_message.assert_called_once()
        msg = mock_messenger.send_message.call_args.args[1]
        assert "eliminad" in msg.lower() or "borrad" in msg.lower() or "eliminados" in msg.lower()


@pytest.mark.asyncio
async def test_agent_creates_new_client_if_not_exists():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(
        content='{"intent": "GREETING"}', raw={}
    ))
    mock_messenger = AsyncMock()

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db

        # Simular cliente nuevo (no existe)
        no_data = MagicMock(data=[])
        with_data = MagicMock(data=[FAKE_CLIENT])
        created_client = MagicMock(data=[FAKE_CLIENT])
        created_conv = MagicMock(data=[FAKE_CONVERSATION])

        select_mock = MagicMock()
        select_mock.eq.return_value.eq.return_value.execute.side_effect = [
            no_data,       # buscar cliente → no existe
            no_data,       # buscar conversación → no existe
        ]
        db.table.return_value.select.return_value = select_mock
        db.table.return_value.insert.return_value.execute.side_effect = [
            created_client,
            created_conv,
        ]
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=999888, text="Hola", tenant_bot_token="fake_token", username="nuevo_usuario")
        await core.handle(incoming)

        # Debe haber intentado insertar cliente
        assert db.table.return_value.insert.called


@pytest.mark.asyncio
async def test_terminal_state_resets_appointment_fields_but_keeps_consent():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "GREETING"}', raw={}),
        LLMResponse(content='{"datetime_str": null, "service": null, "pet_name": null, '
                            '"rut": null, "phone": null, "email": null, "name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    scheduled_conversation = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "scheduled",
        "context_json": {
            "consent": True,
            "name": "María",
            "service": "Baño",
            "datetime_str": "2026-06-20 15:00",
            "pet_name": "Luna",
        },
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db

        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[scheduled_conversation]),
        ]
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="Hola de nuevo", tenant_bot_token="fake_token")
        await core.handle(incoming)

        # La actualización de la conversación debe limpiar los campos de la cita anterior
        update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "context_json" in c.args[0]
        ]
        assert len(update_calls) == 1
        new_context = update_calls[0].args[0]["context_json"]
        assert "service" not in new_context
        assert "datetime_str" not in new_context
        assert "pet_name" not in new_context
        assert new_context.get("consent") is True
        assert new_context.get("name") == "María"

        # El nuevo estado no debe seguir siendo "scheduled"
        new_state = update_calls[0].args[0]["state"]
        assert new_state != "scheduled"


@pytest.mark.asyncio
async def test_identity_is_persisted_to_clients_table():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "GREETING"}', raw={}),
        LLMResponse(content='{"name": "Juan Pérez", "rut": "12.345.678-5", '
                            '"phone": "912345678", "email": "juan@correo.com", '
                            '"datetime_str": null, "service": null, "pet_name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db

        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(
            data=[FAKE_CLIENT]
        )
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[FAKE_CONVERSATION]),
        ]
        db.table.return_value.update.return_value.eq.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="Me llamo Juan Pérez", tenant_bot_token="fake_token")
        await core.handle(incoming)

        identity_update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "name" in c.args[0] or "rut_encrypted" in c.args[0]
        ]
        assert len(identity_update_calls) == 1
        updated_fields = identity_update_calls[0].args[0]
        assert updated_fields["name"] == "Juan Pérez"
        assert "rut_encrypted" in updated_fields
        assert "phone_encrypted" in updated_fields
        assert "email_encrypted" in updated_fields


@pytest.mark.asyncio
async def test_faq_query_returns_business_info_without_advancing_state():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(return_value=LLMResponse(
        content='{"intent": "FAQ_QUERY"}', raw={}
    ))
    mock_messenger = AsyncMock()

    tenant_with_config = dict(FAKE_TENANT)
    tenant_with_config["config_json"] = {
        "address": "Av. Siempre Viva 123",
        "hours": "Lunes a Sábado 9:00 - 19:00",
        "services": [{"name": "Baño", "price": 12000, "duration_minutes": 45}],
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[FAKE_CONVERSATION]),
        ]

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=tenant_with_config)
        incoming = IncomingMessage(user_id=111222, text="¿Cuánto cuesta el baño?", tenant_bot_token="fake_token")
        await core.handle(incoming)

        mock_messenger.send_message.assert_called_once()
        msg = mock_messenger.send_message.call_args.args[1]
        assert "Av. Siempre Viva 123" in msg
        assert "Baño" in msg
        assert "12.000" in msg or "12000" in msg

        # No debe avanzar el estado de la conversación (FAQ no toca la máquina de estados)
        assert not db.table.return_value.update.called


@pytest.mark.asyncio
async def test_does_not_advance_state_when_extraction_fails_to_capture_field():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}),
        # El extractor no logra capturar el servicio (vuelve null)
        LLMResponse(content='{"datetime_str": null, "service": null, "pet_name": null, '
                            '"rut": null, "phone": null, "email": null, "name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    conversation_collecting_service = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "collecting_service",
        "context_json": {"consent": True},
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[conversation_collecting_service]),
        ]

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="mmm no sé", tenant_bot_token="fake_token")
        await core.handle(incoming)

        # Se persiste el contador de reintentos, pero el estado no avanza
        update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "state" in c.args[0]
        ]
        assert len(update_calls) == 1
        assert update_calls[0].args[0]["state"] == "collecting_service"
        assert update_calls[0].args[0]["context_json"]["_retry_collecting_service"] == 1

        mock_messenger.send_message.assert_called_once()
        msg = mock_messenger.send_message.call_args.args[1]
        assert "No logré entender" in msg


@pytest.mark.asyncio
async def test_escalates_after_max_retries_on_same_field():
    mock_llm = AsyncMock()
    mock_llm.chat = AsyncMock(side_effect=[
        LLMResponse(content='{"intent": "OUT_OF_SCOPE"}', raw={}),
        LLMResponse(content='{"datetime_str": null, "service": null, "pet_name": null, '
                            '"rut": null, "phone": null, "email": null, "name": null, "reason": null}', raw={}),
    ])
    mock_messenger = AsyncMock()

    conversation_at_max_retries = {
        "id": "conv-uuid-789",
        "tenant_id": "tenant-uuid-123",
        "client_id": "client-uuid-456",
        "state": "collecting_service",
        "context_json": {"consent": True, "_retry_collecting_service": 2},
    }

    with patch("app.agent.core.get_db_client") as mock_db, \
         patch("app.agent.core.get_settings") as mock_settings:

        from tests.conftest import TEST_FERNET_KEY
        mock_settings.return_value = MagicMock(fernet_encryption_key=TEST_FERNET_KEY)
        db = MagicMock()
        mock_db.return_value = db
        db.table.return_value.select.return_value.eq.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[FAKE_CLIENT]),
            MagicMock(data=[conversation_at_max_retries]),
        ]
        db.table.return_value.insert.return_value.execute.return_value = MagicMock()

        core = AgentCore(llm=mock_llm, messenger=mock_messenger, tenant=FAKE_TENANT)
        incoming = IncomingMessage(user_id=111222, text="mmm no sé", tenant_bot_token="fake_token")
        await core.handle(incoming)

        update_calls = [
            c for c in db.table.return_value.update.call_args_list
            if "state" in c.args[0]
        ]
        assert update_calls[-1].args[0]["state"] == "escalated"
        # Debe haber notificado al cliente Y registrado la escalación
        assert mock_messenger.send_message.called
        assert db.table.return_value.insert.called
