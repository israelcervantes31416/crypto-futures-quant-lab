# Evidencia de tarifa taker USDⓈ-M (G5-BLK-001)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** evidencia oficial de tarifas y materialización del fallback congelado
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## Evidencia oficial verificable

1. **Anuncio «Binance Futures Fee Update — Improved Fee Structure & VIP
   Discounts»** (publicado 2019-12-18 03:51; efectivo 2019-12-20T08:00Z;
   actualizado 2022-03-14 renombrando VIP 0→Regular). Tabla completa: Regular
   maker 0.020 % / **taker 0.040 %**. Snapshot `G5-BLK-001.fee-2019-announcement-rendered.2d3102bcf18491f1`.
2. **FAQ oficial 360033544231** (publicado 2019-09-09; actualizado 2026-05-01):
   Regular USDⓈ-M maker 0.02 % / **taker 0.05 %** sin BNB. Salvedad literal del
   FAQ: las cifras se presentan como «hypothetical fee rates». Snapshot
   `G5-BLK-001.fee-faq-360033544231-rendered.940c2fa33f474993`.

Método de captura: GET directo devuelve HTTP 202 vacío (WAF; 202 sellados como
evidencia de ruta) ⇒ captura de texto renderizado por navegador, hasheada, con
URL verificable. Exclusiones aplicadas: maker, rebates, promociones («Taker
Program»), descuentos BNB/referidos, VIP>0.

## Resultado del fallback congelado

`CONSERVATIVE_FEE_BACKFILL = max(0.040 %, 0.050 %) = **0.050 %** (0.0005)` —
regla íntegramente determinada por el frozen, sin discreción.

## Intervalos verificables y consecuencia

No se localizó announcement oficial del cambio 0.04 %→0.05 % (búsquedas
negativas registradas). Por ello NINGÚN instante de development tiene tarifa
verificable por intervalo efectivo (fracción verificada = 0): el 100 % del
turnover usaría backfill ⇒ **el resultado del tramo sería INCONCLUSO por
construcción** (frozen §12, >20 %). Veredicto: `RESOLVED_WITHIN_FROZEN_V1` — el mecanismo
está resuelto dentro del frozen; la consecuencia INCONCLUSO queda documentada
en `G5_HUMAN_DECISION_PACKET.md`.
