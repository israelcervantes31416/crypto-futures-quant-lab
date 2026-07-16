# Freeze técnico G2 v2.1

**Estado:** HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD
**Autoridad:** USER + D-35
**Fecha:** 2026-07-16
**No contiene:** auditoría independiente PASS, pretrial, reserva ni resultados

## Cadena sellada

| Artefacto | SHA-256 |
|---|---|
| candidato v2.1 | `73b4e871451a383403fdfe48363b81e81f3a896c5967c0370aedd475074db9b1` |
| config candidata | `3be9d8775378b26249b41e29fe62c4a32d709a48c5476a198ea7db1472ec640f` |
| ratificación JSON | `6ed8f84f0018fda58f4cd3903e64feabccf10425c1b137ceb7e43401f2f72252` |
| frozen v2.1 | `636cbcf5f75abcf7e5f5d4d35064582397a9ca986a8310f52cf898c41a238e5e` |
| config final v2.1 | `b814de823f139eccbc6ca721b4f8e9db7be2ddfba301210d0ae5745d7c970671` |
| dependencies.lock | `78fab223a24eb4d59ef92a37d2536a459efa92c0e8ce3f23bdb8373e73f53932` |
| environment | `e39b2a57860163fba9b43ff7ad61273b2dc805636fd99faf8d1343148a2d7f24` |
| schema bundle lógico | `d102e95781251826462b006daf33127fe941878047a89db538e1c9739980a7d9` |
| requirement test map | `8e9bd2114e55e0552ae078594f3fc23d680dfd6347a6a997a81713b10b5a9e2d` |

Implementación sellada: commit
`b9eae67470b045aee3ec1fe41bd5a1cb9023f2e6`, tree lógico
`b00a444eb81cec8d9e8fe49f5d7fc2b1a0d62b52bd43fab3b721aa17e9123186`.

Protegidos revalidados: v1 `416493…`, v2.0 `2ce3b4…`, config v2.0
`5f3057…`, ratificación v2.0 `69f4ad…`, G3 `e128b8…`, G4 `05b911…` y
split `14c0b3…`.

## Diferencias candidato → frozen

Solo cambian estado/autoridad técnica: `candidate true→false`,
`human_ratified false→true`, `frozen false→true`, config-id final y pin de la
config candidata. Estrategia, objetivo D-27, datos, marks, causalidad, costos,
funding, cartera, clasificación y N=1 son idénticos.

## Estado

El freeze no equivale a auditoría independiente ni autorización de trial.
`selection_trial_budget_remaining=1`, reserva/ejecución/resultados false;
validation cerrada, test final locked y G6/testnet/live/dinero real false.
