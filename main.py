import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Response
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.messaging.whatsapp import WhatsAppMessenger
from app.security.middleware import WhatsAppWebhookValidator, RateLimiter
from app.agent.core import AgentCore
from app.llm.ollama import OllamaLLM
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

    # Registrar job de recordatorios para el negocio configurado
    try:
        booking = BookingRepository()
        business = booking.get_business(settings.whatsapp_business_id)
        if business:
            reminder_scheduler = ReminderScheduler(db=get_db_client())
            _apscheduler.add_job(
                reminder_scheduler.tick,
                trigger="interval",
                minutes=5,
                id="reminders_whatsapp_business",
                replace_existing=True,
            )
            logger.info("Job de recordatorios registrado (cada 5 minutos)")
        else:
            logger.warning(f"Negocio {settings.whatsapp_business_id} no encontrado")
    except Exception as e:
        logger.error(f"Error al registrar job de recordatorios: {e}")

    yield
    # Cierre limpio
    _apscheduler.shutdown(wait=False)
    logger.info("Scheduler detenido")


app = FastAPI(title="Agente de Agendamiento", lifespan=lifespan)
rate_limiter = RateLimiter(max_per_minute=settings.rate_limit_per_minute)
webhook_validator = WhatsAppWebhookValidator(app_secret=settings.whatsapp_app_secret)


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

    messenger = WhatsAppMessenger(
        access_token=settings.whatsapp_access_token,
        phone_number_id=settings.whatsapp_phone_number_id,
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

    booking = BookingRepository()
    business = booking.get_business(settings.whatsapp_business_id)
    if not business:
        raise HTTPException(status_code=500, detail="Business not configured")

    llm = OllamaLLM(base_url=settings.ollama_base_url, model=settings.ollama_model)
    core = AgentCore(llm=llm, messenger=messenger, business=business)
    await core.handle(incoming)

    return {"ok": True}


@app.get("/health")
async def health():
    return {"status": "ok", "scheduler_running": _apscheduler.running}
