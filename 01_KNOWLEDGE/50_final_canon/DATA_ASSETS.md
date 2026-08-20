---
id: quant-lab-data-assets
type: dataset
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/data/DATA_LOCATION.md", "docs/data/QUANT_LAB_DATA_INVENTORY.md", "docs/gates/b24/evidence/B24_DATASET_INVENTORY_SUMMARY.json", "docs/evidence/B33_ARTIFACT_MANIFEST.json"]
related: ["01_KNOWLEDGE/50_final_canon/UNDERUSED_ASSETS_AND_OPEN_QUESTIONS.md", "01_KNOWLEDGE/50_final_canon/CAPABILITY_CATALOG.md"]
tags: ["data", "manifests", "holdouts"]
aliases: ["Quant Lab Data Assets"]
---

# Activos de datos

Los bytes viven fuera de Git bajo `TRADING_DATA_ROOT`; esta página sólo enruta
manifests. No copiar tapes ni abrir splits sellados.

| Activo | Cobertura verificada | Uso legítimo de archivo | Restricción |
|---|---|---|---|
| B24 panel | 40 perpetuos, 15m, WARMUP+TRAIN 2019-09…2024-12 | falsación multiactivo, régimen y capacidad | VALIDATION/TEST sellados |
| B31 execution panel | BTC/ETH 1m 2020–2024; 2.63m minutos, sin gaps | geometría de fills/stop y falsaciones | historia DEVELOPMENT |
| B29 event corpus | ~280.5m eventos públicos de 5 s, BTC/ETH, 42 días | microestructura/event windows | días seleccionados por extremos |
| B33 official archive | 18,930 objetos, 10 USD-M, 481,824 barras 5m/símbolo | OI, funding, ratios, panel causal | CONFIRMATION 2025-07…2026-07 sin abrir |
| B27.2R receive-time | ~38 h order flow prospectivo | estudiar integridad/reconciliación | incompleto; 608/1000 y reconciliación fallida |
| B26 durable segments | BTC/ETH/SOL/BNB, streams públicos | adquisición/continuidad | colector detenido; no reiniciar aquí |

## Ausencias demostradas

- El archivo público consultado no ofrece liquidaciones USD-M históricas.
- Best bid/ask histórico cubría sólo ~320 días en el gate B33.
- No existe L2 secuenciado histórico suficiente para justificar fills maker.

Estas ausencias son conocimiento: no deben rellenarse con datos sintéticos ni
con inferencias OHLCV. Todo acceso futuro debe resolver primero el manifest
existente bajo `TRADING_DATA_ROOT` para evitar duplicación.
