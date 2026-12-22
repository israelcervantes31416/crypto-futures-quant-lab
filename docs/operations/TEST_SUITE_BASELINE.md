# Baseline de la suite completa

**Estado:** registro operativo
**Fecha:** 2026-08-20
**Autoridad de alcance:** [`../NEXT_MISSION.md`](../NEXT_MISSION.md)
**No contiene:** autorización de gate, resultado científico ni cambio de veredicto

> **English summary.** This is a dated record, not a current test result. On
> 2026-08-20 the full historical suite ran 2,992 tests, with 11 failures, 10
> errors and 10 skips. The causes are data that is not distributed, two document
> contracts from different periods, and a retired local bundle. Public CI runs the
> narrower set in the [quick start](../PUBLIC_QUICKSTART.md#verify-a-checkout).

## Por qué existe este documento

La validación focal vinculante del laboratorio archivado es:

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
python scripts\validate_knowledge.py
git diff --check
```

Esas cuatro pasan limpias. La **suite completa**, en cambio, no pasa limpia y no
va a pasar limpia en este cierre. Sin este registro, cada auditoría futura vuelve
a descubrir los mismos 21 hallazgos y no puede distinguir una regresión nueva de
una condición heredada. Aquí queda el corte exacto.

## Corte medido

`python -m unittest discover -s tests`, repetido durante el cierre terminal del
canon el 2026-08-20 tras integrar las ramas históricas B23 y B33:

```text
Ran 2992 tests
FAILED (failures=11, errors=10, skipped=10)
```

El corte previo sobre `main` era 2,891 tests con los mismos 11 fallos, 10 errores
y 10 skips. Los 101 tests añadidos por B23 (24) y B33 (77) pasan; el conjunto de
21 hallazgos resultó **idéntico**, así que la recuperación genealógica y el
canon final no introdujeron regresiones.

## Causas de los 21 hallazgos

Los 21 se agrupan en tres causas, ninguna de ellas un resultado económico:

### 1. Datos locales externalizados (10 hallazgos)

Requieren árboles de datos o entorno Demo que ya no viven en el repositorio,
sino bajo `TRADING_DATA_ROOT` o que fueron retirados al cerrar el laboratorio.
Ver [`../data/DATA_LOCATION.md`](../data/DATA_LOCATION.md).

- `test_b13_engine_parity.TestEngineRealDataParity` (`setUpClass`)
- `test_b6_replay_e2e.PublicTrainGuardTests` (`setUpClass`)
- `test_b6_replay_e2e.ScenarioRunnerTests` (`setUpClass`)
- `test_b6_replay_e2e.EvidenceDocumentTests.test_committed_evidence_matches_a_fresh_run`
- `test_b13_demo72.TestCampaign`: `test_daily_loss_breach_flattens_and_kills`,
  `test_max_three_simultaneous_positions`,
  `test_open_close_round_trip_reduce_only`, `test_partial_fill_then_filled`,
  `test_rejection_counted_not_fatal`
- `test_g6_evaluability.JitterCausalCoverageTests.test_incident_reproduction_old_zero_new_fifteen`

### 2. Consolidación canónica a manifest compacto (8 hallazgos)

`docs/CANONICAL_DOCS.json` pasó a `schema_version` `2.0`, con un límite duro de
menos de 50 documentos verificado por
`tests.test_canonical_docs.test_compact_manifest_is_exact_and_bounded`. Al
compactarlo dejaron de registrarse artefactos y rondas de auditoría por
separado. Estas pruebas siguen exigiendo el registro anterior, uno por artefacto.

- `test_b7_alpha_research_freeze.…test_canonical_manifest_contains_every_b7_freeze_artifact`
- `test_b8_realtime_shadow_demo.B8ArtifactTests.test_b8_canonical_artifacts_are_registered_once`
- `test_g5_v21_protocol_guards.FrozenSemanticsTests.test_audit_rounds_are_in_both_canonical_routers`
- `test_b0_1_canonical_consistency.ManifestClassifiesAuthorityCorrectly`
  (3 pruebas) y
  `test_b0_1_canonical_consistency.DocsIndexRoutesOperativeWorkToTrackB`
  (3 pruebas), que esperan el enrutamiento Track A/Track B previo al cierre.

Son contradicciones entre dos contratos documentales de épocas distintas, no
defectos de código ejecutable. Resolverlas exigiría **o** re-expandir el manifest
compacto por encima de su límite contractual, **o** reescribir pruebas
históricas. Ninguna de las dos se hace sin mandato USER: ambas tocan contratos
congelados.

### 3. Sellado y esquemas v2.1 (2 hallazgos)

- `test_g5_v21_protocol_guards.…test_all_v21_schemas_are_machine_readable_and_closed`
- `test_g5_v21_protocol_guards.…test_exact_physically_segregated_bundle_and_eligibility_are_sealed`

Dependen del bundle segregado local de G5 v2.1, retirado del árbol al
externalizar artefactos. Track A permanece pausado.

## Reglas

- Estos 21 hallazgos son **estado heredado aceptado**, no una regresión.
- Cualquier hallazgo nuevo fuera de esta lista **sí** es una regresión y debe
  investigarse antes de commit.
- No se «arreglan» cambiando resultados, veredictos, freezes ni clasificaciones.
- Reproducir el corte antes de afirmar que algo empeoró:

```powershell
python -m unittest discover -s tests
```

## Enlaces

- Estado vinculante: [`../CURRENT_STATE.md`](../CURRENT_STATE.md)
- Alcance permitido: [`../NEXT_MISSION.md`](../NEXT_MISSION.md)
- Ubicación de datos: [`../data/DATA_LOCATION.md`](../data/DATA_LOCATION.md)
- Ramas y worktrees: [`WORKTREE_BRANCH_CLEANUP.md`](WORKTREE_BRANCH_CLEANUP.md)
