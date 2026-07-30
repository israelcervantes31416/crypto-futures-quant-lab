# B27 — evidencia de pruebas (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** qué se probó de la fundación B27 y con qué comandos
**Última revisión:** 2026-07-29

## 1. Comandos

```powershell
python -m unittest tests.test_b27_prospective_foundation
python -m unittest tests.test_frozen_sources tests.test_canonical_docs
python .\bibliografia\validate_research.py --mode repo
python .\scripts\validate_knowledge.py
git diff --check
```

## 2. Cobertura focal de `tests/test_b27_prospective_foundation.py`

33 casos, todos en verde. Las fixtures son filas sintéticas en el esquema exacto
`b26-shadow-event-v1`; ninguna prueba abre red ni toca la raíz del colector.

| Requisito de la misión | Caso |
|---|---|
| alineación de bordes de cuarto de hora | `test_quarter_hour_alignment` |
| timestamps de exchange vs recepción | `test_exchange_and_receive_clocks_are_separate` |
| sin fuga de futuro | `test_no_future_data_enters_a_feature` |
| retardo de publicación | `test_publication_delay_defines_the_decision_timestamp` |
| gaps de secuencia de profundidad | `test_depth_sequence_gap_invalidates_until_resync`, `test_depth_gap_abstains` |
| reconexión y resync | `test_depth_sequence_gap_invalidates_until_resync` |
| datos viejos | `test_stale_book_abstains` |
| reconstrucción determinista de features | `test_feature_reconstruction_is_order_independent` |
| cálculo de flujo firmado | `test_signed_flow_sign_convention`, `test_complete_window_produces_all_required_features` |
| desbalance de libro | `test_complete_window_produces_all_required_features` |
| sincronización entre streams | `test_cross_stream_synchronization_uses_latest_causal_sample` |
| datos faltantes fail-closed | `test_missing_trades_fail_closed`, `test_abstention_carries_a_reason_and_never_an_action` |
| cero llamadas autenticadas | `test_package_has_no_network_credential_or_order_surface` |
| cero órdenes | `test_runner_exposes_no_order_path`, aserciones de `orders_transmitted` |
| protección de partición sellada | `SealedPartitionTests` (3 casos) |
| decisiones shadow deterministas | `test_decision_ids_are_deterministic` |
| reconciliación de ledger | `test_end_of_day_accounting_reconciles_and_carries_nothing` |
| recuperación tras reinicio | `test_journal_is_restart_safe_and_idempotent` |
| sin semántica overnight | `test_late_boundary_abstains_before_any_feature_work`, `test_horizon_may_not_cross_the_utc_day` |
| integridad de la preregistración | `test_preregistration_is_pinned_and_consistent` |
| puerta de cobertura del colector | `CoverageTests` (2 casos, uno contra la matriz publicada) |
| spread y elegibilidad | `test_wide_spread_abstains` |
| variantes declaradas | `test_threshold_monotonicity_across_declared_variants` |
| esquema de filas rechazadas | `test_foreign_schema_is_rejected`, `test_row_without_exchange_timestamp_is_rejected` |

## 3. Resultados

| Comando | Resultado |
|---|---|
| `unittest tests.test_b27_prospective_foundation` | OK (33) |
| `unittest tests.test_frozen_sources tests.test_canonical_docs` | OK (87) |
| `validate_research.py --mode repo` | PASS |
| `validate_knowledge.py` | PASS |
| `git diff --check` | limpio |

## 4. Lo que las pruebas todavía no pueden cubrir

- No hay prueba económica: la colección prospectiva no ha comenzado y el stream de
  trades está bloqueado. Cualquier número económico sería inventado.
- La causa de la ausencia de `aggTrade`, `markPriceUpdate` y `forceOrder` en el
  registro durable no se puede probar sin una sonda pública en vivo, fuera del
  alcance de esta misión.
- La integración con el runtime B21.3.4 no se probó porque no se implementó.
