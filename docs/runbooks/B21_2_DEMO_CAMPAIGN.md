# Runbook B21.2 — campaña económica Binance Futures Demo

**Alcance:** Demo con fondos ficticios. Mainnet y dinero real están bloqueados.

## Gates

La campaña sólo puede arrancar si, sobre el mismo commit operativo:

1. `python -m b21_2bot.cli preflight --cycles 10` devuelve `PASS`;
2. `python -m b21_2bot.cli probe` devuelve `PASS` técnico y no estratégico;
3. `python -m b21_2bot.cli stress --events 120000` devuelve `PASS`;
4. cuenta flat, órdenes normales/Algo y unknowns en cero;
5. el gate externo liga commit, paquete, config, champion, schema, adapter,
   cuenta, leverage 2, isolated y fingerprint no reversible.

## Operación

```powershell
python -m b21_2bot.cli install-service --mode DEMO
python -m b21_2bot.cli status
python -m b21_2bot.cli stop
```

`status` sólo clasifica
`B21_2_DEMO_ECONOMIC_CAMPAIGN_RUNNING` cuando supervisor/engine, market
heartbeat, User Data Stream, reconciliación, cobertura y transmisión Demo
están simultáneamente sanos.

## Incidentes

- `UNKNOWN`: bloquear entradas; consultar ID, posición, órdenes normales y
  Algo; nunca reenviar a ciegas.
- cobertura perdida: conservar stop o salida reduceOnly; reparar de forma
  idempotente; si no es posible, cerrar en Demo.
- stream autenticado stale/reconnect: reconciliar REST antes de reanudar.
- drift de config/código/credencial: el gate falla cerrado; repetir preflight.
- stop: solicitar cierre graceful; el supervisor sólo termina el child
  verificado después del timeout.

Los secretos permanecen exclusivamente en el archivo externo autorizado; no
se copian a logs, journal, estado, evidencia ni repositorio.
