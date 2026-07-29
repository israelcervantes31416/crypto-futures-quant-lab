---
id: current-project-state
type: authority
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-29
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
- Track A está pausado; G5 cerró `INCONCLUSIVE` y G6 no tiene resultado válido.

## Restricciones

- VALIDATION/TEST permanecen sellados.
- Shadow, Demo, mainnet autenticado, órdenes, margen, apalancamiento operativo
  y dinero real están bloqueados.
- TRAIN, backtests, búsqueda y tuning sólo dentro del alcance vigente de
  [`docs/NEXT_MISSION.md`](../../../docs/NEXT_MISSION.md).
- Misión vigente, FASE 3 completada sin iniciar investigación posterior:
  [`docs/missions/INTRADAY_ALPHA_DISCOVERY.md`](../../../docs/missions/INTRADAY_ALPHA_DISCOVERY.md).

## Última unidad científica

- Atribución B25→B26 completa en TRAIN: B26 quedó −551.105014 USDT net relativo;
  el deterioro de gross superó el ahorro de costos.
- Router aprendido: mayor daño aislado (−581.074045 USDT).
- VALIDATION/TEST/OOS no se abrieron; no hubo promoción ni nueva campaña.
- Autoridad:
  [`B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](../../../docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md).
