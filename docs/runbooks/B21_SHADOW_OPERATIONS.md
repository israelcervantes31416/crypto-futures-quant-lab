# B21 — operación del champion shadow sin órdenes

**Estado:** ACTIVE_CANONICAL
**Canónico para:** preflight, servicio, status, stop y recuperación B21
**Config:** `../../configs/track_b/b21_ranked_b13_champion_v1.0.json`
**Clasificación máxima:** `B21_AMBITIOUS_ROBUST_CHAMPION_SHADOW_RUNNING`

## Frontera

B21 lee, sin modificar, el journal 15m de mercado público que mantiene el
servicio B13 oficial. Produce ranking, targets y riesgo exclusivamente shadow
en un runtime separado. No importa adapters Demo, no hace requests
autenticadas y no puede transmitir órdenes.

## Comandos

```powershell
cd C:\Users\israe\OneDrive\Escritorio\Trading-b21
python -m b20bot.b21_shadow preflight
python -m b20bot.b21_shadow install-service
python -m b20bot.b21_shadow start
python -m b20bot.b21_shadow status
python -m b20bot.b21_shadow stop
```

`install-service` intenta una tarea de inicio de sesión y, si Windows la
deniega, instala un launcher en Startup y arranca el supervisor. `start` es
idempotente.

## Runtime

`C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b10\b21\shadow`

- `process.lock`: exclusión del engine;
- `checkpoint.json`: heartbeat, cursor fuente y última decisión;
- `shadow-evidence.jsonl`: cadena hash de preflight y decisiones;
- `supervisor.json`: PID/restarts;
- `logs/`: salida del supervisor y engine;
- `stop.request` / `supervisor.stop`: parada acotada.

## Interpretación

`source_state=STALE` degrada la frescura pero nunca habilita otra fuente ni
órdenes. Una rotura de hash, truncación, discontinuidad, drift del config o
riesgo fuera de límites falla cerrado. Los targets forward son evidencia
shadow nueva; las métricas históricas continúan etiquetadas
`KNOWN_HISTORICAL_DEVELOPMENT`.
