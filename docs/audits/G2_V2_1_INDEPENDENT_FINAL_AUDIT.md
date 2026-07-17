# Auditoría independiente final G2 v2.1 — certificación focal (ronda 5)

**Estado:** ACTIVE_AUDIT_RECORD

**Canónico para:** veredicto PASS de la quinta ronda independiente v2.1 antes de N=1

**Autoridad:** certificación focal fresh/read-only sobre el refreeze round 4

**Última revisión:** 2026-07-16

**Sustituye:** la ronda 5 iniciada por Codex, inconclusa por agotamiento de créditos

**No contiene:** resultados económicos, reserva, autorización de trial ni apertura de G6

**Commit auditado:** `e19ab87dca7b6ac2323e86bf1a00c54b6fefcb92` (refreeze)

**Source commit sellado:** `9a7bd90cb0159ea0da64db7583a27ef44ee8dacb`

**Git tree source:** `8fff40e2eddb74a85ca1525f0e621f061cbaec66`

**Tree lógico recursivo:** `fac5412bd6be2fe206f3045e9d5b44bd3dc30ab203519848e5b2915656f576be`

**Fecha:** 2026-07-16

**Alcance:** la ronda 5 de cuatro contextos quedó inconclusa; esta certificación
focal la sustituye. Verificó exclusivamente el cierre de los cuatro hallazgos
R4, la reproducibilidad del refreeze y los invariantes N=1, sin repetir las
auditorías R1–R4 ni ejecutar datos económicos.

## Dictamen

**PASS — 0 BLOCKER, 0 MATERIAL.**

| ID | Cierre verificado |
|---|---|
| R4-B01 | `TrialRegistry._verify_completed_result` exige inventario exacto de los 8 artefactos, run manifest completo, 42 réplicas con conteos coherentes y reclasificación D-27 recomputada desde resultados; un bundle mínimo o fabricado no puede producir `COMPLETED`. |
| R4-M01 | `ResultWriter._write` limpia el claim en `finally` incluso si falla el primer fsync tras crearlo; un fallo técnico previo a resultados ya no deja claim huérfano ni bloquea el retry permitido. |
| R4-M02 | La seed D-26 runtime deriva de `SHA256(NEGATIVE_CONTROL_SEED_MATERIAL)` literal (`G2-CRYPTO-PERP-MVP\|D-26\|joint-target-weight-block-permutation\|v2.1`), idéntica a la derivación congelada en el prerregistro v2.1, sin wrapper, sufijo ni concatenación de intervalo. |
| R4-M03 | `CANONICAL_DOCS.json`, `DOCS_INDEX.md`, D-35 y la cabecera del requirement map registran las rondas 1–4 sin omisiones ni contradicciones. |

## Reproducibilidad del refreeze

- Frozen v2.1 `2c85d00b582b84793b82f82d4be53cba68ee0255adeade4cf7a46f8185f58a58`: reproducido.
- Config final `7a02fea915b38539b454d132426f5319e43a83dd8e75782acaefe2bb219ac387`: reproducido.
- Ratificación `6ed8f84f0018fda58f4cd3903e64feabccf10425c1b137ceb7e43401f2f72252`: reproducida.
- Candidato `9d046937…` y config candidata `f9e557d7…`: reproducidos.
- Git tree de `9a7bd90` = `8fff40e2…`: coincide con el status frozen.
- Diff `9a7bd90..e19ab87` es exclusivamente documental (canon/status/manifests);
  cero cambios de código, tests, configs o schemas.

## Invariantes verificados

- Cero control runtime: no existe `control.json`, claim ni registro de trial.
- Cero resultados: `artifacts/g5/v2_1/` solo contiene el bundle sellado `0057d85…`.
- N=1 intacto: `reserved=false`, `executed=false`, `budget_remaining=1`.
- `validation`/`test` bloqueadas; G6 no autorizado; `test_final_locked=true`.

## Pruebas ejecutadas (una sola vez)

- `tests.test_g5_registry_trial` + `tests.test_g5_v21_exact_once_artifacts` +
  `tests.test_canonical_docs`: 73 tests OK (registry, result writer, state
  machine, seed D-26, manifest COMPLETED, canon router).
- `validate_research.py --mode repo`: PASS.

## Corrección permitida aplicada

`validate_research.py` no admitía ningún estado G5 post-PASS (defecto de
representación, no de protocolo): se agregó
`G5_V2_1_FIFTH_AUDIT_PASSED_N1_INTACT_TRIAL_NOT_AUTHORIZED_G6_BLOCKED` a la
allowlist con su bloque de invariantes (frozen, PASS, N=1, bloqueos aguas
abajo y registros MD/JSON tracked), y los dos tests focales que fijan el
conjunto de estados (`test_g5_preflight_gates`, `test_g5e_evidence`) se
extendieron coherentemente. Reejecutados solo esos tests (52 OK) y el
validator repo (PASS). No hubo segunda ronda de búsqueda.

## Efecto sobre gates

El refreeze v2.1 queda certificado con cero BLOCKER/MATERIAL. El trial NO está
autorizado todavía: pretrial, reserva, ejecución, validation/test y G6
requieren acto USER posterior. Esta certificación no produce resultados.
