# Auditoría independiente de PR #6 y PR #7

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** auditoría adversarial del stack G5 previo a la transición v2
**Autoridad:** mandato USER de transición G5 v1→v2 de 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, precios, retornos, P&L ni una autorización de trial

## Alcance e identidades

- `main`/`origin/main`: `2c4fb9d580340d5de4e7fd8b8a95c1d59ef9e05c`.
- PR #6: abierto, `gate/g5-selection-trial` en
  `f5a416ab2757825814972b1e2962691c107c10d4`, base `main`.
- PR #7: abierto, `research/g5-point-in-time-evidence` en
  `f3954d44857eb376a325885f28567b9d8ce63f34`, base PR #6.
- Frozen G2 v1: SHA-256
  `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`
  idéntico en main, PR #6, PR #7 y esta rama.

Se revisaron diffs, código, contratos, estados, evidencia local sellada,
manifests y pruebas. No se aceptaron conclusiones previas por autoridad.

## Matriz de hallazgos

| # | Clasificación | Evidencia directa | Conclusión |
|---|---|---|---|
| 1 | CONFIRMED | `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md` + `.sha256`; recomputación SHA-256 | Frozen v1 íntegro e inmutable. |
| 2 | CONFIRMED | `g5eval/protocol.py`, `direction.py`, `volatility.py`, `weights.py`, `classification.py` y tests G5 | PR #6 implementa r90, sigma30, inverse-vol, estados y clasificación congelados sin optimización. |
| 3 | MATERIAL | `pretrial/G5_SPLIT_MANIFEST.json` frente a `G5_PARTITION_LOCK_REPORT.md` | El reporte humano mostraba fronteras falsas. El manifest correcto es development `[1585612800000,1704758400000)`, validation `[1704758400000,1744502400000)` y test `[1744502400000,1784131200001)`. Corregido aquí. |
| 4 | CONFIRMED | `PartitionGuard`, `G3DataReader`, `test_g5_partitions_access.py` | Solo warmup+development están permitidas; validation y test fallan cerrados y quedan en access log. |
| 5 | CONFIRMED | ausencia de `artifacts/g5/registry/g5_trials.jsonl`; `G5TrialRegistry.selection_trial_state()` | Ninguna reserva/ejecución; presupuesto N=1 permanece en uno. |
| 6 | CONFIRMED | frozen §6/§8, `g5eval/band.py`, `test_g5_protocol_math.py` | `b(i,t)` es banda/veto de entrada basada en fricción round-trip predecible; no se sustrae otra vez del P&L. |
| 7 | CONFIRMED | `g5evidence/feehistory.py`, `verdicts.py`, snapshots sellados | `CONSERVATIVE_FEE_BACKFILL=max(0.0004,0.0005)=0.0005`; no prueba un schedule histórico exacto. |
| 8 | CONFIRMED | anuncio oficial 2019 + FAQ oficial vigente ligados en `G5_OFFICIAL_SOURCE_REGISTRY.json` | Hay soporte oficial para el máximo conservador; cero intervalo histórico completo verificado. |
| 9 | MATERIAL | `g5evidence/shortfallmeta.py` frente al split manifest | PR #7 fijó por error development end en 2023-11-10. La cobertura correcta es bookTicker ≈17.3 % y bookDepth ≈27.0 %. Corregido con regresiones. |
| 10 | MATERIAL | `G5_TEMPORAL_COVERAGE_REPORT.md` + claims de `min_notional` | El reporte decía 100 % pese a declarar ausencia antes de 2021-02-24. Cobertura correcta ≈76.1 %. Corregido. |
| 11 | CONFIRMED | `specshistory.py`, anuncios ligados y gaps recomputados | Tick/step/minQty históricos siguen sin evidencia; cobertura conjunta de cuatro specs = 0 %. |
| 12 | MATERIAL | `coverage.development_blocks()` sobre la frontera correcta | Son 45 bloques completos de 30 días, no 43; evaluables por metadata siguen siendo 0 (<12). Corregido en estado, reportes y tests. |
| 13 | CONFIRMED | búsqueda Git de registry/results/signals; `G5_RESULTS_SUMMARY.md` | No existen métricas económicas, clasificación experimental, señales ni P&L. |
| 14 | CONFIRMED | manifests G3, access guards y suite offline | La investigación de PR #7 usó metadata/listings; no abrió precios de validation/test ni descargó payloads económicos. |
| 15 | CONFIRMED | diff de PR #6/#7 y hashes G3/G4 | Los PR previos no mutaron estados, configs ni código G3/G4 congelado. |
| 16 | CONFIRMED | 400 tests baseline; validadores repo/local-full | Suite baseline pasó; `repo` PASS y `local-full` solo advirtió procedencia Hull ya aceptada. |
| 17 | CONFIRMED | validator de secretos/endpoints, AST guards y diff | Cero secretos, credenciales, endpoints privados, adaptadores de órdenes o rutas live. |
| 18 | CONFIRMED | metadata GitHub de PR #6/#7 | La relación apilada es correcta: PR #7 tiene como base la cabeza de PR #6. |

## Correcciones limitadas a esta rama

Se corrigieron únicamente la representación humana y los cálculos derivados
del endpoint ya versionado en el manifest. No se cambió el split, no se abrió
ninguna partición y no se leyó contenido económico. Las regresiones
`RealSplitManifestTests.test_human_report_matches_machine_boundaries`,
`ShortfallDeterminacyTests.test_availability_coverage_fraction` y
`CoverageAndVerdictTests.test_development_has_45_complete_blocks` impiden
reintroducir la inconsistencia.

## Veredicto de los PR previos

- PR #6: arquitectura y barreras confirmadas, con un error MATERIAL de reporte
  de fronteras que debía corregirse antes de usar sus documentos.
- PR #7: conclusión científica principal confirmada (v1 no tiene bloques
  evaluables), pero tres derivados temporales eran MATERIALMENTE incorrectos.
- Tras corregirlos: 0/45 bloques, shortfall v1 no determinado y specs conjuntas
  0 %; por tanto v1 sigue sin ser científicamente ejecutable y N=1 no se toca.

Esta auditoría no es la auditoría independiente aprobatoria requerida para una
futura v2 congelada; esa revisión debe ocurrir en otra sesión/modelo después
de ratificación y freeze.
