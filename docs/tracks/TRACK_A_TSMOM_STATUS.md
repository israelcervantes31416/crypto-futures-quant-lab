# Track A — TSMOM 4h (estado)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado y utilidad de la línea TSMOM 4h (G0–G6), PAUSADA
**Autoridad:** realineación intradía 2026-07-17 + estados JSON de gate
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** duplicado de hashes/resultados (por referencia) ni autorización

## Resumen G0–G6 (por referencia)

TSMOM 90/30 sobre BTCUSDT+ETHUSDT, 4h primaria / daily control, costos
point-in-time, un solo trial de selección (N=1). Detalle vinculante en
`docs/core/CURRENT_STATE.md` y estados JSON de gate; **no se duplican hashes
aquí**.

- **G0–G4:** CERRADOS (datos G3 point-in-time, backtester causal G4 sintético).
- **G5:** CERRADO — **INCONCLUSIVE** definitivo; trial único ejecutado; N=1
  consumido (`selection_trial_budget_remaining=0`). No se afirma alpha.
- **G6:** contrato v1.1 ratificado/congelado; semántica causal D-35 auditada
  **PASS**; motor `g6eval/` implementado y verificado sintéticamente. Una
  corrida de Fase A sobre validation quedó **INVALIDADA**
  (PRE_ECONOMIC_EVALUABILITY, hallazgo G6R-M01) y fue corregida; **G6 no tiene
  resultado económico válido ni autorización**.

## Resultados e intentos inválidos

- Resultados económicos válidos: **ninguno** en G6; G5 INCONCLUSIVE es el único
  resultado y es válido pero no concluyente.
- Intento invalidado preservado byte-a-byte:
  `docs/gates/g6/runtime/G6_PHASE_A_ATTEMPT_ERRATA.json`
  (`scientific_result_valid=false`).

## Presupuestos

`validation` 1/1 y `test_opening` 1/1 **sin reservar**; N=1 de G5 consumido.

## Estado del track

**PAUSADO.** Prohibido, sin nuevo mandato USER: nuevas corridas G6, consumir
presupuestos, reinterpretar resultados, editar frozen, borrar evidencia.

Preservación: tag `track-a-g6-paused-20260717` y rama
`archive/track-a-g6-paused-20260717` (`e8a8283`); tag de restauración
`pre-intraday-realignment-20260717`.

## Utilidad futura (sin declararlo inútil)

- **Benchmark swing** para contrastar Track B intradía.
- **Filtro de régimen** (tendencia 4h) para condicionar señales intradía.
- **Infraestructura reutilizable:** datos point-in-time, motor causal, costos,
  funding, riesgo, particiones, validadores y tests — ver
  `docs/theory/INTRADAY_THEORY_REUSE_MAP.md`.

## Reanudación

Requiere mandato USER explícito y, si aplica, una versión de protocolo nueva.
