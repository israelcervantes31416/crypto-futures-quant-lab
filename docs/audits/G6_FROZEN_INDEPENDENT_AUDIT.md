# Auditoría independiente del freeze G6 — FAIL

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** veredicto FAIL de la auditoría read-only del contrato G6 congelado
**Autoridad:** auditoría independiente focal sobre commit exacto
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** correcciones, implementación, autorizaciones ni aperturas

**Commit auditado:** `7fdf4347d5e7d00cdeca0bc8206207ecd80460b9` (merge PR #13)

## Dictamen

**FAIL — 0 BLOCKER, 1 MATERIAL, 1 MINOR, 1 NOTE.** El freeze es mecánicamente
reproducible, pero el contrato congelado contradice una decisión ratificada
sobre el gating de G7 y no puede editarse sin nueva versión + re-freeze.

| ID | Severidad | Hallazgo |
|---|---|---|
| G6A-M01 | MATERIAL | `frozen/G6_PREREGISTRATION_v1.0.md` §16 (líneas 140–145) admite considerar G7 tras «cierre NON_EVALUABLE/negativo documentado» con mandato nuevo, en contradicción directa con D-40/O-26 («G7 solo con G6 final PASS y auditoría post-resultado válida; FAIL, NON_EVALUABLE o INCONCLUSIVE mantienen G7 bloqueado») y con `configs/g6/g6_final.json#g7_gate`. El texto proviene del draft pre-ratificación (candidato O-26) y quedó congelado sin incorporar la resolución más estricta del USER. |
| G6A-m01 | MINOR | §12 del frozen conserva «Pendiente de ratificación USER; este draft no reserva ni ejecuta nada»: autodescripción obsoleta post-D-37. Los valores de presupuesto son correctos e idénticos en config/status/ratificación; no afecta números ni reservas. |
| G6A-N01 | NOTE | §18 remite al decision packet como pendiente; el packet ya tiene banner de resolución (D-36…D-40). Solo linaje. |

## Evidencia positiva verificada (15 puntos)

- Hashes reproducidos exactos: frozen `6541037b…`, config final `f8bdea0b…`,
  ratificación `9dc5002b…`, candidata `ed458d23…`; manifest `.sha256` exacto.
- Cadena `G6_DRAFT→G6_HUMAN_RATIFIED→G6_FROZEN` válida, encadenada por
  `logical_hash`, terminal `267223ba…` coincidente con el status.
- Config final valida contra schema cerrado sin campos no declarados.
- D-36…D-39 coinciden con el preregistro sin contradicción; la única
  contradicción D↔frozen es la de D-40 (G6A-M01).
- Presupuestos independientes validation=1 y test_opening=1, remaining=1,
  `reserved=false`, `executed=false`; separados del N=1 de G5.
- G5 inmutable: `g5_closed=true`, INCONCLUSIVE, budget 0, manifest `e8080c30…`.
- `g6_authorized=false`, `engine_implemented=false`; el requirement map
  declara `PREREGISTERED_ONLY_NOT_IMPLEMENTED` sin afirmaciones falsas.
- Fase A puede cerrar `NON_EVALUABLE_no_economic_phase_no_test_opening`.
- Mark: solo causal point-in-time con procedencia y hash; prohibidos
  `mark_last_proxy`, `synthetic_backfill`, `favorable_reconstruction`.
- Apertura del test condicionada a las cinco precondiciones D-39, incluida
  auditoría BLOCKER=0/MATERIAL=0.
- validation/test/testnet/live/dinero real cerrados.

## Pruebas ejecutadas (una sola vez)

Batería de reproducción de hashes/cadena/schema/presupuestos (15/15 OK);
93 tests focales de canon/decisiones/estado OK; validator repo PASS;
`git diff --check` OK. Sin suite completa, sin local-full, sin economía.

## Efecto

`G6_STATUS` pasa a `G6_FROZEN_INDEPENDENT_AUDIT_FAILED_NOT_AUTHORIZED`.
La corrección exige acto humano: nueva versión del contrato (v1.1) alineada
con D-40, re-freeze y nueva auditoría. Esta auditoría no corrige, no
implementa, no autoriza y no abre particiones.
