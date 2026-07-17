# Auditoría independiente G2 v2.1 — ronda 4

**Estado:** ACTIVE_AUDIT_RECORD

**Canónico para:** evidencia FAIL de la cuarta ronda independiente v2.1 antes de N=1

**Autoridad:** cuatro contextos fresh/read-only sobre commit exacto

**Última revisión:** 2026-07-16

**Sustituye:** ninguno; el audit final PASS se versionará por separado

**No contiene:** resultados económicos, reserva, autorización de trial ni apertura de G6

**Commit auditado:** `c4979515c11277754b12ce522a57f21f7d2df24a`

**Git tree:** `5cd8fe81ca88e45a2c849acab6ea2918f5302d15`

**Tree lógico recursivo:** `f0715e4f2fc34d0d5531ea9008aa69942a4cbfeb861f3068aafb860907d4d4d6`

**Fecha:** 2026-07-16

**Efecto:** detiene integración, pretrial y N=1; exige corrección, nuevo
source commit/refreeze y otra auditoría fresh/read-only.

Cuatro contextos fresh/read-only revisaron causalidad/particiones,
costos/portfolio/riesgo, protocolo/trazabilidad y runner/registry. No editaron
el target, no abrieron validation/test, no ejecutaron datos económicos y no
crearon control ni resultados.

## Dictamen consolidado

**FAIL — 1 BLOCKER, 3 MATERIAL y 0 MINOR únicos.** Los conteos individuales no
se suman porque D-26 y canon fueron detectados por varios auditores.

| ID | Severidad | Hallazgo reproducible |
|---|---|---|
| R4-B01 | BLOCKER | Un bundle real mínimo con solo `classification` puede registrar `COMPLETED/TRIAL_EXECUTED`; no se exige el inventario del runner, 42 réplicas ni recomputación desde resultados. |
| R4-M01 | MATERIAL | Si falla el primer fsync después de crear el claim y antes del bloque de cleanup, queda claim huérfano; el retry autorizado encuentra `FileExistsError` y no puede ejecutarse. |
| R4-M02 | MATERIAL | Runner concatena intervalo y reutiliza el helper O-10, por lo que la seed efectiva D-26 difiere de la seed material exacta sellada. |
| R4-M03 | MATERIAL | `DECISIONS`, `DOCS_INDEX`, `CANONICAL_DOCS` y la cabecera de la matriz omiten o contradicen las rondas 2–3. |

## Evidencia positiva preservada

- HEAD/Git tree/tree lógico/source/frozen/config/ratificación/schema bundle
  coinciden exactamente.
- `assert_execution_delta_permitted(433cf7d…, c497951…)`: PASS; el refreeze no
  alteró código/config/schemas/tests.
- Los demás 14 hallazgos de ronda 3 cerraron en los focos inspeccionados:
  source recursivo, manifest existente, post-rename, LF/CRLF, liquidación,
  mark, gaps, readiness log, schemas, map y volumen futuro.
- Fee/shortfall/funding, Decimal, riesgo y paridad no produjeron nuevos
  BLOCKER/MATERIAL.

## Efecto sobre gates

No existe auditoría PASS, pretrial, autorización técnica, reserva, ejecución ni
resultado. `selection_trial_budget_remaining=1`; validation/test/G6 permanecen
bloqueados. Esta ronda no puede usarse como evidencia de readiness.
