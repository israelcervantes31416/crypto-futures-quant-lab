# Reporte del selection_trial G5 — NO EJECUTADO (bloqueo pre-trial)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** determinación formal del bloqueo previo al único selection_trial
**Autoridad:** preflight fail-closed de `g5eval/preflight.py` sobre el frozen G2 y el dataset cerrado G3
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** resultados económicos, métricas de mercado ni clasificación de hipótesis

## Resultado de la fase

**El selection_trial NO fue reservado ni ejecutado. N=1 permanece intacto
(presupuesto restante = 1).** El preflight formal produjo veredicto `BLOCKED`
con exactamente tres bloqueos, todos de la clase que el mandato ordena detectar
antes de consumir el trial («falta de una fuente point-in-time requerida»).
Ninguna barra, retorno, señal ni métrica de mercado fue calculada sobre datos
reales; los precios reales jamás entraron al motor.

## Bloqueos (machine-readable en el preflight; verificables por cualquiera)

### G5-BLK-001 — Tarifa taker sin documentación oficial verificable

- **Cláusula congelada:** frozen §12: «prioridad absoluta a taker oficial
  vigente al fill… Si no puede verificarse una tarifa histórica, usar solo la
  mayor taker no-VIP oficialmente documentada **entre todos los snapshots
  verificables** del mismo venue y producto… **Ausencia total de documentación
  oficial verificable invalida el resultado neto**». El paquete G2 canónico
  añade: «nunca se sustituye por cero ni por cifras del material local».
- **Evidencia:** el único snapshot de la página de tarifas adquirido en G3
  devolvió HTTP 202 con cuerpo vacío (0 bytes); `G3_ACQUISITION_CONTRACT.md` §5
  declara que «no constituye evidencia histórica de tarifa». Las cifras
  0.02/0.05 existen únicamente en `docs/archive/` (no autoridad, material
  local). No existe en el repositorio ningún snapshot oficial verificable de
  tarifas del venue con URL+as-of+hash.
- **Consecuencia:** todo fill quedaría sin tarifa aplicable ⇒ resultado neto
  inválido por el propio frozen.

### G5-BLK-002 — Shortfall sin calibración development

- **Cláusula congelada:** frozen §12: «implementation shortfall one-way…
  **calibrado en development** con muestra pública L1/trades por símbolo,
  bucket UTC 4h y participación»; «Fuera de bucket/sin muestra: capacidad y
  **P&L neto inválidos**»; §4: «El bloque no es evaluable si… falta provenance
  válida para algún `b(i,t_k)` requerido»; §12: los valores se congelan por
  bloque «usando **solo información previa** ya liberada por el embargo».
- **Evidencia:** la única muestra L1/trades cerrada en G3 (24 bookTicker +
  2 000 aggTrades) fue capturada el 2026-07-15T16:xx UTC — dentro del periodo
  de la partición test, no de development (2020-03-31→2023-11-10) — y el
  cierre G3 registra que «no calibra costos». No existe fuente adquirida de
  microestructura del periodo development.
- **Consecuencia:** `b(i,t)` y los percentiles p50/p90/worst de los escenarios
  no son computables con provenance válida ⇒ cero bloques evaluables.

### G5-BLK-003 — Filtros de contrato sin snapshot point-in-time

- **Cláusula congelada:** frozen §12: «Filtros de contrato (tick, step, mínimo
  nocional): snapshot oficial vigente; **ausencia/conflicto invalida fill**»;
  §5: la inclusión exige «spec activo conocido»; DATA_CONTRACT/G3: las specs
  valen desde `observed_at`, **sin aplicación retroactiva**; el mandato G5
  prohíbe inventar specs históricas.
- **Evidencia:** el único snapshot de specs fue observado en
  `2026-07-15T16:12:54.467Z` (epoch ms `1784131974467`), **posterior incluso al
  cutoff** `2026-07-15T16:00:00Z` (`1784131200000`): `available_time >
  decision_time` para el 100 % de las decisiones del periodo evaluable.
- **Consecuencia:** ningún fill del periodo evaluable tiene filtros
  contractuales válidos ⇒ todos los fills serían inválidos por el frozen.

## Efecto conjunto según el frozen

Con §4 («el bloque no es evaluable si `E(t_k)` está vacío o falta provenance
válida para algún `b(i,t_k)`») y §5 (elegibilidad exige provenance de fee
suficiente), el periodo development produce **cero bloques evaluables** (<12) y
un neto **inválido** por §12/§13 («costo/funding crítico ausente»). Una corrida
no podría generar «una salida económica válida»: consumir N=1 sería
científicamente nulo y expondría desempeño sin presupuesto — la violación
central del protocolo. Por ello la corrida no se realizó.

## Por qué esto no es un technical_retry ni una reinterpretación

- No hubo reserva ni ejecución: no existe trial padre, no hay retry.
- No se observó ningún desempeño: la determinación usa solo metadata, hashes y
  texto canónico (verificable en `tests/test_g5_preflight_gates.py`).
- Las tres ausencias tienen tratamiento prescrito por el frozen (invalidez /
  INCONCLUSO forzado), pero el propio frozen y el mandato ordenan detenerse
  antes de consumir el presupuesto cuando la salida válida es imposible.

## Ruta de desbloqueo (actos humanos requeridos; fuera de este mandato)

1. **Tarifas:** adquisición autorizada (tipo G3, read-only) de un snapshot
   oficial verificable del fee schedule del venue (URL+as-of+hash) y/o ADR que
   materialice `CONSERVATIVE_FEE_BACKFILL` con esa provenance. Nota: con
   backfill >20 % del turnover el resultado del tramo será INCONCLUSO por
   construcción (frozen §12); esa consecuencia debe aceptarse ex ante.
2. **Shortfall:** adquisición autorizada de microestructura histórica del
   periodo development desde fuente oficial gratuita (p. ej. archivos
   `bookTicker` de data.binance.vision, si su cobertura alcanza) **o**
   preinscripción v2/ADR que cambie la fuente de calibración (cambio material,
   D-29).
3. **Specs:** evidencia oficial point-in-time de filtros históricos si
   existiera, **o** preinscripción v2/ADR que ratifique un tratamiento
   etiquetado no retroactivo (cambio material).
4. Tras el desbloqueo: extensión auditada de la frontera del motor G4
   (ver `G5_LIMITATIONS.md`), nuevo pretrial freeze y ejecución única bajo un
   mandato humano nuevo.

## Estado resultante

`G5_STATUS.json` = `G5_BLOCKED_BEFORE_SELECTION_TRIAL`:
`selection_trial_reserved=false`, `selection_trial_executed=false`,
`selection_trial_budget_remaining=1`, `test_final_locked=true`,
`g6_authorized=false`, `next_allowed_gate=null`. Este reporte no cierra G5 ni
autoriza gate alguno; la auditoría independiente debe verificar la
determinación de bloqueo.
