# Índice canónico y router documental

**Estado:** ACTIVE_CANONICAL
**Canónico para:** routing, autoridad y alcance de la documentación activa
**Autoridad:** `CANONICAL_DOCS.json` y AGENTS
**Última revisión:** 2026-07-18
**Sustituye:** mapas, handoffs y propuestas documentales anteriores
**No contiene:** teoría, decisiones completas, estado detallado ni historia

## Entry points y reglas

| Documento | Propósito | Autoridad | Cuándo leer | No contiene | Sustituye | Estado | Revisión |
|---|---|---|---|---|---|---|---|
| `../AGENTS.md` | entrada automática/routing | reglas repo | toda tarea de agente | teoría/historia | contexto anterior | ACTIVE | 2026-07-14 |
| `../CLAUDE.md` | import y diferencias Claude | AGENTS | Claude Code | duplicación | ninguno | ACTIVE | 2026-07-14 |
| `../README.md` | mapa humano | canon enlazado | orientación | expediente | README largo | ACTIVE | 2026-07-17 |
| `core/PROJECT_CHARTER.md` | propósito, éxito, principios, tracks, gobierno | USER 2026-07-17 | orientación estratégica | parámetros/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `core/REPOSITORY_MAP.md` | clasificación de rutas y reutilización Track B | realineación 2026-07-17 | mapear el repo | instrucciones | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `core/LOCAL_DATA_AND_ARTIFACT_POLICY.md` | qué se versiona vs local, secretos, restauración | realineación + .gitignore | datos/artefactos | secretos | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `tracks/TRACK_A_TSMOM_STATUS.md` | estado y utilidad de TSMOM 4h (PAUSADO) | realineación + gate JSON | Track A | duplicar hashes | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `tracks/TRACK_B_INTRADAY_CHARTER.md` | carta del track intradía (principal) | USER 2026-07-17 | Track B | parámetros congelados | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `roadmap/INTRADAY_AUTOMATION_ROADMAP.md` | **roadmap operativo principal**: gates B0–B10 intradía | USER hasta auditoría/release B6 2026-07-22 | roadmap operativo actual (Track B) | implementación | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `theory/INTRADAY_THEORY_REUSE_MAP.md` | reutilización teoría/módulos para intradía | realineación 2026-07-17 | planear Track B | bibliografía nueva | ninguno | ACTIVE_CANONICAL | 2026-07-17 |
| `DOCS_INDEX.md` | router completo | manifest | elegir lectura | contenido temático | handoffs/mapas | ACTIVE_CANONICAL | 2026-07-14 |
| `AGENTS.md` | reglas bajo docs | reglas repo | editar docs | teoría | reglas dispersas | ACTIVE | 2026-07-14 |
| `CLAUDE.md` | diferencias Claude bajo docs | docs/AGENTS | Claude edita docs | reglas duplicadas | ninguno | ACTIVE | 2026-07-14 |

## Canon temático

