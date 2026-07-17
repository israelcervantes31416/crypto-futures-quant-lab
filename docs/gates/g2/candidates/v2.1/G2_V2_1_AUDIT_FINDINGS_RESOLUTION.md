# Resolución verificable de hallazgos v2.0 y auditorías v2.1

**Estado:** ROUND4_CORRECTIONS_IMPLEMENTED — FREEZE/AUDIT STATUS EXTERNAL
**Autoridad:** auditorías v2.0 y v2.1 rondas 1–4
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

## Disposición consolidada — ronda 1 v2.1

La ronda 1 reportó 24 BLOCKER/MATERIAL. Cuando varios auditores describieron la
misma causa se conserva un ID consolidado y se indica si la ronda 2 la reabrió.

| ID consolidado | Disposición verificable | Estado tras ronda 2 |
|---|---|---|
| G2V21-R1-C01 primera fila validation/prefetch | materializador eliminado del runtime | RESUELTO |
| G2V21-R1-C02 hash full/monolito G3 | único bundle byte-pinned | RESUELTO |
| G2V21-R1-C03 binding run/fronteras | manifest/pins/bounds exactos | RESUELTO |
| G2V21-R1-C04 symlink/junction | ancestor+reparse+identity pre/open/post | REFORZADO R2 |
| G2V21-R1-C05 causalidad liquidación | fill estrictamente posterior | RESUELTO |
| G2V21-R1-C06 gross post-fill | preview+post-check en todos los fills | REABIERTO/RESUELTO R2 |
| G2V21-R1-C07 fill inmediatamente liquidable | veto por preview exacto | RESUELTO |
| G2V21-R1-C08 caps/margen drift | reducción total first-eligible | REABIERTO/RESUELTO R2 |
| G2V21-R1-C09 elegibilidad D-25 | listing/delisting/capacity ligados | REABIERTO/RESUELTO R2 |
| G2V21-R1-C10 controles D-26 | 42 inventario + control de pesos | REABIERTO/RESUELTO R2 |
| G2V21-R1-C11 source/audit pin | commit/tree/delta exactos | RESUELTO |
| G2V21-R1-C12 reserva antes de input | registry RUNNING precede loader | RESUELTO |
| G2V21-R1-C13 registry alternativo | una ruta fija `control.json` | REFORZADO R2 |
| G2V21-R1-C14 state desconectada | control atómico único | REABIERTO/RESUELTO R2 |
| G2V21-R1-C15 retry genérico | solo `TechnicalFailure` output I/O | REABIERTO/RESUELTO R2 |
| G2V21-R1-C16 Decimal ambiental | contexto local 34 | RESUELTO |
| G2V21-R1-C17 writer/durabilidad | claim+staging+fsync+rename/no-overwrite | RESUELTO |
| G2V21-R1-C18 schemas/contratos/IDs | schemas cerrados y canon actualizado | REABIERTO/RESUELTO R2 |

## Disposición por hallazgo — ronda 2 v2.1

| ID | Cambio | Prueba/evidencia | Estado |
|---|---|---|---|
| G2V21-R2-B01 | se borraron `_stream_prefix` y `build_partition_inputs` | no materializer oracle | IMPLEMENTADO |
| G2V21-R2-B02 | path fijo + reparse/identity pre-open-post + hashes | barrier/symlink/corruption | IMPLEMENTADO |
| G2V21-R2-B03 | drift mark/funding programa reducción total | drift oracle | IMPLEMENTADO |
| G2V21-R2-B04 | retornos conservan timestamps y segmentan gaps | GapSafeD27Oracles | IMPLEMENTADO |
| G2V21-R2-B05 | readiness antes y dentro de lock ignorado | registry lock/CAS | IMPLEMENTADO |
| G2V21-R2-B06 | identidad cargada se compara con reserva | runner attestation pins | IMPLEMENTADO |
| G2V21-R2-B07 | reducing fills sin bypass; preview/post-check | reducing-fill oracle | IMPLEMENTADO |
| G2V21-R2-B08 | ningún símbolo elegible=no-evaluable/reset | eligibility/gap oracles | IMPLEMENTADO |
| G2V21-R2-M01 | eligibility exacta dentro del policy lógico | policy hash `0e547578…` | IMPLEMENTADO |
| G2V21-R2-M02 | access log atómico hash-chained por decisión | DENY persisted | IMPLEMENTADO |
| G2V21-R2-M03 | schema input reproduce manifest real | real bundle schema test | IMPLEMENTADO |
| G2V21-R2-M04 | interval/available/record identity validada | `validate_records` | IMPLEMENTADO |
| G2V21-R2-M05 | state+trial comparten documento/reemplazo | atomic control tests | IMPLEMENTADO |
| G2V21-R2-M06 | permutación de weights completos, sin sigma actual | negative-control oracle | IMPLEMENTADO |
| G2V21-R2-M07 | target cap `0.0001×median` | capacity oracle | IMPLEMENTADO |
| G2V21-R2-M08 | limitaciones/contrato reescritos para D-35 | canonical validators | IMPLEMENTADO |
| G2V21-R2-M09 | schemas incluyen todos los campos/retryable | schema tests | IMPLEMENTADO |
| G2V21-R2-M10 | hashes candidate/refreeze se regeneran | freeze validator | RESUELTO EN REFREEZE RECHAZADO R3 |
| G2V21-R2-M11 | esta matriz dispone cada hallazgo | documento presente | IMPLEMENTADO |
| G2V21-R2-M12 | contrato declara motor v2.1 propio | canonical docs | IMPLEMENTADO |
| G2V21-R2-M13 | metadata canon D-35/estado ronda 2 | validators | IMPLEMENTADO |
| G2V21-R2-M14 | Dyhrberg→COST-ASSUMPTION, no FUND | evidence map | IMPLEMENTADO |
| G2V21-R2-M15 | state exige SHA-256 y verifica artefactos | state tests | IMPLEMENTADO |
| G2V21-R2-M16 | retry solo `TechnicalFailure` | retry tests | IMPLEMENTADO |
| G2V21-R2-M17 | mapa funding sin floors/receipts/stress | implementation map | IMPLEMENTADO |
| G2V21-R2-M18 | reserve/complete+state en un replace | atomic control tests | IMPLEMENTADO |

