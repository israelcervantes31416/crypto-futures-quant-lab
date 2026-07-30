---
id: current-project-state
type: authority
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-30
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
- Track A está pausado; G5 cerró `INCONCLUSIVE` y G6 no tiene resultado válido.

## Restricciones

- VALIDATION/TEST permanecen sellados.
- Sólo continúa el shadow público B27.2R ya autorizado. Shadow B29, Demo,
  mainnet autenticado, órdenes, margen, apalancamiento y dinero real están
  bloqueados.
- TRAIN, backtests, búsqueda y tuning sólo dentro del alcance vigente de
  [`docs/NEXT_MISSION.md`](../../../docs/NEXT_MISSION.md).
- Misión B29 terminal:
  [`docs/missions/B29_CROSS_MARKET_EVENT_LEVEL_LATENT_INTENSITY_ALPHA.md`](../../../docs/missions/B29_CROSS_MARKET_EVENT_LEVEL_LATENT_INTENSITY_ALPHA.md).

## Última unidad científica

- B29 fixed 8h: net +19.44, adverso +18.49 y ambos símbolos positivos, pero
  27/30 trades mínimos.
- B29 stopping final: gross +12.88, net +8.44, adverso +7.33 y PF 1.94;
  BTC −0.82 tras remover ETH.
- VALIDATION/TEST/OOS y resultados prospectivos B27.2R no se usaron.
- Evidencia:
  [`B29_HISTORICAL_RESULT.json`](../../../docs/evidence/B29_HISTORICAL_RESULT.json).
