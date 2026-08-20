---
id: research-pipeline
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/DOCS_INDEX.md", "docs/engineering/PRESERVED_CAPABILITIES.md"]
related: ["01_KNOWLEDGE/MOC.md", "01_KNOWLEDGE/INDEX.md"]
tags: ["pipeline", "architecture", "entrypoint"]
aliases: ["Research Pipeline", "Pipeline de investigación"]
---

# Pipeline de investigación

Esta página explica cómo una idea recorría el laboratorio, de dato crudo a
ejecución. Es la vista de conjunto: cada etapa enlaza a su índice temático y a
la autoridad canónica correspondiente.

Ninguna idea completó el recorrido. La barrera nunca fue estadística: fue
económica, y siempre en la misma etapa.

```text
DATA → FEATURES → HYPOTHESIS → BACKTEST → VALIDATION → PASS / NO_PASS
                                                            ↓
                                            PAPER → SHADOW → DEMO
```

## Etapas

| # | Etapa | Qué decidía | Índice temático |
|---|---|---|---|
| 1 | **DATA** | Si el dato era completo, causal y reconciliable | [datasets](datasets/DATASET_INDEX.md) |
| 2 | **FEATURES** | Si la transformación era causal y no miraba al futuro | [métodos](methods/RESEARCH_METHODS_INDEX.md) |
| 3 | **HYPOTHESIS** | Qué se afirmaba, preregistrado antes de mirar | [investigación](../40_research/RESEARCH_INDEX.md) |
| 4 | **BACKTEST** | Cuánto PnL neto sobrevivía a costos y fills reales | [backtesting](backtesting/BACKTESTING_INDEX.md) |
| 5 | **VALIDATION** | Si el resultado era estable fuera de la muestra usada para elegir | [validación estadística](validation/STATISTICAL_VALIDATION_INDEX.md) |
| 6 | **PASS / NO_PASS** | El veredicto terminal, irreversible | [registro `NO_PASS`](campaigns/NO_PASS_REGISTRY.md) |
| 7 | **PAPER** | Si la política se comportaba igual sin dinero | [ejecución](execution/EXECUTION_INDEX.md) |
| 8 | **SHADOW** | Si el runtime sobrevivía al mercado en vivo, sin órdenes | [ejecución](execution/EXECUTION_INDEX.md) |
| 9 | **DEMO** | Si el ciclo completo de órdenes reconciliaba en testnet | [contabilidad](accounting/ACCOUNTING_INDEX.md) |

Transversales a todas las etapas: [riesgo](risk/RISK_INDEX.md),
[arquitectura](architecture/SYSTEM_MAP.md) y
[fallos verificables](failures/FAILURE_REGISTRY.md).

## Dónde se detuvo realmente

- Las etapas 1–4 se recorrieron muchas veces y funcionaron.
- La etapa 5 fue el filtro decisivo: los candidatos perdían estabilidad
  cronológica, transversal o de régimen en cuanto se evaluaban fuera de la
  muestra usada para seleccionarlos.
- La etapa 6 emitió `NO_PASS` en todas las campañas económicas cerradas y
  `INCONCLUSIVE_REPLAY_DEFECTS` en B33. `profitable_strategy_demonstrated=false`.
- Las etapas 7–9 se construyeron y probaron como **capacidad técnica**, nunca
  con un candidato económico promovido. B21.3.4 es su baseline preservada e
  inactiva; el shadow público B27.2R está detenido; Demo, mainnet autenticado,
  órdenes, margen, apalancamiento y dinero real están bloqueados.

VALIDATION y TEST permanecen sellados. Esta página describe un recorrido
histórico y no autoriza ninguna etapa. El alcance vivo es
[`docs/NEXT_MISSION.md`](../../docs/NEXT_MISSION.md).

## La restricción que gobernó todo

Un round trip sin movimiento de precio debe perder exactamente sus costos:

```text
Si ΔS = 0, entonces PnL neto = −(fees + spread + slippage + impacto + funding)
```

Esa identidad fue la prueba de que el replay era honesto, y el motivo por el que
varios resultados aparentemente positivos se cayeron al aplicarla. El cuello de
botella final del proyecto fue costo contra excursión adversa, no señal ni
potencia estadística.

Ver también: [capacidades preservadas](capabilities/PRESERVED_CAPABILITIES_INDEX.md)
y [la travesía de investigación](../40_research/RESEARCH_JOURNEY.md).
