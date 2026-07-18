# Track B — Intradía automatizado (carta)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** definición del track principal intradía (aún sin implementar)
**Autoridad:** realineación intradía 2026-07-17 (USER)
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** decisiones científicas congeladas (todas OPEN hasta B1)

## Posición

**Track principal.** Bot de trading **intradía automatizado** de futuros cripto.
Esta tarea no implementa el motor; solo establece el track.

## Características

- Trades de **minutos a pocas horas**; cierre **dentro del mismo día**.
- **Overnight prohibido por defecto.**
- **LONG / SHORT / FLAT.**
- Automatización de extremo a extremo: **señal → sizing → ejecución → gestión
  → cierre**, event-driven.
- **No** requiere trading discrecional manual; la supervisión humana es de
  riesgo, autorización y kill switch, no decisión trade a trade.
- **No** es HFT: no se compite por microsegundos.
- Objetivo: **rentabilidad neta** tras costos y ejecución realistas.
- Progresión backtest → testnet → shadow → capital real mínimo.

## Decisiones OPEN (a resolver en B1; ninguna congelada ahora)

- Frecuencia exacta (p. ej. 5m vs 15m; datos base 1m).
- Holding típico y holding máximo.
- Hora/regla de cierre diario.
- Nº máximo de trades diarios.
- Riesgo por trade; pérdida diaria máxima; exposición máxima; apalancamiento
  máximo.
- Universo (BTCUSDT/ETHUSDT u otro ratificado).
- Familias de estrategia candidatas y benchmark.
- Criterio de rentabilidad y criterio de abandono.

## Reglas heredadas reutilizables

Causalidad point-in-time, costos completos (fee/spread/slippage/funding),
validación fuera de muestra, anti-overfitting, control de riesgo y
reproducibilidad — de Track A, adaptadas a horizonte intradía (ver mapa de
reutilización teórica).

## Siguiente paso

**B1 — Especificación de mercado, horizonte y riesgo**
(`docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md`). No implementar el motor ni
congelar parámetros en esta tarea.
