# Runbook — B9 realtime predictive shadow

**Estado:** ACTIVE_CANONICAL
**Canónico para:** operación del shadow realtime con forecasts B9 (Track B).
**Autoridad:** mandato USER B9 2026-07-22.
**No contiene:** autorización de Demo/mainnet ni de dinero real.

## Alcance y seguridad (HECHO)

El shadow realtime consume **datos públicos mainnet** (klines cerradas) del
feed B8 y produce forecasts diagnósticos B9. **Nunca** conecta señales
predictivas a Binance Demo ni mainnet; **cero** órdenes de exchange, **cero**
dinero real. Estrategias permitidas:

- `B9_DIAGNOSTIC_FORECAST` — siempre; `paper_orders=0`, `fills=0`.
- `B9_FROZEN_PAPER` — **sólo** si existe `B9_TRAIN_PASS_SHADOW_ONLY` congelado;
  produce paper orders **locales** (`exchange_orders=0`, `real_money=0`).

Con `B9_CLOSED_NO_PASS` sólo se permite el modo diagnóstico; el bloqueo de paper
orders del modelo está aserido por test.

## Cadena (HECHO)

```
B8 market stream (público) -> closed bars 1m -> 15m
  -> feature builder causal (paridad con TRAIN, ventanas trailing)
  -> regime detector -> forecast calibrado (regime-gated)
  -> cost barrier -> filtro de incertidumbre -> decisión LONG/SHORT/FLAT
  -> risk engine (paper) -> ejecución paper local -> journal
  -> checkpoint -> reconciliación
```

Paridad de features: en realtime sólo están disponibles causalmente las
familias derivables de klines públicas (precio, volatilidad, clásicos,
estructura). Funding/basis y microestructura aggTrades no forman parte del feed
público realtime B8; sus features se marcan no disponibles y el motor **se
abstiene** (`FLAT`) cuando faltan, en lugar de imputar (evita fuga y falso edge).

## Ejecución del smoke (mínimo 60 minutos)

```bash
python -m b9alpha.shadow --duration-seconds 3600 --strategy B9_DIAGNOSTIC_FORECAST
```

Registra por decisión: `forecast_ts, symbol, horizon, feature_availability,
regime, p_long/p_short/p_flat, expected_return, quantiles, volatility,
cost_barrier, uncertainty, decision, abstention_reason, latency, stale, gaps,
paper_orders, paper_fills, position, pnl_paper, reconciliation`.

Resultado obligatorio: `mainnet_authenticated=0`, `exchange_orders=0`,
`real_money=false`, `exchange_positions=0`, `validation/test/oos=false`,
reconciliación final PASS.

## Riesgo paper (DECISIÓN)

Equity normalizada; riesgo máx/op 0.10 %; una posición simultánea; leverage
simulado 1; fractional Kelly ≤ 0.10; pérdida diaria ≤ 0.50 %; kill switch DD
2 %; forced-flat diario; sin overnight/martingale/averaging/pyramid/add-on; sin
aumentar tamaño tras pérdidas.

## Reanudación

Estado, checkpoints y journal quedan bajo `data/track_b/b9/shadow/`
(gitignored). Ante gaps irrecuperables, stale data o kill switch: el motor pasa
a `FLAT` y detiene la emisión de decisiones nuevas hasta reconciliar.

## Referencias

Contrato: [`../specs/INTRADAY_B9_PREDICTIVE_CONTRACT.md`](../specs/INTRADAY_B9_PREDICTIVE_CONTRACT.md);
evidencia TRAIN: `../gates/b9/evidence/`; runbook B8 shadow público:
[`../gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md`](../gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md).