| Documento | Propósito | Autoridad | Cuándo leer | No contiene | Sustituye | Estado | Revisión |
|---|---|---|---|---|---|---|---|
| `core/PROJECT_CHARTER.md` | propósito/alcance | D-01…D-20 | alcance/éxito | estado fino | resumen ejecutivo | ACTIVE_CANONICAL | 2026-07-14 |
| `core/CURRENT_STATE.md` | estado operativo único | USER + estados históricos Track A | gate/acción actual | teoría | estados/handoffs | ACTIVE_CANONICAL | 2026-07-22 |
| `core/DECISIONS.md` | ADR D-01…D-40 históricas + B1-ADR-01…05 | actos USER Track A/B | cambio normativo | O-xx completas | 02_DECISIONS | ACTIVE_CANONICAL | 2026-07-17 |
| `core/OPEN_DECISIONS.md` | B1-EXT resuelto, pendientes B2-DEF + O-xx históricos | usuario | bloqueos/autoridad | propuestas completas | 04_OPEN_DECISIONS | ACTIVE_CANONICAL | 2026-07-18 |
| `core/ROADMAP.md` | gates G0–G10 — **histórico Track A** (no operativo) | ADR/usuario (histórico) | linaje/secuencia histórica Track A | calendario comprometido | roadmap v1.2 | ACTIVE_CANONICAL·HISTÓRICO | 2026-07-17 |
| `theory/DOMAIN_MODEL.md` | mecánica de perpetuos | fuentes+D-20…22 | datos/backtest/riesgo | fees permanentes | dossier/due diligence | ACTIVE_CANONICAL | 2026-07-14 |
| `theory/RESEARCH_METHODS.md` | método estadístico | D-01…07/D-14/D-23…30 | hipótesis/validación | protocolo íntegro | playbook | ACTIVE_CANONICAL | 2026-07-14 |
| `theory/EVIDENCE_MAP.md` | fuente→requisito/prueba | ledger/notas | justificar afirmación | bibliografía completa | 05_TRACEABILITY | ACTIVE_CANONICAL | 2026-07-14 |
| `specs/SYSTEM_ARCHITECTURE.md` | módulos/dependencias | D-03/04/07/12 | diseño futuro | endpoints live | blueprint | ACTIVE_CANONICAL | 2026-07-14 |
| `specs/DATA_CONTRACT.md` | schema/tiempo/linaje | D-04/21/22 | G3 futuro | descargas | reglas dispersas | ACTIVE_CANONICAL | 2026-07-14 |
| `specs/BACKTEST_CONTRACT.md` | semántica motor | D-03…07/12/D-31…33 | G4 | estrategia/resultados de mercado | reglas dispersas | ACTIVE_CANONICAL | 2026-07-15 |
| `specs/COST_AND_FUNDING_MODEL.md` | fricciones/signos | D-06/20…22/D-30 | costos/backtest | tarifas vigentes | COST_MODEL_SPEC | ACTIVE_CANONICAL | 2026-07-14 |
| `specs/RISK_POLICY.md` | sizing/límites/pausa | D-02/03/07/20/D-31…33 | riesgo | límites live | leverage policy | ACTIVE_CANONICAL | 2026-07-15 |
| `specs/TEST_STRATEGY.md` | verificación por gate | requisitos specs | pruebas/review | código de tests | pruebas dispersas | ACTIVE_CANONICAL | 2026-07-14 |
| `specs/INTRADAY_B1_SPEC.md` | autoridad narrativa única de mercado/horizonte/riesgo B1 y transición B2 | USER + B1-ADR-01…05 + apertura B2 | Track B B1/B2 | resultados/implementación | preguntas B1 abiertas | ACTIVE_CANONICAL | 2026-07-18 |
| `../configs/track_b/b1_v1.0.json` | espejo machine-readable B1 y guards de apertura B2 | spec B1 + actos USER | validar parámetros/estado | narrativa | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b1.schema.json` | tipos/rangos/enums/coherencia B1/B2 | spec/config B1 | validar config | parámetros nuevos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b1/ratifications/B1_RATIFICATION_2026-07-17.md` | acto USER que formaliza B1 sin abrir B2 | USER 2026-07-17 | verificar autoridad B1 | elegibilidad confirmada/resultados | preguntas B1 abiertas | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-17 |
| `gates/b2/authorizations/B2_OPENING_2026-07-18.md` | registro humano de autorización del gate B2 para datos públicos | USER 2026-07-18 | verificar apertura B2 | datos personales/credenciales/resultados | B1-EXT-01 abierto | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-18 |
| `../tests/test_track_b_b1_contract.py` | guard semántico focal B1 y apertura B2 | spec/config/schema/estado | cambio B1/B2 | test de estrategia | ninguno | ACTIVE_RULES | 2026-07-18 |
| `specs/INTRADAY_B2_DATA_CONTRACT.md` | contrato de datos públicos B2.1 REST, B2.2 histórico y B2.3a cinco feeds REST | USER B2 + fuentes oficiales | Track B B2/datos | señales/normalizado/credenciales | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../configs/track_b/b2_data_v1.0.json` | espejo machine-readable B2: símbolos/intervalo/límites/autorizaciones | contrato B2 + acto USER | validar adquisición | secretos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b2_data.schema.json` | schema Draft 2020-12 del config B2 | contrato/config B2 | validar config | endpoints nuevos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md` | endpoints públicos oficiales verificados (server time/exchangeInfo/klines) | doc oficial Binance 2026-07-18 | verificar fuentes | credenciales/privados | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b2_public_rest_foundation.py` | guard offline focal B2.1 | contrato/config/schema/fuentes | cambio B2.1 | red/fecha viva | ninguno | ACTIVE_RULES | 2026-07-18 |
| `../configs/track_b/b2_history_v1.0.json` | ventana histórica fija, paginación/resume, continuidad y bloqueos B2.2 | contrato B2 + acto USER B2.2 | adquirir histórico 1m | secretos/overrides | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b2_history.schema.json` | schema Draft 2020-12 cerrado del config histórico B2.2 | contrato/config B2.2 | validar histórico | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md` | semántica, límite y pesos oficiales de klines históricos | doc oficial Binance 2026-07-18 | verificar `/fapi/v1/klines` | credenciales/privados | limitación B2.1 no verificada | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b2_historical_continuity.py` | guard offline focal B2.2 de continuidad, raw/hash, resume y manifest | contrato/config/schema/fuentes | cambio B2.2 | red/dataset real | núcleo checkpoint B2.2a | ACTIVE_RULES | 2026-07-18 |
| `../configs/track_b/b2_public_feeds_v1.0.json` | cinco feeds REST públicos B2.3a, ventanas, limits y bloqueos | contrato B2 + mandato USER B2.3a | adquirir mark/index/funding/snapshots | aggTrades/B2.3b/WebSocket | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b2_public_feeds.schema.json` | schema cerrado del config B2.3a | contrato/config B2.3a | validar feeds públicos | overrides/credenciales | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md` | endpoints oficiales mark/index/funding/bookTicker/premiumIndex y deferral aggTrades | doc oficial Binance 2026-07-18 | verificar fuentes B2.3 | credenciales/privados | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b2_public_feeds.py` | guard offline focal B2.3a de paginación, journal, calidad y COMPLETE | contrato/config/schema/fuentes | cambio B2.3a | red/dataset real | ninguno | ACTIVE_RULES | 2026-07-18 |
| `specs/INTRADAY_B2_AGGTRADES_180D_CONTRACT.md` | contrato B2.3b del archivo público aggTrades 180d Data Vision, agregación 1m y reconciliación v3-A (klines diagnóstico) | USER B2.3b 2026-07-21 + fuentes oficiales | Track B B2.3b aggTrades | señales/métricas/OOS/credenciales | reconciliación v1/v2 | ACTIVE_CANONICAL | 2026-07-21 |
| `gates/b2/decisions/B2_AGGTRADES_RECONCILIATION_ADR_2026-07-20.md` | ADR v3-A: COMPLETE por identidades internas; cross-check klines/raw trades diagnóstico; cobertura con pérdida del producto aggTrades | USER 2026-07-21 + desambiguación empírica | Track B B2.3b decisión | gates/O-xx/resultados | reconciliación v1/v2 | ACTIVE_CANONICAL | 2026-07-21 |
| `../configs/track_b/b2_aggtrades_180d_v1.0.json` | espejo machine-readable B2.3b: fuente Data Vision, ventana, inventario, reconciliación y bloqueos | contrato B2.3b + acto USER | validar/adquirir aggTrades | overrides/secretos | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../schemas/track_b_b2_aggtrades_180d.schema.json` | schema cerrado del config B2.3b aggTrades 180d | contrato/config B2.3b | validar config aggTrades | overrides/credenciales | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `gates/b2/evidence/B2_AGGTRADES_180D_2026-07-20.md` | congelación y resultado del dataset aggTrades 180d | USER B2.3b 2026-07-20 + config/schema/tests | verificar B2.3b | métricas económicas/OOS | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../tests/test_b2_aggtrades_archive.py` | guard offline focal B2.3b de descarga/resume, ZIP, schema, agregación, reconciliación y verifier | contrato/config/schema/fuentes | cambio B2.3b | red/dataset real | ninguno | ACTIVE_RULES | 2026-07-20 |
| `specs/INTRADAY_B34_ANALYTIC_BACKTEST_CONTRACT.md` | contrato causal del dataset 15m, funding, splits y backtester mínimo B3/B4 | USER B3/B4 + B1/B2 | Track B B3/B4 bar-based | estrategia/evaluación OOS/ejecución | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../configs/track_b/b34_backtester_v1.0.json` | fuentes, ventana, fee, slippage, split, ejecución y bloqueos B34 exactos | contrato B34 + actos USER | build/benchmark B34 | overrides económicos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b34_backtester.schema.json` | schema cerrado fail-closed del config B34 | contrato/config B34 | validar config | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md` | evidencia de clausura real única build + benchmarks TRAIN | manifests B2/B34 + mandato USER | verificar B3/B4 mínimo | alpha/VALIDATION/TEST | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b34_analytic_backtester.py` | guard offline B34 de integridad, causalidad, funding, splits, costos y gates | contrato/config/schema B34 | cambio B3/B4 | red/estrategia | ninguno | ACTIVE_RULES | 2026-07-18 |
| `specs/INTRADAY_B234_180D_EXTENSION_CONTRACT.md` | contrato cerrado de extensión pública del TRAIN a 180d y preservación OOS | mandato USER 2026-07-19 + B2/B34 v1 | adquirir prefijo/build 180d | candidatos/métricas/OOS | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../configs/track_b/b2_history_180d_v1.0.json` | ventana/paginación/linaje exactos de history 180d | contrato B234 180d | adquirir prefijo trade 1m | overrides/otras fuentes | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../schemas/track_b_b2_history_180d.schema.json` | schema exacto fail-closed de history 180d | config/contrato 180d | validar freeze | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../configs/track_b/b2_public_feeds_180d_v1.0.json` | feeds públicos y linaje exactos 180d | contrato B234 180d | adquirir prefijo mark/index/funding | feeds nuevos/credenciales | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../schemas/track_b_b2_public_feeds_180d.schema.json` | schema exacto fail-closed de feeds 180d | config/contrato 180d | validar freeze | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../configs/track_b/b34_backtester_180d_v1.0.json` | fuentes/splits/preservación exactos del analítico 180d | contrato B234 180d + B34 v1 | build estructural 15m | benchmarks/candidatos/OOS | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../schemas/track_b_b34_backtester_180d.schema.json` | schema exacto fail-closed del B34 180d | config/contrato 180d | validar freeze | overrides económicos | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `gates/b34/evidence/B234_180D_EXTENSION_2026-07-19.md` | freeze y cierre verificable de adquisición/build 180d | manifests locales verificados + mandato USER | auditar linaje/calidad | datos/métricas | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../tests/test_b234_180d_extension.py` | guards offline de ventana, linaje, raw/OOS y gates | contrato/config/schema 180d | cambio B2/B34 180d | red/economía | ninguno | ACTIVE_RULES | 2026-07-19 |
| `../configs/track_b/b5_c01_v1.0.json` | huella cerrada de C01: reglas, costos, pantalla y bloqueos | acto USER B5-C01 + contrato | ejecutar/auditar C01 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b5_c01.schema.json` | schema cerrado fail-closed del config C01 | config/acto USER | validar freeze C01 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `specs/INTRADAY_B5_C01_CONTRACT.md` | contrato causal del primer candidato Donchian 4×15m y pantalla TRAIN | acto USER B5-C01 + B34 | Track B B5-C01 | VALIDATION/TEST/ejecución | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md` | evidencia de la corrida real única BTC discovery + ETH locked | runner/manifest C01 + mandato USER | verificar C01 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b5_c01_breakout.py` | guard offline de señal, reloj, costos, pantalla y artefactos C01 | contrato/config/schema C01 | cambio B5-C01 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-18 |
| `../configs/track_b/b5_c02_v1.0.json` | huella cerrada de C02: z-score causal del basis, costos, pantalla y bloqueos | acto USER B5-C02 + contrato | ejecutar/auditar C02 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../schemas/track_b_b5_c02.schema.json` | schema cerrado fail-closed del config C02 | config/acto USER | validar freeze C02 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `specs/INTRADAY_B5_C02_CONTRACT.md` | contrato causal del segundo candidato, basis z-score 32×15m y pantalla TRAIN | acto USER B5-C02 + B34 | Track B B5-C02 | VALIDATION/TEST/ejecución | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md` | evidencia de la corrida real única BTC discovery + ETH locked de C02 | runner/manifest C02 + mandato USER | verificar C02 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-18 |
| `../tests/test_b5_c02_basis_mean_reversion.py` | guard offline de rolling causal, señal, reloj, costos, pantalla y artefactos C02 | contrato/config/schema C02 | cambio B5-C02 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-18 |
| `../configs/track_b/b5_c03_v1.0.json` | huella cerrada de C03: rango de cierres UTC previo, costos, pantalla y bloqueos | acto USER B5-C03 + contrato | ejecutar/auditar C03 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../schemas/track_b_b5_c03.schema.json` | schema cerrado fail-closed del config C03 | config/acto USER | validar freeze C03 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `specs/INTRADAY_B5_C03_CONTRACT.md` | contrato causal del tercer candidato, breakout del rango de cierres UTC previo 15m | acto USER B5-C03 + B34 | Track B B5-C03 | VALIDATION/TEST/ejecución posterior | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `gates/b5/evidence/B5_C03_TRAIN_RESULT_2026-07-19.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked C03 | runner/manifest C03 + mandato USER | verificar C03 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-19 |
| `../tests/test_b5_c03_prev_utc_breakout.py` | guard offline de niveles UTC previos, señal, reloj, costos, pantalla y artefactos C03 | contrato/config/schema C03 | cambio B5-C03 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-19 |
| `../configs/track_b/b5_c04_v1.0.json` | huella cerrada de C04: VWAP acumulado UTC, umbral 0.0020, costos, pantalla y bloqueos | acto USER B5-C04 + contrato | ejecutar/auditar C04 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../schemas/track_b_b5_c04.schema.json` | schema cerrado fail-closed del config C04 | config/acto USER | validar freeze C04 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `specs/INTRADAY_B5_C04_CONTRACT.md` | contrato causal del cuarto candidato, reversión al VWAP acumulado UTC 15m sobre TRAIN 180d | acto USER B5-C04 + B34 180d | Track B B5-C04 | VALIDATION/TEST/ejecución posterior | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked C04 | runner/manifest C04 + mandato USER | verificar C04 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../tests/test_b5_c04_cumulative_vwap_reversion.py` | guard offline de fórmula VWAP, señal, reloj, costos, pantalla y artefactos C04 | contrato/config/schema C04 | cambio B5-C04 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-20 |
| `../configs/track_b/b5_c05_v1.0.json` | huella cerrada de C05: modelo logístico walk-forward, features, filtro cost-aware, costos, pantalla y bloqueos | acto USER B5-C05 + contrato | ejecutar/auditar C05 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../schemas/track_b_b5_c05.schema.json` | schema cerrado fail-closed del config C05 | config/acto USER | validar freeze C05 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `specs/INTRADAY_B5_C05_CONTRACT.md` | contrato causal del quinto candidato, logístico walk-forward cost-aware 15m sobre TRAIN 180d | acto USER B5-C05 + B34 180d | Track B B5-C05 | VALIDATION/TEST/ejecución posterior | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked C05 | runner/manifest C05 + mandato USER | verificar C05 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-20 |
| `../tests/test_b5_c05_walkforward_logistic.py` | guard offline de features, labels, modelo walk-forward, filtro cost-aware, pantalla y artefactos C05 | contrato/config/schema C05 | cambio B5-C05 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-20 |
| `../configs/track_b/b5_c06_v1.0.json` | huella cerrada de C06: features de flujo de microestructura, política causal de cobertura, costos, pantalla y bloqueos | acto USER B5-C06 + contrato | ejecutar/auditar C06 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-21 |
| `../schemas/track_b_b5_c06.schema.json` | schema cerrado fail-closed del config C06 | config/acto USER | validar freeze C06 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-21 |
| `specs/INTRADAY_B5_C06_CONTRACT.md` | contrato causal del sexto candidato, continuación de flujo de microestructura 15m sobre TRAIN 180d con fuentes duales B34/aggTrades | acto USER B5-C06 + B34/aggTrades 180d | Track B B5-C06 | VALIDATION/TEST/ejecución posterior | ninguno | ACTIVE_CANONICAL | 2026-07-21 |
| `gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked C06 | runner/manifest C06 + mandato USER | verificar C06 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b5_c06_microstructure_flow.py` | guard offline de features causales, cobertura, entradas, seam del motor, pantalla y artefactos C06 | contrato/config/schema C06 | cambio B5-C06 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-21 |
| `../configs/track_b/b5_1_c01_v1.0.json` | huella cerrada de B5.1-C01: reversión por agotamiento de flujo, features/cobertura reutilizadas de C06, cooldown, límite diario, costos, pantalla y bloqueos | acto USER B5.1-C01 + contrato | ejecutar/auditar B5.1-C01 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b5_1_c01.schema.json` | schema cerrado fail-closed del config B5.1-C01 | config/acto USER | validar freeze B5.1-C01 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `specs/INTRADAY_B5_1_C01_CONTRACT.md` | contrato del candidato B5.1-C01, reversión por agotamiento de flujo 15m (contraria al flujo extremo) sobre TRAIN 180d | acto USER B5.1-C01 + B34/aggTrades 180d + núcleo C06 | Track B B5.1-C01 | VALIDATION/TEST/ejecución posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked B5.1-C01 | runner/manifest B5.1-C01 + mandato USER | verificar B5.1-C01 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b51_c01_flow_exhaustion.py` | guard offline de dirección contraria, umbrales, holding 2, cooldown 16, una entrada diaria, features/cobertura reutilizadas y artefactos B5.1-C01 | contrato/config/schema B5.1-C01 | cambio B5.1-C01 | red/retuning/OOS | ninguno | ACTIVE_RULES | 2026-07-22 |
| `../configs/track_b/b5_1_remaining_candidates_v1.0.json` | freeze machine-readable conjunto e inmutable de B5.1-C02 absorción y B5.1-C03 opening-range flow antes del resultado C02 | mandato USER 2026-07-22 | auditar candidatos restantes B5.1 | resultados/retuning | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b5_1_remaining_candidates.schema.json` | schema exacto fail-closed del freeze conjunto B5.1-C02/C03 | freeze conjunto + mandato USER | validar inmutabilidad C02/C03 | extensiones implícitas | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b5/decisions/B5_1_C02_C03_FREEZE_2026-07-22.md` | acto y SHA-256 del freeze conjunto previo a la corrida C02; C03 no implementado ni ejecutado | mandato USER + config/schema conjunto | verificar autoridad y adaptatividad B5.1 | resultados/OOS | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../configs/track_b/b5_1_c02_v1.0.json` | huella cerrada C02: absorción flujo/precio, ret1, close_location, cobertura, cooldown, costos, pantalla y pin del freeze conjunto | freeze conjunto + contrato C02 | ejecutar/auditar B5.1-C02 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b5_1_c02.schema.json` | schema exacto fail-closed del config B5.1-C02 | config/acto USER C02 | validar freeze C02 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `specs/INTRADAY_B5_1_C02_CONTRACT.md` | contrato del candidato B5.1-C02, reversión por absorción contemporánea de flujo/precio 15m sobre TRAIN | freeze conjunto + B34/aggTrades + núcleo C06 | Track B B5.1-C02 | C03 implementado/VALIDATION/TEST | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b5/evidence/B5_1_C02_TRAIN_RESULT_2026-07-22.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked B5.1-C02 | runner/manifest C02 + mandato USER | verificar B5.1-C02 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b51_c02_flow_absorption.py` | guards offline de causalidad, absorción, ret1/close_location, timing, cobertura, artefactos, freeze conjunto y splits sellados C02 | contrato/config/schemas C02 | cambio B5.1-C02 | red/retuning/OOS/C03 | ninguno | ACTIVE_RULES | 2026-07-22 |
| `../configs/track_b/b5_1_c03_v1.0.json` | huella cerrada C03: rango inicial UTC, ret4 mark, confirmación de flujo/volumen, ventana, cobertura, costos, pantalla y pin del freeze conjunto | freeze conjunto + acto USER C03 | ejecutar/auditar B5.1-C03 | overrides/resultados | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b5_1_c03.schema.json` | schema exacto fail-closed del config B5.1-C03 | config/acto USER C03 | validar freeze individual C03 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `specs/INTRADAY_B5_1_C03_CONTRACT.md` | contrato del candidato B5.1-C03, ruptura del rango 00:00–03:45 con confirmación causal de flujo/volumen y ret4 sobre TRAIN | freeze conjunto + B34/aggTrades + núcleo C06 + acto USER C03 | Track B B5.1-C03 | VALIDATION/TEST/C04 | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b5/evidence/B5_1_C03_TRAIN_RESULT_2026-07-22.md` | evidencia PENDING y luego resultado de la corrida única BTC discovery + ETH locked B5.1-C03 | runner/manifest C03 + mandato USER | verificar cierre B5.1 3/3 | OOS/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b51_c03_opening_range_flow.py` | guards offline de rango exacto, causalidad, dirección, ventana, timing, cobertura, artefactos, freeze conjunto y splits sellados C03 | contrato/config/schemas C03 | cambio B5.1-C03 | red/retuning/OOS/C04 | ninguno | ACTIVE_RULES | 2026-07-22 |
| `gates/b5/evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json` | cierre machine-readable de 9 candidatos B5/B5.1, conteos, métricas registradas, motivos mecánicos y frontera B6 paper local | nueve evidencias canónicas + pantallas congeladas + acto USER de cierre | verificar cierre B5/B5.1 | recomputación económica/OOS | estados dispersos como autoridad consolidada | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b5_b51_scientific_closeout.schema.json` | schema exacto fail-closed del cierre científico B5/B5.1 | closeout JSON + acto USER | validar consolidación | extensiones implícitas | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b5/decisions/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.md` | dictamen humano breve: B5 y B5.1 CLOSED_NO_PASS, OOS preservado y B6 paper local como única frontera posterior | closeout JSON + acto USER | decisión de cierre y siguiente alcance | implementación B6/testnet/live | estados dispersos como autoridad de cierre | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b5_b51_scientific_closeout.py` | guards focales de schema, 9 candidatos, conteos, budgets, hashes, evidencias, motivos, OOS sellado y coherencia B6 paper local | closeout/schema/dictamen/estado/roadmap | cambio de cierre B5/B5.1 | backtests/datos/OOS | ninguno | ACTIVE_RULES | 2026-07-22 |
| `specs/INTRADAY_B6_PAPER_CONTRACT.md` | contrato de infraestructura paper local B6 v1: incrementos, broker, riesgo, forced-flat, kill switch, checkpoint, reconciliación y escenarios | acto USER B6 paper local 2026-07-22 + cierre B5/B5.1 | Track B B6 paper local | rentabilidad/estrategias económicas/VALIDATION/TEST/OOS/testnet/live | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../configs/track_b/b6_paper_v1.0.json` | espejo machine-readable congelado B6 paper v1: identidad, modo, broker, riesgo, kill switch, reconciliación y escenarios | contrato B6 + acto USER | validar/ejecutar paper local | red/testnet/live/órdenes reales/dinero real | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/track_b_b6_paper.schema.json` | schema cerrado fail-closed del config B6 paper v1 | contrato/config B6 | validar freeze B6 | parámetros alternos | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json` | evidencia machine-readable del end-to-end B6.3 (10 escenarios, hashes deterministas) | runner B6.3 + acto USER | verificar cierre B6 paper | rentabilidad/OOS/testnet/live | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `gates/b6/decisions/B6_PAPER_LOCAL_V1_CLOSEOUT_2026-07-22.md` | dictamen de cierre B6 paper local COMPLETE; testnet bloqueado; sin rentabilidad | evidencia B6.3 + acto USER | decisión de cierre y alcance siguiente | testnet/live/dinero real | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b6_foundation.py` | guard offline focal B6.1 (replay, reloj, broker, portfolio, journal, artefactos) | contrato/config/schema B6 | cambio B6.1 | red/economía | ninguno | ACTIVE_RULES | 2026-07-22 |
| `../tests/test_b6_risk_reconciliation.py` | guard offline focal B6.2 (riesgo, kill switch, checkpoint, reconciliación, recuperación) | contrato/config/schema B6 | cambio B6.2 | red/economía | ninguno | ACTIVE_RULES | 2026-07-22 |
| `../tests/test_b6_replay_e2e.py` | guard offline focal B6.3 (10 escenarios y evidencia) | contrato B6 + evidencia | cambio B6.3 | red/economía | ninguno | ACTIVE_RULES | 2026-07-22 |
| `audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.json` | dictamen machine-readable final B6 y release candidate paper local | auditoría independiente final + mandato USER 2026-07-22 | aprobar/revisar release B6 | rentabilidad/testnet/live | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.md` | revisión adversarial, hallazgos corregidos y frontera de seguridad B6 | audit JSON + evidencia/tests | revisar cierre final B6 | autorización de capital | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-22 |
| `releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md` | alcance y exclusiones de v0.1.0-paper-local | auditoría final B6 + cierre B5/B5.1 | revisar release candidate | tag/merge/autorización posterior | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../schemas/b6_final_independent_audit.schema.json` | schema fail-closed del dictamen final B6 | audit JSON + mandato USER | validar auditoría final | extensiones implícitas | ninguno | ACTIVE_CANONICAL | 2026-07-22 |
| `../tests/test_b6_final_independent_audit.py` | guards focales de auditoría, aislamiento, OID históricos y coherencia de release | auditoría/schema/release/contrato B6 | cambio del cierre final B6 | red/economía/OOS | ninguno | ACTIVE_RULES | 2026-07-22 |
| `gates/g2/README.md` | proceso G2 | state machine | cualquier tarea G2 | freeze/autorización G3 | prereg README | ACTIVE_CANONICAL | 2026-07-14 |
| `gates/g2/G2_READINESS.md` | preparación/límites | evidencia+ledger+D-23…30+actos G2/G3 | trabajo G3 | resultados/G4 | readiness brief | ACTIVE_CANONICAL | 2026-07-14 |
| `gates/g2/G2_DECISION_PACKET.md` | alternativas y protocolo O-06…14 | usuario | auditar ratificación G2 | freeze | paquete anterior | ACTIVE_CANONICAL | 2026-07-14 |
| `gates/g2/frozen/G2_PREREGISTRATION_v1.0.md` | protocolo G2 inmutable | ratificación+freeze USER+SHA-256 | G2/G3 | resultados/autorización G3 | template/candidate | FROZEN_CANONICAL | 2026-07-14 |
| `gates/g2/G2_PREREGISTRATION_STATUS.json` | estado machine-readable | schema 1.2 | validar gate | narrativa | JSON anterior | ACTIVE_CANONICAL | 2026-07-14 |
| `gates/g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT.md` | draft v2 autosuficiente preservado | acto USER transición | linaje draft→frozen | autoridad vigente/resultados | ninguno | DRAFT_CANDIDATE | 2026-07-16 |
| `gates/g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT_STATUS.json` | snapshot machine-readable del draft | validator v2 | verificar linaje | estado vigente de trial | ninguno | ACTIVE_CANDIDATE_STATUS | 2026-07-16 |
| `gates/g2/candidates/v2/G2_V2_SHORTFALL_DECISION_PACKET.md` | evidencia y propuesta 3/6/12 bps | fuentes primarias/oficiales | auditar D-34 | autorización de trial | ninguno | CANDIDATE_PACKET | 2026-07-16 |
| `gates/g2/candidates/v2/G2_V2_DRAFT_TO_FROZEN_DIFF.md` | diferencias exactas draft→frozen | D-34 + hashes | auditar transición v2 | resultados/audit independiente | ninguno | ACTIVE_LINEAGE_RECORD | 2026-07-16 |
| `gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md` | acto humano que resuelve O-21 | USER | verificar autoridad v2 | trial/auditoría aprobada | ninguno | HUMAN_RATIFICATION_RECORD | 2026-07-16 |
| `gates/g2/frozen/G2_PREREGISTRATION_v2.0.md` | protocolo v2.0 inmutable | D-34 + USER + SHA-256 | auditar v2 | resultados/autorización trial | draft v2 | FROZEN_CANONICAL | 2026-07-16 |
| `gates/g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json` | estado/hashes v2 machine-readable | validator v2 | validar freeze | autoridad de trial | draft status | ACTIVE_FROZEN_STATUS | 2026-07-16 |
| `gates/g2/freezes/G2_V2_FREEZE_2026-07-16.md` | cadena técnica del freeze v2 | USER + hashes | verificar freeze | pretrial freeze/audit | ninguno | HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD | 2026-07-16 |
| `gates/g2/candidates/v2.1/G2_PREREGISTRATION_v2.1.md` | protocolo causal v2.1 completo | D-35 + USER | implementación/freeze/audit v2.1 | resultados | v2.0 no se edita | HUMAN_RATIFIED_CANDIDATE | 2026-07-16 |
| `gates/g2/candidates/v2.1/G2_PREREGISTRATION_v2.1_STATUS.json` | estado candidato v2.1 | validator v2.1 | gate/status | resultados | ninguno | ACTIVE_CANDIDATE_STATUS | 2026-07-16 |
| `gates/g2/candidates/v2.1/G2_V2_0_TO_V2_1_CHANGELOG.md` | linaje v2.0→v2.1 | D-35/audit v2.0 | auditar cambios | autoridad económica nueva | ninguno | ACTIVE_LINEAGE_RECORD | 2026-07-16 |
| `gates/g2/candidates/v2.1/G2_V2_1_REQUIREMENT_IMPLEMENTATION_MAP.md` | requisito→código→prueba v2.1 | D-35 | trazabilidad | verdict independiente | ninguno | ACTIVE_TRACEABILITY_RECORD | 2026-07-16 |
| `gates/g2/candidates/v2.1/G2_V2_1_AUDIT_FINDINGS_RESOLUTION.md` | resolución de 12 hallazgos v2.0 | audit v2.0 + D-35 | auditoría v2.1 | PASS anticipado | ninguno | ACTIVE_REMEDIATION_RECORD | 2026-07-16 |
| `gates/g2/ratifications/G2_V2_1_RATIFICATION.md` | acto humano v2.1 | USER | verificar autoridad | resultado/trial ejecutado | ninguno | HUMAN_RATIFICATION_RECORD | 2026-07-16 |
| `gates/g2/frozen/G2_PREREGISTRATION_v2.1.md` | protocolo v2.1 inmutable | D-35 + USER + SHA-256 | audit/pretrial v2.1 | resultados | candidato v2.1 | FROZEN_CANONICAL | 2026-07-16 |
| `gates/g2/frozen/G2_PREREGISTRATION_v2.1_STATUS.json` | hashes/estado frozen v2.1 | validator v2.1 | gate/status | autorización trial | candidato status | ACTIVE_FROZEN_STATUS | 2026-07-16 |
| `gates/g2/freezes/G2_V2_1_FREEZE_REPORT.md` | cadena técnica freeze v2.1 | USER + D-35 | verificar hash/source/env | audit PASS | ninguno | HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD | 2026-07-16 |
| `audits/G2_V2_1_FREEZE_VALIDATION_REPORT.md` | validación interna pre-audit v2.1 | suites/validator | code review | independencia | ninguno | ACTIVE_VALIDATION_RECORD | 2026-07-16 |
| `audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND1.md` | primera auditoría fresh/read-only v2.1 FAIL | cuatro auditores | corregir/refreeze | PASS anticipado | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND2.md` | segunda auditoría fresh/read-only v2.1 FAIL | cuatro auditores | corregir/refreeze | PASS anticipado | ronda 1 | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND3.md` | tercera auditoría fresh/read-only v2.1 FAIL | cuatro auditores | corregir/refreeze | PASS anticipado | rondas 1–2 | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND4.md` | cuarta auditoría fresh/read-only v2.1 FAIL | cuatro auditores | corregir/refreeze | PASS anticipado | rondas 1–3 | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md` | certificación focal ronda 5 v2.1 PASS | certificación fresh/read-only + hashes + tests focales | verificar cierre R4/N=1 | resultados/trial | ronda 5 Codex inconclusa | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `gates/g3/G3_README.md` | superficie G3: índice/reproducción/readiness/cierre | autorización G3 + specs | trabajo G3 | señales/backtests/autorización G4 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g3/G3_ACQUISITION_CONTRACT.md` | fuentes/corte/almacenamiento/política Git de datos | DATA_CONTRACT + D-21/D-22 | adquisición G3 | credenciales/endpoints privados | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g3/G3_FIXTURES_CATALOG.md` | 35 casos sintéticos y cobertura de prueba | DATA_CONTRACT/TEST_STRATEGY | pruebas de datos | mercado real | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g3/G3_STATUS.json` | estado G3 machine-readable | validador check_g3_gate | validar gate | autorización de G4 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g3/closures/G3_CLOSURE_2026-07-15.md` | auditoría y cierre humano G3 | USER + evidencia de validación | verificar cierre G3 | autorización de G4 | ninguno | HUMAN_GATE_CLOSURE_RECORD | 2026-07-15 |
| `gates/g4/README.md` | superficie e índice G4 | autorización USER + D-31…33 | trabajo/auditoría G4 | G5/resultados de mercado | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_IMPLEMENTATION_CONTRACT.md` | arquitectura G4 implementada | specs + código/pruebas | backtester mecánico | DirectionModel/G5 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_RISK_DECISION_PACKET.md` | resumen normativo O-15…17 | D-31/D-32/D-33 | riesgo G4 | límites live | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_FIXTURES_CATALOG.md` | catálogo 60 fixtures/12 golden | fixtures + oráculos | pruebas G4 | datos reales | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_VALIDATION_REPORT.md` | evidencia final G4 | suites/validator/auditoría | verificar cierre | resultados económicos | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_LIMITATIONS.md` | fronteras y claims prohibidos | gate USER | interpretar alcance | autorización G5 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/G4_STATUS.json` | estado G4 machine-readable | validador + acto USER | validar gate | narrativa | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g4/closures/G4_CLOSURE_2026-07-15.md` | auditoría y cierre humano G4 | USER + evidencia final | verificar cierre G4 | autorización G5 | ninguno | HUMAN_GATE_CLOSURE_RECORD | 2026-07-15 |
| `gates/g5/README.md` | superficie e índice G5 | autorización USER + frozen G2 | trabajo/auditoría G5 | resultados de mercado/cierre G5 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_EVALUATION_CONTRACT.md` | requisitos G5-001…G5-012 | frozen G2 + D-23…33 | evaluación preinscrita | resultados/autorización G6 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_PROTOCOL_IMPLEMENTATION_MAP.md` | trazabilidad frozen→código→prueba | frozen G2 + contrato G5 | auditar implementación | interpretaciones nuevas | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_PARTITION_LOCK_REPORT.md` | split real 60/20/20 y candado | frozen §10 + D-28 | verificar particiones | precios/retornos | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_PRETRIAL_VALIDATION_REPORT.md` | evidencia pretrial sintética | suite + validadores | verificar readiness | datos reales | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_SELECTION_TRIAL_REPORT.md` | bloqueo formal pre-trial (N=1 intacto) | preflight fail-closed | entender el bloqueo | resultados económicos | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_RESULTS_SUMMARY.md` | ausencia declarada de resultados | reporte de bloqueo | verificar no-resultados | métricas de mercado | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_LIMITATIONS.md` | limitaciones y trabajo futuro | contrato G5 + cierres | interpretar alcance | degradación de fallos | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/G5_STATUS.json` | estado G5 machine-readable | validador check_g5_gate | validar gate | autorización de G6 | ninguno | ACTIVE_CANONICAL | 2026-07-15 |
| `gates/g5/authorizations/G5_AUTHORIZATION_2026-07-15.md` | acto humano que abre G5 | USER 2026-07-15 | verificar autoridad | cierre/resultados | ninguno | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-15 |
| `gates/g5/authorizations/G5_V1_TO_V2_AUTHORIZATION_2026-07-16.md` | acto de transición limitado | USER 2026-07-16 | verificar alcance v1→v2 | ratificación shortfall/trial | ninguno | HUMAN_TRANSITION_AUTHORIZATION_RECORD | 2026-07-16 |
| `gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json` | acto USER que autoriza ciclo completo v2.1 | USER 2026-07-16 | verificar autorización trial | validation/test/G6/testnet/live | ninguno | HUMAN_TRIAL_AUTHORIZATION_RECORD | 2026-07-16 |
| `gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json` | pretrial freeze v2.1 machine-readable | verifier de readiness v2.1 | verificar pines pre-N=1 | resultados/segundo trial | ninguno | ACTIVE_PRETRIAL_FREEZE | 2026-07-16 |
| `gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_VALIDATION_REPORT.json` | validación previa al trial v2.1 | suite + validator + hashes | verificar readiness | datos de validation/test | ninguno | ACTIVE_VALIDATION_RECORD | 2026-07-16 |
| `gates/g5/runtime_v2_1/control.json` | control atómico state machine + TrialRegistry v2.1 | cadena hash + verificadores runtime | verificar exact-once/N=1 | edición manual | ninguno | ACTIVE_RUNTIME_CONTROL | 2026-07-16 |
| `gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json` | cierre G5 con clasificación INCONCLUSIVE | USER + protocolo congelado + auditoría post-resultado | verificar cierre/linaje | apertura de G6 | ninguno | ACTIVE_CLOSURE_RECORD | 2026-07-16 |
| `audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json` | auditoría focal post-resultado del trial único | revisión exact-once/hashes/costos/clasificación | verificar validez del resultado | rerun/tuning | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `gates/g6/G6_PREREGISTRATION_DRAFT.md` | preregistro G6 en borrador (18 puntos) | ROADMAP §G6 + D-27/D-28 + cierre G5 | diseñar/ratificar G6 | ejecución/implementación/aperturas | ninguno | G6_DRAFT_READY_FOR_HUMAN_RATIFICATION | 2026-07-16 |
| `gates/g6/G6_STATUS.json` | estado G6 machine-readable | draft + linaje G5 por hash | validar gate G6 | autorización G6/G7 | ninguno | ACTIVE_DRAFT_STATUS | 2026-07-16 |
| `gates/g6/G6_DECISION_PACKET.md` | decisiones humanas abiertas O-22…O-26 | usuario | ratificar G6 | resolución por defecto | ninguno | ACTIVE_DECISION_PACKET | 2026-07-16 |
| `gates/g6/G6_REQUIREMENT_TEST_MAP.json` | trazabilidad requisito→decisión→config→prueba futura | draft G6 | auditar completitud del preregistro | afirmar implementación | ninguno | PREREGISTERED_ONLY | 2026-07-16 |
| `gates/g6/ratifications/G6_RATIFICATION_2026-07-16.md` | acto USER que resuelve O-22…O-26 (D-36…D-40) | USER 2026-07-16 | verificar autoridad G6 | ejecución/aperturas/G7 | ninguno | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-16 |
| `gates/g6/frozen/G6_PREREGISTRATION_v1.0.md` | contrato G6 v1.0 (linaje inmutable; FAIL G6A-M01) | D-36…D-40 + SHA-256 | linaje/auditoría | uso como contrato vigente | draft G6 | FROZEN_LINEAGE | 2026-07-16 |
| `gates/g6/frozen/G6_PREREGISTRATION_v1.1.md` | contrato G6 vigente v1.1 alineado con D-40 | enmienda USER + D-36…D-40 + SHA-256 | auditoría/implementación futura G6 | resultados | v1.0 | FROZEN_CANONICAL | 2026-07-16 |
| `gates/g6/G6_V1_1_AMENDMENT_2026-07-16.md` | enmienda autorizada v1.0→v1.1 (G6A-M01) | USER + D-40 | verificar corrección limitada | cambios científicos | ninguno | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-16 |
| `gates/g6/G6_V1_0_TO_V1_1_CHANGELOG.md` | diff exacto v1.0→v1.1 | enmienda | auditar alcance del cambio | contenido nuevo | ninguno | ACTIVE_LINEAGE_RECORD_G6 | 2026-07-16 |
| `audits/G6_FROZEN_INDEPENDENT_AUDIT.md` | auditoría independiente FAIL del freeze G6 v1.0 | auditoría focal read-only | verificar hallazgos/remediación | correcciones automáticas | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G6_V1_1_INDEPENDENT_AUDIT.md` | auditoría independiente PASS del contrato G6 v1.1 | auditoría focal read-only + diff v1.0→v1.1 | verificar resolución G6A-M01 | autorización/implementación | FAIL v1.0 | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `gates/g6/G6_IMPLEMENTATION.md` | módulos del motor G6 y decisiones técnicas restrictivas | contrato v1.1 + pruebas sintéticas | auditar implementación | ejecución real/autorización | ninguno | ACTIVE_CANONICAL | 2026-07-16 |
| `audits/G6_ENGINE_INDEPENDENT_AUDIT.md` | auditoría FAIL del motor G6 (G6E-M01/m01) | auditoría focal read-only + sonda adversarial | verificar hallazgos del motor | correcciones automáticas | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G6_ENGINE_CORRECTION_REAUDIT.md` | reauditoría PASS del motor corregido | 24 sondas + suite completa + validator | certificar motor pre-autorización | autorización/ejecución | FAIL previo | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G6_D35_FINAL_REAUDIT.md` | reauditoría PASS de la semántica causal D-35 ilimitada (cierra G6P-M01) | 22 sondas + suite completa + equivalencia v2.1 | certificar Fase A pre-corrida | autorización/ejecución | FAIL G6P-M01 | ACTIVE_AUDIT_RECORD | 2026-07-17 |
| `gates/g6/prerun/G6_VALIDATION_RUN_AUTHORIZATION_2026-07-17.json` | acto USER de la corrida única validation | USER 2026-07-17 | verificar autorización del run | test/G7/rerun | ninguno | HUMAN_GATE_AUTHORIZATION_RECORD | 2026-07-17 |
| `gates/g6/prerun/G6_VALIDATION_PRERUN_FREEZE.json` | freeze operativo pre-run (pines/entradas/reglas) | pre-run + hashes congelados | reproducir la corrida | segunda corrida | ninguno | ACTIVE_PRETRIAL_FREEZE | 2026-07-17 |
| `gates/g6/runtime/control.json` | runtime hash-encadenado de la corrida G6 | máquina de estados congelada | verificar cierre/presupuestos | edición manual | ninguno | ACTIVE_RUNTIME_CONTROL | 2026-07-17 |
| `audits/G6_VALIDATION_RUN_POST_AUDIT.md` | auditoría post-run: cierre NON_EVALUABLE disputado (G6R-M01) | revisión focal + recuento D-35 | decidir disposición del gate | correcciones automáticas/rerun | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-17 |
| `gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md` | cierre v1 no ejecutable | auditoría+USER | linaje v1/N=1 | resultado experimental | ninguno | ACTIVE_CLOSURE_RECORD | 2026-07-16 |
| `gates/g5/v1/G5_V1_EXECUTABILITY_STATUS.json` | estado v1 machine-readable | validator v2 | comprobar hash/N=1 | v2 | ninguno | ACTIVE_CLOSURE_STATUS | 2026-07-16 |
| `audits/G5_PR6_PR7_INDEPENDENT_AUDIT.md` | auditoría de PR #6/#7 | evidencia/código/tests | revisar transición | aprobación independiente v2 | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G5_V2_CANDIDATE_FINAL_ADVERSARIAL_AUDIT.md` | auditoría final interna v2 | diff/config/tests/Git | revisar candidata | independencia post-freeze | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `audits/G2_V2_FREEZE_VALIDATION_REPORT.md` | validación interna post-freeze | tests/validators/hashes | preparar auditoría independiente | aprobación independiente/trial | ninguno | ACTIVE_VALIDATION_RECORD | 2026-07-16 |
| `audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md` | auditoría científica/ejecutable independiente v2 | fresh-context auditors + evidencia | verificar cierre FAIL/N=1 | resultados/trial | ninguno | ACTIVE_AUDIT_RECORD | 2026-07-16 |
| `evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md` | evidencia limitada | atestación fechada | D-21/venue | elegibilidad jurídica | ninguno | ACTIVE_CANONICAL | 2026-07-14 |
| `references/BIBLIOGRAPHY.md` | bibliografía anotada | references.bib | fuentes | cobertura total | 03_BIBLIOGRAPHY | ACTIVE_CANONICAL | 2026-07-14 |
| `references/READING_LEDGER.md` | cobertura real | notas/manifests | atribución | bibliografía completa | ledger anterior | ACTIVE_CANONICAL | 2026-07-14 |
| `workflows/CHANGE_PROTOCOL.md` | cambio científico/spec | AGENTS/ADR | cambios normativos | autorización | procedimientos dispersos | ACTIVE_CANONICAL | 2026-07-14 |
| `workflows/EXECUTION_PLAN_TEMPLATE.md` | plan complejo | workflow | multitarea | plan activo | handoffs | ACTIVE_CANONICAL | 2026-07-14 |
| `workflows/CODE_REVIEW_CHECKLIST.md` | pre-commit | AGENTS/specs | antes de commit | aprobación/merge | checklists históricos | ACTIVE_CANONICAL | 2026-07-14 |

