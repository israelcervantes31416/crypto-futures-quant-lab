---
id: research-index
type: research
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/missions/B32_RESULT.md", "docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md", "docs/NEXT_MISSION.md"]
related: ["01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md", "01_KNOWLEDGE/30_decisions/CONFLICT_LOG.md"]
tags: ["research", "entrypoint"]
aliases: ["Research Index"]
---

# Índice de investigación

El laboratorio está archivado y no tiene unidades de investigación en curso.
La última campaña ejecutada fue B33, preservada como
`INCONCLUSIVE_REPLAY_DEFECTS`; la última campaña económica cerrada fue B32,
`B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`: trend y cross-sectional
conservaron PnL adverso positivo en algunos finalistas, pero ninguno sobrevivió
simultáneamente estabilidad trimestral, drawdown, ES y riesgo de ruina;
relative value fue negativo. CONFIRMATION no se abrió. B27.2R no autoriza
continuidad: colector y shadow están detenidos. El alcance sólo es válido en
[`docs/NEXT_MISSION.md`](../../docs/NEXT_MISSION.md); esta página no autoriza
nada.

El recorrido completo, en orden y con lo aprendido en cada etapa, está en
[la travesía de investigación](RESEARCH_JOURNEY.md).

Unidades ejecutadas de la misión:

- [reproducción de B25 (FASE 2)](B25_REPRODUCTION.md) —
  `B25_REPRODUCED_WITH_EXPLAINED_DIFFERENCES`.
- [semánticas terminales B25 vs B26](B25_B26_TERMINAL_SEMANTICS.md) — Δ = 0 en el
  modo que decide el gate; recomendación: aislar en B26.
- [fundación prospectiva B27](B27_PROSPECTIVE_FOUNDATION.md) — `UNVERIFIED`:
  fundación construida, colección prospectiva bloqueada por el stream de trades.
- [atribución económica completa B25 → B26](B25_B26_ECONOMIC_ATTRIBUTION.md) —
  `B25_B26_ATTRIBUTION_COMPLETE`; la pérdida de gross domina el ahorro de
  costos y el router aprendido es el mayor bloque perjudicial aislado.
- [resultado compacto B28](../../docs/evidence/B28_HISTORICAL_RESULT.json) —
  tres familias exactas, cero candidato elegible y cero shadow/Demo.
- [resultado compacto B29](../../docs/evidence/B29_HISTORICAL_RESULT.json) —
  un mecanismo event-level integrado, cero candidato elegible y cero
  shadow/Demo.
- [resultado B32](../../docs/missions/B32_RESULT.md) — 1,600 trials, diez
  finalistas, cero candidato elegible y CONFIRMATION intacta.
- B33 — 2,664 trials, 40 supervivientes y 12 finalistas congelados sin
  retuning; el replay presentó defectos que impiden una conclusión económica
  definitiva. Defectos catalogados en
  [`KNOWN_ECONOMIC_FAILURES.md`](../../artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md).

Conocimiento preservado que enruta esta página:

- [campañas y baselines](../20_wiki/campaigns/CAMPAIGN_INDEX.md);
- [resultados `NO_PASS`](../20_wiki/campaigns/NO_PASS_REGISTRY.md);
- [fallos verificables](../20_wiki/failures/FAILURE_REGISTRY.md);
- [conflictos abiertos](../30_decisions/CONFLICT_LOG.md);
- [fuentes](../10_sources/SOURCE_REGISTRY.md);
- [métodos de investigación](../20_wiki/methods/RESEARCH_METHODS_INDEX.md);
- [backtesting](../20_wiki/backtesting/BACKTESTING_INDEX.md);
- [validación estadística](../20_wiki/validation/STATISTICAL_VALIDATION_INDEX.md).

TRAIN, backtests, búsqueda y tuning sólo dentro del alcance vigente de
`docs/NEXT_MISSION.md`. VALIDATION, TEST y OOS permanecen sellados.
