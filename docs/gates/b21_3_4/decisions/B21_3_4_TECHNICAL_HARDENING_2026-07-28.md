# B21.3.4 — decisión de endurecimiento técnico sin cambio económico

**Fecha:** 2026-07-28
**Alcance:** runtime B21.3 Demo y su continuidad operativa.
**Estado:** implementado; el cutover exige cuenta flat y parada confirmada del
predecesor.

## Decisión

B21.3.4 sustituye la coordinación basada sólo en archivos y PID por propiedad
real del sistema operativo, journal durable y recuperación explícita de huecos.
La campaña, su frontera económica y su historia no se reinician.

Este cambio no altera ninguna regla económica:

- mismo campeón, señales, umbrales, ventanas, sizing y apalancamiento;
- mismos costos, universo y políticas de riesgo;
- ninguna entrada forzada ni probe económico;
- ninguna autorización de mainnet o dinero real.

## Contrato de single writer

Engine, supervisor y writer del journal poseen locks exclusivos del kernel y
publican leases con identidad de creación del proceso. Un PID vivo pero
reutilizado no demuestra propiedad. `status` separa el lock medido del último
snapshot persistido y nunca presenta un heartbeat histórico como capacidad
viva.

El instalador de servicio hace un cutover reversible: conserva y desactiva la
entrada de Startup de B21.3.2, instala la de B21.3.4 y la restaura si el nuevo
arranque no llega a `STARTED` o `ALREADY_RUNNING`. Una entrada ajena con el
mismo nombre tampoco se sobrescribe.

## Durabilidad y reparación

Cada append del journal se serializa bajo el lock exclusivo y fuerza el buffer
del sistema operativo antes de publicar el checkpoint. Los checkpoints se
escriben a un archivo temporal único y se sustituyen atómicamente.

Una reparación sólo puede ejecutarse con el runtime detenido y tras adquirir
los locks de engine, supervisor y journal. Conserva una copia previa y produce
evidencia; no corrige en caliente ni convierte una cadena inválida en PASS sin
registro.

## Huecos de decisión

Al reiniciar, el scheduler enumera los cierres faltantes. Sólo el cierre más
reciente puede evaluarse como decisión actual; los anteriores se documentan
como huecos históricos con **cero decisiones económicas**. Si el backfill no
puede demostrar continuidad y vela cerrada, el runtime entra en
`DEGRADED_GAP_RECOVERY` y bloquea entradas.

## Frontera de campaña

El journal append-only es autoridad para `CAMPAIGN_BOUNDARY`. Si el checkpoint
falta, está atrasado o pertenece a material operativo distinto, B21.3.4
recupera del journal el mismo `campaign_id`, baseline y sello; no crea otra
campaña ni pone la economía estratégica en cero por conveniencia.

## Criterios de cutover

El cutover sólo se considera completo si:

1. el predecesor termina con gracia, sin posiciones ni órdenes y con
   reconciliación dual PASS;
2. el journal y checkpoint se copian a un root nuevo sin editar el root viejo;
3. el nuevo runtime recupera la frontera y el baseline exactos;
4. un único engine, supervisor y writer poseen los locks;
5. el estado conserva `mainnet_authenticated=false`,
   `real_money=false` y `profitable_strategy_demonstrated=false`.

El procedimiento y rollback están en
`docs/runbooks/B21_3_4_SINGLE_WRITER_RECOVERY.md`.
