# Reconciliación de blockers G5 v1

**Estado:** ACTIVE_CLOSURE_RECORD
**Canónico para:** disposición final de G5-BLK-001/002/003 en v1
**Autoridad:** evidencia oficial auditada y frozen G2 v1
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** una remediación dentro de v1 ni autorización de trial

| Blocker | Evidencia final | Disposición v1 |
|---|---|---|
| G5-BLK-001 | snapshots oficiales documentan 0.0004 y 0.0005, sin schedule histórico completo | mecanismo resuelto por `CONSERVATIVE_FEE_BACKFILL=0.0005`; backfill sobre todo development implica consecuencia INCONCLUSIVE por construcción si hay turnover, no una clasificación observada |
| G5-BLK-002 | L1 empieza 2023-05-16 (≈17.3 % de development) y el frozen deja seis decisiones metodológicas abiertas | no resoluble sin alterar protocolo; queda como razón de no ejecutabilidad v1 |
| G5-BLK-003 | minNotional parcial; tick/step/minQty sin historia oficial | cobertura conjunta 0 %; 0/45 bloques evaluables; no se inventan specs ni fills |

La tarifa no vuelve ejecutable v1 porque los otros dos blockers impiden una
evaluación neta válida. No se degradó ningún fallo a warning.
