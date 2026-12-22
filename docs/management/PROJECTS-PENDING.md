# Pendientes

**El reparto de tareas se lleva en GitHub Issues** (#5 a #32), con responsable asignado. Este archivo es para lo
que surge en cada sesión de trabajo y todavía no tiene Issue, y para las decisiones abiertas.
Al cerrar algo: `- [x] ~~texto~~ — hecho el DD/MM (rama / PR)`.
Detalle técnico de cada código (V1, B2…) en `docs/analisis/2026-12-21-analisis-inicial.md`.

## Etiquetas de los Issues

| Etiqueta | Significa |
|---|---|
| `en-pr-2` | Ya lo cubre el PR #2 (`whatsapp-agent`); se cierra al unirlo |
| `espera-pr-2` | Toca archivos del PR #2 (`core.py`, `main.py`, `booking.py`, `middleware.py`): empezar cuando se una |
| `seguridad` | Vulnerabilidad o privacidad |

## Reparto inicial (propuesta, ajustar en los Issues)

| Responsable | Issues |
|---|---|
| Toasted1996 | #5–#11 (PR #2), #12 doble reserva |
| fernandogbz, ahora | #13–#19 |
| fernandogbz, después del PR #2 | #20–#26 |
| Sin asignar | #27–#32 |

## Decisiones pendientes

- [x] ~~Dónde llevar las tareas~~ — GitHub Issues, decidido el 21/12 (fernandogbz).
- [ ] Confirmar el reparto con Toasted1996.
- [ ] Renombrar `master` → `main` (decide el dueño del repo; ver `docs/propuestas/2026-12-21-master-a-main.md`).
- [ ] Primer rubro piloto después de barberías (sugerido: veterinaria o taller).
- [ ] Herramienta para recordatorios del equipo («Duet» u otra): por definir qué es y cómo se integra.

## Para más adelante

- [ ] Esquema real de Supabase en este repo (hoy vive en el repo de la app móvil). Se ve después.
- [ ] Credenciales de prueba compartidas (Meta + Supabase de desarrollo) para probar de punta a punta.
