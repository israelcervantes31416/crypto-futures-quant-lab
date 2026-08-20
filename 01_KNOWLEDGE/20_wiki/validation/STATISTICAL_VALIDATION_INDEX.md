---
id: statistical-validation-index
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/engineering/CANONICAL_BASELINES.md"]
related: ["01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md", "01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md"]
tags: ["validation", "statistics", "entrypoint"]
aliases: ["Statistical Validation", "Validación estadística"]
---

# Índice de validación estadística

La etapa donde murieron casi todos los candidatos. No por falta de significancia
estadística, sino por falta de estabilidad económica fuera de la muestra usada
para seleccionarlos.

## Baseline metodológica

B25 es la `CANONICAL_STATISTICAL_RESEARCH_BASELINE` y terminó
`B25_TRAIN_NO_PASS`. Se preserva como método, no como estrategia. B26 no la
mejora: su economía terminó `B26_TRAIN_NO_PASS`. Detalle:
[`CANONICAL_BASELINES.md`](../../../docs/engineering/CANONICAL_BASELINES.md).

## Criterios de estabilidad exigidos

Un candidato debía sobrevivir simultáneamente, no en promedio:

- expectativa neta positiva por operación;
- PnL neto positivo en escenario adverso, no sólo central;
- profit factor por encima del piso;
- drawdown y Expected Shortfall acotados;
- riesgo de ruina acotado;
- ambas mitades cronológicas positivas;
- mayoría de trimestres positivos;
- positividad tras retirar el mejor trade, día, semana y mes;
- independencia de un solo símbolo;
- concentración mensual acotada;
- supervivencia a perturbación pequeña de costos;
- muestra suficiente;
- significancia ajustada por selección múltiple.

## Por qué fallaban

El patrón se repitió a lo largo de las campañas: un candidato podía ser positivo
en bruto, incluso positivo en neto en estimación puntual, y aun así perder al
retirarle su mejor mes, al cambiar de símbolo, al cruzar un régimen distinto o al
aplicarle la corrección por haber probado muchas configuraciones.

La causa dominante en el cierre fue **inestabilidad**, no ausencia de señal.

## Sellado

VALIDATION y TEST de B24/B25/B26 permanecen sellados y no fueron abiertos.
B32 declaró una CONFIRMATION que nunca adquirió ni abrió. Un split sellado que
se consulta deja de ser evidencia independiente: por eso ningún candidato se
promovió después de mirar información sellada.

## Veredictos

Todos los veredictos terminales y su causa económica verificable están en el
[registro `NO_PASS`](../campaigns/NO_PASS_REGISTRY.md) y en el
[índice de campañas](../campaigns/CAMPAIGN_INDEX.md).
`profitable_strategy_demonstrated=false`.

Ver también: [pipeline de investigación](../RESEARCH_PIPELINE.md),
[métodos](../methods/RESEARCH_METHODS_INDEX.md),
[backtesting](../backtesting/BACKTESTING_INDEX.md) y
[riesgo](../risk/RISK_INDEX.md).
