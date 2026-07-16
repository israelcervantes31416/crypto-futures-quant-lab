# Resolución verificable de hallazgos de auditoría v2.0

**Estado:** IMPLEMENTATION_COMPLETE_PENDING_INDEPENDENT_AUDIT
**Autoridad:** texto literal de `docs/audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md`
**Fecha:** 2026-07-16

| Hallazgo | Requisito | Decisión | Archivo / función | Prueba | Evidencia esperada |
|---|---|---|---|---|---|
| G2V2-AUD-B01 | G5V21-OBJ-001 | D-27/D-35 | config `objective`; `classify_primary` | candidate D-27 exact; classification oracles | frozen/config hash + audit gobierno |
| G2V2-AUD-B02 | G5V21-PRICE-001 | D-35 | config `causality`; mark events en `engine.py` | absent-mark never scores; liquidation mark | G3 hash y cobertura mark declarada |
| G2V2-AUD-B03 | G5V21-CAUSAL-001 | D-24/D-35 | `_fill_pending`; `FillRecord.decision_time` | strictly later, future mutation, permutation | decision/fill timestamps |
| G2V2-AUD-B04 | G5V21-FUND-001 | D-30/D-35 | `settle_funding`; priority event loop | funding without intents; duplicate; parity | funding event IDs/hash |
| G2V2-AUD-B05 | G5V21-PART-001 | D-28/D-35 | `PartitionAccessPolicy.authorize` | validation sentinel; list/stat/map/read | access-policy/log hashes |
| G2V2-AUD-B06 | G5V21-REG-001 | D-29/D-35 | `V21TrialRegistry.reserve` llama verifier interno | READY kwarg TypeError; second reserve; lock | registry chain/readiness hash |
| G2V2-AUD-B07 | G5V21-RUN-001 | D-35 | `runner.py`; `result_writer.py` | end-to-end synthetic; no overwrite/corruption | root result manifest |
| G2V2-AUD-B08 | G5V21-PORT-001 | D-31/D-32/D-35 | `portfolio.py`; global engine | BTC+ETH identity; Decimal; liquidation | ledger/equity hashes |
| G2V2-AUD-M01 | G5V21-FUND-001 | D-35 | config funding same series/no stress | scenario funding IDs identical | frozen text/config |
| G2V2-AUD-M02 | G5V21-STATE-001 | D-33/D-35 | `state_machine.py`; action-specific readiness | reachable chain/jump rejection | transition hash chain |
| G2V2-AUD-M03 | G5V21-HASH-001 | D-35 | v2.1 frozen status/pretrial bundle | corruption/config/source mismatch | complete hash inventory |
| G2V2-AUD-M04 | G5V21-TRACE-001 | D-34/D-35 | `references.bib`, BIBLIOGRAPHY, READING_LEDGER, EVIDENCE_MAP | validators/canonical docs | notes Perold/Dyhrberg + venue limits |

“Resuelto” en esta matriz significa implementación y prueba interna disponible;
el dictamen PASS solo puede otorgarlo la auditoría independiente v2.1 posterior
al freeze.
