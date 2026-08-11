from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class IncomingMessage:
    user_id: int
    text: str
    tenant_bot_token: str
    username: Optional[str] = None


class BaseMessenger(ABC):
    @abstractmethod
    async def send_message(self, user_id: int, text: str) -> None:
        """Enviar un mensaje de texto al usuario."""

    @abstractmethod
    async def send_template_message(
        self, user_id: int, template_name: str, language_code: str, params: list[str],
    ) -> None:
        """Enviar un mensaje de plantilla pre-aprobada (fuera de la ventana de
        sesión). Los proveedores sin este concepto deben lanzar
        NotImplementedError."""

    @abstractmethod
    def extract_message(self, payload: dict, bot_token: str) -> IncomingMessage:
        """Extraer un IncomingMessage del payload raw del proveedor."""
