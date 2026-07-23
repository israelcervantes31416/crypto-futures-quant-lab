# Contrato B10 — Systematic Multi-Asset Alpha (shadow-only)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato técnico y científico del motor multi-activo cross-sectional B10 (Track B).
**Autoridad:** mandato USER B10 2026-07-23; freeze `docs/gates/b10/decisions/B10_RESEARCH_FREEZE.md`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno (nuevo incremento B10).
**Identidad:** `B10-SYSTEMATIC-MULTIASSET-ALPHA-V1`.
**No contiene:** resultados numéricos (ver evidencia), VALIDATION/TEST/OOS ni autorización de Demo/mainnet/dinero real.

## Objetivo (HECHO)

Investigar si un portafolio intradía **multi-activo, cross-sectional,
beta-neutral y consciente de costos** sobre futuros perpetuos USDⓈ-M puede
producir ventaja neta robusta. B10 cambia la superficie económica respecto a
B9 (predicción aislada BTC/ETH): la unidad de decisión es el **rank relativo**
dentro de un universo point-in-time y la cartera long-short consolidada. No se
promete rentabilidad ni se fuerza PASS. Sin ML complejo antes de demostrar edge
bruto y neto en señales estructurales simples.

## Ventana y splits (DECISIÓN, congelada)

- Datos con buffer desde `2024-10-01` (solo selección trailing); ventana
  económica `[2025-01-01, 2026-07-23)` UTC = 568 días completos (~18.7 meses).
- Splits cronológicos 60/20/20: TRAIN `[2025-01-01, 2025-12-08)` 341 d;
  VALIDATION `[2025-12-08, 2026-04-01)` 114 d; TEST `[2026-04-01, 2026-07-23)`
  113 d. **Sólo TRAIN puede abrirse en B10.** VALIDATION/TEST quedan con hash,
  declarados en manifest, **físicamente sellados**, rechazados por los loaders
  de investigación y cubiertos por tests de acceso prohibido; no aparecen en
  métricas ni logs B10.

## Universo point-in-time (DECISIÓN, congelada)

Fuente exclusiva: endpoints públicos oficiales de Binance USDⓈ-M (sin API keys,
sin credenciales, sin cuenta). Candidatos: `contractType=PERPETUAL`,
`marginAsset=USDT`, estado de trading válido; sin stablecoin-vs-stablecoin, sin
tokens apalancados, sin delivery. Selección **mensual**: elegible si
`onboardDate` ≥ 90 días antes del inicio del mes y cobertura diaria completa en
los 30 días trailing; ranking por **mediana trailing 30 d del quote volume
diario**; top 12 (mínimo 8 o mes FLAT); la selección del mes M usa sólo datos
hasta el fin de M−1 y se aplica desde M (nunca retrospectiva; sin volumen
futuro). Listings/delistings/gaps gestionados explícitamente.
**LIMITACIÓN:** `exchangeInfo` público sólo lista símbolos vigentes; el
historial completo de delistings no es reconstruible →
`survivorship_bias_fully_eliminated=false` (flag explícito, no ocultado).

## Datos (DECISIÓN, congelada)

15m primario; 1h/4h/1d derivados causales. Series por símbolo del universo:
klines (OHLCV, quote volume, trade count, taker buy base/quote),
markPriceKlines, indexPriceKlines, premiumIndexKlines, fundingRate liquidado;
klines 1d de todos los candidatos para la selección; exchangeInfo con filtros y
onboardDate. **Sin aggTrades en la primera campaña** (alta resolución sólo si
un candidato estructural supera el screen). Dataset bajo
`TradingData/track_b/b10/` con dataset_id, manifest, SHA-256, lineage, universo
mensual, cobertura, gaps, duplicados, missingness, splits y archivos sellados.
Descarga reanudable, idempotente, paginada, con journal y hashes.

## Features cross-sectional (DECISIÓN)

Seis familias (A momentum multi-horizonte vol-normalizado y ranks; B reversal
15m/1h/4h, VWAP/media, extremos; C residual market-neutral con beta trailing
causal frente al factor de mercado equal-weight del universo elegible;
D funding/basis observados y liquidados, carry, convergencia, interacciones;
E volatilidad/liquidez relativas, Amihud/spread/impact proxies; F régimen de
mercado, dispersión, breadth, correlación, liquidez, funding). Toda feature:
timestamp de disponibilidad, warm-up, trailing-only, tests de no-lookahead,
NaN explícito, winsorización dentro del fold y normalización cross-sectional
en el mismo timestamp. Cero estadísticas globales futuras.

## Estrategias (DECISIÓN, exactamente cuatro)

- **M1** momentum cross-sectional (long top / short bottom por momentum
  vol-ajustado; beta-neutral; no-trade band; rebalanceo 1h/4h; forced-flat).
- **M2** reversal cross-sectional (long perdedores / short ganadores extremos;
  filtros de vol/liquidez; horizonte corto; turnover cap; forced-flat).
