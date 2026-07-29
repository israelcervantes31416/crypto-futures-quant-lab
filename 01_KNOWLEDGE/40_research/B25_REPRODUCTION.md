---
id: b25-reproduction
type: research
status: ACTIVE
authority: derived
created: 2026-07-29
updated: 2026-07-29
sources: ["docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md", "docs/gates/b25/evidence/B25_TRAIN_RESULT.json", "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"]
related: ["01_KNOWLEDGE/40_research/RESEARCH_INDEX.md", "01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md"]
tags: ["research", "b25", "reproducibility"]
aliases: ["B25 Reproduction"]
---

# Reproducción de B25 (FASE 2)

Página derivada. Autoridad primaria:
[`docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md`](../../docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md).

## Resultado

`B25_REPRODUCED_WITH_EXPLAINED_DIFFERENCES`. La campaña TRAIN de B25 vuelve a
producir exactamente sus cifras terminales: net 46.3131888795955 USDT, PF
1.0038755046509222, mediana de folds −41.431365956486026 USDT, 3 de 7 folds
positivos, PBO 0.757, DSR 0.271, reality check p 0.829, drawdown 0.243, 4 696
round trips y clasificación `B25_TRAIN_NO_PASS`.

## Diferencias explicadas

- `protocol_sha256` cambia entre corridas porque el digest cubre `created_utc`.
  Por contenido, el protocolo recomputado sólo difiere en ese timestamp.
- `b25engine/replay.py` en `main` no es el archivo congelado: el commit
  `a41c584` (`fix(b26)`) modificó en sitio una fuente económica congelada de
  B25. La reproducción restaura ese archivo desde el commit baseline `d642cb2`;
  las otras 20 fuentes del freeze coinciden con `main`.

## Consecuencias

- La baseline estadística es re-ejecutable y su contabilidad es determinista.
- El efecto económico del drift de `replay.py` **no está medido**: pertenece a la
  atribución B25→B26.
- Separar las semánticas terminales de B26 de la fuente congelada de B25
  requiere decisión humana previa por tocar una baseline preservada.

No hay promoción, no se abrió VALIDATION ni TEST y
`profitable_strategy_demonstrated` sigue `false`.
