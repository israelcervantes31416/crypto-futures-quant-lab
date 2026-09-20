---
id: current-project-state
type: authority
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-09-19
sources: ["docs/CURRENT_STATE.md", "docs/START_HERE.md", "docs/NEXT_MISSION.md"]
related: ["00_HOME/CURRENT_STATE.md", "01_KNOWLEDGE/20_wiki/campaigns/CAMPAIGN_INDEX.md"]
tags: ["state", "authority"]
aliases: ["Current Project State"]
---

# Estado vigente del proyecto

Esta página no es autoridad primaria. Consultar
[`docs/CURRENT_STATE.md`](../../../docs/CURRENT_STATE.md), cuyo estado es
`ARCHIVED_RESEARCH_AND_TOOLBOX_CANON` con corte 2026-08-20.

## Hechos

- `profitable_strategy_demonstrated=false`.
- El laboratorio está archivado: no hay campañas, colectores ni procesos
  activos. Toda investigación nueva continúa en
  `btc-futures-autonomous-alpha`.
- B21.3.4 es baseline técnica inactiva.
- B25 es baseline estadística `B25_TRAIN_NO_PASS`.
- B26 conserva collector/durabilidad; su economía es
  `B26_TRAIN_NO_PASS` y no mejora B25.
- B27 terminó `NO_PASS`: muestra incompleta y reconciliación fallida.
- B28 terminó `B28_ECONOMIC_NO_PASS`; ninguna familia pasó a shadow.
- B29 terminó `B29_ECONOMIC_NO_PASS`; ningún candidato pasó a shadow.
- B30 terminó `B30_ECONOMIC_NO_PASS`.
- B31 terminó `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`.
- B32 terminó `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`;
  `eligible_count=0` y CONFIRMATION permaneció sin abrir.
- B33 se preserva como `INCONCLUSIVE_REPLAY_DEFECTS`: no es PASS ni NO_PASS
  definitivo y su replay no debe copiarse.
- Track A está pausado; G5 cerró `INCONCLUSIVE` y G6 no tiene resultado válido.

## Restricciones

- VALIDATION/TEST permanecen sellados.
- B27.2R ya no autoriza continuidad: colector y shadow están detenidos. Shadow
  de estrategia, Demo, mainnet autenticado, órdenes, margen, apalancamiento y
  dinero real están bloqueados.
- TRAIN, backtests, búsqueda y tuning requieren un nuevo mandato en
  [`docs/NEXT_MISSION.md`](../../../docs/NEXT_MISSION.md).
- Cierre legado y export reproducible:
  [`artifacts/legacy_final_export/`](../../../artifacts/legacy_final_export/).

## Última unidad científica

- B33: 2,664 trials, 40 supervivientes y 12 finalistas congelados.
- El replay presentó defectos que impiden una conclusión económica definitiva,
  por lo que la campaña no se clasifica como NO_PASS.
- Los 12 finalistas se conservan sin retuning, únicamente para reproducción en
  un motor económico independiente.
- Defectos y fallos económicos catalogados:
  [`KNOWN_ECONOMIC_FAILURES.md`](../../../artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md).

La unidad económica cerrada inmediatamente anterior es B32:
[`B32_FINAL_RESULT.json`](../../../docs/evidence/B32_FINAL_RESULT.json).
