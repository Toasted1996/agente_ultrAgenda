import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Response
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.messaging.whatsapp import WhatsAppMessenger
from app.security.middleware import WhatsAppWebhookValidator, RateLimiter, FernetCipher, IdempotencyGuard, SupabaseRateStore
from app.agent.core import AgentCore
from app.llm.groq import GroqLLM
from app.booking import BookingRepository
from app.db import get_db_client
from app.notifications.scheduler import ReminderScheduler
from config.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()
_apscheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Arranque: iniciar scheduler de recordatorios
    _apscheduler.start()
    logger.info("Scheduler de recordatorios iniciado")

    # Registrar job de recordatorios — tick() resuelve el negocio y el
    # cliente por cada reminder pendiente, así que un solo job cubre todos
    # los negocios dados de alta, no uno fijo.
    try:
        reminder_scheduler = ReminderScheduler(
            db=get_db_client(),
            cipher=FernetCipher(key=settings.fernet_encryption_key),
            whatsapp_access_token=settings.whatsapp_access_token,
        )
        _apscheduler.add_job(
            reminder_scheduler.tick,
            trigger="interval",
            minutes=5,
            id="reminders",
            replace_existing=True,
        )
        logger.info("Job de recordatorios registrado (cada 5 minutos)")
    except Exception as e:
        logger.error(f"Error al registrar job de recordatorios: {e}")

    yield
    # Cierre limpio
    _apscheduler.shutdown(wait=False)
    logger.info("Scheduler detenido")


app = FastAPI(title="Agente de Agendamiento", lifespan=lifespan)
# El conteo vive en la base (tabla rate_limits) para que no se pierda al
# reiniciar ni dependa de la instancia; si la base falla, se cuenta en memoria.
_rate_store = SupabaseRateStore(get_db_client)
rate_limiter = RateLimiter(max_per_minute=settings.rate_limit_per_minute, name="user", store=_rate_store)
# Groq free tier es una cuota compartida entre todos los negocios; sin este
# límite, un negocio con tráfico alto agota la cuota de los demás.
business_rate_limiter = RateLimiter(
    max_per_minute=settings.business_rate_limit_per_minute, name="business", store=_rate_store,
)
webhook_validator = WhatsAppWebhookValidator(app_secret=settings.whatsapp_app_secret)
idempotency_guard = IdempotencyGuard()


@app.get("/webhook/whatsapp")
async def whatsapp_verify(request: Request):
    params = request.query_params
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == settings.whatsapp_verify_token:
        return Response(content=params.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    body = await request.body()

    signature = request.headers.get("X-Hub-Signature-256", "")
    if not webhook_validator.is_valid(body, signature):
        raise HTTPException(status_code=403, detail="Invalid signature")

    payload = json.loads(body)

    try:
        value = payload["entry"][0]["changes"][0]["value"]
        phone_number_id = value.get("metadata", {}).get("phone_number_id")
        message_id = value.get("messages", [{}])[0].get("id")
    except (KeyError, IndexError):
        phone_number_id = None
        message_id = None

    if message_id and idempotency_guard.already_processed(message_id):
        # Reintento de Meta del mismo mensaje — ya se procesó, no duplicar.
        return {"ok": True}

    business = None
    if phone_number_id:
        booking = BookingRepository()
        business = booking.get_business_by_phone_number_id(phone_number_id)

    if not business:
        # No hay negocio registrado para este número — Meta reintentaría en
        # loop si respondemos con error, así que se acepta el webhook igual.
        logger.warning(f"phone_number_id sin negocio asociado: {phone_number_id}")
        return {"ok": True}

    messenger = WhatsAppMessenger(
        access_token=settings.whatsapp_access_token,
        phone_number_id=phone_number_id,
    )
    incoming = messenger.extract_message(payload, bot_token="")
    if incoming is None:
        # Payload de "status" (entregado/leído) u otro evento que no es un mensaje
        return {"ok": True}

    if not rate_limiter.allow(str(incoming.user_id)):
        await messenger.send_message(
            incoming.user_id,
            "Has enviado demasiados mensajes. Por favor espera un momento.",
        )
        return {"ok": True}

    if not business_rate_limiter.allow(business["id"]):
        logger.warning(f"[business={business['id']}] límite de mensajes por negocio alcanzado")
        await messenger.send_message(
            incoming.user_id,
            "Estamos con alta demanda en este momento. Por favor intenta en unos minutos.",
        )
        return {"ok": True}

    llm = GroqLLM(api_key=settings.groq_api_key, model=settings.groq_model)
    core = AgentCore(llm=llm, messenger=messenger, business=business)
    await core.handle(incoming)

    return {"ok": True}


@app.get("/health")
async def health():
    return {"status": "ok", "scheduler_running": _apscheduler.running}