## Disposición por hallazgo — ronda 3 v2.1

| ID | Cambio | Prueba/evidencia | Estado |
|---|---|---|---|
| R3-B01 | source tree recursivo y doble vínculo implementation→audit→execution | nested source hash y delta guards | IMPLEMENTADO |
| R3-B02 | allowlist incluye todo metadata de refreeze, no código/tests post-source | source/refreeze delta oracle | IMPLEMENTADO |
| R3-B03 | `COMPLETED` exige bundle real y manifest byte-hash verificado | nonexistent manifest adversarial | IMPLEMENTADO |
| R3-B04 | output visible post-rename se reconcilia o queda no-retryable | post-rename fsync adversarial | IMPLEMENTADO |
| R3-B05 | schema bundle usa JSON lógico, independiente de LF/CRLF | line-ending oracle | IMPLEMENTADO |
| R3-M01 | liquidación total usa preview stress y post-check | liquidation preview oracle | IMPLEMENTADO |
| R3-M02 | D-26 exige >=2 bloques, seed sellada y offset no cero | identity/single-block oracles | IMPLEMENTADO |
| R3-M03 | mark solo avanza por mayor `event_time` | late-old-mark oracle | IMPLEMENTADO |
| R3-M04 | gaps D-25 segmentan/no-evaluable sin invalidez global | critical-gap oracle | IMPLEMENTADO |
| R3-M05 | readiness usa log local persistente hash-chained | attestation access hash | IMPLEMENTADO |
| R3-M06 | schema de ratificación incluye fecha y campos cerrados | schema instance oracle | IMPLEMENTADO |
| R3-M07 | requirement map apunta a clase existente | canonical map check | IMPLEMENTADO |
| R3-M08 | canon/estado/matriz actualizados a ronda 3 | validators | IMPLEMENTADO |
| R3-m01 | validator revisa `runtime_v2_1/control.json` | repo validator | IMPLEMENTADO |
| R3-m02 | adversarial de volumen futuro versionado | causal prefix oracle | IMPLEMENTADO |

## Disposición por hallazgo — ronda 4 v2.1

| ID | Cambio | Prueba/evidencia | Estado |
|---|---|---|---|
| R4-B01 | `COMPLETED` exige 8 artefactos exactos, cinco mapas con 42 claves, conteos/identidades coherentes, run manifest/access chain y reclasificación D-27 reproducida | manifest mínimo rechazado + end-to-end completo | IMPLEMENTADO |
| R4-M01 | el fsync inicial del claim queda dentro del cleanup y elimina claim antes de propagar `TechnicalFailure` | claim-fsync fault injection y segundo write exitoso | IMPLEMENTADO |
| R4-M02 | D-26 usa el SHA-256 directo de la seed frozen, sin template ni sufijo de intervalo | oráculo independiente de 5 bloques | IMPLEMENTADO |
| R4-M03 | decisiones, router, manifest canónico, validator y tests enumeran rondas 1–4 | canonical/router round audit guard | IMPLEMENTADO |

Los estados IMPLEMENTADO describen disposición técnica, no freeze ni PASS.
El estado operativo vigente se consulta únicamente en `CURRENT_STATE.md` y
`G5_STATUS.json`.
