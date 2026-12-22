import logging
from datetime import datetime, date
from zoneinfo import ZoneInfo
from app.messaging.base import IncomingMessage, BaseMessenger
from app.llm.base import BaseLLM
from app.agent.intent import IntentClassifier, Intent
from app.agent.entities import EntityExtractor
from app.agent.state import ConversationStateMachine
from app.agent.escalation import EscalationHandler
from app.agent.staff_selection import match_staff
from app.agent.dates_es import format_date_es
from app.booking import BookingRepository, SlotTakenError
from app.notifications.scheduler import ReminderScheduler
from data.niche_config import get_effective_config, match_service
from app.agent.validators import normalize_rut
from app.calendar.availability import find_available_slots_supabase
from app.calendar.business_hours import parse_business_hours
from config.settings import get_settings

logger = logging.getLogger(__name__)

CONSENT_KEYWORDS = {"sí", "si", "s", "yes", "acepto", "ok", "dale", "claro"}
CONFIRM_KEYWORDS = {"sí", "si", "s", "yes", "confirmo", "ok", "dale", "claro"}
DENY_KEYWORDS = {"no", "n", "nop", "nope", "cancelar"}

TERMINAL_STATES = {"scheduled", "cancelled"}
APPOINTMENT_FIELDS = {
    "service", "staff_id", "staff_name", "datetime_str", "date_str", "time_str",
    "pet_name", "reason",
}
MAX_RETRIES_BEFORE_ESCALATION = 3
# Campos que nunca se guardan en claro en conversations.context_json
SENSITIVE_FIELDS = ("rut", "phone", "email")
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
DEFAULT_TIMEZONE = "America/Santiago"

REQUIRED_FIELD_BY_STATE = {
    "collecting_name": "name",
    # RUT/teléfono/correo solo se persisten cifrados (ver _merge_entities), así
    # que la presencia de la clave `_encrypted` es la señal de "ya capturado".
    "collecting_rut": "rut_encrypted",
    "collecting_phone": "phone_encrypted",
    "collecting_email": "email_encrypted",
    "collecting_service": "service",
    "collecting_entity": "pet_name",
    "collecting_datetime": "datetime_str",
}

# Estados que esperan una respuesta puntual (sí/no, nombre de staff, aceptar
# consentimiento) y tienen su propio manejo más abajo en handle(). No están en
# REQUIRED_FIELD_BY_STATE porque no usan el mecanismo de reintentos, pero por
# eso mismo el corte por FAQ_QUERY/OUT_OF_SCOPE no debe interrumpirlos: si el
# clasificador malinterpreta un "sí"/"no" corto como fuera de tema, el mensaje
# nunca llegaría al bloque que sabe manejarlo.
STATES_WITH_DEDICATED_HANDLING = {"collecting_consent", "collecting_staff", "confirming"}