## Rutas de lectura

- **Continuidad operativa actual (Track B, principal):** `core/CURRENT_STATE.md` → `specs/INTRADAY_B5_C06_CONTRACT.md` → `gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md` → `roadmap/INTRADAY_AUTOMATION_ROADMAP.md`; C01/C02/C03/C04/C05 permanecen preservados en sus contratos/evidencias propios.
- **Nuevo agente:** `../AGENTS.md` → `core/CURRENT_STATE.md` → documento de routing.
- **Investigación estadística (Track A, histórico):** `core/OPEN_DECISIONS.md` → `theory/RESEARCH_METHODS.md` → `theory/EVIDENCE_MAP.md`.
- **Implementación de datos futura (Track A, histórico):** `core/CURRENT_STATE.md` → `specs/DATA_CONTRACT.md` → `theory/DOMAIN_MODEL.md` → `specs/TEST_STRATEGY.md`.
- **Backtester G4 (Track A, histórico):** `gates/g4/README.md` → `specs/BACKTEST_CONTRACT.md` → costos → riesgo → test strategy.
- **Transición G5 v1→v2 (Track A, histórico):** `gates/g5/README.md` → cierre `gates/g5/v1/` → linaje `gates/g2/candidates/v2/` → ratificación → frozen v2 → auditoría independiente.
- **Revisión adversarial:** `workflows/CODE_REVIEW_CHECKLIST.md` → specs afectadas → evidencia → diff/tests.
- **Decisión de gate (Track A, histórico):** `core/CURRENT_STATE.md` (snapshot) → `tracks/TRACK_A_TSMOM_STATUS.md` → `core/ROADMAP.md` (histórico Track A). No define el siguiente paso global.

## Archivo

`archive/` se consulta solo para linaje explícito. Sus documentos no son autoridad y no forman parte de ninguna ruta normal.
