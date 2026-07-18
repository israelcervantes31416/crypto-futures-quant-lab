# Ratificación humana B1 — 2026-07-17

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** acto USER que cierra las decisiones B1 sin abrir B2
**Autoridad:** USER, mandato explícito 2026-07-17
**Última revisión:** 2026-07-17
**Sustituye:** preguntas B1 abiertas; no sustituye D-20…D-40
**No contiene:** resultados, alpha, elegibilidad Binance confirmada ni autorización B2/testnet/live

## Acto de autoridad

El USER ratifica el contrato B1 documentado en
[`../../../specs/INTRADAY_B1_SPEC.md`](../../../specs/INTRADAY_B1_SPEC.md) y su
espejo legible por máquina
[`../../../../configs/track_b/b1_v1.0.json`](../../../../configs/track_b/b1_v1.0.json),
sujeto al schema
[`../../../../schemas/track_b_b1.schema.json`](../../../../schemas/track_b_b1.schema.json).
La autoridad es humana; este registro no deriva parámetros ni reanaliza las
alternativas del mandato.

## Tres correcciones vinculantes del USER

1. La métrica primaria es el límite inferior del IC95 de la **media diaria
   neta OOS** a riesgo fijo y costos completos, mediante block bootstrap de
   días UTC e incluyendo días sin trade. No es accuracy, hit rate ni una media
   por trade sin jerarquía.
2. La clasificación es interval-based y exactamente **POSITIVE / NEGATIVE /
   INCONCLUSIVE**. INCONCLUSIVE consume presupuesto, no habilita retuning, no
   se renombra NEGATIVE y no avanza.
3. El schedule UTC (última entrada 19:45, flat 23:45, reconciliación
   23:45–00:15) es **PROVISIONAL** y debe recalibrarse causalmente antes del
   freeze de estrategia, nunca después del test final.

## Condición de venue y efecto de gate

Binance USDⓈ-M permanece **condicionado** a verificación manual por el USER de
elegibilidad desde México, acceso a Futures y disponibilidad de API para su
cuenta. En la fecha del acto, las tres verificaciones están pendientes. Por
tanto:

- B1 queda formalizado y sus decisiones dejan de estar OPEN;
- `b2_authorized=false` y `next_allowed_gate=null`;
- si Binance falla, B2 sigue bloqueado hasta un nuevo acto humano acotado a
  venue;
- datos B2, backtest, señales, validation/test, testnet, shadow, live y dinero
  real permanecen no autorizados.

## Estados ratificados

- **RATIFIED:** venue condicionado, contrato, universo BTC discovery/ETH locked,
  15m primaria/5m challenger/1m base, actividad, riesgo, exposición, stops,
  costos, familias, presupuesto 6, benchmarks, métrica y clasificación.
- **PROVISIONAL:** schedule UTC, time stop 4h, ATR(14) 15m 1–2×, slippage
  BTC 1/3/8 bps y ETH 2/5/12 bps, latencia 250/1000/5000 ms y estabilidad.
- **DEFERRED_TO_B2:** L2 condicionado, umbrales técnicos de kill switches y
  definición previa de folds/vecindad, además de las calibraciones empíricas
  prescritas en la spec.

No se afirma alpha ni rentabilidad. La formalización no consume presupuesto de
candidatos ni presupuesto histórico de Track A y no autoriza B2 por sí sola.
