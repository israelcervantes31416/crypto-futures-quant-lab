# B9 — Cierre científico TRAIN (2026-07-22)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen de la campaña TRAIN del motor predictivo B9.
**Autoridad:** mandato USER B9 2026-07-22; config congelado B9 v1.0.
**Última revisión:** 2026-07-22
**No contiene:** VALIDATION/TEST/OOS, clasificación OOS ni autorización de ejecución.

## Dictamen: `B9_CLOSED_NO_PASS`

La campaña TRAIN del motor `B9-SYSTEMATIC-PREDICTIVE-SHADOW-V1` cerró **sin
candidato PASS**. Ningún trial cumplió simultáneamente el gate B9; **0 passers**.
No se fuerza un resultado ni se relajan umbrales. VALIDATION/TEST/OOS permanecen
intactos y sellados.

## Alcance y datos (HECHO)

- Fuentes verificadas fail-closed: B34 analytic `b34_analytic_d2c50179e5ff5fcf61fa`
  (manifest `2d4d2f4f…d52c`) + aggTrades `b2_aggtrades_180d_edc849c445b1de26`
  (manifest `c9ca8c02…3db7bc`). Dataset derivado `b9_causal_train_1306228d0e7111abe609`.
- Sólo `TRAIN` (16 128 barras 15m/símbolo, BTC/ETH). 65 features causales en 6
  grupos. Barrera de costos ~15 bps (BTC) / 17 bps (ETH) ida y vuelta.

## Campaña (HECHO)

- **17 trials de 48** (M1 4/8, M2 8/24, CRG-CAE 5/16). El presupuesto no se agotó;
  el cierre no crea trials adicionales ni cambia el límite.
- Walk-forward purgado 6 folds, embargo 4 barras, preprocesado fold-local,
  decisiones out-of-fold, backtester BASE/ADVERSE/STRESS con fees 5 bps/lado.
- **Todos los trials neto negativo.** Mejor neto BASE observado
  `-0.04160841`; mejor neto ADVERSE `-0.08167923`; Sharpe siempre negativo.
  **PBO = 0.25** (> 0.20). Ningún trial superó bruto>0 ni DSR ≥ 0.95.
- Registro de trials inmutable, semillas deterministas, sin duplicados, sin
  trials ocultos. Evidencia legible por máquina:
  [`../evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json`](../evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json).

## Interpretación (LIMITACIÓN)

El objetivo económico —una ventaja neta de costos, estable y ajustada por
riesgo— **no se alcanzó en TRAIN**. La dirección a 15/30/60 min es predecible en
parte, pero el borde no sobrevive la barrera de costos ida y vuelta (~10 bps de
fees + slippage + spread + margen). Esto es coherente con los 12 candidatos
previos (`CLOSED_NO_PASS` en B5/B5.1/B7). Un PASS en TRAIN tampoco habría
demostrado rentabilidad: exigiría VALIDATION OOS estricta posterior.

## Consecuencias (DECISIÓN)

- `profitable_strategy_demonstrated=false`. No se declara producción, live,
  rentabilidad ni certeza predictiva.
- Sólo se conectan **forecasts diagnósticos** al shadow realtime
  (`B9_DIAGNOSTIC_FORECAST`); **cero paper orders del modelo**, cero órdenes de
  exchange, cero mainnet autenticado, cero dinero real (aserido por test).
- No se abre VALIDATION. No se crea nueva campaña ni se retunea. Los 12
  candidatos previos y sus cierres se preservan sin cambios.

## Smoke realtime diagnóstico (HECHO)

El shadow realtime B9 (`python -m b9alpha.shadow`, run
`b9-shadow-smoke-2026-07-22`) corrió **3 600.4 s** (≥ 60 min) sobre datos
públicos mainnet con estrategia `B9_DIAGNOSTIC_FORECAST` y warm-start causal:

- 150 barras 1m → 10 barras 15m; 0 gaps, 0 duplicados, 0 reconnects.
- **10 forecasts, 10 abstenciones** (`FLAT` por barrera de costos/incertidumbre;
  disponibilidad `PARTIAL_OHLCV_ONLY` — microestructura/funding no disponibles en
  el feed público se excluyen en lugar de imputarse).
- `paper_orders_from_model=0`, `exchange_orders=0`, `mainnet_authenticated=false`,
  `real_money_used=false`, posiciones BTC/ETH = 0.
- Reconciliación final **PASS** (`SHADOW_FLAT_RECONCILED`).

Artefactos (journal de forecasts, checkpoints, manifest) bajo
`data/track_b/b9/shadow/runs/` — gitignored.

## Invariantes preservados

`validation/test/oos_consumed=false`, `real_money_used=false`,
`mainnet_authenticated=false`, `exchange_orders=0`. Releases `v0.1.0-paper-local`
y `v0.2.0-alpha-research` intactos.
