# Limpieza de worktrees y ramas

**Estado:** registro operativo
**Fecha:** 2026-08-09; actualizado 2026-08-20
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
- `codex/legacy-environment-data-hygiene`: rama temporal de esta misión, ya
  integrada y eliminada (ver «Cierre» más abajo).

Los 19 tags se preservaron. No hubo rebase, amend, force-push ni reescritura.
El bundle de recuperación y los snapshots de ramas permanecen sin cambios.

## Renombrado — completado

El renombrado quedó ejecutado. La raíz canónica es
`~\Desktop\crypto-futures-quant-lab` y el worktree B33 es
`~\Desktop\crypto-futures-quant-lab_B33`. `git worktree repair` se
aplicó y `git worktree list --porcelain` reporta ambos worktrees sanos, sin
rutas administrativas rotas. No se creó una segunda copia ni hubo traslado
parcial.

## Cierre

- `codex/legacy-environment-data-hygiene` se integró a `main` mediante el PR
  `#104` (merge `f70fa854172c5413656921c33e8957364e4af1e2`) y se eliminó local y
  remotamente sólo después de comprobar que no conservaba commits únicos.
- Un ref local roto bajo `refs/codex/turn-diffs/checkpoints/`, generado por
  herramientas externas y apuntando a un árbol en lugar de a un commit, impedía
  `git fetch`. Se eliminó tras registrar su contenido; no contenía historia
  alcanzable.
- Ramas conservadas y su motivo verificable:

| Rama | Commits únicos fuera de `main` | En algún tag | Decisión |
|---|---|---|---|
| `main` | — | sí | KEEP |
| `research/b23-cost-aware-robust-alpha` | 4 | no | KEEP |
| `b33/futures-flow-positioning-alpha` | 16 | no | KEEP |

- Los 19 tags se preservan y todos resuelven a un commit. `git fsck` no reporta
  objetos faltantes ni corrupción.
- Sin rebase, amend, force-push ni reescritura de historia publicada.

## Trabajo local B33 sin comprometer — requiere decisión USER

El worktree `crypto-futures-quant-lab_B33` mantiene 11 archivos modificados y 3
sin rastrear que **no existen en ningún commit ni en el remoto**. Entre ellos
`docs/evidence/B33_FINAL_RESULT.json`, `docs/evidence/B33_ARTIFACT_MANIFEST.json`
y `docs/missions/B33_RESULT.md`, además de modificaciones a `docs/CURRENT_STATE.md`,
`docs/NEXT_MISSION.md` y `docs/CANONICAL_DOCS.json`.

Ese material declara `final_status = B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`,
distinto de la clasificación canónica vigente en `main`,
`INCONCLUSIVE_REPLAY_DEFECTS`. Coincide con el canon en
`profitable_strategy_demonstrated=false`.

Integrar o descartar ese trabajo cambiaría una clasificación científica
terminal, así que **no se toca sin mandato USER explícito** y, si llega, debe
pasar por la skill `quant-research-change`. Mientras tanto el worktree se deja
intacto y existe una copia de seguridad fuera de Git en
`%TRADING_DATA_ROOT%\External\crypto-futures-quant-lab-repository-local\b33_uncommitted_safety_20260820\`
(parche de los archivos rastreados, copia de los no rastreados, HEAD y estado).

Riesgo residual: mientras el trabajo siga sólo en el working tree, depende de un
único disco. La copia externa lo mitiga, no lo elimina.
