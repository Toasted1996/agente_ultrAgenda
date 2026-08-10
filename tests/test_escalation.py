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
