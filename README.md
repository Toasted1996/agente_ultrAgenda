# Agente de Agendamiento por WhatsApp — Barbería UltrAgenda

Agente conversacional que atiende por **WhatsApp** (Meta Cloud API) a los clientes de una barbería, agenda citas en tiempo real y las inserta directamente en el Supabase de la app móvil [UltrAgenda](https://github.com/Toasted1996/ultrAgenda_App) — sin backend intermedio ni sincronización manual.

---

## ¿Qué hace este proyecto?

- Un cliente le escribe por WhatsApp al número del negocio.
- El agente conversa con el cliente en español (tono cercano, chileno-coloquial), recopila el servicio, el barbero preferido (o "cualquiera"), la fecha/hora, y —si es la primera vez— sus datos de identidad (nombre, RUT, teléfono, correo, con consentimiento explícito).
- Verifica disponibilidad en tiempo real contra la tabla `appointments` de Supabase y crea la cita.
- La cita aparece al instante en la app móvil del dueño, vía Realtime — sin que nadie del negocio tipee nada.
- Si el cliente pide hablar con una persona, o el agente no logra capturar un dato tras varios intentos, escala al dueño del negocio (WhatsApp Message Template + notificación en la app).
- El cliente puede pedir "eliminar mis datos" en cualquier momento y el agente anonimiza su registro.

Alcance actual: **un solo negocio** (la barbería semilla de UltrAgenda, nicho `barbershop`), pensado para correr localmente contra el Supabase real vía ngrok — no hay onboarding multi-negocio en este repo.

---

## Arquitectura

```
WhatsApp (cliente) ──► Meta Cloud API ──► FastAPI webhook ──► AgentCore
                                                                   │
                              ┌────────────────────────────────────┼───────────────────────┐
                              ▼                                    ▼                        ▼
                       IntentClassifier                    EntityExtractor          ConversationStateMachine
                              │                                    │
                              └──────────────────┬─────────────────┘
                                                  ▼
                                            OllamaLLM (llama3.2, local)
                                                  │
                              ┌───────────────────┼───────────────────┐
                              ▼                   ▼                   ▼
                     BookingRepository    availability.py     WhatsAppMessenger
                   (Supabase UltrAgenda)  (slots contra          (Graph API:
                                            `appointments`)      texto + templates)
```

**Capas de abstracción:**

| Capa | Abstracción | Implementación actual |
|---|---|---|
| Mensajería | `BaseMessenger` | `WhatsAppMessenger` (Meta Cloud API) — `TelegramMessenger` queda como código legacy, sin usar |
| LLM | `BaseLLM` | Ollama (llama3.2, local) |
| Disponibilidad | — | Cálculo directo contra `appointments` en Supabase (sin Google Calendar ni Cal.com) |
| Base de datos | `BookingRepository` | Supabase de UltrAgenda (Postgres + RLS), acceso vía service_role key |

El agente nunca genera texto libre con el LLM hacia el cliente: el LLM solo produce JSON estructurado (intención, entidades) validado contra un schema fijo. Todo el texto que llega al cliente es una de varias variantes pre-escritas (`STATE_PROMPTS`), elegida al azar — así se evita tanto la injection de prompts como respuestas robóticas repetitivas.

---

## Tech Stack

| Tecnología | Uso |
|---|---|
| Python 3.11+ | Lenguaje base |
| FastAPI + uvicorn | Servidor webhook |
| Supabase (`supabase-py`) | Base de datos de UltrAgenda — acceso con service_role key |
| Ollama + llama3.2 | LLM local (clasificación de intención y extracción de entidades) |
| httpx | Cliente HTTP para la Graph API de WhatsApp |
| cryptography (Fernet) | Cifrado de PII (RUT, teléfono, email) |
| APScheduler | Scheduler de background (recordatorios — actualmente desconectado, ver abajo) |
| ngrok | Túnel para exponer el webhook en desarrollo local |
| pytest + pytest-asyncio | Tests (174 tests, TDD) |

---

## Flujo de conversación

```
Cliente: Hola
Bot:     Hola, soy el asistente de Barbería Demo 👋
         Antes de continuar necesito tu autorización...
         ¿Aceptas? Responde SÍ para continuar.

Cliente: Sí
Bot:     Dale, veamos qué te hacemos 💈 ¿Cuál de estos te acomoda?
         • corte clásico ($8.000)
         • corte + barba ($12.000)
         • afeitado ($6.000)
         • corte infantil ($6.000)

Cliente: corte clásico
Bot:     ¿Con quién prefieres tu cita? Carla / Diego
         (Puedes responder "cualquiera" si no tienes preferencia)

Cliente: cualquiera
Bot:     Genial 🙌 ¿Para qué fecha y hora te gustaría la cita?

Cliente: mañana a las 11
Bot:     Dale, esto quedaría así:
         📋 Servicio: corte clásico
         👤 Con: Diego Soto
         📅 Fecha y hora: 2026-08-11 11:00
         ¿Lo dejamos así? Responde SÍ o NO.

Cliente: sí
Bot:     ✅ ¡Tu cita está agendada! ¿Hay algo más en que pueda ayudarte?
```

Ese mismo intercambio inserta una fila real en `appointments` — la app móvil la muestra de inmediato.

---

## Demo local — paso a paso

### Requisitos previos

- Python 3.11+
- [ngrok](https://ngrok.com/download) instalado y autenticado (`ngrok config add-authtoken <tu_token>`)
- [Ollama](https://ollama.com) instalado con `llama3.2` (`ollama pull llama3.2`)
- Acceso al proyecto Supabase de UltrAgenda (service_role key)
- Una app de WhatsApp Business en Meta for Developers, con un número de prueba

### 1. Configurar el entorno

```bash
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt

copy .env.example .env
```

Completar `.env` con valores reales (ver tabla de variables más abajo).

### 2. Levantar los servicios (terminales separadas)

**Terminal 1 — Ollama:**
```bash
ollama run llama3.2
```

**Terminal 2 — FastAPI** (sin `--reload` si vas a probar contra WhatsApp real — ver nota):
```bash
uvicorn main:app --port 8000
```

**Terminal 3 — ngrok:**
```bash
ngrok http 8000
# Copia la URL pública: https://xxxx.ngrok-free.app (o tu dominio fijo si tenés uno)
```

> **Nota:** evitá `--reload` mientras probás contra un número de WhatsApp real. Cualquier archivo que cambie dentro del proyecto (incluyendo logs, si redirigís stdout a un archivo dentro del repo) puede disparar una recarga que corta una petición a mitad de camino.

### 3. Registrar el webhook en Meta for Developers

En tu app de Meta → WhatsApp → Configuration → Webhook:
- **Callback URL:** `https://tu-url-de-ngrok/webhook/whatsapp`
- **Verify token:** el mismo valor que pusiste en `WHATSAPP_VERIFY_TOKEN`
- Suscribite al campo `messages`.

### 4. ¡Probar!

Escribile "Hola" al número de WhatsApp de prueba. El flujo de la sección anterior debería arrancar solo.

---

## Escalación al dueño (WhatsApp Message Template)

WhatsApp Business Cloud API rechaza mensajes de texto libre iniciados por el negocio fuera de una ventana de 24h desde el último mensaje del destinatario. Por eso, la notificación al dueño cuando hay una escalación usa un **Message Template** en vez de texto libre.

Antes de que esto funcione en la práctica, hay que crear y aprobar el template en Meta Business Manager → WhatsApp Manager → Message Templates:

| Campo | Valor |
|---|---|
| Nombre | `escalacion_agente` (o el que configures en `WHATSAPP_ESCALATION_TEMPLATE_NAME`) |
| Categoría | Utility |
| Idioma | Spanish (`es`) |
| Cuerpo | `⚠️ Atención requerida en {{1}}. Motivo: {{2}}. Revisa la conversación en la app.` |

La aprobación de Meta puede tardar minutos a un par de días. Mientras no esté aprobado, el envío del template falla silenciosamente (se loguea, no rompe el flujo del cliente) — la fila en `notifications` sigue siendo la fuente de verdad que ve la app móvil.

---

## Variables de entorno

| Variable | Descripción | Obligatoria |
|---|---|---|
| `WHATSAPP_BUSINESS_ID` | UUID del negocio en el Supabase de UltrAgenda | Sí |
| `WHATSAPP_ACCESS_TOKEN` | Token de acceso de Meta for Developers | Sí |
| `WHATSAPP_PHONE_NUMBER_ID` | ID del número de WhatsApp de prueba | Sí |
| `WHATSAPP_APP_SECRET` | App Secret de Meta, usado para validar la firma HMAC del webhook | Sí |
| `WHATSAPP_VERIFY_TOKEN` | Token elegido por vos, usado en la verificación GET del webhook | Sí |
| `WHATSAPP_ESCALATION_TEMPLATE_NAME` | Nombre del Message Template para escalaciones | No (default: `escalacion_agente`) |
| `WHATSAPP_ESCALATION_TEMPLATE_LANG` | Código de idioma del template | No (default: `es`) |
| `SUPABASE_URL` | URL del proyecto Supabase de UltrAgenda | Sí |
| `SUPABASE_KEY` | **service_role key** (no la anon key) — el agente bypasea RLS deliberadamente | Sí |
| `FERNET_ENCRYPTION_KEY` | Clave Fernet para cifrar RUT/teléfono/email | Sí |
| `PHONE_HASH_KEY` | Clave secreta para el hash HMAC del teléfono (`python -c "import secrets; print(secrets.token_hex(32))"`). No cambiarla una vez en uso | Sí |
| `OLLAMA_BASE_URL` | URL de Ollama | No (default: `http://localhost:11434`) |
| `OLLAMA_MODEL` | Modelo de Ollama | No (default: `llama3.2`) |
| `NGROK_AUTH_TOKEN` | Token de ngrok | No |
| `RATE_LIMIT_PER_MINUTE` | Límite de mensajes por minuto por usuario | No (default: `10`) |

### Cómo generar la clave Fernet

```python
from cryptography.fernet import Fernet
print(Fernet.generate_key().decode())
```

---

## Seguridad y privacidad

- **Cifrado Fernet** (`FernetCipher`): RUT, teléfono y email se cifran antes de guardar en Supabase — nunca en texto plano, ni siquiera en `conversations.context_json`.
- **Validación HMAC del webhook** (`WhatsAppWebhookValidator`): cada petición de Meta se verifica contra la firma `X-Hub-Signature-256` con el App Secret — peticiones falsas se rechazan con HTTP 403.
- **Identificación por hash**: el número de WhatsApp del cliente se matchea vía `whatsapp_phone_hash` (SHA-256), nunca descifrando el teléfono almacenado.
- **Rate limiting** (`RateLimiter`): máximo configurable de mensajes por minuto por usuario.
- **Row Level Security**: el agente usa la service_role key (bypasea RLS deliberadamente, como un servicio de backend confiable), pero toda tabla nueva tiene RLS habilitado para el resto de la app.
- **Consentimiento explícito**: el bot pide autorización antes de guardar cualquier dato personal.
- **Derecho al olvido**: el cliente puede escribir "eliminar mis datos" y el agente anonimiza su registro.
- **Defensa contra prompt injection**: el LLM nunca genera texto libre hacia el cliente — solo JSON validado contra un schema fijo; un intento de injection que rompa el formato esperado cae a un fallback seguro.

---

## Estructura de archivos

```
Full_mascotas_demo/
├── app/
│   ├── messaging/
│   │   ├── whatsapp.py       # WhatsAppMessenger (Graph API: texto + templates)
│   │   └── telegram.py       # Legacy, sin usar
│   ├── llm/                  # Capa LLM (Ollama)
│   ├── calendar/
│   │   ├── availability.py   # Slots disponibles contra `appointments` (Supabase)
│   │   └── business_hours.py
│   ├── agent/
│   │   ├── core.py           # AgentCore — orquestador principal
│   │   ├── state.py          # Máquina de estados + STATE_PROMPTS (variantes de copy)
│   │   ├── intent.py         # Clasificador de intención
│   │   ├── entities.py       # Extractor de entidades
│   │   ├── staff_selection.py
│   │   ├── escalation.py     # Escalación al dueño (Message Template)
│   │   └── dates_es.py       # Formateo de fechas en español
│   ├── booking.py            # BookingRepository — acceso al Supabase de UltrAgenda
│   ├── notifications/        # Scheduler de recordatorios (desconectado, ver nota abajo)
│   └── security/             # Cifrado Fernet + validación de webhook + rate limiter
├── config/
│   └── settings.py           # Variables de entorno (Pydantic Settings)
├── data/
│   └── niche_config.py       # Configuración por nicho de negocio
├── tests/                    # Suite de tests TDD (pytest + pytest-asyncio)
├── main.py                   # Entry point FastAPI — endpoints /webhook/whatsapp y /health
└── requirements.txt
```

> **Nota sobre recordatorios:** `app/notifications/scheduler.py` todavía apunta al esquema antiguo (`tenant_id`/`client_telegram_id`) y no al `reminders` de UltrAgenda — el job está intencionalmente desconectado en `main.py` hasta que se migre. El mensaje de confirmación de cita ya no promete recordatorios automáticos.
