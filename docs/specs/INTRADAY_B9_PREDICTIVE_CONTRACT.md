# Contrato B9 — Systematic Predictive Alpha Engine (shadow-only)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato técnico y científico del motor predictivo B9 (Track B).
**Autoridad:** mandato USER B9 2026-07-22.
**Última revisión:** 2026-07-22
**Sustituye:** ninguno (nuevo incremento B9).
**Identidad:** `B9-SYSTEMATIC-PREDICTIVE-SHADOW-V1`.
**No contiene:** resultados numéricos (ver evidencia), VALIDATION/TEST/OOS ni
autorización de ejecución con dinero real.

## Objetivo (HECHO)

Motor causal, probabilístico, cost-aware y ajustado por riesgo que emite
`LONG` / `SHORT` / `FLAT` y **se abstiene** cuando la ventaja esperada no supera
costos e incertidumbre. Predice dirección, retorno esperado, cuantiles,
volatilidad futura, incertidumbre y excursión adversa/favorable. No busca
acertar cada movimiento ni optimizar accuracy; busca una ventaja neta de costos,
estable y ajustada por riesgo, sin forzar un PASS ni sobreajustar.

## Datos autorizados (DECISIÓN)

- Fuentes verificadas fail-closed antes de consumir filas:
  - B34 analytic 180d `b34_analytic_d2c50179e5ff5fcf61fa`
    (manifest SHA-256 `2d4d2f4f…d52c`).
  - aggTrades 180d `b2_aggtrades_180d_edc849c445b1de26`
    (manifest SHA-256 `c9ca8c02…3db7bc`).
- **Sólo split económico `TRAIN`** (16 128 barras 15m por símbolo; BTCUSDT,
  ETHUSDT). VALIDATION/TEST (576 c/u) **nunca** se materializan aquí.
- OHLCV + mark/index/basis + funding liquidado (B34) y microestructura
  aggTrades (base/quote, taker buy/sell) agregada causalmente a 15m.
- Prohibido: información posterior al timestamp de decisión, ventanas centradas,
  normalización global, funding futuro, VALIDATION/TEST/OOS, datos de cuenta.
- Dataset derivado con `derived_dataset_id`, lineaje a ambos padres, warm-up y
  timestamp de disponibilidad de features (ver `b9alpha/dataset.py`).

## Feature factory causal (HECHO)

65 features en 6 grupos, agrupadas para ablation (ver `b9alpha/features.py`):
A precio/tendencia, B volatilidad, C volumen/flujo aggTrades, D funding/basis,
E indicadores clásicos, F estructura (incl. lead-lag cross-symbol BTC/ETH).
Toda feature usa ventanas **trailing**; los z-scores excluyen la barra actual;
warm-up 96 barras; NaN explícito ⇒ fila inválida. **No-lookahead** garantizado
estructuralmente y verificado por test de perturbación (una barra `> t` nunca
altera la fila `t`). Los indicadores son features, no reglas de verdad.

## Target cost-aware (DECISIÓN)

- Horizontes congelados 15/30/60 min (1/2/4 barras); horizonte primario 4.
- Entrada teórica en `t+1` (nunca la barra de señal). Retorno forward ejecutable
  = suma de retornos intrabar `mark_close/mark_open` de `t+1..t+h`, base exacta
  del backtester congelado.
- `cost_barrier = fees(10bps ida/vuelta) + slippage + spread_proxy +
  uncertainty_margin`, por símbolo.
- Clases: `LONG` si forward > barrera; `SHORT` si < −barrera; `FLAT` en otro
  caso. Se predicen además retorno esperado, cuantiles 10/50/90, vol futura,
  MAE/MFE. Accuracy **no** es el criterio económico primario.

## Modelos (DECISIÓN)

- **M1** logístico multinomial ridge (softmax GD determinista) + Ridge para
  retorno esperado; probabilidades calibradas.
- **M2** gradient-boosted trees **en numpy puro** (histograma). sklearn/xgboost/
  lightgbm no están instalados en el stack lean; se implementa una sola familia
  no-lineal propia (sin colección ilimitada de modelos).
