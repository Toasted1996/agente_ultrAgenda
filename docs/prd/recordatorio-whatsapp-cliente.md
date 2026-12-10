# PRD — Recordatorio de cita por WhatsApp al cliente («el recuerda»)

**Estado:** Borrador · **Dueño:** Giorthy · **Creado:** 2026-08-11
**Alcance:** envío del recordatorio por WhatsApp al cliente que agendó — NO toca la notificación al dueño en la app móvil (ya funciona vía Realtime), NO permite responder ni reagendar desde el recordatorio.

---

## 1 · Resumen

**Hoy:** cuando se agenda una cita, el sistema guarda dos recordatorios (24h y 2h antes) en la base de datos, pero nadie se los envía al cliente. Cada 5 minutos, un job solo los marca como "listos" — el cliente nunca se entera.

**Después:** en el momento exacto (24h y 2h antes), el cliente recibe un WhatsApp real recordándole su cita.

---

## 2 · La historia

**ANTES** Diego agendó un corte de pelo para el martes a las 15:00. El lunes se le llenó la semana de pega y se olvidó por completo. El martes a las 15:10 el barbero lo llama — Diego no contesta, ya no le sirve llegar tarde. El turno queda vacío.

**DESPUÉS** El lunes a las 15:00, a Diego le suena el WhatsApp: *"🔔 Recordatorio: mañana tienes cita en Barbería Demo a las 15:00."* Dos horas antes de la cita, otro mensaje corto se lo vuelve a recordar. Diego llega a tiempo — y el turno no se pierde.

---

## 3 · Objetivos / No-objetivos

**O1** el cliente recibe su recordatorio por WhatsApp en la ventana correcta (24h y 2h antes), sin importar cuándo corra el job — con un margen de tolerancia de hasta 5 minutos
**O2** un recordatorio nunca se envía dos veces, aunque el job falle y se reintente
**O3** si la cita fue cancelada antes de la hora del recordatorio, no se envía nada
**O4** si falla el envío de un recordatorio (número inválido, error de red), no bloquea el envío de los demás recordatorios pendientes
**O5** un envío fallido se reintenta hasta 2 veces más (3 intentos en total) antes de darse por vencido

**NO1** no reabre la conversación — el cliente no puede responder para reagendar o cancelar desde ahí (eso ya lo maneja el flujo conversacional normal)
**NO2** no reintenta más de 3 veces en total — pasado ese límite se da por perdido y no vuelve a intentarlo
**NO3** no manda recordatorios de citas que ya pasaron (si el sistema estuvo caído varias horas, no dispara un aluvión de mensajes tardíos)

---

## 4 · Cómo funciona hoy → cómo va a funcionar

```
HOY                                    DESPUÉS

cita confirmada                        cita confirmada
 └─ se guardan 2 filas en `reminders`   └─ se guardan 2 filas en `reminders` (igual que hoy)
     (24h antes, 2h antes)
                                        cada 5 min, el job de recordatorios:
cada 5 min, el job de recordatorios:     └─ busca recordatorios pendientes y vencidos
 └─ marca sent=true                      └─ revisa que la cita siga confirmada
     (no envía nada)                     └─ busca el teléfono del cliente
                                          └─ envía el WhatsApp
                                          └─ marca sent=true
```

Reúsa lo que ya existe: `ReminderScheduler.tick()` (el job que ya corre cada 5 minutos), `WhatsAppMessenger.send_message()` (ya usado para el resto de la conversación), y el cifrado de teléfono que ya vive en `BookingRepository`.

---

## 5 · Los datos

Se reutilizan tablas existentes, y se agrega un solo campo nuevo para poder contar los reintentos:

| Tabla | Campo | Uso en este PRD |
|---|---|---|
| `reminders` | `send_at`, `sent`, `message_template`, `appointment_id` | ya existen — sin cambios |
| `reminders` | `attempts: número` ← **nuevo**, arranca en 0 | cuenta los intentos de envío fallidos; al llegar a 3, se da por vencido |
| `appointments` | `status`, `client_id` | leer para saber si la cita sigue `confirmed` y a quién pertenece |
| `clients` | `phone_encrypted` | desencriptar para obtener el número al que enviar el WhatsApp |

**Candado:** `reminders.sent` sigue siendo la señal de "ya terminó con esto" (enviado con éxito, o se dio por vencido) — `attempts` es lo que decide cuándo llegar a ese punto tras varios fallos.

---

## 6 · Pseudo-código — el acuerdo

```
CADA 5 MINUTOS, para cada recordatorio con sent=false y send_at ya vencido:

  ¿la cita asociada sigue "confirmed"?
    → si fue cancelada, marcar sent=true y seguir (no se envía nada)

  ¿tenemos el teléfono del cliente?
    → si no se puede obtener, marcar sent=true, loguear el error, seguir con el siguiente

  ENTONCES enviarle el mensaje ya guardado (message_template) por WhatsApp

  si el envío tuvo éxito:
    marcar sent=true

  si el envío falla (red, número inválido):
    sumar 1 a attempts
    ¿attempts ya llegó a 3?
      → sí: darse por vencido, marcar sent=true, loguear como fallo definitivo
      → no: dejarlo tal cual (sent=false) — el próximo tick, 5 minutos después, lo vuelve a intentar
```

**Promesas:** nunca se envía el mismo recordatorio dos veces · nunca se envía si la cita ya no está confirmada · un recordatorio fallido se reintenta hasta 3 veces en total y después se da por vencido · un fallo nunca bloquea a los demás recordatorios pendientes.

---

*El PRD guarda el razonamiento — la historia, qué se toca y cómo cambia — y nada del código final.*
