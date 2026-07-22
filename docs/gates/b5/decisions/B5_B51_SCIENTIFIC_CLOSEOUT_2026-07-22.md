# Cierre científico B5 y B5.1

**Estado:** ACTIVE_CANONICAL
**Canónico para:** dictamen humano consolidado de las campañas B5 y B5.1
**Autoridad:** acto USER de cierre científico y autorización posterior limitada a B6 paper local, 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** estados dispersos de campaña como fuente de la decisión consolidada; no sustituye evidencias individuales
**No contiene:** recomputación económica, OOS, implementación B6 ni autorización de testnet/live

## Resumen ejecutivo

B5 cierra `6/6` y B5.1 cierra `3/3`, ambas `CLOSED_NO_PASS`. Los nueve
candidatos están consumidos: **7 `TRAIN_SCREEN_FAIL`, 2
`TRAIN_INSUFFICIENT_ACTIVITY`, 0 PASS y 0 técnicamente inválidos**. BTCUSDT fue
el decisor congelado; ETHUSDT fue réplica y nunca cambia el dictamen. No se
consumió VALIDATION, TEST ni OOS. No se autoriza retuning, reejecución, otra
estrategia ni nueva campaña económica.

El registro exacto y sus fuentes están en
[`../evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json`](../evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json).
Se consolidaron valores ya publicados; `economic_recomputation_performed=false`.

## Nueve candidatos

| Campaña/slot | Candidato | Estado | BTC entradas/días/turnover | Bruto BTC | Motivos mecánicos |
|---|---|---|---:|---|---|
| B5 1/6 | `B5-C01-MOM15-DONCHIAN4` | FAIL | 72/18/144 | no registrado | BASE/ADVERSE net no positivo; MaxDD; métrica no registrada |
| B5 2/6 | `B5-C02-MR15-BASISZ32` | FAIL | 72/18/144 | no registrado | BASE/ADVERSE net no positivo; MaxDD; métrica no registrada |
| B5 3/6 | `B5-C03-BRK15-PREVUTC` | FAIL | 14/14/28 | negativo | bruto negativo; BASE/ADVERSE net no positivo |
| B5 4/6 | `B5-C04-MR15-CUMVWAP20` | FAIL | 167/167/334 | positivo | BASE/ADVERSE net no positivo; exceso entradas/turnover; MaxDD |
| B5 5/6 | `B5-C05-LOG15-WF4H-COST20` | INSUFFICIENT | 12/12/24 | positivo | entradas/días insuficientes; BASE/ADVERSE net no positivo |
| B5 6/6 | `B5-C06-FLOW15-MICRO` | FAIL | 438/159/876 | negativo | bruto/netos; exceso entradas/turnover; MaxDD |
| B5.1 1/3 | `B51-C01-FLOW-EXHAUSTION` | FAIL | 66/66/132 | positivo | BASE/ADVERSE net no positivo; MaxDD |
| B5.1 2/3 | `B51-C02-FLOW-ABSORPTION` | INSUFFICIENT | 2/2/4 | positivo | entradas/días insuficientes |
| B5.1 3/3 | `B51-C03-OPENING-RANGE-FLOW` | FAIL | 110/110/220 | negativo | bruto/netos; exceso entradas/turnover; MaxDD |

## Fallos y hallazgos observados

Conteos por categoría, no mutuamente excluyentes: bruto BTC negativo 3;
BASE net no positivo 8; ADVERSE net no positivo 8; entradas insuficientes 2;
días insuficientes 2; exceso de entradas 3; exceso de turnover 3; MaxDD BASE
excedido 6; invalidez técnica 0. En B5-C01/C02 el bruto y execution commit no
están registrados en la evidencia, por lo que el JSON usa `null` sin estimarlos.

- Bruto positivo pero netos BTC insuficientes: B5-C04, B5-C05 y B5.1-C01.
- Actividad insuficiente con precedencia: B5-C05 y B5.1-C02.
- Exceso de actividad/turnover: B5-C04, B5-C06 y B5.1-C03.
- Diferencias BTC/ETH: ETH fue favorable en B5-C05 y B5.1-C03; en B5.1-C02
  BTC fue favorable en netos pero insuficiente en actividad y ETH fue negativo.
  Ninguno de estos casos altera el dictamen BTC.

## Límites y decisión

TRAIN no es OOS; B5.1 fue adaptativa y no aporta evidencia TRAIN independiente.
La ausencia de PASS no demuestra que ningún alpha exista. Sí determina, bajo las
pantallas congeladas, que ningún candidato habilita VALIDATION.

Decisión: B5 `CLOSED_NO_PASS`; B5.1 `CLOSED_NO_PASS`; preservar
VALIDATION/TEST/OOS; no crear otra campaña; no retunear ni reejecutar.

La única frontera autorizada después de este cierre es
`B6_PAPER_LOCAL_ONLY`: datos públicos, órdenes simuladas y estrategia FLAT o
sintética exclusivamente para probar infraestructura, sin afirmación de
rentabilidad. B6 **no se implementa en este PR**. Testnet, shadow, live, órdenes
reales y dinero real permanecen bloqueados.
