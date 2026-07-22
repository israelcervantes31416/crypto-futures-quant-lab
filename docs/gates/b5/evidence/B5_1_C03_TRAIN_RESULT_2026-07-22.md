# Resultado TRAIN B5.1-C03

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN de B5.1-C03 (slot 3/3)
**Autoridad:** acto USER 2026-07-22, freeze conjunto y manifests locales B34/aggTrades
**Última revisión:** 2026-07-22
**Sustituye:** evidencia PENDING del mismo incremento
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización posterior

## Identidad y alcance

- candidato `B51-C03-OPENING-RANGE-FLOW`; campaña `B5.1-RAPID-2026-01`; fingerprint `8b81f77a9d321859c5a5e4da167d05dbcbeb593cd6f98aff41ae47ab99a559eb`;
- execution commit `468b9e549584d898bf83c87faae1968d80f12419`; freeze conjunto SHA-256 `3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`;
- fuentes B34 `b34_analytic_d2c50179e5ff5fcf61fa` y aggTrades `b2_aggtrades_180d_edc849c445b1de26`; solo TRAIN 168 días;
- rango: 16 barras 00:00--03:45 UTC; decisiones inclusivas 04:00--20:00;
- LONG: close>range_high, flow_z>=1.5, volume_z>=0.5, ret4_mark>0; SHORT simétrico con close<range_low, flow_z<=-1.5 y ret4_mark<0;
- holding máximo 8; sin cooldown adicional; máximo una entrada ejecutada/día;
- BTC discovery decide; ETH `LOCKED_PARAMETERS_FROM_BTC`; B5.1 no aporta evidencia TRAIN independiente;
- consumo B5.1 3/3 y campaña cerrada; no existe C04; OOS sellado.

## Resultados por símbolo y escenario

| Símbolo/escenario | Señales L/S | Entradas L/S | Días | Exposición | Hold med/max | Turnover | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 96/86 | 58/52 | 110 | 873 (0.05412946428571428571428571429) | 7.936363636363636363636363636/8 | 220 | -0.0225202557049617924829054846 | 0.11 | 0.022 | -0.00069695 | -0.1466723348171280421792525415 | 0.8533276651828719578207474585 | 0.1766962592146029979468761891 |
| BTCUSDT/ADVERSE | 96/86 | 58/52 | 110 | 873 (0.05412946428571428571428571429) | 7.936363636363636363636363636/8 | 220 | -0.0225202557049617924829054846 | 0.11 | 0.066 | -0.00069695 | -0.1834239880418001077437674922 | 0.8165760119581998922562325078 | 0.2058251112166909223026112261 |
| BTCUSDT/STRESS | 96/86 | 58/52 | 110 | 873 (0.05412946428571428571428571429) | 7.936363636363636363636363636/8 | 220 | -0.0225202557049617924829054846 | 0.11 | 0.176 | -0.00069695 | -0.2685547017934078298680192859 | 0.7314452982065921701319807141 | 0.2803479442719306064153931563 |
| ETHUSDT/BASE | 89/86 | 53/49 | 102 | 811 (0.05028521825396825396825396825) | 7.950980392156862745098039216/8 | 204 | 0.2454339534770668700064612681 | 0.102 | 0.0408 | -0.00025691 | 0.100595080236763991472843186 | 1.100595080236763991472843186 | 0.09417449453411381938322070879 |
| ETHUSDT/ADVERSE | 89/86 | 53/49 | 102 | 811 (0.05028521825396825396825396825) | 7.950980392156862745098039216/8 | 204 | 0.2454339534770668700064612681 | 0.102 | 0.102 | -0.00025691 | 0.035223579626215883743583946 | 1.035223579626215883743583946 | 0.1307026149013165680038224139 |
| ETHUSDT/STRESS | 89/86 | 53/49 | 102 | 811 (0.05028521825396825396825396825) | 7.950980392156862745098039216/8 | 204 | 0.2454339534770668700064612681 | 0.102 | 0.2448 | -0.00025691 | -0.1026707989184485635663948588 | 0.8973292010815514364336051412 | 0.2196681690176816185000786645 |

## Pantalla, bloqueos y controles

- BTCUSDT: señales 182 (L/S 96/86), entradas 110 (L/S 58/52), días 110; rangos válidos/inválidos 168/0; bloqueos horario/rango/coverage/daily 39/0/0/50; DATA_QUALITY_EXIT 2; coverage limpia/bloqueada 16040/88.
- ETHUSDT: señales 175 (L/S 89/86), entradas 102 (L/S 53/49), días 102; rangos válidos/inválidos 168/0; bloqueos horario/rango/coverage/daily 41/0/0/49; DATA_QUALITY_EXIT 2; coverage limpia/bloqueada 16059/69.
- dictamen BTC: **TRAIN_SCREEN_FAIL**; STRESS diagnóstico; ETH no decide;
- overnight/infracciones: 0/0;
- candidate manifest SHA-256: `9ffdf2f4850911058ddb11beebfaf8d13ab09f0d6fd344a46018b19d6d2bbbf3`;
- VALIDATION/TEST/OOS consumidos: `false/false/false`.

Un PASS no abre VALIDATION y exige revisión humana más acto separado para OOS estricto. Cualquier estado cierra B5.1 en 3/3; no se crea C04. Testnet, live, órdenes y dinero real siguen bloqueados.
