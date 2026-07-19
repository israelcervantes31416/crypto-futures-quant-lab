# Resultado TRAIN B5-C01

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C01
**Autoridad:** acto USER 2026-07-18, config congelado y manifest local C01
**Última revisión:** 2026-07-18
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C01-MOM15-DONCHIAN4`; fingerprint `d34e41484e53bb50ce7e5c33e51e551091c88a511694ede26e35c84115632ba8`;
- fuente: `b34_analytic_e1f02dbe8cd0daf30c3c`; split económico exclusivo `TRAIN`;
- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;
- slot C01 consumido `1/6`; slot momentum 15m consumido `1/2`; cero retuning;
- VALIDATION y TEST permanecieron sellados y no consumidos.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días activos | Neto | Equity | MaxDD | Turnover | Fees | Slippage | Funding |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 72 | 18 | -0.0759326508290264920895715442 | 0.9240673491709735079104284558 | 0.09500505396781135209312145324 | 144 | 0.072 | 0.0144 | -0.00007994 |
| BTCUSDT/ADVERSE | 72 | 18 | -0.1021912038012477454357938648 | 0.8978087961987522545642061352 | 0.1099192560679079514213222638 | 144 | 0.072 | 0.0432 | -0.00007994 |
| BTCUSDT/STRESS | 72 | 18 | -0.1646536160026746370710802189 | 0.8353463839973253629289197811 | 0.1646536160026746370710802189 | 144 | 0.072 | 0.1152 | -0.00007994 |
| ETHUSDT/BASE | 72 | 18 | -0.1042878739620953364157651533 | 0.8957121260379046635842348467 | 0.1399581794942169876997256946 | 144 | 0.072 | 0.0288 | -0.00015027 |
| ETHUSDT/ADVERSE | 72 | 18 | -0.1422071399410349512464473557 | 0.8577928600589650487535526443 | 0.1651146496103515830357464695 | 144 | 0.072 | 0.072 | -0.00015027 |
| ETHUSDT/STRESS | 72 | 18 | -0.2246201898620989022476025094 | 0.7753798101379010977523974906 | 0.2246201898620989022476025094 | 144 | 0.072 | 0.1728 | -0.00015027 |

## Pantalla y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS fue solo diagnóstico;
- holding BTC medio/máximo: 9.902777777777777777777777778/16 barras;
- holding ETH medio/máximo: 10.01388888888888888888888889/16 barras;
- overnight, infracciones diarias y fallos causal/integridad: 0;
- fee, slippage y funding permanecieron separados;
- candidate manifest SHA-256: `05248f352956a97e20990d2bd4455c53c9a06586a13061e810ae96f14a6fa56b`.

Un PASS solo permite proponer un acto humano posterior para VALIDATION. Un FAIL o actividad
insuficiente mantiene C01 consumido y exige un candidato distinto mediante acto separado.
Testnet, shadow, live, trading y dinero real continúan bloqueados.
