# Contrato B5.1-C03 — opening-range breakout con confirmación de flujo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** identidad, reglas y artefactos de la única corrida TRAIN de B5.1-C03
**Autoridad:** acto USER 2026-07-22 y freeze conjunto C02/C03
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** resultados, VALIDATION, TEST, OOS ni autorización posterior

## Identidad y límite adaptativo

- candidato `B51-C03-OPENING-RANGE-FLOW`;
- nombre `OPENING_RANGE_BREAKOUT_WITH_FLOW_CONFIRMATION_15M`;
- familia `OPENING_RANGE_FLOW_BREAKOUT`, slot familiar 1/1;
- campaña `B5.1-RAPID-2026-01`, slot 3/3;
- BTCUSDT discovery y ETHUSDT réplica `LOCKED_PARAMETERS_FROM_BTC`;
- una sola corrida económica TRAIN autorizada por el acto USER de este incremento;
- `independent_train_evidence=false`, porque B5.1 se formuló después de observar B5.

El freeze conjunto permanece byte a byte sin cambios y conserva SHA-256 canónico
`3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`.
Sus campos históricos de autorización de C03 siguen en `false`; la autoridad de
implementación y corrida procede exclusivamente del acto USER posterior y queda
registrada en el config individual fail-closed.

## Datos y universo económico

- B34 analítico `b34_analytic_d2c50179e5ff5fcf61fa`, manifest
  `2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`;
- aggTrades `b2_aggtrades_180d_edc849c445b1de26`, manifest
  `c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc`;
- únicamente TRAIN `[2026-01-19T00:00:00Z, 2026-07-06T00:00:00Z)`;
- 16,128 barras 15m y 168 días UTC exactos por símbolo;
- VALIDATION y TEST permanecen sellados y no se calculan métricas sobre ellos.

## Features causales

Se reutiliza literalmente de `B5-C06-FLOW15-MICRO`:

- `flow_ratio_t=(taker_buy_base_t-taker_sell_base_t)/max(total_base_t,1e-12)`;
- `flow_z_t`: z-score contra 96 barras completas previas, excluyendo `t`;
- `volume_z_t`: z-score de `log1p(total_base_t)` contra las mismas 96 barras;
- cobertura rolling 30m, umbrales 0.005 y recuperación tras dos barras limpias.

Se deriva de B34, sin estimación:

- `ret4_mark_t=mark_close_t/mark_close_{t-4}-1`.

No se permite búsqueda de ventanas, umbrales, indicadores ni parámetros.

## Rango inicial y ventana

Para cada día UTC se requieren exactamente las 16 barras cuyos opens son
00:00, 00:15, ..., 03:45. El rango es:

- high: máximo `mark_high` de esas 16 barras;
- low: mínimo `mark_low` de esas 16 barras.

Un día incompleto invalida el rango y bloquea entradas. El rango solo es usable
desde la decisión de la barra abierta a las 04:00. La ventana elegible incluye
04:00 y 20:00 y excluye 03:45 y 20:15.

## Entradas y ejecución

LONG requiere simultáneamente:

- `mark_close_t > opening_range_high` (estricto);
- `flow_z_t >= 1.5`;
- `volume_z_t >= 0.5`;
- `ret4_mark_t > 0` (estricto);
- rango válido, ventana elegible, cobertura habilitada, posición flat y cupo diario.

SHORT es simétrico: `mark_close_t < opening_range_low`, `flow_z_t <= -1.5`,
`volume_z_t >= 0.5` y `ret4_mark_t < 0`.

- lag de ejecución: una barra;
- exposiciones permitidas: -1/0/1, tamaño normalizado 1;
- máximo una entrada ejecutada por símbolo/día; el cupo se consume al ejecutar;
- holding máximo: ocho barras ejecutadas;
- sin cooldown adicional, reentrada mientras está abierta, reversión, piramidación,
  add-ons, stop, take profit ni trailing stop;
- salida `DATA_QUALITY_EXIT` si una posición abierta pierde cobertura;
- flat forzoso a las 23:45 UTC y overnight prohibido.

## Costos y pantalla TRAIN

Se conserva el motor B34: taker 0.0005 por lado, funding real separado y
slippage por lado BASE BTC/ETH 1/2 bps, ADVERSE 3/5 y STRESS 8/12. STRESS es
solo diagnóstico; ETH no decide.

Precedencia del dictamen BTC:

1. `TECHNICALLY_INVALID` ante cualquier infracción;
2. `TRAIN_INSUFFICIENT_ACTIVITY` con menos de 20 entradas o 20 días activos;
3. `TRAIN_SCREEN_PASS` solo con 20–80 entradas, turnover <=160, netos BASE y
   ADVERSE estrictamente positivos y MaxDD BASE estrictamente menor que 0.06;
4. `TRAIN_SCREEN_FAIL` en los demás casos válidos.

Un PASS no abre OOS. Requeriría revisión humana y un acto separado. C03 consume
el último slot 3/3 cualquiera que sea el resultado; no se crea C04.

## Publicación exact-once

El runner exige Git limpio, commit exacto, manifests y hashes congelados; rechaza
outputs preexistentes. Publica 19 artefactos antes del manifest final `COMPLETE`:
snapshot del config, referencia de fuentes, pantalla, dos CSV de señales, dos JSON
de cobertura, seis ledgers y seis resúmenes. Cada artefacto lleva SHA-256 y ruta
relativa. El manifest se crea al final, sin overwrite. La evidencia registra
señales/entradas LONG y SHORT, actividad, exposición, hold, turnover, bruto,
fees, slippage, funding, neto, equity, MaxDD, días de rango válidos/inválidos,
bloqueos por horario/rango/cobertura/límite diario, exits DQ, overnight e infracciones.
