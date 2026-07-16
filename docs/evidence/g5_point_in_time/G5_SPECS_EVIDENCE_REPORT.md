# Evidencia de specs históricas (G5-BLK-003)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** cronología oficial de filtros contractuales y huecos restantes
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## Cronología oficial reconstruida (min_notional, ambos extremos oficiales)

| Símbolo | Intervalo (UTC) | Valor | Evidencia |
|---|---|---|---|
| BTCUSDT/ETHUSDT | [2021-02-24T03:00, 2023-11-02T10:00) | **5 USDT** | anuncio de introducción del umbral (2021-02-23) + anuncio 2023 que documenta «Previous … 5.0 USDT» |
| BTCUSDT | [2023-11-02T10:00, →) | **100 USDT** | anuncio 2023-10-27, efectivo 2023-11-02T10:00Z; consistente con snapshot G3 (2026) |
| ETHUSDT | [2023-11-02T10:00, →) | **20 USDT** | ídem |

Salvedad oficial registrada (anuncio 2021): «Binance Futures will adjust the
threshold from time to time without prior announcement» — un cambio intermedio
sin anuncio no es excluible con certeza; ambos extremos del intervalo 5 USDT
están, no obstante, documentados oficialmente.

## Huecos sin evidencia oficial

- **tick_size, step_size, min_qty (BTCUSDT y ETHUSDT): SIN historia oficial.**
  Los announcements de tick localizados (2021-04-20, 2021-11-15, 2022-10-25,
  2024-07-25…) afectan a otros símbolos; no existe exchangeInfo histórico ni
  dataset de specs en data.binance.vision (búsquedas negativas registradas).
  Prohibido presumir que no cambiaron o aplicar el snapshot 2026 al pasado.
- min_notional antes de 2021-02-24: el anuncio de introducción sugiere que el
  umbral no existía antes, pero no se afirma como intervalo (sin claim).

## Cobertura resultante

Cobertura conjunta oficial de los 4 filtros requeridos sobre development:
**0 %** (bloqueada por tick/step/minQty). Bloques de 30 días evaluables por
metadata: **0 de 43** (mínimo congelado: 12). Veredicto: `PARTIALLY_RESOLVED`.
