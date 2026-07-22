# Resultado TRAIN B5-C06

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C06 (slot 6/6)
**Autoridad:** acto USER 2026-07-22, config congelado y manifests locales B34/aggTrades
**Última revisión:** 2026-07-22
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C06-FLOW15-MICRO`; fingerprint `98cbfec6b8d255b3aa9f0980808ad668e671d2c8f39d460f00e272ace5d957fa`;
- execution commit: `f130ab47266400e73c3afca5dc44b12662e387dc`;
- fuentes: B34 `b34_analytic_d2c50179e5ff5fcf61fa` (ejecución/costos) y aggTrades `b2_aggtrades_180d_edc849c445b1de26` (microestructura); split económico `TRAIN` 168 días;
- features causales flow_z/volume_z (96 barras previas, excluyen la barra actual) y ret4; coverage-gap causal 30m (base/quote gap <= 0.005) y recuperación de 2 barras limpias;
- BTCUSDT discovery decide la pantalla; ETHUSDT `LOCKED_PARAMETERS_FROM_BTC` (parámetros idénticos);
- C06 consumido `6/6`; familia MICROSTRUCTURE_FLOW `1/1`; cero retuning; VALIDATION/TEST sellados.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 438 | 159 | -0.3109798359294506877451662515 | 0.438 | 0.0876 | -0.00042692 | -0.5699329796549540583029742341 | 0.4300670203450459416970257659 | 0.5768563880031378211618527377 | 876 |
| BTCUSDT/ADVERSE | 438 | 159 | -0.3109798359294506877451662515 | 0.438 | 0.2628 | -0.00042692 | -0.6391000880443883074491572397 | 0.3608999119556116925508427603 | 0.64428981323005630932818475 | 876 |
| BTCUSDT/STRESS | 438 | 159 | -0.3109798359294506877451662515 | 0.438 | 0.7008 | -0.00042692 | -0.7672194685932944225299367139 | 0.2327805314067055774700632861 | 0.7700477509071632156930964626 | 876 |
| ETHUSDT/BASE | 458 | 160 | -0.1845180955108300776097627681 | 0.458 | 0.1832 | 0.00075433 | -0.5685839783342979922588068064 | 0.4314160216657020077411931936 | 0.5875654574029405273540066803 | 916 |
| ETHUSDT/ADVERSE | 458 | 160 | -0.1845180955108300776097627681 | 0.458 | 0.458 | 0.00075433 | -0.6723245127353835728654469557 | 0.3276754872646164271345530443 | 0.6824867536211285237862303538 | 916 |
| ETHUSDT/STRESS | 458 | 160 | -0.1845180955108300776097627681 | 0.458 | 1.0992 | 0.00075433 | -0.8275821139894112690375055941 | 0.1724178860105887309624944059 | 0.8302088850746597823367715067 | 916 |

## Pantalla, cobertura y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS solo diagnóstico;
- actividad BTC: 438 entradas en 159 días UTC; turnover 876;
- BTC coverage: 16040 barras limpias / 88 bloqueadas; entradas bloqueadas por cobertura 1; DATA_QUALITY_EXIT 9; peor base_gap 0.0984614464049306;
- ETH coverage: 16059 limpias / 69 bloqueadas; DATA_QUALITY_EXIT 3;
- overnight, infracciones técnicas y consumo OOS: 0/0/0;
- candidate manifest SHA-256: `46325d171cbe611d5300a781bd36438048fdec08e43cb25d53b23457764ec5fd`.

Un PASS solo permite proponer un acto humano posterior; no abre VALIDATION.
FAIL o actividad insuficiente cierran la campaña B5 (6/6) sin crear C07.
B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
