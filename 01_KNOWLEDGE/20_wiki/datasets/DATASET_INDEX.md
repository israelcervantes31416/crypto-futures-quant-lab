---
id: dataset-index
type: index
status: ACTIVE
authority: derived
created: 2026-07-30
updated: 2026-07-31
sources: ["docs/gates/b26/B26_DATA_INVENTORY.md", "docs/evidence/B28_HISTORICAL_RESULT.json", "docs/evidence/B29_HISTORICAL_RESULT.json", "docs/evidence/B32_FINAL_RESULT.json", "docs/CURRENT_STATE.md"]
related: ["01_KNOWLEDGE/40_research/RESEARCH_INDEX.md"]
tags: ["datasets", "entrypoint"]
aliases: ["Dataset Index"]
---

# Índice de datasets

- B24 WARMUP+TRAIN: panel público 15m hash-verificado, usado por B28 mediante
  el cargador que bloquea splits sellados.
- B26 histórico: métricas públicas de OI/posicionamiento normalizadas
  causalmente; B28 usó sólo BTC/ETH/BNB/SOL.
- B26 realtime: colector público operativo; no fue fuente de entrenamiento ni
  selección histórica B28.
- B29 event-level: 506 archivos Binance oficiales, 42 días UTC
  régimen-balanceados, BTC/ETH spot y USD-M, 104.8 M + 175.6 M aggTrades
  nativos y reloj causal 5 s; no usa outcomes B27.2R.
- B32 reutilizó exclusivamente B24 WARMUP+TRAIN: DEVELOPMENT 2020–2022 y
  SELECTION 2023–2024, con decisiones 4h derivadas causalmente de barras 15m.
  La CONFIRMATION declarada 2025-01→2026-06 no fue adquirida ni abierta.
- VALIDATION, TEST y OOS permanecen sellados.

Autoridad de inventario:
[`docs/gates/b26/B26_DATA_INVENTORY.md`](../../../docs/gates/b26/B26_DATA_INVENTORY.md).
Resultado B28:
[`docs/evidence/B28_HISTORICAL_RESULT.json`](../../../docs/evidence/B28_HISTORICAL_RESULT.json).
Resultado B29:
[`docs/evidence/B29_HISTORICAL_RESULT.json`](../../../docs/evidence/B29_HISTORICAL_RESULT.json).
