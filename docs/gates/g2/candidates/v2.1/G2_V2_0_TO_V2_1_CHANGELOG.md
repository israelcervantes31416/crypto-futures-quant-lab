# Changelog gobernado v2.0 → v2.1

**Estado:** HUMAN_RATIFIED_CHANGE_RECORD
**Autoridad:** D-35 y auditoría v2.0
**Fecha:** 2026-07-16

V2.0 permanece byte-for-byte intacta. V2.1 cambia únicamente ejecutabilidad,
causalidad, trazabilidad y seguridad requeridas por la auditoría:

| Área | v2.0 fallida | v2.1 ratificada |
|---|---|---|
| objetivo | alternativa vs no-band | D-27 net 30d vs FLAT=0, benchmark solo control |
| mark | no ratificado | último mark G3 de settlement, sin proxy; ausencia no evaluable |
| fill | next-open anticipado | primer bar event estrictamente posterior a decision |
| funding | condicionado a intent | evento independiente exact-once |
| escenarios funding | ambiguos | misma serie G3; solo cambia shortfall |
| particiones | parse-before-filter/caller allowlist | bundle físico warmup/dev y deny-before-filesystem |
| reserva | READY string | readiness interna, CAS, lock, fsync, hash chain |
| runner | inexistente | runner único con 42 réplicas (7 variantes × 3 escenarios × 2 frecuencias) dentro de un trial |
| cartera | single-symbol/spec-rounded | BTC+ETH Decimal continuo y ledger agregado |
| guard | genérico/inalcanzable | state machine de aristas verificables |
| hashes | config parcial | config/perfiles/schemas/source/data/env/audits/artifacts |
| trazabilidad | D-34 incompleta | D-34/D-35 en bibliografía/ledger/map/matriz |

No cambian TSMOM, universo, 4h/daily, r90, sigma30, inverse-vol, banda,
benchmarks, split, bootstrap, clasificación, capital, N=1, fee ni shortfall.
