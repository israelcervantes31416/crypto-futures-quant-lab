# Limpieza de worktrees y ramas

**Estado:** registro operativo
**Fecha:** 2026-08-09
**Repositorio:** `israelcervantes31416/crypto-futures-quant-lab`

## Worktrees antes

| Ruta | Rama / HEAD | Estado | En `main` / tag | Decisión |
|---|---|---|---|---|
| `Trading` | maintenance desde `main` / `65af272...` | misión no rastreada | sí / historia final | clon canónico; renombrado bloqueado por handle de workspace |
| `archived-worktree-B28` | detached / `ee18423...` | limpio; sólo `.pyc` ignorado | sí / `legacy-final-freeze-2026-07-31` | eliminado con `git worktree remove` |
| `archived-worktree-B29` | detached / `8f227e6...` | limpio; sólo `.pyc` ignorado | sí / mismo tag | eliminado con `git worktree remove` |
| `archived-worktree-B30` | detached / `d4424ef...` | limpio; sólo `.pyc` ignorado | sí / mismo tag | eliminado con `git worktree remove` |
| `archived-worktree-B31` | detached / `b2de585...` | limpio; sólo `.pyc` ignorado | sí / mismo tag | eliminado con `git worktree remove` |
| `archived-worktree-B33` | `b33/futures-flow-positioning-alpha` / `7c66b88...` | 12 modificados + 3 no rastreados | no / no | conservado: stop condition |

Las rutas administrativas antiguas de OneDrive se repararon antes de auditar.
Después de las cuatro retiradas se ejecutó `git worktree prune`. Permanecen el
clon canónico y B33.

## Ramas

El exceso provenía de la genealogía previa a consolidación. Se eliminaron
localmente, tras probar alcance desde `main` o tags: `archive/track-a-g6-paused-20260717`,
`b2/public-market-feeds`, `bot/b21-3-4-single-writer-recovery`,
`codex/canonical-vault-pointer` y
`research/b26-orthogonal-regime-moe-intraday-alpha`.

También se eliminaron sus cuatro ramas remotas publicadas (todas salvo el
puntero local `codex/canonical-vault-pointer`). Se conservaron:

- `main`;
- `research/b23-cost-aware-robust-alpha`: rama lateral divergente, publicada y
  preservada además en bundle, mantenida por prudencia histórica;
- `b33/futures-flow-positioning-alpha`: publicada, divergente y con trabajo
  local pendiente;
- `codex/legacy-environment-data-hygiene`: rama temporal de esta misión.

Los 19 tags se preservaron. No hubo rebase, amend, force-push ni reescritura.
El bundle de recuperación y los snapshots de ramas permanecen sin cambios.

## Renombrado pendiente

`Trading` se confirmó como clon canónico y la identidad remota/HEAD no cambió,
pero Windows rechazó el movimiento porque la sesión actual mantiene un handle
abierto. No se creó una segunda copia ni se hizo un traslado parcial. El único
acto pendiente es cerrar el workspace, renombrar la carpeta a
`~\Desktop\crypto-futures-quant-lab`, reabrirla y ejecutar:

```powershell
git worktree repair ~\Desktop\archived-worktree-B33
git status --short --branch
git worktree list --porcelain
```
