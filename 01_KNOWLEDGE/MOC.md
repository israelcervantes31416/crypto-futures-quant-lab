---
id: knowledge-moc
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/START_HERE.md", "docs/CURRENT_STATE.md", "docs/DOCS_INDEX.md"]
related: ["01_KNOWLEDGE/INDEX.md", "01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md"]
tags: ["entrypoint", "moc", "knowledge"]
aliases: ["MOC", "Map of Content", "Mapa de contenido"]
---

# Mapa de contenido

Punto de entrada humano de la bóveda. Capa derivada: la autoridad canónica es
[`docs/START_HERE.md`](../docs/START_HERE.md).

El laboratorio está archivado. `profitable_strategy_demonstrated=false`.

## Empezar por aquí

| Si quieres… | Ve a |
|---|---|
| entender cómo funcionaba el laboratorio | [pipeline de investigación](20_wiki/RESEARCH_PIPELINE.md) |
| entender qué pasó y en qué orden | [la travesía de investigación](40_research/RESEARCH_JOURNEY.md) |
| saber el estado exacto de hoy | [estado vigente](20_wiki/authority/CURRENT_PROJECT_STATE.md) |
| ver todos los veredictos | [registro `NO_PASS`](20_wiki/campaigns/NO_PASS_REGISTRY.md) |
| saber qué vale la pena reutilizar | [capacidades preservadas](20_wiki/capabilities/PRESERVED_CAPABILITIES_INDEX.md) |
| saber qué NO repetir | [fallos verificables](20_wiki/failures/FAILURE_REGISTRY.md) |
| recuperar el canon final por mecanismo/activo | [visión final del archivo](50_final_canon/FINAL_OVERVIEW.md) |

## El recorrido

```text
DATA → FEATURES → HYPOTHESIS → BACKTEST → VALIDATION → PASS / NO_PASS
                                                            ↓
                                            PAPER → SHADOW → DEMO
```

Mapa completo de etapas: [pipeline de investigación](20_wiki/RESEARCH_PIPELINE.md).

## Por dominio

**Cómo se investigaba**

- [métodos de investigación](20_wiki/methods/RESEARCH_METHODS_INDEX.md)
- [backtesting](20_wiki/backtesting/BACKTESTING_INDEX.md)
- [validación estadística](20_wiki/validation/STATISTICAL_VALIDATION_INDEX.md)
- [conceptos](20_wiki/concepts/CONCEPT_INDEX.md)

**Qué se investigaba**

- [datasets](20_wiki/datasets/DATASET_INDEX.md)
- [estrategias](20_wiki/strategies/STRATEGY_INDEX.md)
- [campañas y baselines](20_wiki/campaigns/CAMPAIGN_INDEX.md)
- [índice de investigación](40_research/RESEARCH_INDEX.md)

**Cómo se ejecutaba**

- [arquitectura del sistema](20_wiki/architecture/SYSTEM_MAP.md)
- [ejecución](20_wiki/execution/EXECUTION_INDEX.md)
- [riesgo](20_wiki/risk/RISK_INDEX.md)
- [contabilidad](20_wiki/accounting/ACCOUNTING_INDEX.md)

**Qué quedó**

- [canon final del archivo](50_final_canon/FINAL_OVERVIEW.md)
- [near-misses](50_final_canon/NEAR_MISSES.md)
- [activos subutilizados](50_final_canon/UNDERUSED_ASSETS_AND_OPEN_QUESTIONS.md)
- [capacidades preservadas](20_wiki/capabilities/PRESERVED_CAPABILITIES_INDEX.md)
- [registro `NO_PASS`](20_wiki/campaigns/NO_PASS_REGISTRY.md)
- [fallos verificables](20_wiki/failures/FAILURE_REGISTRY.md)
- [travesía de investigación](40_research/RESEARCH_JOURNEY.md)

**Gobernanza**

- [jerarquía de autoridad](20_wiki/authority/AUTHORITY_HIERARCHY.md)
- [estado vigente](20_wiki/authority/CURRENT_PROJECT_STATE.md)
- [registro de decisiones](30_decisions/DECISION_LOG.md)
- [conflictos](30_decisions/CONFLICT_LOG.md)
- [fuentes](10_sources/SOURCE_REGISTRY.md)
- [log](LOG.md)

## Reglas de la bóveda

- Esta capa es **derivada**: el código, los tests y los artefactos reproducibles
  tienen más autoridad que cualquier página de aquí.
- No completar hechos internos con la web ni mezclar campañas, datasets, splits
  o configuraciones.
- No abrir datos sellados ni leer datasets grandes sin petición explícita.
- Ante una contradicción con el canon, gana el canon y se registra el conflicto
  en [conflictos](30_decisions/CONFLICT_LOG.md).

Índice plano y navegación alterna: [`INDEX.md`](INDEX.md).
