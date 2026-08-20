---
id: quant-lab-experiment-history-map
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/ARCHIVE_INDEX.md", "docs/engineering/CODE_PROVENANCE.json"]
related: ["01_KNOWLEDGE/50_final_canon/MECHANISM_AND_FAILURE_MAP.md", "01_KNOWLEDGE/50_final_canon/PROVENANCE_AND_CONTRADICTIONS.md"]
tags: ["experiments", "history", "routing"]
aliases: ["Quant Lab Experiment Map"]
---

# Mapa de historia experimental

Este router evita una narrativa cronológica como producto principal. Los rangos
sirven para recuperar procedencia.

| Bloque | Pregunta dominante | Cierre |
|---|---|---|
| G1–G6 / Track A | gobierno, backtest y selección inicial | histórico; G5 inconclusive, G6 sin resultado válido |
| B1–B11 | ¿hay edge intradía simple y monetizable? | no; costos/turnover y portfolio construction |
| B12–B13 | ¿puede E14 sobrevivir OOS y ensamblarse? | TEST positivo puntual pero no estable; ensemble expuesto |
| B20–B21.3.4 | ¿puede operarse de forma durable en Demo? | baseline técnica, no evidencia de rentabilidad |
| B22–B23 | ¿mejoran modelos causales la señal intradía? | B22 invalidado; B23 next-open gross negativo |
| B24–B26 | multiyear, estadística y mixture-of-experts | tres NO_PASS; tooling preservado |
| B27–B28 | order flow prospectivo/matemático | muestra/reconciliación y economía negativas |
| B29–B31 | eventos, volatilidad y post-shock | escala predecible; dirección/stop/costos fallan |
| B32 | trend/cross-sectional continuous search | PnL puntual, estabilidad/ruina/multiplicidad fallan |
| B33 | flow/positioning/funding | artefacto NO_PASS emitido; autoridad exacta inconclusive |

## Ramas recuperadas en el cierre

- `research/b23-cost-aware-robust-alpha`, antes sólo en PR #69 cerrado: cuatro
  commits únicos y 7.5k líneas de causal audit/tooling integrados al archivo.
- `b33/futures-flow-positioning-alpha`: dieciséis commits únicos más el cierre
  local terminal, integrados al archivo.

El historial se preservó mediante merges genealógicos, no squash. Los tags y el
bundle anterior se enrutan desde [`../../docs/ARCHIVE_INDEX.md`](../../docs/ARCHIVE_INDEX.md).
