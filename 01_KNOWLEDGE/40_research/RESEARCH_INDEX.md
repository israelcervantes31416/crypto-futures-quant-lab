---
id: research-index
type: research
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-30
sources: ["docs/CURRENT_STATE.md", "docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md", "docs/NEXT_MISSION.md", "docs/missions/B29_CROSS_MARKET_EVENT_LEVEL_LATENT_INTENSITY_ALPHA.md"]
related: ["01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md", "01_KNOWLEDGE/30_decisions/CONFLICT_LOG.md"]
tags: ["research", "entrypoint"]
aliases: ["Research Index"]
---

# Índice de investigación

B29 terminó `B29_ECONOMIC_NO_PASS`: fixed 8h fue transversal pero con muestra
insuficiente, y el stopping adaptativo dependió de ETH. Ningún candidato pasó
a shadow. B27.2R continúa operativamente sin ser fuente de selección B29. El
alcance sólo es válido en
[`docs/NEXT_MISSION.md`](../../docs/NEXT_MISSION.md); esta página no autoriza
nada.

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

Conocimiento preservado que enruta esta página:

- [campañas y baselines](../20_wiki/campaigns/CAMPAIGN_INDEX.md);
- [resultados `NO_PASS`](../20_wiki/campaigns/NO_PASS_REGISTRY.md);
- [fallos verificables](../20_wiki/failures/FAILURE_REGISTRY.md);
- [conflictos abiertos](../30_decisions/CONFLICT_LOG.md);
- [fuentes](../10_sources/SOURCE_REGISTRY.md).

TRAIN, backtests, búsqueda y tuning sólo dentro del alcance vigente de
`docs/NEXT_MISSION.md`. VALIDATION, TEST y OOS permanecen sellados.
