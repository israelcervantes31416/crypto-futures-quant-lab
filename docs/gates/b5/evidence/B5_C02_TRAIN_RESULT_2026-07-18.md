# Resultado TRAIN B5-C02

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C02
**Autoridad:** acto USER 2026-07-18, config congelado y manifest local C02
**Última revisión:** 2026-07-18
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C02-MR15-BASISZ32`; fingerprint `774b48fe59844155256669bb25511d97ff65fd94c12aefe777769c25b882df8d`;
- fuente: `b34_analytic_e1f02dbe8cd0daf30c3c`; split económico exclusivo `TRAIN`;
- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;
- C02 consumido `2/6`; basis mean reversion 15m consumido `1/2`; cero retuning;
- C01 quedó intacto; VALIDATION y TEST permanecieron sellados y no consumidos.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días | Neto | Equity | MaxDD | Turnover | Fees | Slippage | Funding |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 72 | 18 | -0.0868177796547292427696768804 | 0.9131822203452707572303231196 | 0.0868479875742836219403832768 | 144 | 0.072 | 0.0144 | 0.00000595 |
| BTCUSDT/ADVERSE | 72 | 18 | -0.1127622508692472333286950541 | 0.8872377491307527666713049459 | 0.1127622508692472333286950541 | 144 | 0.072 | 0.0432 | 0.00000595 |
| BTCUSDT/STRESS | 72 | 18 | -0.1744665177447156056055419703 | 0.8255334822552843943944580297 | 0.1744665177447156056055419703 | 144 | 0.072 | 0.1152 | 0.00000595 |
| ETHUSDT/BASE | 71 | 18 | -0.1440713457390710617479968753 | 0.8559286542609289382520031247 | 0.1477281893618630535411266436 | 142 | 0.071 | 0.0284 | -0.00008717 |
| ETHUSDT/ADVERSE | 71 | 18 | -0.1798106832207822707593809499 | 0.8201893167792177292406190501 | 0.1824174737542634665601428935 | 142 | 0.071 | 0.071 | -0.00008717 |
| ETHUSDT/STRESS | 71 | 18 | -0.2575450060735095499545645873 | 0.7424549939264904500454354127 | 0.2593858581978193657770421635 | 142 | 0.071 | 0.1704 | -0.00008717 |

## Pantalla y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS fue solo diagnóstico;
- actividad BTC: 72 entradas en 18 días UTC;
- holding BTC medio/máximo: 2.819444444444444444444444444/8 barras;
- holding ETH medio/máximo: 2.690140845070422535211267606/8 barras;
- overnight, infracciones técnicas y consumo OOS: 0;
- fee, slippage y funding permanecieron separados;
- candidate manifest SHA-256: `1fa5877b7e4f8c327cc6eb1fa543fd551cc36cdc8257f21adf9736b7f815079e`.

Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C02.
Un FAIL o actividad insuficiente mantiene C02 consumido y exige un candidato distinto
mediante acto separado. B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
