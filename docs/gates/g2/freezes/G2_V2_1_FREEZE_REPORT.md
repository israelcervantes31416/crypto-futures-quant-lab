# Refreeze técnico G2 v2.1 tras auditoría round 2

**Estado:** HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD
**Autoridad:** USER + D-35
**Fecha:** 2026-07-16
**No contiene:** auditoría independiente PASS, pretrial, reserva ni resultados

## Cadena sellada

| Artefacto | SHA-256 |
|---|---|
| candidato v2.1 | `bf342c237a56cda21f515e89f2f3b82ca373e5e9ddf9bceeed5105b5fe525a5f` |
| config candidata | `85fda80bede7e6ebf9e3dd10d27202790d504850c3fcd3b24a7855b2eb8774d9` |
| ratificación JSON | `6ed8f84f0018fda58f4cd3903e64feabccf10425c1b137ceb7e43401f2f72252` |
| frozen v2.1 | `4cbe133b61fce33a64c7214596e931abf6ea9f9c647e5a8c7ffcd6d234576d08` |
| config final v2.1 | `1cf974064b33d4b9d3e4bc7d930becd1a1214e1be7d98ae6f3bfc679db9fc830` |
| dependencies.lock | `78fab223a24eb4d59ef92a37d2536a459efa92c0e8ce3f23bdb8373e73f53932` |
| environment | `e39b2a57860163fba9b43ff7ad61273b2dc805636fd99faf8d1343148a2d7f24` |
| schema bundle lógico | `4bea3e1856f15b86b5c920702e9d323c2b5c150ff1675e9ccbbf289f12b2d97b` |
| requirement test map | `5467f02985af5cb8019087347eddf3b9b98490372b3fae72903239da3c756d6a` |
| input manifest byte | `e8a38b7bf9e25ca2fffc8b3e3789fb40569c35a809b60858150737e56600ade6` |
| source policy byte | `f3ce36eb2ab98b99e3dcbff7ec7137ad9f8ed0e3fb4748a751cf2ef12fa4a347` |
| policy efectivo + eligibility | `0e54757834decfe8c59b33ff7aa0d6d57be89bbdc8dd2b76c920467cd4e63a36` |

Implementación sellada: commit
`4bc0a595827dba417b7a594c2e92d11a613008e5`, tree lógico
`beeaa76176a25495cd1f9168e836074c66fb1a9084223a5cc1a648548c1e57eb`.

Las rondas 1/2 FAIL quedan preservadas en `docs/audits/`; ningún hash preliminar fue
usado para pretrial o trial.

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
