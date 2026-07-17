# Ratificación G6 — acto USER 2026-07-16

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** ratificación de O-22…O-26 y freeze del preregistro G6
**Autoridad:** USER
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** autorización de ejecución, implementación, aperturas ni G7

El USER ratificó expresamente, sin observar resultados nuevos:

- **O-22 → D-36:** el preregistro G6 se aprueba y congela como contrato
  (`../frozen/G6_PREREGISTRATION_v1.0.md`).
- **O-23 → D-37:** presupuestos independientes `validation_budget=1` y
  `test_opening_budget=1`; nada se reserva ni consume en esta tarea.
- **O-24 → D-38:** cobertura de mark solo causal point-in-time con
  procedencia verificable y hash congelado; prohibidos proxies, `mark=last`,
  backfills sintéticos y reconstrucciones favorables; si no alcanza, G6
  cierra NON_EVALUABLE sin abrir test.
- **O-25 → D-39:** la apertura única del test exige validation con ≥12
  bloques 30d completos evaluables, mismas reglas congeladas, cero acceso
  anticipado, cero tuning adaptativo y auditoría BLOCKER=0/MATERIAL=0.
- **O-26 → D-40:** G7 solo con G6 final PASS y auditoría post-resultado
  válida; FAIL/NON_EVALUABLE/INCONCLUSIVE mantienen G7 bloqueado.

El registro machine-readable con budgets y exclusiones es
[`G6_RATIFICATION_2026-07-16.json`](G6_RATIFICATION_2026-07-16.json).
Permanecen: `g6_authorized=false`, `validation_open=false`,
`test_final_locked=true`, `g7_authorized=false`, testnet/live/dinero real
bloqueados. El motor G6 sigue sin implementar.
