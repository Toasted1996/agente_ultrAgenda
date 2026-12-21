# Pendientes y reparto de tareas

Archivo único de pendientes del equipo. Todo lo que no se hace de inmediato se anota acá, con el porqué.
Al cerrarlo: `- [x] ~~texto~~ — hecho el DD/MM (rama / PR)`.
Detalle técnico de cada código (V1, B2…) en `docs/analisis/2026-12-21-analisis-inicial.md`.

**Responsables:** `@toasted` = Toasted1996 · `@fernando` = fernandogbz · `—` = sin asignar.
Antes de empezar algo sin asignar, ponerle tu nombre acá (en tu rama) y avisar al otro.

## En curso

| Tarea | Responsable | Rama / PR |
|---|---|---|
| Multi-negocio por `phone_number_id` | @toasted | PR #2 |
| LLM por API (Groq) | @toasted | PR #2 |
| V1 Idempotencia del webhook (en memoria) | @toasted | PR #2 |
| V5 Hash de teléfono con sal por negocio | @toasted | PR #2 |
| V8 Rate limit por negocio | @toasted | PR #2 |
| B5 Recordatorios reales | @toasted | PR #2 |
| B6 Cancelar respondiendo al recordatorio | @toasted | PR #2 |
| V2 Doble reserva | @toasted | — |
| Flujo de trabajo, análisis y pendientes | @fernando | `fernandogbz-docs` → `fernandogbz` |
| Propuesta: renombrar `master` → `main` | @fernando | `fernandogbz-docs` → `fernandogbz` |

## Propuesta de reparto (por confirmar entre los dos)

Criterio: mientras el PR #2 esté abierto, @fernando no toca `app/agent/core.py`, `main.py`, `app/booking.py`
ni `app/security/middleware.py` (los cambia el PR #2; habría conflictos).

**@fernando — ahora, sin chocar con el PR #2**

- [ ] V10 Actualizar dependencias (`requirements.txt`) y fijar Python 3.12 (con 3.15 no instala).
- [ ] B2 Procesar todos los mensajes del payload (`app/messaging/whatsapp.py`).
- [ ] B3 Responder «por ahora solo leo texto» a audios, fotos y ubicaciones (`app/messaging/whatsapp.py`).
- [ ] Mensajes interactivos de WhatsApp (listas y botones) en `WhatsAppMessenger`.
- [ ] Configuración de rubros nuevos en `data/niche_config.py` (veterinaria, taller, clínica).
- [ ] Set de conversaciones de prueba (evals) para comparar modelos (Groq, Haiku, Gemini Flash).
- [ ] Material comercial: rubros, precios, demo.

**@fernando — después de que se una el PR #2**

- [ ] V3 Confirmar antes de borrar datos (`DELETE_MY_DATA`).
- [ ] V4 No guardar datos antes del consentimiento.
- [ ] V6 Anonimización completa (hash, conversación).
- [ ] V7 Sacar el teléfono de los logs.
- [ ] V9 `compare_digest` en el verify token.
- [ ] B1 «mañana» con la zona horaria del negocio (`app/agent/entities.py`).
- [ ] B4 «cualquiera» resuelto con verificación de cupo.

**Sin asignar**

- [ ] V1 completo: responder 200 al tiro y procesar en segundo plano; idempotencia persistente (no en memoria).
- [ ] V11 Placeholder en vez de la URL real de Supabase en `.env.example` (lo toca el PR #2).
- [ ] Limpiar restos de Telegram, `db/schema.sql` viejo y Google Calendar.
- [ ] Una sola llamada al LLM por mensaje (intención + entidades).
- [ ] Abonos con link de pago.
- [ ] Agente con tool use (análisis §7).

## Decisiones pendientes

- [ ] Confirmar el reparto de arriba (los dos).
- [ ] Dónde llevar las tareas: este archivo o GitHub Issues con asignado (ver `docs/guidelines/FLUJO-DE-TRABAJO.md`).
- [ ] Renombrar `master` → `main` (decide el dueño del repo; ver `docs/propuestas/2026-12-21-master-a-main.md`).
- [ ] Primer rubro piloto después de barberías (sugerido: veterinaria o taller).
- [ ] Herramienta para recordatorios del equipo («Duet» u otra): por definir qué es y cómo se integra.

## Para más adelante

- [ ] Esquema real de Supabase en este repo (hoy vive en el repo de la app móvil). Se ve después.
- [ ] Credenciales de prueba compartidas (Meta + Supabase de desarrollo) para probar de punta a punta.
