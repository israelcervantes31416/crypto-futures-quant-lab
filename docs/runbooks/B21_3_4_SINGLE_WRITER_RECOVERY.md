# Runbook B21.3.4 — single writer, recuperación y cutover Demo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** operación y rollback del runtime B21.3.4
**Autoridad:** mandato USER B21.3.4 de 2026-07-28
**Última revisión:** 2026-07-28
**No contiene:** credenciales, autorización mainnet ni cambio económico

**Alcance:** Binance Futures Demo con fondos ficticios. Mainnet y dinero real
siguen bloqueados.

## Precondiciones

- Código auditado y versionado; worktree B21.3.3 original intacto.
- Cuenta Demo flat, sin órdenes normales ni Algo y sin unknowns.
- Reconciliación económica y de atribución en PASS.
- Un solo runtime B21 activo; no iniciar B21.3.4 mientras el engine anterior
  conserve propiedad.

## Cutover

Desde el worktree B21.3.3, capturar `status`, detener con gracia y volver a
capturar `status`:

```powershell
python -m b21_3bot.cli status
python -m b21_3bot.cli stop
python -m b21_3bot.cli status
```

Con ambos procesos detenidos, crear el root
`artifacts/track_b/b21_3_4` y copiar de forma no destructiva
`journal.jsonl` y `checkpoint.json` desde `b21_3_2`. No copiar `.lock`,
leases, PID, solicitudes de stop ni snapshots de liveness. El root anterior
permanece sin editar y sirve de rollback.

Desde el worktree B21.3.4:

```powershell
python -m b21_3bot.cli preflight --cycles 10
python -m b21_3bot.cli install-service --mode DEMO
python -m b21_3bot.cli status
```

El checkpoint predecesor puede quedar supersedido por cambio de material
operativo; se preserva y el estado se reconstruye desde la cadena del journal.
El arranque debe recuperar el mismo `campaign_id` y baseline.

## Verificación

Aceptar el cutover únicamente cuando:

- `supervisor_alive` y `engine_alive` son verdaderos;
- engine, supervisor y journal muestran lock exclusivo y lease atribuible;
- `campaign_boundary_recovery.status` es PASS con fuente `JOURNAL`;
- `campaign_id` y `baseline_equity` coinciden con el predecesor;
- cuenta flat, ambos libros de órdenes vacíos y reconciliación dual PASS;
- no se produjo una decisión económica por cada hueco histórico;
- mainnet, dinero real y rentabilidad demostrada permanecen falsos.

Una clasificación temporal `DEGRADED_GAP_RECOVERY` es fail-closed: permite
reconstruir continuidad, pero no entradas. No se fuerza una operación para
obtener una clasificación RUNNING.

## Rollback

Si el arranque inmediato falla, el instalador elimina su entrada nueva y
restaura automáticamente la entrada preservada del predecesor.

Para un fallo posterior:

1. detener B21.3.4 con gracia;
2. confirmar que sus tres locks quedaron libres;
3. retirar sólo su entrada de Startup;
4. restaurar la entrada B21.3.2 preservada;
5. iniciar B21.3.2 contra su root original, sin copiar hacia atrás ni editar
   ninguno de los journals;
6. confirmar cuenta flat, reconciliación dual PASS y propietario único.

No reparar un journal con el runtime vivo. La reparación offline debe conservar
backup y evidencia, y nunca se usa para borrar hechos económicos.
