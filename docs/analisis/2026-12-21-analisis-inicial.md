# Análisis inicial — agente_ultrAgenda

**Fecha:** 21/12/26 · **Rama:** `docs/analisis-inicial` · **Base:** `master` @ `4067bf8`
**Verificación:** `pytest` → `174 passed` (Python 3.12, venv local). No se probó contra WhatsApp/Supabase reales (no hay `.env`).

---

## 1. Qué es y cómo funciona

Agente de WhatsApp que agenda citas para **un** negocio (la barbería semilla de la app móvil
[UltrAgenda](https://github.com/Toasted1996/ultrAgenda_App)). Escribe directo en el Supabase de esa app; la
cita aparece en el celular del dueño por Realtime.

```
Cliente WhatsApp ─► Meta Cloud API ─► POST /webhook/whatsapp (main.py)
                                         │ 1. valida firma HMAC (X-Hub-Signature-256)
                                         │ 2. rate limit por número (en memoria)
                                         │ 3. carga el negocio (WHATSAPP_BUSINESS_ID)
                                         ▼
                                   AgentCore.handle (app/agent/core.py)
                                         │
             ┌───────────────────────────┼─────────────────────────────┐
             ▼                           ▼                             ▼
  IntentClassifier (LLM→JSON)   EntityExtractor (LLM→JSON)   ConversationStateMachine
  ¿qué quiere?                  nombre, RUT, servicio,        estado: idle → consentimiento →
                                fecha, hora…                  datos → servicio → staff →
                                                              fecha → confirmar → agendado
             └───────────────────────────┬─────────────────────────────┘
                                         ▼
          BookingRepository (Supabase)  +  availability.py (cupos contra `appointments`)
                                         ▼
                      WhatsAppMessenger.send_message (Graph API v21.0)
```

Puntos clave:

- **El LLM nunca le escribe al cliente.** Solo devuelve JSON (intención y entidades). Las respuestas son
  textos fijos de `app/agent/state.py`. Es una buena decisión: barata, predecible y resistente a prompt injection.
- **Cada mensaje = 2 llamadas al LLM** (clasificar + extraer).
- **PII cifrada** con Fernet (RUT, teléfono, correo); el cliente se reconoce por `sha256(teléfono)`.
- **Escalación** al dueño: fila en `notifications` + plantilla de WhatsApp (`escalacion_agente`).
- **Recordatorios desconectados** (`app/notifications/scheduler.py` apunta al esquema viejo).
- `TelegramMessenger`, `db/schema.sql` (tablas `tenants`, `telegram_user_id`) y `scripts/setup_google_auth.py`
  son **restos del diseño anterior** (Telegram + mascotas). El esquema real (`businesses`, `staff`,
  `appointments.starts_at`, `notifications`) vive en el repo de la app móvil, no en este.

### Seams (vocabulario de `codebase-design`)

| Seam | Adapters | Estado |
|---|---|---|
| `BaseMessenger` | WhatsApp, Telegram | Real (2 adapters), aunque Telegram está muerto |
| `BaseLLM` | Ollama | **Hipotético** (1 adapter). Agregar un adapter por API lo vuelve real |
| `BookingRepository` | Supabase | Sin seam: `AgentCore` mete la mano en `_booking._db` y `_booking._cipher` (core.py:280, 372, 527) → poca *locality* |

---

## 2. Cómo ejecutarlo

Requisitos: Python 3.11–3.12 (con 3.15 las dependencias fijadas no compilan), cuenta Meta for Developers con app
de WhatsApp, acceso al Supabase de UltrAgenda (service_role key), ngrok, y Ollama **o** un LLM por API.

```bash
python3.12 -m venv venv && source venv/bin/activate      # macOS
pip install -r requirements.txt
cp .env.example .env                                     # completar valores
python -m pytest -q                                      # 174 tests, sin red

ollama pull llama3.2 && ollama serve                     # terminal 1
uvicorn main:app --port 8000                             # terminal 2 (sin --reload)
ngrok http 8000                                          # terminal 3
```

Conectar todo:

1. **Meta** → developers.facebook.com → crear app tipo *Business* → agregar *WhatsApp* → copiar
   `Phone number ID`, token temporal (o de usuario de sistema, permanente) y `App secret`
   (Configuración → Básica).
2. **Webhook** → WhatsApp → Configuration → Callback `https://<ngrok>/webhook/whatsapp`, Verify token =
   `WHATSAPP_VERIFY_TOKEN`, suscribir el campo `messages`.
3. **Número de prueba**: agregar tu celular como destinatario permitido.
4. **Supabase**: `SUPABASE_URL` + service_role key; `WHATSAPP_BUSINESS_ID` = `id` de la fila en `businesses`.
5. **Fernet**: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
6. **Plantilla** `escalacion_agente` (categoría *Utility*, 2 variables) aprobada en Meta Business Manager.

---

## 3. Vulnerabilidades y bugs (ordenados por gravedad)

> Análisis hecho sobre `master`. El PR #2 (`whatsapp-agent`, de Toasted1996) ya trabaja en V1 (idempotencia,
> en memoria), V5 (hash con sal por negocio), V8 (rate limit por negocio), B5 (recordatorios), B6 (cancelación
> por respuesta al recordatorio), multi-negocio (§4.1) y LLM por API con Groq (§4.2). La doble reserva (V2)
> también la está haciendo él. Quién hace qué: `docs/management/PROJECTS-PENDING.md`.

| # | Problema | Dónde | Impacto | Arreglo |
|---|---|---|---|---|
| V1 | **Sin idempotencia + webhook síncrono.** El webhook espera 2 llamadas al LLM (hasta 60 s c/u) antes de responder 200. Meta reintenta si tarda o recibe 500, y no se guarda el `message.id`. | `main.py:50-86` | Mensajes duplicados, respuestas dobles, en el peor caso **citas duplicadas**. `raise HTTPException(500)` si falta el negocio provoca reintentos en bucle | Responder 200 de inmediato y procesar en `BackgroundTasks`/cola; tabla `processed_messages(wa_message_id unique)` |
| V2 | **Doble reserva (race condition).** Se revisa el cupo y luego se inserta, sin lock ni restricción en BD. | `core.py:313-329` | Dos clientes confirman el mismo horario a la vez → ambos agendados | Restricción `EXCLUDE USING gist (staff_id WITH =, tstzrange(starts_at, ends_at) WITH &&)` en Postgres, o RPC con `SELECT … FOR UPDATE` |
| V3 | **Borrado de datos sin confirmación.** Si el LLM clasifica mal un mensaje como `DELETE_MY_DATA`, se anonimiza al cliente al instante. | `core.py:138-144` | Pérdida de datos por un falso positivo de un modelo chico | Pedir confirmación («responde BORRAR») antes de anonimizar |
| V4 | **Datos guardados antes del consentimiento.** `get_or_create_client` guarda teléfono cifrado y nombre de perfil, y `_persist_client_identity` corre antes del bloque de consentimiento. | `core.py:107-110, 170` | Contradice el README y la Ley 21.719 (vigente dic-2026) | Crear el cliente recién al aceptar; antes, solo el hash |
| V5 | **Hash de teléfono sin sal.** `sha256(teléfono)` se revierte por fuerza bruta (Chile ≈ 10⁸ números móviles, segundos en una GPU). | `booking.py:8` | Quien lea la BD reidentifica a todos | `HMAC-SHA256(PEPPER, teléfono)` con secreto en `.env` (requiere migrar hashes existentes) |
| V6 | **Anonimización incompleta.** No borra `whatsapp_phone_hash`, `conversations.context_json` ni citas. | `booking.py:75-81` | El «derecho al olvido» no se cumple del todo | Limpiar también conversación y hash |
| V7 | **Teléfono en claro en logs.** | `core.py:123` | Se repite lo del `server.log` que ya se filtró (commit `859534d`) | Loguear el hash o los últimos 4 dígitos |
| V8 | **Rate limiter en memoria sin límite.** El dict crece con cada número nuevo y no se comparte entre procesos. | `security/middleware.py:47-58` | Crecimiento de memoria; inútil con >1 worker | Purgar claves vacías; Redis/Postgres si se escala |
| V9 | **Comparación del verify token no constante.** | `main.py:44` | Menor (timing) | `hmac.compare_digest` |
| V10 | **Dependencias viejas** (fastapi 0.110 / starlette 0.36, cryptography 42.0.5, httpx 0.27). | `requirements.txt` | CVEs conocidos en starlette (multipart) y en el OpenSSL de cryptography 42 | Actualizar y correr tests |
| V11 | `.env.example` trae la URL real del proyecto Supabase. | `.env.example:8` | Menor (revela el project ref) | Dejar placeholder |

Bugs funcionales:

- **B1 — «mañana» con la zona del servidor.** `date.today()` usa la hora del servidor, no la del negocio
  (`entities.py:55`). En un servidor UTC, después de las 21:00 de Chile «mañana» queda un día corrido.
- **B2 — Solo procesa el primer mensaje del payload** (`whatsapp.py:62`); Meta puede agrupar varios.
- **B3 — Audios, fotos y ubicaciones llegan como texto vacío** al LLM. Mínimo: responder «por ahora solo leo texto».
- **B4 — «cualquiera» en la confirmación toma `staff_list[0]`** si no hubo verificación previa (`core.py:302`).
- **B5 — Recordatorios apagados**: es la feature que más reduce inasistencias y hoy no existe.
- **B6 — `CANCEL_APPOINTMENT` y `CHECK_AVAILABILITY` se clasifican pero no tienen flujo.**

---

## 4. Mejoras de arquitectura (para que sea vendible)

1. **Multi-negocio real.** Hoy el negocio sale de `WHATSAPP_BUSINESS_ID` (uno por despliegue). Meta manda
   `metadata.phone_number_id` en cada webhook: mapear `phone_number_id → business_id` en una tabla y servir N
   negocios con un solo servidor. Es el cambio que habilita el negocio.
2. **Adapter LLM por API** (ver sección 5) detrás de `BaseLLM`, elegido por variable de entorno.
3. **Una sola llamada al LLM por mensaje** (intención + entidades en el mismo JSON): mitad de costo y latencia.
4. **Procesamiento en segundo plano + idempotencia** (V1).
5. **Profundizar `BookingRepository`**: que `AgentCore` no toque `_db` ni `_cipher`; mover la disponibilidad
   detrás del repositorio. Facilita cambiar Supabase o probar con un fake.
6. **Recordatorios** con plantillas *Utility* (24 h y 2 h antes) + botón «Confirmar / Reagendar».
7. **Cancelar y reagendar** por WhatsApp.
8. **Mensajes interactivos** (listas y botones de WhatsApp) en vez de texto libre para elegir servicio, staff y
   horario: menos errores del LLM y menos reintentos.
9. **Configuración por rubro** (`data/niche_config.py` ya tiene grooming, veterinaria, barbería, dental…):
   campos requeridos, «entidad» (mascota, paciente, vehículo), duración, si pide RUT, abono.
10. **Pagos/abonos** (link de Mercado Pago/Flow/Webpay) para rubros con alta inasistencia.
11. **Limpiar restos**: Telegram, `db/schema.sql` viejo, Google Calendar → o actualizarlos o moverlos a `legacy/`.
12. **Despliegue**: Docker + Railway/Fly/Render o un VPS; dominio fijo con HTTPS en vez de ngrok.

---

## 5. Modelo de IA por API

La tarea es **clasificación + extracción a JSON en español** con prompts cortos (~500–800 tokens de entrada,
~50 de salida). No necesita un modelo grande: necesita JSON confiable, buen español chileno («pa mañana»,
«a las 11 y media») y baja latencia.

| Nivel | Modelos | Cuándo |
|---|---|---|
| **Barato y suficiente (recomendado para empezar)** | Claude Haiku 5.5, Gemini Flash / Flash-Lite, GPT mini/nano | Producción normal. Todos soportan salida JSON/tool use |
| **Más preciso** | Claude Sonnet 5.5, Gemini Pro, GPT estándar | Si se pasa a un agente que conversa libre o rubros con datos delicados (clínicas) |
| **Ultra barato / open-source por API** | Llama o Qwen en Groq, Together o DeepInfra; DeepSeek | Volumen alto, presupuesto mínimo; probar bien la calidad en español |
| **Local (actual)** | Ollama + llama3.2 3B | Demo gratis; en producción exige un servidor con GPU y el 3B falla más con fechas relativas |

Costo aproximado (orden de magnitud, **verificar precios vigentes** en la página de cada proveedor):
1.000 conversaciones/mes × 10 mensajes × 2 llamadas × ~700 tokens ≈ 14 M tokens de entrada → con un modelo
de la fila «barato» son **unos pocos dólares al mes por negocio**. El costo grande no es el LLM: son las
plantillas de WhatsApp (recordatorios) que Meta cobra por mensaje; las respuestas dentro de la ventana de 24 h
iniciada por el cliente son gratis.

Recomendación: adapter `AnthropicLLM` (o el proveedor que elijan) con salida estructurada vía tool use, Haiku
por defecto y Sonnet como opción por negocio. Mantener Ollama para tests/demo.

---

## 6. Negocio: a quién venderlo

Cualquier negocio que **vive de horas agendadas** y hoy las coordina a mano por WhatsApp:

| Rubro | Gancho de venta | Qué pide el bot además |
|---|---|---|
| Barberías, peluquerías, salones | Agenda 24/7, menos mensajes al dueño | Staff preferido |
| Uñas, pestañas, cejas, depilación, estética | Recordatorios = menos inasistencias | Abono previo |
| Clínicas dentales, oftalmología, kinesiología, psicología, nutrición | Recepción automática fuera de horario | RUT, previsión (Fonasa/Isapre), motivo; **más exigencia legal (datos de salud)** |
| Veterinarias y peluquería canina | Ya está modelado (`entity` = mascota) | Nombre/especie de la mascota |
| Talleres mecánicos, lavados de auto, revisión técnica | Agenda por patente | Patente, modelo |
| Gimnasios boutique, yoga, pilates, crossfit | Reserva de clases con cupo | Cupos por clase (no 1 a 1) |
| Profesores particulares, tatuadores, fotógrafos | Agenda personal | Abono, duración variable |
| Canchas (pádel, fútbol), salas de ensayo, coworking | Reserva de recursos, no de personas | Recurso en vez de staff |
| Abogados, contadores, notarías | Primera consulta | Motivo |

Modelo de cobro sugerido: **instalación** (configurar número, plantillas, servicios) + **mensualidad por local**
según volumen de citas; plan superior con recordatorios, abonos y reportes. Diferenciador real en Chile:
español chileno, RUT validado y cumplimiento de la Ley 21.719 desde el diseño.

Cómo implementarlo por etapas:

1. **Piloto** con 1–2 barberías conocidas (lo que ya funciona) + arreglar V1–V4.
2. **Multi-negocio** (mejora 1) + adapter LLM por API + recordatorios.
3. **Segundo rubro** con «entidad» distinta (veterinaria o taller) para probar la configuración por rubro.
4. **Clínicas** al final: exigen más seguridad, contratos de tratamiento de datos y auditoría.

---

## 7. El agente de WhatsApp: cómo funciona hoy y hacia dónde

Hoy es un **bot guiado por estados con IA solo para entender** (no para responder). Ventaja: barato y seguro.
Desventaja: se siente rígido si el cliente sale del guion.

Evolución sugerida (sin tirar lo que hay): un **agente con herramientas** (tool use) donde el LLM conversa
libremente pero solo puede actuar mediante funciones del backend: `ver_servicios`, `buscar_cupos`,
`crear_cita`, `cancelar_cita`, `escalar`. Las reglas duras (consentimiento, validar RUT, revalidar el cupo,
no inventar precios) quedan en el código de esas funciones, no en el prompt. Requiere un modelo de la fila
«más preciso» o un Haiku bien probado, y un set de conversaciones de prueba (evals) antes de salir a producción.
