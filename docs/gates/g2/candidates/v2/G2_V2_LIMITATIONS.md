# Limitaciones de la candidata v2

**Estado:** CANDIDATE_LIMITATIONS
**Canónico para:** límites de inferencia y realismo de v2 antes de ratificación
**Autoridad:** evidencia auditada, contratos G3/G4 y candidata v2
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** afirmación de alpha, rentabilidad o ejecutabilidad autorizada

- 3/6/12 bps son supuestos de gobierno pre-data, no cuantiles estimados ni
  reconstrucción histórica de Binance USD-M.
- La evidencia académica cuantitativa base es Bitcoin spot de tres exchanges
  estadounidenses y de otro periodo; su transferencia a BTC/ETH perpetual es
  limitada.
- El modelo fijo no varía por volatilidad, profundidad, participación, hora,
  símbolo o régimen. Solo pretende órdenes taker pequeñas respecto al mercado.
- Quantity continua elimina errores de specs históricas, pero también omite
  rechazos, precision, tick/step/minimums y granularidad real.
- No se modelan queue position, maker fills, rebates, ADL venue-exact,
  liquidación parcial exacta, outage exchange o capacidad dinámica.
- Shortfall agrega spread/slippage/impacto pequeño/latencia; no permite sumar
  de nuevo esos componentes. Fee, funding y liquidation fee siguen separados.
- Funding G3 conserva huecos y reglas point-in-time; no se rellena.
- Research continuous no demuestra capacidad operativa, elegibilidad legal,
  comportamiento testnet ni viabilidad live.
- El resultado futuro podrá ser positivo, negativo o inconcluso; ahora no hay
  resultado ni derecho a ejecutar.
