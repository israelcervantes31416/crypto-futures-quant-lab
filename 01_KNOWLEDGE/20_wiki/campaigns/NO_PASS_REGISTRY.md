---
id: no-pass-registry
type: campaign
status: NO_PASS
authority: derived
created: 2026-07-28
updated: 2026-09-19
sources: ["docs/CURRENT_STATE.md", "docs/missions/B32_RESULT.md", "docs/engineering/PRESERVED_CAPABILITIES.md", "docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md", "docs/consolidation/ACTIVE_CODE_SURFACE.json"]
related: ["01_KNOWLEDGE/20_wiki/campaigns/CAMPAIGN_INDEX.md", "01_KNOWLEDGE/20_wiki/failures/FAILURE_REGISTRY.md"]
tags: ["campaigns", "no-pass"]
aliases: ["NO PASS Registry"]
---

# Registro `NO_PASS`

| Identificador | Estado terminal | Causa económica verificable |
|---|---|---|
| B22 | `NO_PASS` | La fuente seleccionada no detalla la causa; tooling preservado, motor inactivo. |
| B24 | `B24_TRAIN_NO_PASS` | La fuente seleccionada no detalla la causa; investigación preservada, inactiva. |
| B25 | `B25_TRAIN_NO_PASS` | No demuestra rentabilidad; el motor estadístico se preserva como baseline metodológica. |
| B26 | `B26_TRAIN_NO_PASS` | Gross negativo, neto −504.79 USDT, PF 0.7905, 2/7 folds y 29/47 criterios fallidos. |
| B27 | `NO_PASS` | Order flow prospectivo con muestra incompleta y reconciliación fallida; colector y shadow detenidos. |
| B28 | `B28_ECONOMIC_NO_PASS` | H sin gross edge; S gross insuficiente para costos; L gross/net/drawdown fallidos. |
| B29 | `B29_ECONOMIC_NO_PASS` | Stopping neto positivo pero dependiente de ETH; fixed 8h transversal con 27/30 trades mínimos. |
| B30 | `B30_ECONOMIC_NO_PASS` | Escala bien predicha, pero el candidato limpio tuvo net adverso negativo y muestra insuficiente. |
| B31 | `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS` | Reversión bruta insuficiente ante fill posterior, stop y costos; confirmación net −7.20. |
| B32 | `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH` | 1,600 trials y 10 finalistas; ninguno combinó PnL adverso, estabilidad trimestral y supervivencia. CONFIRMATION no se abrió. |
| B33 | artefacto emitido `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`; autoridad exacta degradada | 2,664 trials y 12 finalistas; los doce fallaron los gates emitidos y CONFIRMATION no se abrió. Defectos reproducidos del replay impiden tratar sus magnitudes como economía exacta; clasificación canónica `INCONCLUSIVE_REPLAY_DEFECTS`. |

Fuentes: [estado canónico](../../../docs/CURRENT_STATE.md),
[capacidades](../../../docs/engineering/PRESERVED_CAPABILITIES.md) y
[componentes rechazados](../../../docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md).
El estado exacto de B24 está en la
[superficie activa](../../../docs/consolidation/ACTIVE_CODE_SURFACE.json).
El cierre B32 está en
[`docs/missions/B32_RESULT.md`](../../../docs/missions/B32_RESULT.md).

B33 aparece en la tabla con el artefacto que emitió, pero no es un
`NO_PASS` definitivo: su autoridad económica exacta se preserva como
`INCONCLUSIVE_REPLAY_DEFECTS`. Su estado vive en
el [estado vigente](../authority/CURRENT_PROJECT_STATE.md) y en el
[índice de campañas](CAMPAIGN_INDEX.md).

Un `NO_PASS` no es una hipótesis vigente y no autoriza retuning o nuevas
corridas.
