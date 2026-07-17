# Auditoría independiente del motor G6 — FAIL

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** veredicto FAIL de la auditoría read-only de la implementación G6 (PR #17)
**Autoridad:** auditoría independiente focal sobre commit exacto, con el diff `d6a3444..cc07a68` como índice
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** correcciones, autorizaciones, aperturas ni economía

**Commit auditado:** `cc07a68f02376c79c8795c2f5a326eb6ec906941` (head del PR #17)

## Dictamen

**FAIL — 0 BLOCKER, 1 MATERIAL, 1 MINOR, 1 NOTE.**

| ID | Severidad | Hallazgo reproducible |
|---|---|---|
| G6E-M01 | MATERIAL | `g6eval/evaluability.py::project_evaluable_blocks` agrupa la cobertura de mark por **unión** de todos los registros, ignorando `symbol`. Sobre el universo congelado BTCUSDT+ETHUSDT (D-35: «sin mark causal, el intervalo es no evaluable» a nivel de valoración de cartera), la Fase A declara `EVALUABILITY_SATISFIED` con 12 bloques cuando: (a) solo BTC tiene cobertura y ETH cero; y (b) la cobertura alterna por símbolo sin que NINGUNO tenga un intervalo completo. Reproducción: sonda con registros solo-BTC → `EVALUABILITY_SATISFIED 12`; registros alternados → `EVALUABILITY_SATISFIED 12`. Efecto operativo: cobertura parcial se convierte en bloques completos (viola el punto 10 del mandato y la semántica D-35/D-38) y puede autorizar la Fase B gastando el ÚNICO presupuesto de validation sobre un setup no evaluable. Remediación requerida: proyección por **intersección por símbolo** del universo congelado, con prueba sintética multi-símbolo; sin cambiar el frozen. |
| G6E-m01 | MINOR | `G6PartitionGuard.enter_phase("C", test_attestation_valid=True)` confía en un booleano del llamador en lugar de exigir el objeto attestation verificado. La cadena persistente sí exige `test_opening_attestation_sha256` como evidencia de estado, por lo que no hay bypass del control atómico, pero el guard en memoria debería componer con `verify_test_opening_attestation`. |
| G6E-N01 | NOTE | `g6eval` reutiliza `GateBlockedG5` con alias `GateBlockedG6`; sin efecto operativo, conviene una clase propia en `g5eval/errors` o módulo de errores común. |

## Evidencia positiva (resto de los 22 puntos)

- Diff `d6a3444..cc07a68`: solo módulos/tests G6 nuevos y canon permitido; frozen
  v1.1 (`e27f92bb…`), config (`f8bdea0b…`), G5/N=1 y resultados intactos por hash.
- Import de los 10 módulos sin acceso a particiones; tests solo en tmp;
  `G6Control(raíz real)` fail-closed con `g6_authorized=false`; cero rutas
  runtime reales creadas.
- Presupuestos independientes/atómicos, doble reserva rechazada,
  NON_EVALUABLE sin consumo; persistencia transaccional (append valida sobre
  copia; `atomic_write`); estados inválidos y manifests fabricados
  rechazados; hashes deterministas.
- Fase A no económica (sin precios/P&L/señales); umbral 12 exacto; mark
  tardío/`mark=last`/proxy/backfill rechazados; clasificación cerrada; PASS
  no abre test/G7; attestation D-39 exige todas las precondiciones; D-40
  correcto en `g7_remains_blocked`; engine reutiliza v2.1 solo vía interfaz
  y pines D-34; los 15 requisitos del mapa apuntan a funciones/pruebas
  existentes; sin TODOs operativos ni parámetros científicos nuevos.
- 85 pruebas focales OK (47 G6 + canon). La suite completa NO se ejecutó:
  reservada para un ciclo con auditoría focal PASS.

## Efecto

`G6_STATUS` pasa a `G6_ENGINE_INDEPENDENT_AUDIT_FAILED_NOT_AUTHORIZED`.
El PR #17 NO se fusiona. La corrección de G6E-M01 exige un ciclo nuevo:
fix + prueba multi-símbolo + reauditoría. Presupuestos 1/1 sin reservar;
validation/test cerrados; G7 bloqueado.
