---
id: research-methods-index
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/DOCS_INDEX.md", "bibliografia/REDISTRIBUTION_POLICY.md"]
related: ["01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md", "01_KNOWLEDGE/40_research/RESEARCH_INDEX.md"]
tags: ["methods", "research", "entrypoint"]
aliases: ["Research Methods", "Métodos de investigación"]
---

# Índice de métodos de investigación

Qué familias de método se usaron y con qué controles. Esta página no es
autoridad: enruta hacia el canon y la bibliografía.

## Familias exploradas

- reglas sistemáticas y filtros de régimen;
- métodos estadísticos clásicos y contraste de hipótesis;
- modelado probabilístico y distribución de retornos;
- series de tiempo y procesos estocásticos;
- optimización y búsqueda de parámetros;
- machine learning y diseños híbridos;
- comportamiento transversal (cross-sectional) y relative value.

## Controles aplicados

El laboratorio trató estos controles como parte del método, no como un extra:

- preregistro de hipótesis antes de mirar resultados;
- separación estricta `TRAIN` / `VALIDATION` / `TEST`, con VALIDATION y TEST
  sellados;
- validación walk-forward y estabilidad por fold;
- controles nulos y pruebas adversas;
- corrección por selección múltiple;
- sensibilidad a parámetros, a costos y a turnover;
- detección de look-ahead y de fills no causales;
- concentración del resultado (dependencia de los mejores trades, días, meses,
  símbolos y regímenes).

## Lecciones metodológicas que no deben re-litigarse

Dos hallazgos del canon cambiaron la dirección del proyecto:

- **La volatilidad se predice; la dirección no.** Un pronóstico de volatilidad
  condiciona asequibilidad, tamaño y barreras, pero por paro opcional una
  política de barreras sobre un martingala tiene esperanza bruta exactamente
  cero.
- **Un edge puede ser real en bruto y aun así insuficiente.** La reversión
  medida existe, pero el costo la consume: el cuello de botella es costo contra
  excursión adversa.

Autoridad: [`docs/CURRENT_STATE.md`](../../../docs/CURRENT_STATE.md).

## Bibliografía

Las fuentes, notas propias, manifests y hashes están en `bibliografia/`, con su
[política de redistribución](../../../bibliografia/REDISTRIBUTION_POLICY.md).
Los PDF no redistribuibles se conservan locales y se reconstruyen desde las URL
del manifest. Registro derivado: [fuentes](../../10_sources/SOURCE_REGISTRY.md).

Ver también: [pipeline de investigación](../RESEARCH_PIPELINE.md),
[backtesting](../backtesting/BACKTESTING_INDEX.md) y
[validación estadística](../validation/STATISTICAL_VALIDATION_INDEX.md).
