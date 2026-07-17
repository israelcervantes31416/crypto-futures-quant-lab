# Matriz de implementación G5 v2.1

**Estado:** ACTIVE_CANONICAL
**Canónico para:** frozen v2.1 → código → prueba → artefacto
**Autoridad:** D-23…D-35 y `../g2/frozen/G2_PREREGISTRATION_v2.1.md`
**Sustituye:** mapa v1 como autoridad ejecutable; conserva su linaje
**Última revisión:** 2026-07-16
**No contiene:** resultados, acceso validation/test ni autorización G6

V1 y v2.0 conservan su linaje, pero no gobiernan la ejecución. Esta matriz
reemplaza sus referencias de motor, funding y escenarios para v2.1.

| Requisito v2.1 | Implementación | Prueba/artefacto |
|---|---|---|
| `r90` 90d, `sigma30`, LONG/SHORT/FLAT, inverse-vol y banda 0.0022 | `g5eval/direction.py`, `volatility.py`, `weights.py`; `g5eval/v2_1/engine.py` | oráculos de dirección/volatilidad y `FrozenSemanticsTests` |
| D-25 listing/delisting, endpoints exactos, ≥99 %, mediana diaria estrictamente rezagada y cap nocional `0.0001×` | `PartitionAccessPolicy`; `PortfolioEngine._eligibility/_decision` | `PointInTimeEligibilityOracles` |
| D-26 seis controles, no seleccionables | `protocol.VARIANTS`; mismo `PortfolioEngine` | reporte de 42 réplicas |
| Control negativo = permutación circular no-identidad de pesos target en ≥2 bloques completos 30d; SHA-256 directo de seed sellada sin wrapper/sufijo; un bloque/tail fuera | `SelectionTrialRunner._negative_control_weights`; `control_weights` | oráculo independiente multi-bloque, permutación no cero y single-block no-evaluable |
| Precio de señal/decision/reference/fill/mark separados; no same-close, proxy close ni regresión por mark antiguo tardío | `Bar`, `_events`, `_fill_pending`, `PortfolioLedger.execute` | causal prefix, future price/volume mutation, late mark y mark ausente |
| Único bundle físico `0057d85…`; camino ejecutable sin materializador G3 | `load_sealed_input_bundle`; constants/pins | bundle real, sentinels y ausencia de `_stream_prefix` |
| Allowlist exacta, no traversal/reparse/TOCTOU, identidades de intervalo | `_assert_chain_regular`, `_read_regular_bytes`, `validate_records` | corruption/symlink/locked path |
| Access log persistente hash-chained en readiness/ejecución, incluido DENY | `AccessRecorder` atómico por evento; hash en attestation | denial persisted, readiness y result access artifact |
| Fee 0.0005 separada; shortfall fill-only 0.0003/0.0006/0.0012 | `PortfolioLedger.execute` | accounting oracles; sin doble conteo |
| Funding G3 exact-once en su evento, misma serie/rate/mark en escenarios; sin floors, receipts=0 ni stress | `PortfolioLedger.settle_funding`; prioridad MARK→FUNDING→BAR | duplicate, sin fill y parity de IDs |
| Cartera BTC/ETH Decimal, ledger/equity global, isolated conceptual 2× | `PortfolioLedger` | identidad multisímbolo y precisión |
| Todo fill, incluida liquidación stress, usa preview/post-check; drift mark/funding reduce totalmente en primer bar posterior | `_candidate_passes`, `_post_fill_revalidate`, `_schedule_drift_reduction` | reducing-fill, liquidation preview y drift oracles |
| Retornos y bloques conservan timestamps; nunca comprimen gaps | `_return_segments`, `_block_returns`, `_segmented_bootstrap` | `GapSafeD27Oracles` |
| D-27 es único objetivo; <12 bloques/ausencia causal = INCONCLUSIVE | `classify_primary`, `g5eval/classification.py` | classification/bootstrap tests |
| Un solo trial con 7×3×2=42 réplicas | `SelectionTrialRunner` sin overrides/preview | end-to-end synthetic exact-once |
| State machine y registry comparten un `control.json` atómico | `V21StateMachine`, `V21TrialRegistry` | CAS, corrupción y transición simultánea |
| N=1 1→0 antes del primer input económico | `V21TrialRegistry.reserve` con readiness doble bajo lock | READY no inyectable, segunda reserva falla |
| Retry solo por `TechnicalFailure` del result store tras input verificado y sin output visible; claim siempre limpiado | `ResultWriter`, `SelectionTrialRunner` | claim-fsync, retry policy, post-rename fsync y second retry |
| Resultados canónicos, content-addressed, no-overwrite: 8 artefactos, 42 claves/conteos y reclasificación antes de `COMPLETED` | `ResultWriter`, registry/state semantic verification | manifest mínimo rechazado, end-to-end completo, corruption/no overwrite/extra file |
| Validation/test/G6/testnet/live/dinero real siempre bloqueados | config, pretrial schemas y `TrialReadinessVerifier` | gate guards y validators |

Cobertura machine-readable: `configs/g5/v2.1/g5_v2_1_requirement_test_map.json`.
