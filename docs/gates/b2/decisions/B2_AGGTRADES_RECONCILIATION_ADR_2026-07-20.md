# ADR B2.3b — Reconciliación aggTrades ↔ klines (contrato v3-A reforzado)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** decisión de arquitectura sobre cómo reconcilia y sella COMPLETE el dataset público aggTrades 180d frente a klines y raw trades
**Autoridad:** actos USER 2026-07-20 (contrato dual v2) y 2026-07-21 (contrato v3-A reforzado tras desambiguación empírica); contrato `INTRADAY_B2_AGGTRADES_180D_CONTRACT.md`
**Última revisión:** 2026-07-21
**Sustituye:** la reconciliación exacta por minuto (v1) y el gate dual diario/ventana 1e-5 (v2); ambos quedan como historia dentro de este ADR
**No contiene:** señales, estrategia, backtest, métricas económicas, autorización de gates ni resolución de O-xx

## Linaje de la decisión (HECHO)

- **v1 (exacto por minuto vs klines):** refutado por sonda de 6 días — aggTrades y
  klines difieren en frontera de minuto (bucketing distinto entre productos oficiales).
- **v2 (dual: gate diario/ventana 1e-5 + per-minuto diagnóstico):** refutado por la
  adquisición completa (180 días): 45/180 (BTC) y 42/180 (ETH) días exceden 1e-5,
  con máximo diario ~0.3% y residuo neto de ventana ~1.9e-4 (BTC) / 1.4e-4 (ETH),
  signo consistente. No es ruido de frontera; hay un componente sistemático.
- **Desambiguación read-only (2026-07-21):** ver evidencia. Conclusión #2.

## Evidencia de desambiguación (HECHO)

Muestra: 12 días aggTrades (mensual-subset vs diario) + 6 días raw `trades`, con
CHECKSUM oficial verificado; temporales eliminados; 46 ZIP originales intactos.

- **Mensual == diario aggTrades, byte-exacto** (12/12 días): mismo conteo, mismos
  first/last agg_id, Δbase=0. ⇒ **no** es un defecto de archivo mensual (#1 descartada).
- **raw trades == klines**: base a ~1e-11 y `trade_count` idéntico en todos los días
  (incl. divergentes). ⇒ trades y klines son el mismo conjunto; klines **no** es el
  atípico (#3 descartada).
- Días divergentes: aggTrades base **0.24–0.32% por debajo** de raw/klines; días
  control: los tres coinciden a ~1e-11.

**Conclusión #2 — AGGTRADES_PRODUCT_COVERAGE_DIFFERENCE:** el producto aggTrades de
Binance es un derivado de **cobertura con pérdida**: omite ~0.1–0.3% del volumen que
`trades` y `klines` (coincidentes entre sí) contienen, en días concretos (mayo/junio).
Sin corrupción interna, sin gaps de agg_id, sin duplicados.

## Opciones rechazadas

1. Ampliar la tolerancia (1e-5→mayor) para forzar COMPLETE — oculta una diferencia real.
2. Reasignar/dividir/imputar aggTrades para imitar klines — falsifica la microestructura.
3. Reemplazar mensual por diario — idénticos; no cambia la divergencia.
4. Cambiar la fuente a raw `trades` (v3-B) — rompería la paridad investigación/producción.

## Decisión (v3-A reforzado)

- **Autoridad canónica:** los 46 ZIP aggTrades ya verificados; `floor(transact_time/60000)`;
  schema, símbolos, ventana y agregación Decimal actuales. No dividir, completar, imputar
  ni reasignar; no incorporar filas de raw trades al dataset canónico.
- **Gate HARD interno (sella COMPLETE):** checksums oficiales; ZIP/CSV seguros; schema
  exacto de 7 columnas; agg_id estrictamente creciente; transact_time no decreciente;
  259,200 minutos/símbolo; cero minutos vacíos; `buy+sell=total`; `vwap×base=quote` con
  tolerancia interna **1e-8**; reproducción byte a byte; reports y manifest canónicos.
- **Cross-check externo (DIAGNÓSTICO, no bloquea COMPLETE):** por símbolo/día
  `coverage_base_ratio`, `coverage_quote_ratio`, `coverage_base_gap`,
  `coverage_quote_gap`; mismatch por minuto/día/ventana; `trade_count` difference; signo
  del residuo; concentración mensual; fuente monthly/daily. Bandera `coverage_status` por
  día: `EXACT_OR_NEAR` (|gap|≤1e-5 en base y quote) o `COVERAGE_GAP`. El quality report
  resume: #EXACT_OR_NEAR, #COVERAGE_GAP, peor gap, mediana, p95, p99, meses afectados y
  signo. La clasificación **no** modifica el dataset.
- **klines y raw trades** quedan como **autoridades independientes de auditoría/cobertura**.

## Paridad investigación/producción (justificación)

Histórico = Binance Data Vision aggTrades; producción futura = USDⓈ-M Aggregate Trade
WebSocket. Entrenar con aggTrades y ejecutar con aggTrades preserva la paridad; entrenar
con raw trades para ejecutar con aggTrades la rompería. Por eso se conserva aggTrades pese
a su menor cobertura.

## Preparación C06 y paridad live

El dataset puede quedar COMPLETE, pero **C06 NO queda autorizado**: antes de ejecutarse,
C06 deberá congelar una política explícita para días/minutos con `coverage_status =
COVERAGE_GAP` (excluir, suspender o usar), sin decidirse aquí. Live futura (especificación,
no implementación): consumir aggTrade WS + kline 1m en paralelo, comparar volumen al cierre
de cada minuto, emitir la misma coverage flag histórica y suspender nuevas señales ante
discrepancia superior al umbral operativo que se congele más adelante.

## Riesgos

- La microestructura hereda ~0.3% de pérdida de cobertura en días concretos (sesgo posible
  en imbalance/taker); mitigado por la coverage flag + la política C06 pendiente.
- Riesgo de presentar el dataset como cobertura de mercado completa: **PROHIBIDO**
  (`market_coverage_is_complete=false` en config, quality y manifest).

## Rollback

Revertir a un contrato más estricto o marcar el dataset no publicable si aparece: corrupción
interna, gap de agg_id, duplicado cross-file, fallo de identidad interna, o evidencia de que
raw`trades`≠klines (que invalidaría la autoridad de auditoría). No debilitar 1e-8 ni la
clasificación 1e-5 para forzar COMPLETE.

## Invariantes preservados

C06 5/6 disponible y no consumido; B5 5/6; VALIDATION/TEST sellados; sin métricas económicas
ni OOS. HEAD, commits y PR #37 se conservan. Este ADR no autoriza gates ni resuelve O-xx, y
prohíbe presentar el dataset como cobertura completa del mercado.
