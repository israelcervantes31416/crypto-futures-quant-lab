---
id: b25-b26-terminal-semantics
type: research
status: ACTIVE
authority: derived
created: 2026-07-29
updated: 2026-07-29
sources: ["docs/gates/b25/reproduction/B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md", "docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md"]
related: ["01_KNOWLEDGE/40_research/B25_REPRODUCTION.md", "01_KNOWLEDGE/40_research/RESEARCH_INDEX.md"]
tags: ["research", "b25", "b26", "attribution"]
aliases: ["Terminal Semantics Attribution"]
---

# Atribución de las semánticas terminales B25 vs B26

Página derivada. Autoridad primaria:
[`docs/gates/b25/reproduction/B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md`](../../docs/gates/b25/reproduction/B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md).

## Qué se midió

Único factor manipulado: `b25engine/replay.py` congelado (`7cd67e29…`) contra
HEAD (`15627fbd…`, commit `a41c584`). Mismo dataset, folds, features,
configuración, política de costos y driver. Control verificado contra la
evidencia terminal.

## Resultado

- `FOLD_ISOLATED`, el modo que decide el gate: **Δ = 0** en trades, gross, fees,
  slippage, funding, costos totales, net, PF, turnover, drawdown, folds
  positivos, mediana y net por fold. Sólo cambia contabilidad: 148 intents no
  ejecutables pasan a tener tipo (`END_OF_FOLD_CANCEL` 120,
  `NOT_EXECUTABLE_END_OF_PANEL` 20, `NEXT_OPEN_NOT_EXECUTABLE` 8),
  `MISSING_EXECUTION_PRICE` cae de 1 a 0 y el flat final se etiqueta
  `TERMINAL_FORCED_FLAT`.
- Capital continuo: −3 trades, gross −17.77, costos totales −2.62, net −15.14
  (−12.56 → −27.70), PF −0.0012, turnover −0.75, drawdown +0.0019, mediana de
  folds +5.63, error de estimación de costo −81 %.
- Gate: un solo criterio cambia de valor (`continuous_capital_net_strictly_positive`),
  ya fallaba y sigue fallando. **Cero flips PASS/FAIL**, mismo candidato
  seleccionado, `B25_TRAIN_NO_PASS` en ambos brazos.
- Ledger: auditoría sin diferencias, aislamiento de folds válido en los dos.

## Recomendación registrada

**Aislarlo en B26**: no aporta economía a B25, sí corrige contabilidad —por eso
no se descarta— y mantenerlo dentro de una fuente congelada cuesta el contrato de
reproducibilidad de la baseline. Ejecutar el aislamiento toca una baseline
preservada y requiere autorización humana explícita.

No hubo refactor, ni cambio de hashes, ni atribución completa B25→B26, ni
apertura de VALIDATION/TEST.
