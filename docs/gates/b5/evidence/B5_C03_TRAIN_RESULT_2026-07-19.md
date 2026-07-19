# Resultado TRAIN B5-C03

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C03
**Autoridad:** acto USER 2026-07-19, config congelado y manifest local C03
**Última revisión:** 2026-07-19
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C03-BRK15-PREVUTC`; fingerprint `9226ed5575cd3aca5b21786dbc55b07ecd53d1028a0fe0c86f73cee1282b1a48`;
- execution commit: `b95ec04270f362b47a6c35428b75559b2a55b3d6`;
- fuente: `b34_analytic_e1f02dbe8cd0daf30c3c`; split económico exclusivo `TRAIN`;
- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;
- C03 consumido `3/6`; SESSION_BREAKOUT 15m consumido `1/2`; cero retuning;
- máximo una entrada por símbolo/día; C01/C02 intactos; VALIDATION/TEST sellados.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 14 | 14 | -0.0003227363094723414056413073 | 0.014 | 0.0028 | 0.00001682 | -0.0174562921533223473872216158 | 0.9825437078466776526127783842 | 0.05684630704518149978029470114 | 28 |
| BTCUSDT/ADVERSE | 14 | 14 | -0.0003227363094723414056413073 | 0.014 | 0.0084 | 0.00001682 | -0.0229530073139350120141895935 | 0.9770469926860649879858104065 | 0.06043282915889938250787428852 | 28 |
| BTCUSDT/STRESS | 14 | 14 | -0.0003227363094723414056413073 | 0.014 | 0.0224 | 0.00001682 | -0.0365653769108286965263012393 | 0.9634346230891713034736987607 | 0.0693426916406589435394473527 | 28 |
| ETHUSDT/BASE | 14 | 14 | -0.0334304914533398418122581413 | 0.014 | 0.0056 | -0.00004604 | -0.0524279172305966771268269355 | 0.9475720827694033228731730645 | 0.07469611735388291766315869667 | 28 |
| ETHUSDT/ADVERSE | 14 | 14 | -0.0334304914533398418122581413 | 0.014 | 0.014 | -0.00004604 | -0.0603757221249109731525523909 | 0.9396242778750890268474476091 | 0.08107925026907170925807084815 | 28 |
| ETHUSDT/STRESS | 14 | 14 | -0.0334304914533398418122581413 | 0.014 | 0.0336 | -0.00004604 | -0.0786714063684648132547877802 | 0.9213285936315351867452122198 | 0.09580984059395535857352166642 | 28 |

## Pantalla y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS fue solo diagnóstico;
- actividad BTC: 14 entradas en 14 días UTC;
- holding BTC medio/máximo: 4.5/16 barras;
- holding ETH medio/máximo: 4.785714285714285714285714286/16 barras;
- reentradas bloqueadas BTC/ETH: 283/334;
- overnight, infracciones técnicas y consumo OOS: 0;
- candidate manifest SHA-256: `9c56427911f2184cd9446d7c304deb778a3d756d586968f581ad90fea523d372`.

Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C03.
FAIL o actividad insuficiente mantienen C03 consumido; C04 exige acto separado.
B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
