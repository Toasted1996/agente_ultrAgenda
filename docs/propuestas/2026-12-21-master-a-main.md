# Propuesta: renombrar `master` → `main`

**Estado:** propuesta, decide el dueño del repo (Toasted1996). **Autor:** fernandogbz.

## Por qué

- `main` es el nombre por defecto de GitHub y de `git init` desde hace años; las guías, plantillas de CI y
  herramientas (incluido Claude Code) lo asumen.
- Unifica con el resto de los proyectos del equipo.

## Cómo (lo hace el dueño, 2 minutos)

1. GitHub → Settings → General → Default branch → lápiz → renombrar `master` a `main`.
   GitHub redirige los enlaces viejos y **reapunta los PR abiertos** (#2 y el de `fernandogbz`) a `main`.
2. Cada uno, en su copia local:

   ```bash
   git branch -m master main
   git fetch origin
   git branch -u origin/main main
   git remote set-head origin -a
   ```

3. Reemplazar `master` por `main` en `CLAUDE.md`, `docs/guidelines/FLUJO-DE-TRABAJO.md` y
   `docs/management/PROJECTS-PENDING.md` (un commit en cualquiera de las dos ramas personales).

## Riesgos

- Ninguno para el código: no hay CI ni despliegues que apunten a `master` en este repo.
- Mejor hacerlo **después de unir el PR #2**, para no mover la base de un PR grande mientras se revisa.
