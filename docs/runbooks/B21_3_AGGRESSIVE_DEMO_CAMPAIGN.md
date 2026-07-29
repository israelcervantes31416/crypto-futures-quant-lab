# Runbook B21.3 — campaña Demo agresiva

**Estado:** ACTIVE_CANONICAL
**Canónico para:** operación, cutover, incidentes y parada de la campaña B21.3
**Autoridad:** contrato B21.3 y mandato USER de 2026-07-25
**Última revisión:** 2026-07-25
**Sustituye:** ninguno
**No contiene:** credenciales, autorización mainnet ni evidencia económica suficiente

**Alcance:** Binance Futures Demo con fondos ficticios. Mainnet y dinero real
siguen bloqueados.

## Secuencia

```powershell
python -m b21_3bot.cli observe-real-slots --consecutive 3 --after-restart 1
python -m b21_3bot.cli stress --events 120000
python -m unittest tests.test_b21_3_aggressive_runtime tests.test_b21_2_runtime tests.test_b21_2_execution
python .\bibliografia\validate_research.py --mode repo
python .\bibliografia\validate_research.py --mode local-full
git diff --check
```

Después de auditar y versionar el código, confirmar cuenta flat y detener
B21.2 con gracia antes del primer acceso autenticado B21.3:

```powershell
python -m b21_3bot.cli preflight --cycles 10
python -m b21_3bot.cli probe
```

La evidencia del probe se versiona; después se repite el preflight para ligar
el gate al commit final y sólo entonces se instala el servicio:

```powershell
python -m b21_3bot.cli preflight --cycles 10
python -m b21_3bot.cli install-service --mode DEMO
python -m b21_3bot.cli status
```

El observador de slots ejecuta tres cierres consecutivos en un proceso,
escribe un handoff ligado a config/champion y exige el siguiente cierre desde
otro PID. Sus decisiones no se incorporan a contadores live.

`status` no publica RUNNING por heartbeats solamente. Exige ciclo cerrado y
decisión natural, reloj sano, universo sano, régimen, cuenta reconciliada,
stream autenticado y procesos vivos.

## Incidentes

- reloj degradado: bloquear entradas, sincronizar `/fapi/v1/time`; ante
  `-1021`, un solo retry;
- universo degradado: conservar BTC/ETH como control, registrar exclusiones y
  bloquear entradas;
- sin decisión real: clasificar
  `DEGRADED_NO_LIVE_DECISION_CYCLE`;
- ejecución ambigua: consultar ID, posiciones y ambos libros; nunca reenviar
  a ciegas;
- reducción o cierre: sigue autorizada aun cuando las entradas estén
  bloqueadas;
- parada: `python -m b21_3bot.cli stop`.

Los secretos permanecen únicamente en el archivo externo autorizado.
La sonda 2×→3× verifica isolated, Algo protectivo y cierre, pero se excluye
íntegramente del P&L estratégico. Su entrada mínima dedicada es la única que
puede eludir `DEGRADED_NO_LIVE_DECISION_CYCLE`; el adaptador exige a la vez
el flag interno de probe, intent `B21-3-PROBE-*`, BTCUSDT y TAKER_MARKET.
Ningún otro kill-switch se puede eludir.
