# Mapa requisito → implementación v2.1

**Estado:** ROUND4_CORRECTIONS_IMPLEMENTED — FREEZE/AUDIT STATUS EXTERNAL
**Autoridad:** D-35, prerregistro v2.1 y auditorías v2.0/v2.1 rondas 1–4
**Fecha:** 2026-07-16

| ID | Requisito normativo | Decisión | Implementación | Oráculo/prueba |
|---|---|---|---|---|
| G5V21-OBJ-001 | D-27 es objetivo único net 30d vs FLAT | D-27/D-35 | `protocol.verify_semantics`; `engine.classify_primary` | `FrozenSemanticsTests.test_candidate_is_d27_only_and_costs_exact` |
| G5V21-PRICE-001 | signal/decision/reference/fill/mark/liquidation separados y causales | D-24/D-35 | `Bar`, `PortfolioEngine._fill_pending`, `PortfolioLedger.execute` | `CausalPrefixOracleTests.test_every_fill_uses_strictly_later_price_event`; mark ausente |
| G5V21-CAUSAL-001 | features y elegibilidad D-25 solo closed+available; controles D-26 completos | D-24/D-25/D-26/D-28/D-35 | event loop, exact-window eligibility y seis controles | future mutation, gap/completeness/liquidity, control inventory |
| G5V21-PART-001 | materializador/loader físicos warmup/dev, binding G3 y deny antes de FS | D-28/D-35 | exact-stop raw reader, `PartitionAccessPolicy`, no-reparse loader | validation sentinel, smuggled timestamp, symlink/junction, G3 mismatch |
| G5V21-FUND-001 | settlement event-driven, posición previa, exact-once y misma serie | D-30/D-34/D-35 | `PortfolioLedger.settle_funding`; priority MARK→FUNDING | funding sin fills, duplicate, scenario event-id parity |
| G5V21-COST-ASSUMPTION-001 | 3/6/12 bps son supuestos ratificados, no reconstrucción histórica; fee/funding separados | D-34/D-35 | config/frozen; `PortfolioLedger.execute` | costo disjunto y escenarios exactos |
| G5V21-D25-001 | listing/delisting, ventana diaria rezagada y cap nocional `0.0001×mediana` | D-25/D-35 | `PartitionAccessPolicy`; `_eligibility`; target cap | capacity y delisting point-in-time |
| G5V21-D26-001 | control negativo permuta pesos target en >=2 bloques 30d completos, offset no cero y sin reweight contemporáneo | D-26/D-35 | `_negative_control_weights`; SHA-256 directo de seed material sellada; `control_weights` | oráculo independiente multi-bloque, identidad prohibida, un bloque no evaluable y tail excluido |
| G5V21-D27-GAP-001 | bloques/bootstrap jamás comprimen huecos ni intervalos no evaluables | D-27/D-35 | return timestamps; `_return_segments`; `_block_returns` | gap no crea bloque adicional |
| G5V21-REG-001 | READY no falsificable; CAS, lock, fsync/replace/hash chain; resultado semántico completo antes de `COMPLETED` | D-27/D-29/D-35 | `TrialReadinessVerifier`; `V21TrialRegistry`; `FileLock`; reclasificación | READY kwarg, manifest mínimo rechazado, segunda reserva, concurrent lock, corruption |
| G5V21-RUN-001 | runner único 42 réplicas y 8 artefactos exactos, exact-once, sin override/preview | D-26/D-27/D-29/D-35 | `SelectionTrialRunner`; CLI de superficie fija | synthetic end-to-end, inventario/controles completos y segunda ejecución |
| G5V21-PORT-001 | BTC+ETH Decimal, ledger/equity agregado, gross/riesgo/liquidación | D-31/D-32/D-35 | `PortfolioLedger`; `PortfolioEngine` | multi-symbol identity, Decimal, liquidation mark, scenario costs |
| G5V21-STATE-001 | cadena única alcanzable gobierna reserva/ejecución exact-once | D-33/D-35 | `V21StateMachine` integrada con `V21TrialRegistry` | full chain, jump, forged state, reserve exige TRIAL_AUTHORIZED |
| G5V21-HASH-001 | hashes completos, source recursivo y manifest real; corrupción/claim fail-closed | D-29/D-35 | protocol/guards/input/registry/writer | config/hash/source mismatch, manifest inexistente, writer corruption/post-rename/claim-fsync |
| G5V21-TRACE-001 | D-34/D-35 y hallazgos de auditorías v2.0/v2.1 enlazados | D-34/D-35 | decisions, bibliography, ledger, evidence map, este mapa | canonical router rondas 1–4 + validator + resolución |
| G5V21-TEST-001 | oráculos independientes y fixtures sintéticos | D-35 | `tests/v21_fixtures.py`; cuatro suites v2.1 | suite v2.1 completa, sin datos reales |

La evidencia de freeze/auditoría/pretrial/trial se añadirá únicamente al
alcanzar cada estado; ninguna fila declara anticipadamente un gate PASS.
