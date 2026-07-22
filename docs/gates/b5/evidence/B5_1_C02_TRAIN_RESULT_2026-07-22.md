# Resultado TRAIN B5.1-C02

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN de B5.1-C02 (slot 2/3)
**Autoridad:** acto USER 2026-07-22, freeze conjunto y manifests locales B34/aggTrades
**Última revisión:** 2026-07-22
**Sustituye:** evidencia PENDING del mismo incremento
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización posterior

## Identidad y alcance

- candidato `B51-C02-FLOW-ABSORPTION`; campaña `B5.1-RAPID-2026-01`; fingerprint `59b075f04dfc1b37e9ea574a66c8ef08c58b57ff8f3dec25f35d2bedad0c23ea`;
- execution commit `5e726cf95841b58d76b2d542509822bb8ef6eb61`; freeze conjunto SHA-256 `3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`;
- fuentes B34 `b34_analytic_d2c50179e5ff5fcf61fa` y aggTrades `b2_aggtrades_180d_edc849c445b1de26`; solo TRAIN 168 días;
- absorción LONG: flow_z<=-2, volume_z>=1, ret1>=0, close_location>=0; SHORT simétrico con flow_z>=2, ret1<=0 y close_location<=0;
- holding máximo 4; cooldown 16 y primera elegible +17; máximo una entrada ejecutada/día;
- BTC discovery decide; ETH `LOCKED_PARAMETERS_FROM_BTC`; B5.1 no aporta evidencia TRAIN independiente;
- consumo B5.1 2/3; C03 permanece congelado, no implementado y no ejecutado; OOS sellado.

## Resultados por símbolo y escenario

| Símbolo/escenario | Señales L/S | Entradas L/S | Días | Exposición | Hold med/max | Turnover | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 0/3 | 0/2 | 2 | 8 (0.000496031746031746031746031746) | 4/4 | 4 | 0.0058639205013327930298220432 | 0.002 | 0.0004 | 0 | 0.003459775873869628321786135 | 1.003459775873869628321786135 | 0.001916086783446115291141158041 |
| BTCUSDT/ADVERSE | 0/3 | 0/2 | 2 | 8 (0.000496031746031746031746031746) | 4/4 | 4 | 0.0058639205013327930298220432 | 0.002 | 0.0012 | 0 | 0.002657266489398358682139119 | 1.002657266489398358682139119 | 0.001916086783446115291141157972 |
| BTCUSDT/STRESS | 0/3 | 0/2 | 2 | 8 (0.000496031746031746031746031746) | 4/4 | 4 | 0.0058639205013327930298220432 | 0.002 | 0.0032 | 0 | 0.000653098936710398204806237 | 1.000653098936710398204806237 | 0.001916086783446115291141157951 |
| ETHUSDT/BASE | 0/3 | 0/3 | 3 | 12 (0.000744047619047619047619047619) | 4/4 | 6 | -0.0105090173548142728248535187 | 0.003 | 0.0012 | 0 | -0.0146218884109012339821804213 | 0.9853781115890987660178195787 | 0.0146218884109012339821804213 |
| ETHUSDT/ADVERSE | 0/3 | 0/3 | 3 | 12 (0.000744047619047619047619047619) | 4/4 | 6 | -0.0105090173548142728248535187 | 0.003 | 0.003 | 0 | -0.0163959962511757465926425971 | 0.9836040037488242534073574029 | 0.0163959962511757465926425971 |
| ETHUSDT/STRESS | 0/3 | 0/3 | 3 | 12 (0.000744047619047619047619047619) | 4/4 | 6 | -0.0105090173548142728248535187 | 0.003 | 0.0072 | 0 | -0.0205252321779048926903261914 | 0.9794747678220951073096738086 | 0.0205252321779048926903261914 |

## Pantalla, bloqueos y controles

- BTCUSDT: señales 3 (L/S 0/3), entradas 2 (L/S 0/2), días 2; bloqueos coverage/daily/cooldown 1/0/0; DATA_QUALITY_EXIT 0; coverage limpia/bloqueada 16040/88.
- ETHUSDT: señales 3 (L/S 0/3), entradas 3 (L/S 0/3), días 3; bloqueos coverage/daily/cooldown 0/0/0; DATA_QUALITY_EXIT 0; coverage limpia/bloqueada 16059/69.
- dictamen BTC: **TRAIN_INSUFFICIENT_ACTIVITY**; STRESS diagnóstico; ETH no decide;
- overnight/infracciones: 0/0;
- candidate manifest SHA-256: `f2546e13bc85d8cba8d5d3b02139fdd8ec0ad652dbd019a9b5f6c40c0f305b2c`;
- VALIDATION/TEST/OOS consumidos: `false/false/false`.

Un PASS no abre VALIDATION y exige revisión humana más acto separado para OOS estricto. FAIL o actividad insuficiente no activan C03. Testnet, live, órdenes y dinero real siguen bloqueados.
