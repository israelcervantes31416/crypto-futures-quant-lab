# B26 — cierre de Confirmación 2

**Estado:** ACTIVE_CANONICAL
**Clasificación:** `B26_TRAIN_NO_PASS`
**Autoridad:** mandato USER B26 RECOVERY 2026-07-28, protocolo
`cc1ff5071d7afb2374ac08c14a9bd36c83bcf4a5368ae84315a31c0510f14750`
**Última revisión:** 2026-07-28
**No autoriza:** VALIDATION, TEST, shadow trading, Demo B26, retuning,
tercera confirmación, mainnet, órdenes o dinero real

## Dictamen

La única Confirmación 2 autorizada completó `STAGE_0_FREEZE_VERIFIED` a
`STAGE_8_CONFIRMATION_COMPLETE` sin excepción técnica. El claim exact-once se
creó el 2026-07-29T01:01:31.040255Z para WARMUP+TRAIN y el resultado terminó
el 2026-07-29T01:23:59.172271Z. La reparación terminal queda técnicamente
confirmada: calibración, stress, multiplicidad y gate fueron persistidos y
hash-verificados.

El candidato congelado `B26-C4-ORTHOGONAL-REGIME-MOE` no satisface el gate
económico: falló 29 de 47 criterios. Por tanto, el estado terminal es
`B26_TRAIN_NO_PASS`, VALIDATION y TEST permanecen sellados y no existe una
tercera confirmación autorizada.

## Resultado TRAIN aislado

| Métrica | Observado |
|---|---:|
| Gross PnL | -220.9172 USDT |
| Gross edge | -8.7263 bps del notional |
| Costos totales | 283.8746 USDT |
| Costos | 11.2131 bps del notional |
| Net PnL | -504.7918 USDT |
| Expectancy | -19.9394 bps del notional |
| Profit factor | 0.7905 |
| Round trips | 1 032 |
| Folds positivos | 2/7 |
| Mediana por fold | -15.7595 USDT |
| Años positivos | 1/4 |
| Peor año | -262.0171 USDT |
| Maximum drawdown | 7.4275 % |
| Sharpe diario anualizado | -1.9986 |
| PBO CSCV | 0.2571 |
| Reality Check | p=0.7225 |
| SPA | p=0.6015 |
| Deflated Sharpe Ratio | 0.000043 |

Capital continuo también fue negativo: -490.9719 USDT, PF 0.7886 y 2/7 folds
positivos. La calibración sí fue técnicamente válida: cobertura central 90 %
`0.8975` y ECE `0.0300` sobre 466 046 observaciones.

## Criterios fallidos

Fallaron gross/net/expectancy/PF, consistencia por fold y año, resiliencia sin
el mejor año/símbolo/régimen, concentración máxima por régimen, muestreo de
ambas direcciones, Reality Check, SPA, DSR, costos ×1.5/×2, ejecución adversa,
entrada demorada, ambos vecinos de parámetros, detección future-shift, mejora
material frente a B25 y superioridad del router frente al promedio simple.

Los controles contables y causales sí pasaron: auditoría válida sobre 1 032
trades, error máximo de reconciliación `6.37e-12`, cero mismatch de precios de
entrada/salida, cero violación del hard cap y cuatro máscaras terminales
evaluadas sin índice fuera del panel.

## Progresión

- `validation=NOT_OPENED`
- `test=NOT_OPENED`
- `shadow_trading=NOT_STARTED`
- `demo=NOT_STARTED`
- `sealed_splits_opened=[]`
- `mainnet_authenticated=false`
- `order_transmission=false`
- `real_money=false`
- `profitable_strategy_demonstrated=false`

Resultado íntegro:
[`../evidence/confirmation_2/B26_CONFIRMATION_2_TRAIN_RESULT.json`](../evidence/confirmation_2/B26_CONFIRMATION_2_TRAIN_RESULT.json).
