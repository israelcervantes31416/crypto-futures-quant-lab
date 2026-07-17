# Auditoría independiente final de G2 v2.0 frozen

**Estado:** G2_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT
**Canónico para:** dictamen independiente que impide integración, pretrial freeze y selection trial v2
**Autoridad:** cuatro auditores fresh-context read-only, hashes, código, tests y datos locales reproducibles
**Última revisión:** 2026-07-16
**Sustituye:** ninguna auditoría interna pre-freeze
**No contiene:** cambios al frozen/config, resultados económicos, reserva ni ejecución

## Dictamen

**FAIL.** La integridad criptográfica de frozen v1/v2, config final,
ratificación y split es PASS, pero la consistencia científica y la
ejecutabilidad end-to-end son FAIL. Existen **8 BLOCKER, 4 MATERIAL,
5 NON_BLOCKING y 4 FALSE_POSITIVE** consolidados.

`v2_independent_audit_passed` MUST permanecer `false`. No se integra PR #6,
#7 o #8; no se crea autorización de trial ni pretrial freeze; no se reserva ni
ejecuta N=1.

## Independencia y corte

- Rama: `audit/g5-v2-independent-final`.
- Source commit auditado: `046f72cbb2a93442e5ec5c24c0eb8c8b9758b00e`.
- Cuatro auditores Codex 5.6 Sol iniciaron sin contexto heredado y operaron
  read-only sobre gobierno/hashes, ciencia/costos, particiones/seguridad y
  ejecutabilidad end-to-end.
- PR6: `f5a416ab2757825814972b1e2962691c107c10d4`.
- PR7: `f3954d44857eb376a325885f28567b9d8ce63f34`.
- PR8: `046f72cbb2a93442e5ec5c24c0eb8c8b9758b00e`.

## Hallazgos BLOCKER

| ID | Clase | Hallazgo | Disposición |
|---|---|---|---|
| G2V2-AUD-B01 | científico/gobierno | El objetivo v2 usa outperformance frente al benchmark sin banda; D-27/frozen v1 fijan exceso neto 30d frente a FLAT y la transición no autorizó cambiar el estimando | nueva versión y autoridad humana |
| G2V2-AUD-B02 | científico/gobierno | No existe input ratificado de mark price para valoración, margen y liquidación; `mark=last` solo figura como limitación | nueva versión y autoridad humana |
| G2V2-AUD-B03 | causalidad | El runner existente usa next-bar open 120 s antes de que la señal esté disponible | no ejecutar |
| G2V2-AUD-B04 | funding | Funding solo se procesa si coincide con un intent; los settlements G3 reales no coinciden y desaparecen durante holding | no ejecutar |
| G2V2-AUD-B05 | particiones | El caller puede ampliar `allowed`; loaders parsean validation/test antes de filtrar | no reservar/ejecutar |
| G2V2-AUD-B06 | N=1 | `reserve()` confía en un string `READY` falsificable sin ligar gate, auditoría, autorización, hashes o particiones | no reservar |
| G2V2-AUD-B07 | implementación | No existe runner/result writer v2 data→estrategia/benchmark→ledger→bootstrap→clasificación→registry | no ejecutar |
| G2V2-AUD-B08 | cartera | El runner actual es synthetic/spec-rounded/single-symbol y no integra el perfil continuo multi-símbolo con riesgo/funding/liquidación | no ejecutar |

## Hallazgos MATERIAL

| ID | Hallazgo |
|---|---|
| G2V2-AUD-M01 | Funding adverse/stress no determina inequívocamente receipts=0 y pisos p90/p99 preservados de v1 |
| G2V2-AUD-M02 | La config frozen fija trial unauthorized, pero el guard exige mutarla; una condición genérica gobierna también validation/G6/testnet/live |
| G2V2-AUD-M03 | Cost config y execution profile marcados frozen no están hash-pinned por el status |
| G2V2-AUD-M04 | Las fuentes y límites de transferencia de D-34 no están integrados en BIBLIOGRAPHY/READING_LEDGER/EVIDENCE_MAP |

## NON_BLOCKING y FALSE_POSITIVE

Confirmado: hashes protegidos coinciden; N=1 está intacto; no existen registry
ni resultados; fee/shortfall/Decimal pasan oráculos aislados; split y access
log básico son reproducibles; datos G3 y evidencia local verifican hashes.

Descartado: los endpoints hallados son públicos read-only; `create_order` es
simulación sin transporte; los dos PDF tracked están allowlisted; jitter de
funding no es defecto del dato; tests verdes no prueban ejecutabilidad porque
la suite v2 exige explícitamente ausencia de señal/P&L/registry.

## Cobertura de las 40 perspectivas

| Perspectivas | Resultado |
|---|---|
| Ratificación, frozen, SHA, config, schemas, diff, D-34 | hash PASS; semántica/traceability FAIL |
| Estrategia, universo, frecuencia, r90, sigma30, inverse-vol, banda, benchmark | primitivas aisladas PASS; objetivo/runner FAIL |
| Split, clasificación, bootstrap, funding | split/bootstrap unitarios PASS; funding/objetivo integrados FAIL |
| Fee, shortfall, buy/sell, flip, partial/full/liquidación, doble conteo | oráculos aislados PASS; mark/liquidación integrada FAIL |
| Decimal y frontera G7 | PASS aislado |
| Test final, N=1, registry, guards, CLI | estado factual PASS; bypass registry/guard FAIL |
| Matriz, documentación, hashes, ausencia de resultados | hashes/no-resultados PASS; cobertura ejecutable FAIL |
| Leakage validation/test | FAIL |
| Endpoints privados/órdenes | PASS: ausentes |

## Validación preintegración

- `py_compile`: 109 archivos PASS.
- Suite completa: 460 tests ×3 PASS (`skipped=3`): 20.254 s, 20.197 s,
  13.801 s.
- Suite v2: 60 tests ×3 PASS: 0.968 s, 0.779 s, 0.963 s.
- G4: 96; G5: 181; evidencia: 30; todos PASS.
- Validator repo: PASS.
- Local-full: PASS WITH WARNINGS solo por Hull histórico.
- G3: 344 raw, 12 normalizados, reproducción hash
  `e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`.
- Evidencia: 24 snapshots; veredicto reproducido
  `56c89b3c0ed30e0ec9166ab9d2a693b187c1b86b08837143cc77e31db1f15817`.
- Cero secretos, endpoints privados ejecutables, archivos grandes, datos
  económicos tracked, TrialRegistry o resultados previos.

## Estado irreversible preservado

`selection_trial_reserved=false`, `selection_trial_executed=false`,
`selection_trial_budget_remaining=1`, `results_present=false`,
`validation_open=false`, `test_final_locked=true`, `g6_authorized=false`,
`testnet_authorized=false`, `live_authorized=false` y
`real_money_authorized=false`.

El cierre requiere una nueva versión gobernada que resuelva los defectos
científicos, seguida de otro freeze y otra auditoría independiente. Este
dictamen no solicita ni presupone esa autoridad.