def _validate_date_str(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        date.fromisoformat(value)
        return value
    except ValueError:
        return None


def _validate_time_str(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        datetime.strptime(value, "%H:%M")
        return value
    except ValueError:
        return None


class AgentCore:
    def __init__(self, llm: BaseLLM, messenger: BaseMessenger, business: dict):
        self._llm = llm
        self._messenger = messenger
        self._business = business
        self._classifier = IntentClassifier(llm)
        self._extractor = EntityExtractor(llm)
        self._state_machine = ConversationStateMachine()
        self._booking = BookingRepository()
        settings = get_settings()
        self._escalation = EscalationHandler(
            messenger, self._booking,
            template_name=settings.whatsapp_escalation_template_name,
            template_lang=settings.whatsapp_escalation_template_lang,
        )

    async def handle(self, incoming: IncomingMessage) -> None:
        business_id = self._business["id"]
        try:
            # `niche` es nullable y `config_json` puede venir incompleto: si la
            # config no es usable no se puede atender, pero tampoco debe
            # reventar el webhook (Meta reintentaría el mismo mensaje en loop).
            niche_cfg = get_effective_config(self._business)
        except Exception:
            logger.exception(f"[business={business_id}] Configuración del negocio inválida")
            await self._messenger.send_message(
                incoming.user_id, self._state_machine.get_prompt("config_error", tenant_name=self._business.get("name", "")),
            )
            return

        client = self._booking.get_or_create_client(
            business_id, whatsapp_phone=str(incoming.user_id), display_name=incoming.username or ""
        )
        conversation = self._booking.get_or_create_conversation(business_id, client["id"])
        current_state = conversation["state"]
        context = dict(conversation.get("context_json") or {})
        # Descarta PII en claro que pudiera venir de filas antiguas
        for _sensitive in SENSITIVE_FIELDS:
            context.pop(_sensitive, None)

        # --- Cierre de conversación: una cita previa ya quedó resuelta ---
        was_terminal_state = current_state in TERMINAL_STATES
        if was_terminal_state:
            context = {k: v for k, v in context.items() if k not in APPOINTMENT_FIELDS}
            current_state = "idle"

        # Si el cliente responde "no" al "¿algo más?" de cierre, la máquina de
        # estados no debe interpretarlo como un mensaje cualquiera: desde
        # "idle" siempre avanza a collecting_service, lo que reiniciaría el
        # flujo de agendamiento en vez de cerrar la conversación.
        if was_terminal_state and incoming.text.strip().lower() in DENY_KEYWORDS:
            await self._messenger.send_message(
                incoming.user_id, "¡Gracias por escribirnos! Que tengas un excelente día 🙌",
            )
            self._booking.update_conversation(conversation["id"], "idle", context)
            return

        intent = await self._classifier.classify(incoming.text)
        logger.info(f"[business={business_id}] user={incoming.user_id} state={current_state} intent={intent}")

        # --- Salidas de emergencia: siempre se atienden, sin importar el estado ---
        if intent == Intent.HUMAN_ESCALATION:
            await self._escalation.escalate(
                business_id=business_id,
                client_user_id=incoming.user_id,
                escalation_contact=self._business.get("config_json", {}).get("escalation_contact", ""),
                reason="El cliente solicitó hablar con una persona",
                conversation_summary=f"Estado: {current_state}\nContexto: {context}",
                business_name=self._business["name"],
            )
            self._booking.update_conversation(conversation["id"], "escalated", context)
            return

        if intent == Intent.DELETE_MY_DATA:
            self._booking.anonymize_client(client["id"])
            await self._messenger.send_message(
                incoming.user_id,
                "Tus datos personales han sido eliminados de nuestro sistema ✅",
            )
            return

        required_field = REQUIRED_FIELD_BY_STATE.get(current_state)

        # --- FAQ / fuera de alcance solo interrumpen de inmediato si el estado
        # actual no está esperando un dato puntual. Si lo está, se prioriza
        # intentar extraer ese dato primero (ver más abajo el fallback cuando
        # la extracción no lo logra). Los estados con manejo dedicado (confirmar,
        # elegir staff, consentimiento) tampoco se dejan interrumpir: tienen su
        # propio bloque más abajo que sabe interpretar la respuesta corta. ---
        if required_field is None and current_state not in STATES_WITH_DEDICATED_HANDLING:
            if intent == Intent.FAQ_QUERY:
                await self._messenger.send_message(
                    incoming.user_id,
                    self._build_faq_response(niche_cfg),
                )
                return

            if intent == Intent.OUT_OF_SCOPE:
                await self._messenger.send_message(incoming.user_id, self._build_out_of_scope_response())
                return

        # --- Extracción de entidades y fusión al contexto ---
        service_names = [s["name"] for s in niche_cfg.get("services", [])]
        entities = await self._extractor.extract(incoming.text, services=service_names)
        context = self._merge_entities(context, entities, niche_cfg)
        self._persist_client_identity(client["id"], context)

        client_registered = client.get("consent_accepted_at") is not None

        # --- Manejo de consentimiento ---
        if current_state == "collecting_consent":
            if incoming.text.strip().lower() in CONSENT_KEYWORDS:
                context["consent"] = True
                self._booking.register_consent(client["id"])
                client_registered = True
            else:
                prompt = self._state_machine.get_prompt(
                    "collecting_consent", tenant_name=self._business["name"]
                )
                await self._messenger.send_message(incoming.user_id, prompt)
                return

        # --- Selección de staff (siempre se resuelve, nunca reintenta) ---
        if current_state == "collecting_staff":
            staff_list = self._booking.list_staff(business_id)
            matched = match_staff(incoming.text, staff_list)
            context["staff_id"] = matched["id"] if matched else "any"
            context["staff_name"] = matched["full_name"] if matched else "cualquiera disponible"

        # --- Manejo de confirmación de cita ---
        if current_state == "confirming":
            if incoming.text.strip().lower() in CONFIRM_KEYWORDS:
                await self._confirm_and_create_appointment(
                    incoming, business_id, client["id"], conversation["id"], context, niche_cfg
                )
                return
            elif incoming.text.strip().lower() in DENY_KEYWORDS:
                await self._messenger.send_message(
                    incoming.user_id,
                    "Entendido, no se agendó la cita. ¿Deseas elegir otra fecha o servicio?",
                )
                self._booking.update_conversation(conversation["id"], "collecting_service", context)
                return

        # --- No avanzar si el dato que pedía el estado actual no se capturó ---
        if required_field and not context.get(required_field):
            if intent == Intent.FAQ_QUERY:
                await self._messenger.send_message(
                    incoming.user_id,
                    self._build_faq_response(niche_cfg),
                )
                return

            if intent == Intent.OUT_OF_SCOPE:
                await self._messenger.send_message(incoming.user_id, self._build_out_of_scope_response())
                return

            retry_key = f"_retry_{current_state}"
            retries = context.get(retry_key, 0) + 1
            context[retry_key] = retries

            if retries >= MAX_RETRIES_BEFORE_ESCALATION:
                await self._escalation.escalate(
                    business_id=business_id,
                    client_user_id=incoming.user_id,
                    escalation_contact=self._business.get("config_json", {}).get("escalation_contact", ""),
                    reason=f"No se pudo capturar '{required_field}' tras {retries} intentos",
                    conversation_summary=f"Estado: {current_state}\nContexto: {context}",
                    business_name=self._business["name"],
                )
                self._booking.update_conversation(conversation["id"], "escalated", context)
                return

            self._booking.update_conversation(conversation["id"], current_state, context)
            retry_prompt = self._build_retry_prompt(current_state, context, niche_cfg)
            await self._messenger.send_message(incoming.user_id, retry_prompt)
            return

        # Dato capturado con éxito: limpiar contadores de reintentos
        context = {k: v for k, v in context.items() if not k.startswith("_retry_")}

        # --- Verificación de disponibilidad (solo en collecting_datetime) ---
        if current_state == "collecting_datetime":
            availability_result = self._check_availability(context, niche_cfg)
            if availability_result is not None:
                self._booking.update_conversation(conversation["id"], "collecting_datetime", context)
                await self._messenger.send_message(incoming.user_id, availability_result)
                return

        # --- Avanzar en la máquina de estados ---
        requires_entity = niche_cfg.get("requires_entity", False)
        next_state = self._state_machine.next_state(
            current=current_state,
            client_registered=client_registered,
            context=context,
            requires_entity=requires_entity,
        )

        # Saltar estados que ya tienen datos en el contexto
        next_state = self._skip_collected_states(next_state, context, requires_entity, client_registered)

        # --- Generar respuesta ---
        response_text = self._build_response(next_state, context, niche_cfg)
        self._booking.update_conversation(conversation["id"], next_state, context)
        await self._messenger.send_message(incoming.user_id, response_text)

    def _timezone(self) -> ZoneInfo:
        return ZoneInfo(self._business.get("timezone") or DEFAULT_TIMEZONE)

    def _slot_is_free(self, staff_id: str, starts_at: datetime, duration_minutes: int,
                      niche_cfg: dict) -> bool:
        """Revalida contra Supabase que el slot exacto siga libre para ese staff."""
        tz = self._timezone()
        business_hours = parse_business_hours(niche_cfg["hours"])
        slots = find_available_slots_supabase(
            db=self._booking._db,
            business_hours=business_hours,
            staff_id=staff_id,
            requested_date=starts_at.date(),
            duration_minutes=duration_minutes,
            tz=tz,
            requested_time=starts_at.time(),
        )
        return bool(slots) and slots[0] == starts_at

    async def _confirm_and_create_appointment(
        self, incoming: IncomingMessage, business_id: str, client_id: str,
        conversation_id: str, context: dict, niche_cfg: dict,
    ) -> None:
        try:
            service_name = context["service"]
            service = next((s for s in niche_cfg.get("services", []) if s["name"] == service_name), None)
            price = service["price"] if service and service.get("price") is not None else 0
            duration_minutes = service["duration_minutes"] if service and service.get("duration_minutes") else 60

            staff_id = context["staff_id"]
            if staff_id == "any":
                staff_list = self._booking.list_staff(business_id)
                staff_id = staff_list[0]["id"] if staff_list else None
            if not staff_id:
                raise ValueError("No hay staff disponible para asignar la cita")

            tz = self._timezone()
            naive_start = datetime.strptime(context["datetime_str"], DATETIME_FORMAT)
            starts_at = naive_start.replace(tzinfo=tz)

            # El slot pudo ocuparse entre la propuesta y la confirmación (o el
            # staff pudo resolverse recién ahora desde "any", sin verificación).
            slot_taken = not self._slot_is_free(staff_id, starts_at, duration_minutes, niche_cfg)
            created_appt = None
            if not slot_taken:
                try:
                    created_appt = self._booking.create_appointment(
                        business_id=business_id,
                        staff_id=staff_id,
                        client_id=client_id,
                        service_name=service_name,
                        price=price,
                        starts_at=starts_at,
                        duration_minutes=duration_minutes,
                    )
                except SlotTakenError:
                    # Otro cliente confirmo el mismo horario entre la revision y
                    # el insert; la base lo rechazo. Es una carrera esperable.
                    slot_taken = True

            if slot_taken:
                await self._messenger.send_message(
                    incoming.user_id,
                    "Justo tomaron ese horario 😕 ¿Qué otro día y hora te acomoda?",
                )
                self._booking.update_conversation(conversation_id, "collecting_datetime", context)
                return

            # Programar recordatorios automáticos 24h y 2h antes
            settings = get_settings()
            reminder_scheduler = ReminderScheduler(
                db=self._booking._db,
                cipher=self._booking._cipher,
                whatsapp_access_token=settings.whatsapp_access_token,
            )
            reminder_scheduler.schedule(
                business_id=business_id,
                appointment_id=created_appt["id"],
                client_id=client_id,
                datetime_start=starts_at,
                business_name=self._business["name"],
                service=service_name,
                entity_name=context.get("pet_name"),
            )
        except Exception:
            logger.exception(f"[business={business_id}] Error al crear la cita")
            await self._messenger.send_message(
                incoming.user_id,
                "Hubo un problema al agendar tu cita 🙏 ¿Puedes intentar confirmar de nuevo?",
            )
            return

        await self._messenger.send_message(
            incoming.user_id,
            self._state_machine.get_prompt("scheduled"),
        )
        self._booking.update_conversation(conversation_id, "scheduled", context)

    def _check_availability(self, context: dict, niche_cfg: dict) -> str | None:
        """Verifica disponibilidad del datetime_str capturado contra
        `appointments` en Supabase, para el staff elegido (o el primero
        disponible si context['staff_id'] == 'any'). Devuelve None si el
        slot pedido está libre. Devuelve un mensaje de texto con horarios
        alternativos si el slot pedido está ocupado o no se pudo interpretar."""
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

        try:
            business_hours = parse_business_hours(niche_cfg["hours"])
        except Exception:
            logger.exception(
                f"[business={self._business['id']}] Horario del negocio mal configurado"
            )
            return self._state_machine.get_prompt("config_error", tenant_name=self._business.get("name", ""))

        tz = self._timezone()
        business_id = self._business["id"]
        db = self._booking._db  # reutiliza el cliente Supabase ya autenticado

        staff_id = context.get("staff_id")
        candidate_staff_ids = (
            [s["id"] for s in self._booking.list_staff(business_id)]
            if staff_id in (None, "any") else [staff_id]
        )

        for candidate_id in candidate_staff_ids:
            slots = find_available_slots_supabase(
                db=db,
                business_hours=business_hours,
                staff_id=candidate_id,
                requested_date=requested.date(),
                duration_minutes=duration_minutes,
                tz=tz,
                requested_time=requested.time(),
            )
            if slots and slots[0] == requested.replace(tzinfo=tz):
                if staff_id in (None, "any"):
                    context["staff_id"] = candidate_id
                return None

        # Ningún staff candidato tiene el horario pedido libre: ofrece
        # alternativas del primer staff candidato
        slots = find_available_slots_supabase(
            db=db,
            business_hours=business_hours,
            staff_id=candidate_staff_ids[0],
            requested_date=requested.date(),
            duration_minutes=duration_minutes,
            tz=tz,
        )
        if not slots:
            return self._state_machine.get_prompt("no_slots")

        suggestions = ", ".join(s.strftime("%d/%m %H:%M") for s in slots)
        return f"Para esa hora no tengo espacio, pero sí tengo disponible: {suggestions} ¿te sirve alguno?"

    def _skip_collected_states(self, state: str, context: dict, requires_entity: bool, client_registered: bool) -> str:
        """Avanza automáticamente si el dato del estado actual ya está en el contexto."""
        skip_map = {
            "collecting_service": "service",
            "collecting_entity": "pet_name",
            "collecting_staff": "staff_id",
            "collecting_datetime": "datetime_str",
            "collecting_name": "name",
            "collecting_rut": "rut_encrypted",
            "collecting_phone": "phone_encrypted",
            "collecting_email": "email_encrypted",
        }
        while state in skip_map and context.get(skip_map[state]):
            state = self._state_machine.next_state(
                state, client_registered=client_registered, context=context, requires_entity=requires_entity
            )
        return state

    def _build_out_of_scope_response(self) -> str:
        return self._state_machine.get_prompt("out_of_scope", tenant_name=self._business["name"])

    def _build_retry_prompt(self, state: str, context: dict, niche_cfg: dict) -> str:
        if state == "collecting_datetime":
            has_date = bool(context.get("date_str"))
            has_time = bool(context.get("time_str"))
            if has_date and not has_time:
                return self._state_machine.get_prompt(
                    "collecting_datetime_missing_time",
                    date_display=format_date_es(context["date_str"]),
                )
            if has_time and not has_date:
                return self._state_machine.get_prompt(
                    "collecting_datetime_missing_date",
                    time_display=context["time_str"],
                )
        return "No logré entender tu respuesta 🙏 " + self._build_response(state, context, niche_cfg)

    def _build_response(self, state: str, context: dict, niche_cfg: dict) -> str:
        entity_label = niche_cfg.get("entity_label") or "entidad"
        entity_line = f"🐾 {entity_label.capitalize()}: {context.get('pet_name', '')}\n" if context.get("pet_name") else ""
        services_str = "\n".join(f"• {self._format_service(s)}" for s in niche_cfg.get("services", []))
        staff_list = self._booking.list_staff(self._business["id"]) if state == "collecting_staff" else []
        staff_options = " / ".join(s["full_name"].split()[0] for s in staff_list)

        return self._state_machine.get_prompt(
            state,
            tenant_name=self._business["name"],
            welcome_message=niche_cfg.get("welcome_message") or "",
            services=services_str,
            entity_label=entity_label,
            entity_line=entity_line,
            service=context.get("service", ""),
            datetime_str=context.get("datetime_str", ""),
            staff_options=staff_options,
            staff_name=context.get("staff_name", ""),
        )

    def _format_service(self, service: dict) -> str:
        name = service.get("name", "")
        price = service.get("price")
        if price is not None:
            return f"{name} (${price:,.0f})".replace(",", ".")
        return name

    def _build_faq_response(self, niche_cfg: dict) -> str:
        lines = [self._state_machine.get_prompt("faq_intro", tenant_name=self._business["name"])]

        if niche_cfg.get("address"):
            lines.append(f"📍 Dirección: {niche_cfg['address']}")
        if niche_cfg.get("hours"):
            lines.append(f"🕒 Horario: {niche_cfg['hours']}")

        services = niche_cfg.get("services", [])
        if services:
            lines.append("\n💈 Servicios:")
            lines.extend(f"• {self._format_service(s)}" for s in services)

        return "\n".join(lines)

    def _persist_client_identity(self, client_id: str, context: dict) -> None:
        """Guarda nombre/RUT/teléfono/email en `clients` para que el cliente
        sea reconocido en futuras conversaciones, no solo en esta. Nunca
        toca whatsapp_phone_hash (ver BookingRepository.persist_identity)."""
        self._booking.persist_identity(
            client_id,
            name=context.get("name"),
            rut_encrypted=context.get("rut_encrypted"),
            phone_encrypted=context.get("phone_encrypted"),
            email_encrypted=context.get("email_encrypted"),
        )

    def _merge_entities(self, context: dict, entities, niche_cfg: dict) -> dict:
        # El RUT se valida (dígito verificador) y normaliza antes de aceptarlo
        rut = normalize_rut(entities.rut) if entities.rut else None
        # El servicio se compara contra la lista real del negocio; si es ambiguo
        # o no coincide con ninguno, se descarta para que el bot vuelva a preguntar
        service = match_service(entities.service, niche_cfg.get("services", [])) if entities.service else None

        mapping = {
            "name": entities.name,
            "rut": rut,
            "phone": entities.phone,
            "email": entities.email,
            "service": service,
            "pet_name": entities.pet_name,
            "date_str": _validate_date_str(entities.date_str),
            "time_str": _validate_time_str(entities.time_str),
            "reason": entities.reason,
        }
        for key, value in mapping.items():
            if value is not None:
                # Datos sensibles: solo se guarda la versión cifrada. El
                # contexto se persiste tal cual en conversations.context_json,
                # que el staff puede leer vía RLS, así que el valor en claro
                # nunca debe llegar ahí.
                if key in SENSITIVE_FIELDS:
                    context[f"{key}_encrypted"] = self._booking._cipher.encrypt(value)
                    context.pop(key, None)
                    continue
                context[key] = value

        # Solo cuando ambas partes de la fecha están presentes se combinan en
        # el datetime_str interno que usa el resto del pipeline (disponibilidad,
        # confirmación). Si la combinación no es una fecha/hora válida, se
        # descartan las tres claves para que el bot vuelva a preguntar desde cero.
        if context.get("date_str") and context.get("time_str"):
            combined = f"{context['date_str']} {context['time_str']}"
            try:
                datetime.strptime(combined, DATETIME_FORMAT)
                context["datetime_str"] = combined
            except ValueError:
                context.pop("date_str", None)
                context.pop("time_str", None)
                context.pop("datetime_str", None)

        return context
