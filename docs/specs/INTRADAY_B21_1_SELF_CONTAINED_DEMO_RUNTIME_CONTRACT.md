# Contrato B21.1 — runtime intradía self-contained y Demo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** arquitectura, ejecución, riesgo, operación y evidencia B21.1
**Autoridad:** B21.1-D01…D16
**Config:** `../../configs/track_b/b21_1_self_contained_demo_runtime_v1.0.json`
**Mapa:** `../gates/b21_1/B21_1_REQUIREMENT_TEST_MAP.json`
**Última revisión:** 2026-07-25

## Resultado permitido

B21.1 consume directamente mercado público Binance, calcula el champion
congelado y, después de un preflight completo, MAY transmitir únicamente a
Binance Futures Demo. Debe poder operar sin B13, B20, B21 previo, Codex o una
terminal abierta.

## Contratos

### Datos y causalidad

- B21.1-001…008: REST/WS públicos allowlisted, backfill causal, klines,
  aggTrades, bookTicker, mark/index/premium, funding, open interest, reloj,
  gaps, reconexión, 429/418 y stale guard.
- Ningún evento posterior al cierre de decisión puede entrar en features.
- BTC y ETH siempre pertenecen al universo; la selección no se amplía por
  actividad.

### Estado propio

- B21.1-009…015: journal append-only con hash chain y secuencia; checkpoint
  atómico versionado; exact-once; recuperación; rechazo de incompatibilidad;
  separación de market/decision/order/fill/accounting.
- Las rutas de estado deben resolver bajo
  `C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b21_1`.

### Champion y horizonte

- B21.1-016…020: champion/hash congelados; señales DAY_TSMOM y breakout sin
  retuning; ranking top-3; 2–8 h como objetivo, 4 h como centro; TTL desde el
  primer fill; forced-flat estrictamente antes de 23 h.

### Cuenta y ejecución

- B21.1-021…033: autenticación Demo exacta, mainnet bloqueado, lock/lease,
  prefijo `b21-1-`, reconciliación al start/reconnect/restart, unknowns
  fail-closed, exact-once de envío/fill, marketable/maker/taker limitados,
  filters, partial fills, cumulative delta, cancel/replace, retries
  idempotentes y protección reduce-only.
- Las salidas y reducción segura permanecen disponibles con entradas
  bloqueadas. Nunca se cancelan órdenes desconocidas automáticamente.

### Riesgo

- B21.1-034…042: máximo 3 posiciones, 12.5 % por símbolo, 2.5 % de riesgo
  abierto, una posición neta por símbolo, correlación, beta BTC/ETH, ES,
  daily/drawdown kills, sin martingala/averaging down; adds sólo a ganadoras,
  máximo tres.

### Operación y aprendizaje

- B21.1-043…052: supervisor/child únicos, watchdog/backoff, Startup de usuario,
  stop.request, dashboard localhost, reportes económicos segregados, drift y
  cuatro challengers shadow sin promoción automática.

## Preflight vinculante

`DEMO_ENABLED` sólo puede emitirse con:

1. al menos diez ciclos consecutivos sanos;
2. market data fresco y ranking válido;
3. journal/checkpoint propios íntegros;
4. reconnect y restart/recovery controlados;
5. stale, forced-flat y protección probados;
6. cuenta Demo reconciliada, flat y sin unknowns;
7. host Demo exacto y mainnet autenticado bloqueado;
8. cero dependencias o decisiones de runtimes anteriores.

## Evidencia y claims

Cada evento, decisión, orden, fill y trade cerrado conserva IDs enlazables y
contabilidad de gross, fees, funding, slippage y net. MAE/MFE y duración se
miden desde fills confirmados. La muestra Demo no se clasifica rentable con
actividad insuficiente. `profitable_strategy_demonstrated=false` no cambia por
mantener un proceso vivo.
