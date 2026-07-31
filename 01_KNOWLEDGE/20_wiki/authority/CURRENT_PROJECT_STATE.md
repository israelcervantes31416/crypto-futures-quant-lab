---
id: current-project-state
type: authority
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-31
sources: ["docs/CURRENT_STATE.md", "docs/START_HERE.md", "docs/NEXT_MISSION.md"]
related: ["00_HOME/CURRENT_STATE.md", "01_KNOWLEDGE/20_wiki/campaigns/CAMPAIGN_INDEX.md"]
tags: ["state", "authority"]
aliases: ["Current Project State"]
---

# Estado vigente del proyecto

Esta página no es autoridad primaria. Consultar
[`docs/CURRENT_STATE.md`](../../../docs/CURRENT_STATE.md).

## Hechos

- `profitable_strategy_demonstrated=false`.
- B21.3.4 es baseline técnica inactiva.
- B25 es baseline estadística `B25_TRAIN_NO_PASS`.
- B26 conserva collector/durabilidad; su economía es
  `B26_TRAIN_NO_PASS` y no mejora B25.
- B28 terminó `B28_ECONOMIC_NO_PASS`; ninguna familia pasó a shadow.
- B29 terminó `B29_ECONOMIC_NO_PASS`; ningún candidato pasó a shadow.
- B30 terminó `B30_ECONOMIC_NO_PASS`.
- B31 terminó `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`.
- B32 terminó `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`;
  `eligible_count=0` y CONFIRMATION permaneció sin abrir.
- Track A está pausado; G5 cerró `INCONCLUSIVE` y G6 no tiene resultado válido.

## Restricciones

- VALIDATION/TEST permanecen sellados.
- Sólo continúa el shadow público B27.2R ya autorizado. Shadow B29, Demo,
  mainnet autenticado, órdenes, margen, apalancamiento y dinero real están
  bloqueados.
- TRAIN, backtests, búsqueda y tuning requieren un nuevo mandato en
  [`docs/NEXT_MISSION.md`](../../../docs/NEXT_MISSION.md).
- Misión B32 terminal:
  [`docs/missions/B32_RESULT.md`](../../../docs/missions/B32_RESULT.md).

## Última unidad científica

- B32: 1,600 trials DEVELOPMENT y diez finalistas SELECTION.
- Mejor trend adverso +16,057.34 y PF 1.473, pero DD 8,194.13, ES 801.56,
  4/8 trimestres positivos y riesgo de ruina 19.1%.
- Ningún candidato pasó toda la floor; CONFIRMATION no se adquirió ni abrió.
- Evidencia:
  [`B32_FINAL_RESULT.json`](../../../docs/evidence/B32_FINAL_RESULT.json).
