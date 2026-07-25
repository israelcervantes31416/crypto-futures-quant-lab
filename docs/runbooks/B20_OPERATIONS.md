# Operación B20 autonomous market intelligence

**Estado:** ACTIVE_CANONICAL
**Canónico para:** instalar, observar, reconciliar, detener y reiniciar B20
**Autoridad:** contrato B20 y mandato USER 2026-07-24
**Última revisión:** 2026-07-24
**Sustituye:** operación manual ad hoc de B20
**No contiene:** autorización mainnet, afirmación de rentabilidad ni promoción
automática de challengers

## Frontera de seguridad

B20 consume mercado público real y sólo puede autenticar contra Binance
Futures Demo. El guard valida la autoridad exacta antes de transmitir. Si B13,
B13A u otra campaña incompatible está activa, el account arbiter clasifica
`ACCOUNT_BUSY_SHADOW_ONLY`: B20 continúa percepción, ranking y observabilidad,
pero no obtiene `ExecutionPermit` ni envía órdenes.

Los secretos permanecen en el proveedor externo ya aprobado. Logs, dashboard,
SQLite, checkpoint y evidencia no deben contener valores sensibles.

## Comandos

Desde el worktree B20:

```powershell
cd C:\Users\israe\OneDrive\Escritorio\Trading-b20
python -m b20bot.cli preflight
python -m b20bot.cli status
python -m b20bot.cli reconcile
python -m b20bot.cli stop
python -m b20bot.cli start
```

`start` solicita Demo, pero degrada a shadow si falla la exclusividad. Para
forzar percepción sin intentar permiso Demo:

```powershell
python -m b20bot.cli start --shadow
```

Reinicio ordenado:

```powershell
python -m b20bot.cli stop
Start-Sleep -Seconds 5
python -m b20bot.cli start
```

Instalación y retiro de persistencia:

```powershell
python -m b20bot.cli install-service
python -m b20bot.cli uninstall-service
```

## Persistencia Windows

El instalador intenta primero una tarea de usuario
`B20AutonomousMarketIntelligence`. Si Windows rechaza Task Scheduler por
privilegios, instala el launcher de usuario:

`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\B20AutonomousMarketIntelligence.cmd`

y arranca el supervisor inmediatamente. Ambos caminos ejecutan el mismo
watchdog y el mismo engine lock. Nunca deben coexistir dos engines: el lock
fail-closed impide la segunda instancia.

El supervisor:

- comprueba heartbeat con límite de 45 segundos;
- recibe heartbeats `STARTING` durante bootstrap para no reiniciar un proceso
  sano;
- reinicia con backoff 1/5/15/60 segundos;
- conserva stdout/stderr en logs rotables o de supervisor;
- respeta `stop.request` y `supervisor.stop`;
- no transmite por sí mismo: toda orden necesita el permiso Demo del engine.

## Dashboard y almacenamiento

Dashboard local: [http://127.0.0.1:8765](http://127.0.0.1:8765).

Raíz runtime externa:

`C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b10\b20`

Contiene SQLite WAL, checkpoint atómico, journal crítico hash-chain, alertas,
logs, stress y validación. No se versionan estos artefactos mutables.

## Lectura de status

`operational_state=RUNNING` requiere PID vivo y heartbeat fresco.
`STALE`, `KILLED` o reconciliación distinta de `PASS` exige investigar antes de
limpiar cualquier kill. Nunca elimine locks a ciegas.

Una cuenta segura para habilitar Demo debe mostrar:

- host `https://demo-fapi.binance.com`;
- one-way;
- equity ficticio positivo;
- `unknown_orders=0`;
- `foreign_positions=0`;
- `position_mismatches=[]`;
- ausencia de campañas incompatibles;
- `ACCOUNT_AVAILABLE`.

`stop` crea ambas señales de parada. `start` limpia las señales terminales y
es idempotente si el supervisor ya está vivo. Durante una parada Demo el engine
intenta cerrar sólo su exposición local mediante órdenes `reduceOnly`; si no
logra quedar flat activa kill y conserva evidencia crítica.

La orden de limpieza del kill exige el acknowledgement exacto
`OPERATOR_ACK_B20_CLEAR` desde código controlado; no existe una bandera CLI
permisiva.

## Incidentes

- `HTTP 429`: honrar `Retry-After`; no reenviar orden incierta.
- `HTTP 418`: halt sticky del cliente público.
- `UNKNOWN`: consultar el mismo clientOrderId; nunca resend ciego.
- gap o stale con posición: kill y cierre sólo `reduceOnly` cuando la
  reconciliación permita actuar.
- cuenta ocupada: permanecer shadow; no detener ni modificar la campaña ajena.
- dashboard ocupado: el engine no debe saltar el process lock.
- Task Scheduler denegado: conservar el fallback Inicio y registrar el error;
  no afirmar que la tarea programada existe.

`profitable_strategy_demonstrated=false` permanece vinculante.
