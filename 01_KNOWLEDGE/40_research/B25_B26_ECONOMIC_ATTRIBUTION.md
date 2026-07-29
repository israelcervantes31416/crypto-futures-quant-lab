---
id: b25-b26-economic-attribution
type: research
status: ACTIVE
authority: derived
created: 2026-07-29
updated: 2026-07-29
sources: ["docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md", "docs/gates/b26/attribution/B25_B26_ATTRIBUTION_RESULT_2026-07-29.json", "docs/gates/b26/attribution/B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv"]
related: ["01_KNOWLEDGE/40_research/B25_REPRODUCTION.md", "01_KNOWLEDGE/40_research/B25_B26_TERMINAL_SEMANTICS.md", "01_KNOWLEDGE/40_research/RESEARCH_INDEX.md"]
tags: ["research", "b25", "b26", "attribution", "train"]
aliases: ["B25 B26 Economic Attribution"]
---

# Atribución económica completa B25 → B26

Página derivada. Autoridad primaria:
[`B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](../../docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md).

## Resultado causal

B25 y B26 se recomputaron en `WARMUP+TRAIN` y reprodujeron exactamente sus
terminales. Antes de cada contraste, el control se repitió con Δ net 0 y ledger
idéntico.

B26 ahorró 1 180.534363 USDT de costos frente a B25, pero perdió
1 731.639377 USDT de gross: net −551.105014 USDT relativo. La causa dominante
es el router aprendido (−581.074045 frente al mismo core simple), seguida por
costos de ejecución (−297.550580 causal) y competing hazards (−127.258155).

## Componentes

- `ECONOMICALLY_HELPFUL`: promedio estructural frente al mejor experto fijo
  (+421.624684); E1 standalone (+123.513937); contabilidad continua de C4
  frente a folds aislados (+13.819972).
- `ECONOMICALLY_HARMFUL`: router aprendido, hazards, costos; E2, E3, E4, E5 y
  E7 standalone; exclusión inner-best.
- `ECONOMICALLY_NEUTRAL`: dataset/universo/panel/folds, máscara de elegibilidad
  de régimen, sizing ejecutado y semántica terminal en folds aislados.
- `INTERACTION_DEPENDENT`: E4/E8 ortogonal cambia de −2.401638 bajo promedio
  estructural a +19.130499 dentro del router; targets multi-horizonte mejoran
  contra H92, pero H48 es superior y pertenece a una familia de 19 intentos.
- `INCONCLUSIVE`: E6 y E8 sin OOF ejecutable; mean-CVaR/greedy propuesto, que el
  terminal no llama.

## Multiplicidad y decisión

Familia de atribución: PBO 0.142857, DSR de C4
0.000000103845, Reality Check p=0.542 y SPA p=0.0305. SPA puede señalar algún
brazo de la familia; no valida C4, cuyo bootstrap temporal es negativo y cuya
probabilidad de media positiva es 0.014. H48 no se promueve retrospectivamente.

Conservar B25 como control, la durabilidad B26, y sólo como investigación el
promedio simple y E1. Descartar C4/router/hazards actuales y los expertos
standalone perjudiciales. Reutilizar ortogonales o targets únicamente mediante
un nuevo contraste preregistrado de un bloque.

`profitable_strategy_demonstrated=false`. VALIDATION/TEST/OOS permanecieron
sellados. No se inició FASE 4 ni una nueva campaña.
