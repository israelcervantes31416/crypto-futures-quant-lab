# Operación B8 realtime shadow y Demo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** ejecutar, detener y diagnosticar B8 v1
**Autoridad:** contrato B8 y cierre `SHADOW_COMPLETE_DEMO_READY` 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** ninguna operación realtime previa
**No contiene:** autorización live, mainnet autenticado, dinero real ni estrategia rentable

## Preparación

```powershell
python -m pip install -r .\requirements-b8.txt
python -m unittest tests.test_b8_realtime_shadow_demo
```

El modo predeterminado es `shadow-public`; no usa credenciales. Los únicos modos
aceptados son `replay`, `shadow-public`, `demo-readonly` y `demo-canary`. Las
banderas live/mainnet/real-money son rechazadas antes de iniciar una corrida.

## Shadow público

Smoke equivalente al cierre B8:

```powershell
python -m b8realtime.cli `
  --mode shadow-public `
  --duration-seconds 930 `
  --run-id b8-shadow-local-review `
  --strategy FLAT `
  --inject-duplicate-once `
  --inject-reconnect-after-seconds 300 `
  --inject-checkpoint-recovery-after-seconds 600
```

Ruta local gitignored: `data/track_b/b8realtime/runs/<run_id>/`. Una corrida
válida publica `run_manifest.json` al final, registra `HEALTHY` durante el
stream y termina `STOPPED` tras cierre ordenado. `FLAT` debe producir cero
órdenes/fills y posiciones BTC/ETH cero.

## Señal sintética local

Solo para ejercitar el ciclo paper local, nunca para métricas económicas:

```powershell
python -m b8realtime.cli --mode shadow-public --strategy SYNTHETIC_CANARY `
  --allow-synthetic-test-signal --duration-seconds 1800 --run-id b8-shadow-synthetic-local
```

No conecta estrategias B5/B5.1/B7 ni consume VALIDATION/TEST/OOS.

## Demo

Siga primero
[`BINANCE_FUTURES_DEMO_SETUP.md`](BINANCE_FUTURES_DEMO_SETUP.md). Readonly es
obligatorio antes de un canary. La ausencia del archivo externo produce
`B8_DEMO_READY_FOR_DEMO_CREDENTIALS`; no es un fallo del shadow ni confirma Demo.

## Detención y recuperación

CTRL+C solicita cierre ordenado. El supervisor mantiene lock de instancia,
heartbeat y checkpoint. No inicie otra instancia mientras exista un PID vivo.
Un lock huérfano se valida antes de retirarse. Tras reconnect, el feed crea una
nueva generación, resuscribe y rellena cualquier gap exacto por REST público.
Demo reconcilia posiciones y open orders por REST después de reconectar.

## Respuesta a fallos

- `STALE_DATA`, gap no recuperable o reloj fuera del límite: kill switch y halt.
- Orden Demo `UNKNOWN`: consultar por client ID y user stream; nunca reenviar.
- Demo no flat: cancelar pendientes, intentar solo cierre `reduceOnly`, halt.
- MinNotional Demo sobre 25 USDT: no enviar y no elevar el cap.
- Manifest ausente: corrida incompleta; no declararla PASS.

Nunca copie secretos, listen keys, firmas o headers autenticados a artefactos o
reportes. Mainnet autenticado, órdenes mainnet, live y dinero real siguen
prohibidos.
