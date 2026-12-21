# agente_ultrAgenda — Contexto

Agente de WhatsApp que agenda citas en el Supabase de la app UltrAgenda. Hoy: un negocio (barbería). Meta: multi-negocio y multi-rubro.
Equipo: Toasted1996 (dueño del repo) y fernandogbz. Flujo completo en `docs/guidelines/FLUJO-DE-TRABAJO.md`.

## Antes de escribir código

1. Lee `docs/management/PROJECTS-PENDING.md` (pendientes, quién hace qué, archivos que no tocar)
2. Lee `docs/analisis/2026-12-21-analisis-inicial.md` (arquitectura, vulnerabilidades, plan)
3. Si la tarea tiene plan en `docs/superpowers/plans/`, léelo

## Stack

Python 3.12 · FastAPI · Supabase (service_role) · WhatsApp Cloud API · LLM detrás de `BaseLLM` (hoy Ollama) · pytest.
El esquema real de la BD vive en el repo de la app móvil; `db/schema.sql` es del diseño viejo (Telegram).

## Reglas duras

**Nada se marca como terminado sin que `python -m pytest -q` pase.**

**Sin secretos en el repositorio.** `.env.example` con placeholders. No leer `.env`.

**Nunca unir nada a `master` sin permiso explícito del usuario, para ese merge concreto.**
Cada integrante trabaja en su rama personal (`whatsapp-agent` = Toasted1996, `fernandogbz` = fernandogbz) y la
decide cuándo integrarla a `master`. Claude trabaja en una rama aparte (`<rama-personal>-<tema>`) y abre el PR
hacia la rama personal del integrante que lo está usando, nunca hacia `master`. Tampoco commits directos en
`master`, ni push sin orden. Nunca `--force`.

**No tocar archivos que el otro tiene en un PR abierto** (ver `PROJECTS-PENDING.md`).

**Sin créditos de coautor** en commits ni PR.

**Todo lo que no se haga de inmediato se anota como pendiente**, en el mismo turno, en
`docs/management/PROJECTS-PENDING.md`: qué falta y por qué. Al cerrarlo, se tacha ahí.

**Nunca decir «acordamos» sin verificarlo**: si no hay confirmación explícita, es propuesta pendiente.

**PII**: RUT, teléfono y correo solo cifrados; nunca en logs ni en `context_json` en claro.

**El LLM no le escribe texto libre al cliente** (solo JSON validado) salvo decisión explícita registrada.

## Convenciones

- Commits en español, Conventional Commits: `fix(webhook): idempotencia por message id`
- Respuestas en español, con detalle técnico (archivo:línea)
- Reportes cierran con el comando de verificación, su salida y estado `COMPLETO` / `PARCIAL` / `BLOQUEADO`

## Skills

Plugin `mattpocock-skills` para método (`grilling`, `codebase-design`, `tdd`, `code-review`, `diagnosing-bugs`). Una por tarea.

## Qué NO hacer

- No hacer push ni abrir PR sin orden
- No cambiar de framework ni de BD
- No tocar el esquema de Supabase sin coordinar con la app móvil