- **M3 CRG-CAE** (Causal Regime-Gated Cost-Aware Ensemble): detector de régimen
  trailing (`TREND`, `MEAN_REVERSION`, `HIGH_VOLATILITY`, `LOW_LIQUIDITY`,
  `NEUTRAL`), expertos M1/M2, ponderación **sólo por utilidad walk-forward
  previa por régimen**, intervalo de incertidumbre, filtro de costos y
  abstención (`FLAT` ante desacuerdo, incertidumbre, stale, gaps, baja liquidez o
  costos altos). Arquitectura experimental propia; **no se afirma inédita** hasta
  revisión bibliográfica formal.

## Presupuesto de investigación (DECISIÓN)

Máximo absoluto **48 trials** (M1 ≤ 8, M2 ≤ 24, CRG-CAE ≤ 16). Registro
inmutable append-only con provenance completa (id, timestamp, familia, features,
ablation, params, seed, folds, embargo, costos, métricas, duración, hashes,
resultado, errores). Sin borrar negativos, sin reusar IDs, sin repetir specs
idénticas, sin trials 49+, sin selección retrospectiva de semilla. Usar menos de
48 está permitido y se registra.

## Validación interna (sólo TRAIN) (DECISIÓN)

Walk-forward **purgado** con embargo ≥ horizonte máximo; preprocesado y
selección/ablation ajustados **dentro de cada fold**; calibración fuera de
muestra interna; decisiones out-of-fold. PBO vía CSCV; Deflated Sharpe Ratio;
per-fold, concentración diaria/mensual, estabilidad por símbolo. Comparación
contra FLAT. **No** se abre VALIDATION/TEST/OOS.

## Gate B9 (DECISIÓN)

Un candidato alcanza `B9_TRAIN_PASS_SHADOW_ONLY` sólo si cumple **todo** a la
vez: bruto > 0; neto BASE > 0; neto ADVERSE > 0; DSR ≥ 0.95; PBO ≤ 0.20; ≥ 70 %
de folds con neto positivo; ≥ 60 días activos; MaxDD BASE < 0.06; costos < 50 %
del bruto; ninguna jornada > 20 % del P&L; ningún mes > 40 %; estabilidad
BTC/ETH; cero overnight/leakage/violaciones/dependencia futura. **STRESS nunca
rescata.** Se selecciona como máximo uno; no se retunea tras seleccionar. Si
ninguno pasa: `B9_CLOSED_NO_PASS` (sin trial extra, sin relajar umbrales,
forecasts diagnósticos permitidos al shadow, **sin paper orders del modelo**).

## Conexión al shadow realtime (DECISIÓN)

`B8 stream → closed bars → feature builder causal → régimen → forecast calibrado
→ cost barrier → filtro de incertidumbre → decisión → risk engine → ejecución
paper local → journal → checkpoint → reconciliación`. Estrategias permitidas:
`B9_DIAGNOSTIC_FORECAST` (siempre) y `B9_FROZEN_PAPER` (sólo con
`TRAIN_PASS_SHADOW_ONLY`). **Nunca** se conectan señales a Binance Demo ni
mainnet. Riesgo paper: 0.10 %/op, una posición, leverage 1, Kelly ≤ 0.10,
pérdida diaria ≤ 0.50 %, kill switch DD 2 %, forced-flat diario, sin overnight/
martingale/averaging/pyramid.

## Invariantes de seguridad (HECHO)

`real_money=false`, `mainnet_authenticated=false`, `exchange_orders=0`,
`validation/test/oos_consumed=false`. `profitable_strategy_demonstrated=false`
hasta evidencia válida posterior. No se declara producción, live, rentabilidad
garantizada ni certeza predictiva.

## Artefactos

`b9alpha/` (dataset, features, target, models, validation, campaign, cli);
`configs/track_b/b9_systematic_predictive_v1.0.json`;
`schemas/track_b_b9_systematic_predictive.schema.json` y
`…_predictive_result.schema.json`; evidencia en `docs/gates/b9/`; datos y
modelos grandes bajo `data/track_b/b9/` (gitignored). Tests focales en
`tests/test_b9_predictive_engine.py`.
