# Auditoría post-run de la corrida única G6 sobre validation — cierre DISPUTADO

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** registro fiel de la única ejecución real G6 (Fase A) y del hallazgo que disputa su veredicto
**Autoridad:** revisión focal post-run sobre el runtime hash-encadenado y los datos G3 congelados
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** correcciones, re-ejecuciones, aperturas ni economía

## Qué ocurrió (hechos del runtime)

- Pre-run freeze y autorización USER comprometidos en `6d18468` (base
  `a6174f0`, tree `1fef73aa…`); readiness focal completo (pines, auditoría
  del motor PASS, runtime limpio, budgets 1/1, validator PASS).
- El runner canónico (`g6eval/validation_run.py`) ejecutó la **Fase A** sobre
  validation `[1704758400000, 1744502400000)`: 1380 intervalos examinados,
  1380/1380 marks no nulos por símbolo (BTCUSDT y ETHUSDT), procedencia y
  byte-hash congelados verificados, access log hash-encadenado con DENY
  explícito de todo registro `>= test_start` (cero materializados).
- La proyección devolvió **0 bloques comunes** (1198 cubiertos / 182 no
  cubiertos) → `NON_EVALUABLE`; conforme al contrato §12/§15, la máquina
  cerró `G6_EVALUABILITY_DIAGNOSED → G6_CLOSED(NON_EVALUABLE)` **sin
  reservar presupuesto** (0 registros de budget; validation y test_opening
  siguen 1/1). **No hubo Fase B, señales, P&L ni resultado económico.**

## Hallazgo que disputa el veredicto

| ID | Severidad | Hallazgo |
|---|---|---|
| G6R-M01 | MATERIAL | La proyección de Fase A (`evaluability.usable_at`: cobertura half-open `[available_time, event_time+8h)` evaluada en la rejilla exacta de settlements) es frágil al jitter de timestamps del venue: **182 settlements tienen `event_time` con offset de milisegundos** (p. ej. `…400002`), de modo que ese mark «no cubre» su propio slot pese a que `available_time==event_time` (delay 0 en el 100 % de los 2×1380 marks). Bajo la causalidad congelada heredada D-35 («último `mark_price` no nulo con `event_time<=valuation_time»`, la que usa el motor de Fase B), la cobertura es 1379/1380 por símbolo y hay **15 bloques 30d completos por símbolo y en común (≥12)**. El veredicto `NON_EVALUABLE` es un artefacto de una elección de implementación más restrictiva que el contrato, no el veredicto del contrato. La elección fue auditada solo con fixtures sintéticos sin jitter, por lo que las auditorías del motor no podían detectarla. |

Clasificación del run: **el cierre `NON_EVALUABLE` queda DISPUTADO**; no es
evidencia científica contra la evaluabilidad de validation.

## Lo que NO pasó (verificado)

- Cero acceso a test: todos los registros `>= 1744502400000` descartados sin
  materializar (DENY en el access log); cero list/read de la partición test.
- Cero reservas: validation 1/1 y test_opening 1/1, `reserved=false`,
  `executed=false`; ningún trial_id llegó a emitirse.
- Cero resultados económicos: no existe bundle de resultados; solo el
  reporte de Fase A, el closure y el access log (locales, no versionados).
- Frozen v1.1 (`e27f92bb…`), config (`f8bdea0b…`), D-36…D-40 y G5/N=1
  intactos.

## Artefactos del run (locales, hash registrado)

- Fase A: `artifacts/g6/validation/phase_a_evaluability.json`
- Closure: `artifacts/g6/validation/closure_non_evaluable.json`
  (`f331f9f5e3c8…`, evidencia del estado `G6_CLOSED`)
- Access log: `artifacts/g6/validation/access_log.jsonl`
- Runtime: `docs/gates/g6/runtime/control.json` (6 transiciones,
  hash-encadenado, terminal `G6_CLOSED`)

## Disposición

Ni el mandato ni el contrato permiten auto-corrección ni segunda corrida.
Queda a decisión humana: (a) aceptar el cierre `NON_EVALUABLE` tal cual; o
(b) tratar G6R-M01 como defecto de implementación pre-económico —dado que no
se consumió presupuesto ni se observó economía—, corregir la semántica de
Fase A alineándola con D-35, reauditar, y decidir sobre una nueva
autorización de corrida. Esta auditoría no ejecuta ninguna de las dos rutas.
