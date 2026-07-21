# ADR B2.3b — Reconciliación estructural aggTrades ↔ klines (contrato dual)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** decisión de arquitectura sobre cómo reconciliar el dataset público aggTrades 180d contra el histórico 1m de klines B2
**Autoridad:** acto USER 2026-07-20 autorizando el contrato dual B2.3b v2 sobre evidencia empírica; contrato `INTRADAY_B2_AGGTRADES_180D_CONTRACT.md`
**Última revisión:** 2026-07-20
**Sustituye:** la reconciliación exacta por minuto vs klines del freeze inicial B2.3b (commits 156c596/8b20dc5)
**No contiene:** señales, estrategia, backtest, métricas económicas, autorización de gates ni resolución de O-xx

## Contexto y evidencia (HECHO)

El freeze inicial B2.3b exigía reconciliación **exacta por minuto** de OHLC y
`total_base_qty` contra el kline, y `total_quote_qty` con error relativo
`<= 1e-8`. Una sonda empírica read-only sobre seis archivos diarios oficiales
(BTCUSDT y ETHUSDT, 2026-07-15/16/17, 6/6 CHECKSUM verificados) mostró:

- aggTrades **internamente válidos**: `agg_trade_id` estrictamente creciente,
  `transact_time` no decreciente, cobertura 1440/1440 minutos, sin minutos
  vacíos, en los seis archivos.
- Diferencia vs klines **solo** al comparar contra el kline: ~10–13% de minutos
  con mismatch de base/quote; **máximo error relativo por minuto hasta 5.5%**.
- **Conservación al agregar:** los bins con mismatch caen monótonos
  `~180/1440 (1m) → ~30/288 (5m) → ~10/96 (15m) → 0–7/24 (60m) → 0–1/1 (diario)`;
  la **base diaria se conserva a máximo relativo 3.99e-7** (único residuo = un
  trade en la frontera 00:00 UTC).
- Ejemplo probado: ETH 2026-07-15 14:21 — un aggTrade `id=3022177558`,
  `t=14:21:59.998`, `qty≈135.47`, con **OHLC idéntico**, aparece entero en el
  minuto 14:21 por `floor(t/60000)` pero el kline reparte sus trades
  constituyentes en 14:22 (`Δbase +135.46 / −135.46`, cancela exacto).

## Causa (DECISIÓN de hecho técnico)

Los aggTrades sellan cada agregado en **un único `transact_time`**; los klines
bucketean cada trade subyacente por su propio tiempo. Un aggTrade cuyos trades
constituyentes cruzan un borde de minuto se asigna entero por floor pero el
kline lo reparte. Es una **diferencia de construcción entre dos productos
oficiales de Binance**, no corrupción. La reconciliación exacta por minuto vs
klines es, por tanto, **empíricamente inalcanzable**.

## Opciones rechazadas

1. **Reasignar aggTrades al minuto del kline** — falsifica la autoridad de
   microestructura y destruye trazabilidad; rechazada.
2. **Ampliar el umbral interno 1e-8** — oculta errores reales del propio
   dataset; rechazada explícitamente.
3. **Mantener la reconciliación exacta por minuto** — bloquea COMPLETE para
   siempre sobre datos oficiales correctos; rechazada.
4. **Eliminar toda reconciliación** — pierde una verificación cruzada valiosa;
   rechazada.

## Decisión (contrato dual)

- **A. Autoridad de microestructura:** `floor(transact_time/60000)*60000`. No
  mover, dividir ni reasignar aggTrades.
- **B. Identidades internas HARD (1e-8, no se amplía):** schema 7 columnas,
  validez por fila, monotonía, cobertura 259,200 min, `buy+sell=total`,
  `signed=buy−sell`, `vwap*base=quote` dentro de 1e-8, OHLC/first/last exactos,
  CSV/reportes/manifest byte-reproducibles.
- **C. Cross-check HARD vs klines a granularidad de conservación:** por día UTC
  completo y por toda la ventana, `total_base_qty` y `total_quote_qty` contra
  el kline agregado con **tolerancia relativa congelada 1e-5**. Un día o la
  ventana que la supere ⇒ `DATA_MISMATCH`, sin COMPLETE.
- **D. Diagnósticos por minuto NO bloqueantes:** OHLC/base/quote/trade_count
  deltas, máximo error relativo, conservación a 5m/15m/60m/diario y ejemplos
  acotados; etiquetados como diferencia de construcción, nunca gate de COMPLETE.

## Justificación de 1e-5 (HECHO)

Máximo diario observado 3.99e-7; 1e-5 es margen conservador ~25×; cubre
agregados cuyos trades cruzan 00:00 UTC; no se aplica a las identidades
internas. LIMITACIÓN: validado en seis días; la adquisición completa debe
confirmarlo en los 6 meses + 17 diarios.

## Riesgos

- Un día de frontera (inicio/fin de ventana, borde mensual, 00:00 UTC) podría
  acercarse a 1e-5; se registran por separado.
- Corrupción auténtica que **no** cancela a escala diaria debe seguir fallando
  (probado). El camino diagnóstico nunca debe gate COMPLETE.

## Criterios de rollback

Revertir a un contrato más estricto (o marcar el dataset no publicable) si en la
adquisición completa: algún día supera 1e-5 sin ser frontera 00:00 explicada;
o aparece un excursión multi-minuto no conservada; o falla una identidad
interna. No debilitar 1e-5 ni 1e-8 para forzar COMPLETE.

## Invariantes preservados

C06 sin consumir; B5 5/6; VALIDATION/TEST sellados; sin métricas económicas ni
OOS. HEAD, commits y PR #37 se conservan. Este ADR no autoriza gates ni resuelve
O-xx.
