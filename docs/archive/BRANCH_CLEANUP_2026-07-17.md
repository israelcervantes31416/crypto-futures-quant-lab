> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/CURRENT_STATE.md`.

# Limpieza de ramas — 2026-07-17

Registro puntual de la limpieza de ramas durante la realineación intradía.

## Método

Toda rama remota se comparó con `main` (`git merge-base --is-ancestor` y
`git rev-list --count main..<b>`). Todas resultaron ancestros de `main` con
0 commits únicos. No había PR abiertos (PR #1–#22 MERGED/CLOSED). No hubo
commits huérfanos ni evidencia exclusiva.

## Conservadas (KEEP)

`main`; `chore/intraday-realignment-cleanup` (rama de la tarea);
`archive/track-a-g6-paused-20260717` → `e8a8283`.

## Tags

`pre-intraday-realignment-20260717` (main previo); `track-a-g6-paused-20260717`
→ `e8a8283`; previos `g1-ratified`, `v1.2`.

## Eliminadas (SAFE_DELETE — head en main, PR MERGED/CLOSED, unique=0)

Local y remota: audit/g5-v2-independent-final, audit/g6-d35-final-independent,
audit/g6-engine-correction-independent, audit/g6-engine-independent (local),
audit/g6-frozen-independent, audit/g6-phase-a-causal-fix (local),
audit/g6-v1.1-independent, docs/g6-engine-audit-fail,
docs/g6-phase-a-causal-fix-audit-fail, gate/g2-human-ratification,
gate/g3-data-foundation, gate/g4-backtester-foundation,
gate/g5-selection-trial, gate/g5-v2.1-final-trial, gate/g6-preregistration,
gate/g6-v1.1-contract-correction, gate/g6-validation-run, impl/g6-engine,
maintenance/g5-post-close-hardening, protocol/g5-preregistration-v2,
protocol/g5-v2.1-definitive-close, research/g5-point-in-time-evidence.

Tras eliminar: `git fetch --all --prune`. Remotas restantes: `origin/main`,
`origin/archive/track-a-g6-paused-20260717`.

## Confirmación

Ningún commit único quedó sin referencia: cada head eliminado era ancestro de
`main`, y el head máximo de Track A está fijado por tag y rama de archivo.
Recuperación desde `main`, el tag `pre-intraday-realignment-20260717` o
`archive/track-a-g6-paused-20260717`.