- **M3** funding/basis carry (sólo funding observable; filtros de basis y
  momentum adverso; sin overnight; exposición limitada alrededor de eventos).
- **M4** ensemble regime-gated de M1–M3 sólo por reglas congeladas + utilidad
  walk-forward previa + régimen causal + abstención + penalización de turnover.

No hay quinta familia, ni deep learning, ni modelos complejos sin edge bruto
previo en M1–M3.

## Portafolio (DECISIÓN, congelada)

Long-short, beta-neutral frente al factor de mercado causal; gross ≤ 1.0;
|net| ≤ 0.05; leverage simulado ≤ 1; peso por activo ≤ 0.15; ≤ 4 long y ≤ 4
short; mínimo 2+2 para activar (si no: FLAT, sin cartera incompleta forzada);
inverse-vol sizing; normalización de pesos; no-trade band 0.02; turnover cap
0.5 por rebalanceo; una sola cartera consolidada; sin overnight (forced-flat
diario UTC); sin martingale/averaging/pyramid/add-on/rescate.

## Costos y ejecución (DECISIÓN, congelada)

Decisión en t ejecuta en t+1. Escenario obligatorio para PASS: **TAKER_BASE**
(taker fees 5 bps/lado ida y vuelta, spread proxy por liquidez
`clip(0.5+8/√ADV_M, 0.5, 4.0)` bps/lado, slippage `15·√participación` bps/lado,
participación ≤ 1 % del quote volume de la barra con rechazo de fills
imposibles, funding sobre posiciones mantenidas, turnover e impacto adverso).
**TAKER_ADVERSE** obligatorio (spread ×2, slippage ×2.5). Maker sólo
diagnóstico; **ningún candidato pasa por hipótesis maker** ni por el benchmark
sin costos. Equity notional 100 000 USDT para capacidad.

## Benchmarks (DECISIÓN)

FLAT; equal-weight long; market factor; long top-liquidity; random ranks con
seeds congelados; signal permutation; momentum sin neutralización; variante sin
no-trade band; variante sin costos (sólo diagnóstico, jamás justifica PASS).

## Presupuesto (DECISIÓN, congelada)

**36 trials máximo** (M1 ≤ 8, M2 ≤ 8, M3 ≤ 8, M4 ≤ 12); cada trial se registra
**antes** de ejecutarse con provenance completa; sin borrar negativos, sin
reusar IDs, sin repetir idénticos, sin trial 37, sin cambiar seeds tras
observar, sin cherry-pick de ventanas.

## Validación TRAIN (DECISIÓN)

Walk-forward purgado expanding, 8 folds, embargo/purge ≥ 96 barras 15m
(≥ horizonte máximo); universo, preprocesado y beta dentro del fold; costos
point-in-time; bootstrap por bloques; PBO (CSCV); DSR; ablations; estabilidad
por fold/mes/símbolo/familia/régimen/liquidez. Métricas: bruto, neto, Sharpe,
Sortino, MaxDD, Calmar, turnover, costos, EV, hit rate, profit factor,
exposiciones, concentración, beta residual, rank IC, IC IR, capacidad,
participación.

## Gate B10 (DECISIÓN, congelada — ver config)

`B10_TRAIN_PASS_SHADOW_ONLY` sólo si se cumplen simultáneamente los 23
criterios congelados en `configs/track_b/b10_systematic_multiasset_v1.0.json`
(bruto>0; neto BASE y ADVERSE >0; Sharpe neto BASE ≥1.0; DSR ≥0.95; PBO ≤0.20;
≥70 % folds netos positivos; rank IC>0 y positivo en ≥60 % de folds; MaxDD
BASE<0.06 y ADVERSE<0.09; costos <50 % del bruto; |beta| ≤0.10; |net| medio
≤0.05; concentración día ≤15 %/mes ≤35 %/activo ≤30 %; ≥120 días activos; ≥8
símbolos contribuyen; cero overnight/leakage/violaciones/acceso sellado).
Máximo un candidato; sin retuning posterior. Si ninguno pasa:
`B10_CLOSED_NO_PASS` (parar trials, no relajar gates, no abrir VALIDATION, no
shadow económico, conservar campaña).

## Shadow (sólo con PASS)

`public market data → causal universe → features → ranks → portfolio target →
risk → local paper execution → journal → checkpoint → reconciliation`. Nunca
Binance Demo, nunca órdenes de exchange. Smoke ≥ 60 min. Obligatorio:
`exchange_orders=0`, `authenticated_requests=0`, `real_money=false`,
`exchange_positions=0`.

## Invariantes

Se preservan `B8_DEMO_CANARY_CONSUMED_RECOVERED`, `B9_CLOSED_NO_PASS` (17
trials), B5/B5.1/B7, releases y VALIDATION/TEST/OOS sellados.
`profitable_strategy_demonstrated=false` salvo PASS del gate completo; incluso
con PASS no se declara producción/live/mainnet/real-money ready.
