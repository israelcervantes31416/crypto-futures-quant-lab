# Mapa requisito→implementación→prueba de v2

**Estado:** CANDIDATE_TRACEABILITY_MAP
**Canónico para:** trazabilidad verificable de los requisitos v2
**Autoridad:** borrador v2, configs, schemas y suite sintética
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** cobertura económica ni aprobación independiente

| ID | Requisito | Implementación/config | Prueba |
|---|---|---|---|
| V2-001 | frozen/config v1 íntegros y N=1 intacto | `g5/v1/`, guard | `V1IntegrityTests` |
| V2-002 | estrategia/universo/frecuencias/parámetros inmutables | config candidata + `protocol.py` | `ProtocolPreservationTests` |
| V2-003 | fee 0.0005 exact-once y separada | `costs.py`, cost config | `CostModelTests` |
| V2-004 | shortfall 3/6/12 bps adverso | `costs.py`, cost config | `CostModelTests` |
| V2-005 | partial/full/flip/liquidation | `continuous_execution.py` | `ContinuousExecutionTests` |
| V2-006 | Decimal continuo sin specs/rounding | `continuous_execution.py`, profile | `ContinuousExecutionTests` |
| V2-007 | funding separado G3 | config + costo desagregado | `CostModelTests` |
| V2-008 | perfil venue-realistic bloqueado antes de G7 | boundary config + guard | `ProfileBoundaryTests` |
| V2-009 | ratificación/hash/auditoría/config/tests obligatorios | `guards.py`, `preflight.py` | `CandidateGuardTests` |
| V2-010 | CLI allowlist sin mutación ni parámetros | `g5eval/v2/cli.py` | `CandidateCliTests` |
| V2-011 | schemas y hashes deterministas | `ratification.py`, schemas | `SchemaAndDeterminismTests` |
| V2-012 | cero datos reales, señales, P&L o registry | guardias AST/filesystem | `SafetyBoundaryTests` |

La enumeración ejecutable machine-readable vive en
`configs/g5/v2/g5_v2_requirement_test_map.json`; ninguna fila autoriza trial.
