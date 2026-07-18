> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/CURRENT_STATE.md`.

# Pausa de Track A (TSMOM 4h, G0–G6) — 2026-07-17

Registro puntual de la pausa de Track A por la realineación hacia trading
intradía automatizado (Track B). El estado operativo vigente vive en
`docs/core/CURRENT_STATE.md` y `docs/tracks/TRACK_A_TSMOM_STATUS.md`.

## Motivo estratégico

El proyecto se realinea hacia un bot intradía automatizado (Track B). El
trabajo TSMOM 4h (Track A) queda PAUSADO: se conserva íntegro como
investigación histórica, benchmark, estrategia swing candidata e
infraestructura reutilizable. No se declara fallido.

## Estado G0–G6 (referencia)

- G0–G4 CERRADOS. G5 CERRADO — INCONCLUSIVE; N=1 consumido
  (`selection_trial_budget_remaining=0`).
- G6: contrato v1.1 y semántica causal D-35 (carry-forward ilimitado)
  auditados PASS; motor verificado sintéticamente; una corrida de Fase A quedó
  INVALIDADA (PRE_ECONOMIC_EVALUABILITY, G6R-M01) y se corrigió. Sin resultado
  económico válido ni autorización.

## Evidencia y presupuestos

- Resultados económicos G6 válidos: ninguno.
- Intento invalidado preservado byte-a-byte:
  `docs/gates/g6/runtime/G6_PHASE_A_ATTEMPT_ERRATA.json`
  (`scientific_result_valid=false`).
- Presupuestos G6: `validation` 1/1 y `test_opening` 1/1 sin reservar; N=1 de
  G5 consumido. La realineación no consumió ningún presupuesto.
- Frozen intactos: v1.1 `e27f92bb…`, config `f8bdea0b…`, D-27/D-34/D-35/D-36…D-40.

## PR y preservación

Sin PR abiertos (PR #1–#22 MERGED/CLOSED; todo el contenido en `main`; toda
rama remota era ancestro de `main` con 0 commits únicos).

- Tag de restauración: `pre-intraday-realignment-20260717`.
- Tag head Track A: `track-a-g6-paused-20260717` → `e8a8283`.
- Rama de archivo: `archive/track-a-g6-paused-20260717` → `e8a8283`.

## Reanudación

Requiere mandato USER explícito. No reejecutar corridas G6, no consumir
presupuestos, no reinterpretar resultados, no editar frozen, no borrar
evidencia.
