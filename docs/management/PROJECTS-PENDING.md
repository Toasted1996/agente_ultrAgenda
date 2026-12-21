# Pendientes

Todo lo que no se hizo de inmediato, con el porqué. Al cerrarlo: `- [x] ~~texto~~ — hecho el DD/MM (rama)`.
Detalle técnico de cada ítem en `docs/analisis/2026-12-21-analisis-inicial.md`.

## Decisiones tuyas

- [ ] Unir `docs/analisis-inicial` a `master` (y si subirla al repo del amigo). Espera tu orden.
- [ ] Proveedor de LLM por API (recomendación: Claude Haiku 5.5 por defecto). Define el adapter a construir.
- [ ] Primer rubro piloto después de barberías (sugerido: veterinaria o taller).
- [ ] Qué arreglar primero (sugerido: V1 idempotencia, V2 doble reserva, V3 borrado sin confirmar, V4 consentimiento).
- [ ] ¿Commits con o sin línea de coautor? La metodología de El Novillero dice **sin**; se aplicó así.

## Depende del dueño del repo (amigo)

- [ ] Permiso para trabajar en su repo / abrir PRs, y quién decide los merges.
- [ ] Esquema real de Supabase (`businesses`, `staff`, `appointments`, `notifications`): vive en el repo de la app móvil. Sin él no se puede escribir la restricción anti doble reserva (V2) ni la tabla de idempotencia (V1).
- [ ] Credenciales de prueba (Meta + Supabase) para probar de punta a punta. Hasta ahora solo se corrieron los tests unitarios.

## Deuda técnica (ver análisis §3 y §4)

- [ ] V1 Webhook síncrono sin idempotencia → duplicados.
- [ ] V2 Doble reserva por race condition.
- [ ] V3 `DELETE_MY_DATA` anonimiza sin confirmación.
- [ ] V4 Se guardan datos antes del consentimiento.
- [ ] V5 Hash de teléfono sin sal (HMAC con pepper).
- [ ] V6 Anonimización incompleta.
- [ ] V7 Teléfono en claro en logs.
- [ ] V8 Rate limiter crece sin límite.
- [ ] V9 Verify token sin `compare_digest`.
- [ ] V10 Actualizar dependencias.
- [ ] V11 URL real de Supabase en `.env.example`.
- [ ] B1 «mañana» calculado con la zona del servidor.
- [ ] B2 Solo se procesa el primer mensaje del payload.
- [ ] B3 Audios/fotos llegan como texto vacío.
- [ ] B4 «cualquiera» toma el primer staff en la confirmación.
- [ ] B5 Recordatorios desconectados.
- [ ] B6 Cancelar / consultar disponibilidad sin flujo.
- [ ] Limpiar restos de Telegram, `db/schema.sql` viejo y Google Calendar.
- [ ] `requirements.txt` no instala en Python 3.15; fijar 3.12 (README dice 3.11+).

## Ideas de producto (sin decidir)

- [ ] Multi-negocio por `phone_number_id`.
- [ ] Una sola llamada al LLM por mensaje.
- [ ] Mensajes interactivos (listas/botones) de WhatsApp.
- [ ] Abonos con link de pago.
- [ ] Agente con tool use (análisis §7).
