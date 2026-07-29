# B21.1 — operación del runtime intradía Demo self-contained

**Estado:** ACTIVE_CANONICAL

**Clasificación operativa:** `B21_1_DEMO_INTRADAY_RUNNING`

**Autenticación permitida:** Binance Futures Demo exacto

**Autenticación prohibida:** Binance Futures mainnet y cualquier dinero real

## Frontera

B21.1 recibe mercado directamente de REST/WebSocket públicos de Binance,
calcula el champion congelado `R1-V02-RANKED-B13-ENSEMBLE` y puede transmitir
exclusivamente a `https://demo-fapi.binance.com` después de un preflight
25/25. No lee journal, checkpoint, heartbeat ni decisiones B13/B20/B21.

Una instancia viva no implica rentabilidad. FLAT es una decisión válida y no
se fuerzan trades. Champion, sizing y gates no se retunean durante la campaña.

## Comandos

```powershell
cd C:\Users\israe\OneDrive\Escritorio\Trading-b21-1
python -m b21_1bot.cli preflight --cycles 10
python -m b21_1bot.cli install-service --mode DEMO
python -m b21_1bot.cli start --mode DEMO
python -m b21_1bot.cli status
python -m b21_1bot.cli stop
```

`preflight` sólo crea `demo.enable.json` si todos los checks pasan
simultáneamente. `start` y `install-service` son idempotentes. `status` sólo
emite `B21_1_DEMO_INTRADAY_RUNNING` si engine y mercado tienen heartbeat
fresco, la reconciliación está en PASS, el host autenticado es Demo exacto y
la transmisión Demo está habilitada.

## Runtime y observabilidad

Raíz externa:

`C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b21_1`

- `journal.jsonl`: eventos append-only con secuencia y hash chain;
- `checkpoint.json`: cursor, posiciones, counters y ancla al journal;
- `history-cache.json.gz`: warmup público causal propio;
- `demo.enable.json`: gate mutable, hasheado y Demo-only;
- `state.json`: heartbeat, mercado, cuenta, economía, riesgo y challengers;
- `reports/daily/` y `reports/weekly/`: reportes Demo descriptivos;
- `evidence/`: preflight y stress;
- `logs/`: supervisor y engine;
- `stop.request` / `supervisor.stop`: parada con gracia.

Dashboard JSON local:

`http://127.0.0.1:8766/api/status`

No contiene secretos. Muestra host público, host Demo, ranking, abstenciones,
posiciones, protección, equity ficticio, P&L, fees, funding, slippage,
drawdown, exposición, TTL, reconciliación, errores y challengers.

## Controles de ejecución

- prefijo exclusivo `b21-1-`;
- una posición neta por símbolo, máximo tres;
- 12.5% máximo por símbolo y 2.5% de riesgo abierto agregado;
- stop reduce-only obligatorio y take-profit reduce-only cuando se usa;
- cancel/replace máximo dos, exact-once y cumulative fill delta;
- target temporal central 4 h y forced-flat a las 23 h desde el primer fill;
- unknowns, reconciliación, stale data, clock, protección y pérdidas fallan
  cerrado para entradas; reducción segura permanece disponible.

## Incidentes

1. Ejecutar `status`.
2. Confirmar cuenta, unknowns y host autenticado.
3. Revisar sólo las últimas líneas de `logs/engine-supervised.log`.
4. Si hay exposición desconocida, no cancelar automáticamente y no reiniciar
   hasta reconciliar.
5. Para una parada normal, usar `stop`; no matar el proceso salvo emergencia.
6. Antes de reiniciar, la cuenta y el checkpoint deben reconciliar.

## Rollback

El cutover no eliminó artefactos legacy. Los launchers B20/B21 se movieron a:

`C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b21_1\cutover\disabled-startup\20260725T210400Z`

Rollback requiere detener B21.1, verificar cuenta Demo flat/cero órdenes y un
acto operativo consciente antes de restaurar un único launcher legacy. Nunca
se ejecutan dos runtimes con acceso a la misma cuenta. B13 permanece detenido
y su kill switch no se limpia ni se desactiva.

## Interpretación económica

Stress es `SYNTHETIC_STRESS_NOT_ALPHA`; histórico B21 es
`KNOWN_HISTORICAL_DEVELOPMENT`; Demo forward es una tercera capa separada.
Hasta reunir muestra suficiente, los reportes dicen
`INSUFFICIENT_DEMO_SAMPLE`. En todo momento:

`profitable_strategy_demonstrated=false`.
