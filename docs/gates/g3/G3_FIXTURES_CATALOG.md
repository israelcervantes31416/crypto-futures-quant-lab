# Catálogo de fixtures sintéticos y golden datasets G3

**Estado:** ACTIVE_CANONICAL
**Canónico para:** casos sintéticos exigidos por el mandato G3 y su cobertura de prueba
**Autoridad:** `docs/specs/DATA_CONTRACT.md` (golden fixtures) y `docs/specs/TEST_STRATEGY.md`
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** datos de mercado reales

Los fixtures se generan de forma determinista en `tests/g3_fixtures.py` (valores
artificiales, sin mercado). El oracle de cada caso es la aserción del test que
lo cubre; los artefactos golden binarios (zip mensual + CHECKSUM) se construyen
en memoria con hash verificado en el propio test. Ningún caso descarga red.

| # | Caso exigido | Generador | Prueba que lo cubre |
|---|---|---|---|
| 1 | historia válida 4h | `bars_series(...,"4h")` | `test_g3_quality.BarQualityTests.test_valid_series_clean` |
| 2 | historia válida daily | `bars_series(...,"1d")` + integración | `test_g3_acquire_offline.test_full_acquisition_quality_and_lineage` |
| 3 | barra duplicada exacta | `bar()` ×2 | `test_g3_store_normalize.test_exact_duplicate_deduplicated_and_counted` |
| 4 | duplicado conflictivo | `bar()` alterado | `...test_conflicting_duplicate_quarantined_and_fails` |
| 5 | gap interno | serie con hueco | `test_g3_quality.GapAndCoverageTests.test_internal_gap_detected_and_unknown` |
| 6 | barra parcial | `interval_end` recortado | `test_g3_quality.test_wrong_duration_partial_bar` |
| 7 | OHLC inválido | `bar(h="80")` | `test_g3_quality.test_invalid_ohlc` |
| 8 | volumen negativo | `bar(v="-1")` | `test_g3_quality.test_negative_volume` |
| 9 | timestamp desalineado | `+60s` | `test_g3_quality.test_misaligned_timestamp` |
| 10 | listing reciente/warm-up insuficiente | serie corta | `test_g3_quality.EligibilityInfraTests.test_recent_listing_warmup_insufficient` |
| 11 | delisting | cola posterior a `delisting_hint_ms` | `test_g3_quality.GapAndCoverageTests.test_after_delisting_tail_classified` |
| 12 | status desconocido | `spec(status="")` | `test_g3_quality.test_unknown_status` |
| 13 | funding positivo | `funding(rate="0.0001")` | `test_g3_quality.FundingQualityTests.test_signs_preserved_and_zero_ok` |
| 14 | funding negativo | `funding(rate="-0.0002")` | ídem |
| 15 | funding cero | `funding(rate="0")` | ídem |
| 16 | funding duplicado | settlement repetido | `test_g3_quality.test_duplicate_settlement` |
| 17 | funding faltante | settlement 8h omitido | `test_g3_quality.FundingQualityTests.test_missing_funding_settlement_remains_missing` |
| 18 | cambio de schedule | `funding_schedule_change(8h→4h)` | ídem |
| 19 | cambio de tick size | `spec(tick=...)` ×2 | `test_g3_quality.test_tick_and_step_changes_are_new_snapshots` |
| 20 | cambio de step size | ídem | ídem |
| 21 | cambio de min notional | ídem | ídem |
| 22 | snapshot revisado | mismos bytes vs distintos | `test_g3_store_normalize.test_write_verify_and_idempotent_rewrite` + `test_no_overwrite_on_conflict` |
| 23 | fuente hash corrupto | CHECKSUM oficial falso | `test_g3_acquire_offline.test_checksum_mismatch_detected` |
| 24 | payload alterado con manifest | tamper de bytes | `test_g3_store_normalize.test_corruption_detected` + `test_idempotent_retry_rejects_corrupted_existing_payload` |
| 25 | archivo sin manifest | payload suelto | `test_g3_store_normalize.LineageTests.test_orphan_payload_detected` |
| 26 | available_time posterior | `available_time>decision` | `test_g3_quality.EligibilityInfraTests.test_available_time_respected` |
| 27 | dato futuro insertado | barra > cutoff | `test_g3_quality.test_future_bar_beyond_cutoff` |
| 28 | mezcla accidental Binance/OKX | venue distinto en dataset | `test_g3_store_normalize.test_venue_mix_rejected` |
| 29 | descarga parcial recuperable | fallo 500 en funding + resume | `test_g3_acquire_offline.test_source_failure_blocks_honestly` + `test_rerun_same_cutoff_is_idempotent` |
| 30 | respuesta HTTP truncada | Content-Length ≠ body | `test_g3_core.HttpClientTests.test_truncated_response_detected` |
| 31 | rate limit | HTTP 429 → retry | `test_g3_core.test_rate_limit_429_retries` |
| 32 | reintento idempotente | 500,500,200 | `test_g3_core.test_retry_then_success_is_idempotent` + snapshot idempotente |
| 33 | orden temporal alterado | serie permutada | `test_g3_quality.test_out_of_order` |
| 34 | stale quote | quote L1 con edad superior al límite | `test_g3_quality.L1QualityTests.test_stale_quote_detected_without_cost_calibration` |
| 35 | fallback OKX no materializado no puede caer silenciosamente a Binance | config `active_venue=okx_swap` + evidencia OKX aislada | `test_g3_acquire_offline.test_unmaterialized_okx_full_fallback_is_blocked_not_mixed` + `test_full_acquisition_quality_and_lineage` |

Complementarios: exclusión de `ingested_at` del hash lógico
(`test_g3_core.CanonicalTests`), estabilidad de prefijo
(`test_g3_store_normalize.test_prefix_stability`), no-ffill
(`test_no_synthetic_bars_for_gaps`), cutoff determinista
(`test_g3_core.TimeTests.test_deterministic_cutoff`), guardias de gate
(`tests/test_g3_gate_guards.py`: frozen G2 intacto, sin estrategia/backtest,
sin endpoints privados, sin secretos, datos reales fuera de Git).
