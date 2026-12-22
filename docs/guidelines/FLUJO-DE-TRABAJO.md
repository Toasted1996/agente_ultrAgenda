# Flujo de trabajo

Cómo trabajamos en este repo los dos (Toasted1996 y fernandogbz), con o sin Claude Code. Viene de un proyecto
anterior con otro cliente, adaptado a este equipo. Las reglas cortas están en `CLAUDE.md`; acá va el detalle.

---

## 1. Idea general

- **Cada integrante trabaja en su rama personal** (`whatsapp-agent` = Toasted1996, `fernandogbz` = fernandogbz)
  y decide cuándo integrarla a `master`. Nadie commitea directo en `master`, ni de documentación.
- **Lo que hace Claude** va en una rama aparte (`<rama-personal>-<tema>`, por ejemplo `fernandogbz-docs`) con PR
  hacia la rama personal del integrante, nunca hacia `master`.
- **El otro revisa y aprueba.** Un PR se une cuando lo aprobó el otro integrante. Con Claude Code: Claude hace
  el cambio, lo verifica y lo reporta; unir o subir es decisión de una persona, cada vez.
- **Nada se da por hecho sin verificarlo.** Se distingue «pasan los tests» de «lo probé en WhatsApp».
- **Nada se pierde.** Lo que no se hace en el momento queda en `docs/management/PROJECTS-PENDING.md`, no solo en
  el chat ni en la cabeza.

---

## 2. Repartirnos el trabajo sin pisarnos

1. **Antes de empezar**, la tarea tiene un Issue con responsable. Si no lo tiene, te lo asignas y avisas.
2. **Archivos calientes.** Si el otro tiene un PR abierto que toca un archivo, no lo cambies en paralelo:
   espera a que se una o coordinen quién lo hace. Hoy los calientes son `app/agent/core.py`, `main.py`,
   `app/booking.py` y `app/security/middleware.py` (PR #2).
3. **PRs frecuentes.** La rama personal se integra seguido (no acumular semanas): un PR con siete temas es
   difícil de revisar y genera conflictos. Commits chicos, uno por tema, para que el PR se lea commit a commit.
4. **Actualizar antes de abrir el PR:** `git fetch && git rebase origin/master` (en tu rama, nunca en `master`).
5. **Revisión cruzada:** cada uno revisa los PR del otro. Se puede pedir a Claude un `/code-review` del PR como
   primera pasada, pero la aprobación es humana.
6. **Comunicación:** un mensaje corto al abrir un PR y al unirlo. Lo que se decide en el chat se anota en el
   PR o en `PROJECTS-PENDING.md`.

### Tablero de tareas: dos opciones

| Opción | A favor | En contra |
|---|---|---|
| `PROJECTS-PENDING.md` (actual) | Claude lo lee y lo actualiza solo; queda versionado | Cambios al archivo en dos ramas a la vez pueden chocar |
| GitHub Issues + asignado + Project board | Notificaciones, se enlaza con los PR (`Closes #N`) | Claude necesita `gh` para leerlos |

**Decidido (21/12):** Issues para el reparto (responsable = *assignee*, etiquetas `en-pr-2`, `espera-pr-2`,
`seguridad`) y `PROJECTS-PENDING.md` para lo que surge en cada sesión. Los PR cierran su Issue con `Closes #N`.

---

## 3. Ciclo de cada cambio

```
1. Leer       CLAUDE.md, PROJECTS-PENDING.md, el plan si existe y el código que se toca (callers, tests)
2. Asignar    poner tu nombre en la tarea
3. Rama       desde tu rama personal: git switch -c fernandogbz-<tema> origin/fernandogbz
4. Cambio     el más chico que resuelve todo; nada "por si acaso"
5. Verificar  python -m pytest -q  (+ prueba en WhatsApp si cambia la conversación)
6. Pendientes anotar en PROJECTS-PENDING.md lo que quedó fuera, en el mismo momento
7. Commit     en español, Conventional Commits, sin créditos de coautor
8. PR         hacia tu rama personal: qué cambia, por qué, cómo se verificó, qué NO se verificó
9. Revisión   el otro aprueba → se une. Nunca --force sobre ramas compartidas
```

### Vía completa vs. vía corta

- **Vía completa** (features nuevas, cambios de esquema, decisiones discutibles): spec en
  `docs/superpowers/specs/AAAA-MM-DD-<slug>-design.md` → plan en `docs/superpowers/plans/AAAA-MM-DD-<slug>.md` →
  implementación con tests → PR. Con Claude: `/grilling` para interrogar la idea antes de escribir la spec.
- **Vía corta** (fixes, ajustes evidentes): rama, cambio, tests, PR.

Criterio: si alguien podría cuestionar la decisión en tres meses, vía completa.

### Reportes

Todo PR o reporte cierra con el comando de verificación, su salida y un estado: `COMPLETO`, `PARCIAL` o
`BLOQUEADO`.

---

## 4. Reglas duras

- **Sin secretos en el repo.** `.env.example` con placeholders; no se lee `.env` con Claude. Antes de commitear
  logs o documentos generados, buscar tokens, teléfonos y correos (ya se filtró un `server.log`, commit `859534d`).
- **PII** (RUT, teléfono, correo) solo cifrada; nunca en logs ni en `context_json` en claro.
- **Nada destructivo sin preguntar:** borrar ramas ajenas, resetear la base, borrar archivos del otro.
- **No cambiar lo que no se pidió** «de paso».
- **Nunca decir «acordamos» sin que esté escrito** en un PR, Issue o en `PROJECTS-PENDING.md`.

---

## 5. Documentación

| Dónde | Qué |
|---|---|
| `CLAUDE.md` | Contexto y reglas cortas (Claude lo lee en cada sesión) |
| `docs/guidelines/FLUJO-DE-TRABAJO.md` | Este archivo |
| `docs/management/PROJECTS-PENDING.md` | Pendientes y reparto |
| `docs/analisis/` | Análisis (arquitectura, vulnerabilidades, negocio) |
| `docs/superpowers/specs`, `plans` | Specs y planes de la vía completa |

---

## 6. Claude Code

- Skills de método: plugin `mattpocock-skills` (`grilling`, `codebase-design`, `tdd`, `diagnosing-bugs`,
  `code-review`). Una por tarea.
- Subagentes solo si hacen falta, con modelo barato para tareas mecánicas; máximo dos a la vez.
- Si la sesión se corta, todo debe poder retomarse desde `PROJECTS-PENDING.md` y las ramas commiteadas.
