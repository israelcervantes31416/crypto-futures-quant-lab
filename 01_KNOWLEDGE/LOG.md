---
id: knowledge-log
type: log
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-31
sources: []
related: ["01_KNOWLEDGE/INDEX.md"]
tags: ["log", "entrypoint"]
aliases: ["Knowledge Log"]
---

# Log de conocimiento

Registro append-only. Las entradas nuevas se añaden al final.

## [2026-07-28] foundation | Obsidian LLM Wiki foundation created

- Rama: `tooling/obsidian-knowledge-foundation`.
- Commit base: `868f20848f124e26c740b1cdad17ccf04191f129`.
- Documentos fuente: los ocho archivos enumerados en
  [`SOURCE_REGISTRY.md`](10_sources/SOURCE_REGISTRY.md).
- Páginas creadas: portal de workspace y 30 páginas bajo `01_KNOWLEDGE/`.
- Conflicto registrado: `CONFLICT-BIB-001`, estado `OPEN`.
- Validación ejecutada: `python scripts/validate_knowledge.py` — PASS inicial,
  34 páginas derivadas.

## [2026-07-28] lint | Foundation validation completed

- `validate_knowledge.py`: PASS, 35 páginas derivadas.
- `git diff --check`: PASS.
- `.obsidian/`: ignorado por `.gitignore`; Codex no escribió su configuración.
  `workspace.json` cambió concurrentemente por un proceso local y se conservó.
- Rutas canónicas/operativas: sin movimientos ni cambios detectados.

## [2026-07-29] gate | Allowlist canónica de Python reparada

- Rama: `maintenance/knowledge-validator-allowlist`; PR #75; merge `69e3491`.
- Causa: `scripts/validate_knowledge.py` entró en PR #74 sin registrarse en
  `EXPECTED_PYTHON_FILES`, único motivo de FAIL en `--mode repo`.
- Resultado: `validate_research.py --mode repo` PASS; sin tocar decisiones,
  gates ni superficie económica.

## [2026-07-29] mission | Misión intradía integrada, no ejecutada

- Rama: `docs/mission-intraday-alpha-discovery`; commit base `69e3491`;
  commit `d1a5fd4`; PR #76.
- Canon: [`docs/NEXT_MISSION.md`](../docs/NEXT_MISSION.md) pasa a
  `ECONOMIC_MISSION_MANDATED_NOT_STARTED` y enruta el mandato USER
  [`docs/missions/INTRADAY_ALPHA_DISCOVERY.md`](../docs/missions/INTRADAY_ALPHA_DISCOVERY.md).
- Consumidores actualizados por enlace: `docs/CURRENT_STATE.md`,
  `docs/DOCS_INDEX.md`, `docs/START_HERE.md`, `AGENTS.md`, `CLAUDE.md`.
- Wiki derivada actualizada: `INDEX.md`, `40_research/RESEARCH_INDEX.md`,
  `20_wiki/authority/CURRENT_PROJECT_STATE.md`.
- Ejecución económica: no iniciada. Ninguna fase de la misión se ejecutó y
  VALIDATION/TEST no se abrieron.
- Validación: `validate_research.py --mode repo` PASS;
  `unittest tests.test_canonical_docs` OK; `validate_knowledge.py` PASS;
  `git diff --check` limpio.

## [2026-07-29] research | B25 reproducido con diferencias explicadas

- Rama: `research/b25-reproduction`; commit base `4d8b37e`.
- Unidad: FASE 2 de la misión intradía, sólo preflight y reproducción.
- Resultado: `B25_REPRODUCED_WITH_EXPLAINED_DIFFERENCES`. Dos corridas
  independientes; una única diferencia en todo el payload: `protocol_sha256`.
- Diferencia 1: el digest del freeze cubre `created_utc`, así que cambia entre
  corridas; por contenido el protocolo es idéntico.
- Diferencia 2: `b25engine/replay.py` en `main` no es el archivo congelado
  (commit `a41c584`, `fix(b26)`); se restauró desde el baseline `d642cb2`. Las
  otras 20 fuentes económicas coinciden con `main`.
- Efecto económico del drift: no medido; pertenece a la atribución B25→B26.
- Evidencia: [`docs/gates/b25/reproduction/`](../docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md);
  página derivada [`40_research/B25_REPRODUCTION.md`](40_research/B25_REPRODUCTION.md).
- Integridad: freeze externo, `B25_PROTOCOL_FREEZE.json` y
  `B25_TRAIN_RESULT.json` sin cambios; VALIDATION/TEST no se abrieron.

## [2026-07-29] research | Atribución de semánticas terminales B25 vs B26

- Rama: `research/b25-b26-terminal-attribution`; commit base `d32441a`.
- Único factor manipulado: `b25engine/replay.py` congelado vs HEAD (`a41c584`).
  Mismo dataset, folds, features, configuración, costos y driver.
- `FOLD_ISOLATED`: Δ = 0 en trades, gross, fees, slippage, funding, costos, net,
  PF, turnover, drawdown, folds positivos y mediana. Sólo cambia contabilidad de
  intents no ejecutables y la etiqueta `TERMINAL_FORCED_FLAT`.
- Capital continuo: −3 trades, gross −17.77, net −15.14, PF −0.0012, mediana
  +5.63, error de estimación de costo −81 %.
- Gate: un criterio cambia de valor y ya fallaba; cero flips PASS/FAIL;
  `B25_TRAIN_NO_PASS` en ambos brazos.
- Recomendación registrada: **aislar el cambio en B26**; ejecutarlo requiere
  autorización humana porque toca una baseline preservada.
- Evidencia: [`B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md`](../docs/gates/b25/reproduction/B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md);
  página derivada [`40_research/B25_B26_TERMINAL_SEMANTICS.md`](40_research/B25_B26_TERMINAL_SEMANTICS.md).
- Sin refactor, sin cambio de hashes y sin abrir VALIDATION/TEST.

## [2026-07-29] decision | Frontera de reproducibilidad restaurada

- Autorización USER sobre la recomendación de la atribución. PRs #79 (aislamiento),
  #80 (identidad y guards) y #81 (evidencia); commit base `b07f337`.
- `b25engine/replay.py` restaurado byte a byte al freeze `7cd67e29…`; drift del
  inventario congelado vacío.
- `b26engine/replay.py` aloja el `run_replay` de `a41c584` verbatim
  (`9b9c3e39…`), con tipos compartidos del módulo congelado.
- Identidad del protocolo separada de `created_utc`: digest de contenido
  `bebeb1b8…` idéntico entre freeze almacenado y protocolo recomputado.
- Guards: `check_frozen_b25_sources` en el gate canónico (control negativo
  ejecutado) y `tests/test_frozen_sources.py` con 12 casos.
- Verificado: B25 reproduce sus cifras canónicas con una sola diferencia
  (`protocol_sha256`); evidencia terminal de B25 y B26 con hashes intactos; 62
  tests B26 y 58 B25 en verde; VALIDATION y TEST siguen sellados.
- Consecuencia declarada: `aggregate_code_hash()` de B26 cambia porque el código
  se movió de paquete; no se tocó `b26engine/protocol.py` ni evidencia terminal.
- Evidencia: [`B25_REPRODUCIBILITY_BOUNDARY_2026-07-29.md`](../docs/gates/b25/reproduction/B25_REPRODUCIBILITY_BOUNDARY_2026-07-29.md).

## [2026-07-29] research | Atribución económica B25 → B26 completada

- FASE 3 de `INTRADAY_ALPHA_DISCOVERY`, sólo `WARMUP+TRAIN`.
- B25 y B26 recomputados con coincidencia terminal exacta; controles duplicados
  con Δ cero y ledgers idénticos antes de cada contraste.
- Endpoint B26−B25: gross −1 731.639377, costo total −1 180.534363 y net
  **−551.105014 USDT**. El ahorro de costos no compensó la pérdida de borde.
- Mayor daño aislado: router aprendido, −581.074045 USDT. Útiles de forma
  aislada: promedio estructural +421.624684 y E1 +123.513937.
- PBO 0.142857; DSR de C4 ≈ 0; Reality Check p=0.542; SPA p=0.0305 no valida
  al C4 negativo ni autoriza seleccionar H48 retrospectivamente.
- Resultado: `B25_B26_ATTRIBUTION_COMPLETE`; sin promoción, sleeves, modelos
  nuevos ni apertura de VALIDATION/TEST/OOS.
- Evidencia:
  [`B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](../docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md);
  página derivada
  [`40_research/B25_B26_ECONOMIC_ATTRIBUTION.md`](40_research/B25_B26_ECONOMIC_ATTRIBUTION.md).

## [2026-07-29] mission | B27: fundación prospectiva construida, colección bloqueada

- Rama: `research/b27-prospective-quarter-hour-foundation`; commit base `946dc22`.
- Mandato USER:
  [`docs/missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md`](../docs/missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md).
- Preregistración congelada antes de cualquier cómputo económico: SHA-256
  `89f72e2a807df1362254e399692ce2b8e25e99256c7641b2012b3a98df47545c`.
- Auditoría del colector sobre su registro durable: `bookTicker`, `depth`,
  `openInterest` y `premiumIndex` usables con ambos relojes; `aggTrade`,
  `markPriceUpdate` y `forceOrder` **ausentes** pese a estar suscritos. Puerta de
  cobertura: `FAIL` por `aggTrade`. No se modificó el colector.
- Implementación: paquete `b27flow` sin red, credenciales ni órdenes, más 33
  pruebas focales en `tests/test_b27_prospective_foundation.py`.
- Confirmación prospectiva 2026-08-28T04:00Z → 2026-09-25T04:00Z sellada e
  intacta, con fallo cerrado en el lector.
- Estado: `B27_PROSPECTIVE_FOUNDATION_READY_WITH_RESERVATIONS`. Verificación
  independiente de Codex pendiente; nada promovido a canon.
- Evidencia: [`docs/gates/b27/`](../docs/gates/b27/B27_IMPLEMENTATION_REPORT_2026-07-29.md);
  página derivada [`40_research/B27_PROSPECTIVE_FOUNDATION.md`](40_research/B27_PROSPECTIVE_FOUNDATION.md).

## [2026-07-30] mission | B27.1: colector reparado, alpha no probada

- Rama:
esearch/b27-1-order-flow-sprint; base 3ce6fc6.
- Causa real de los streams ausentes: la superficie WebSocket de este entorno no
  entrega ggTrade, markPriceUpdate ni orceOrder; cuatro construcciones de
  suscripcion dieron el mismo resultado y un stream unico de trades dio 0 eventos.
- Correccion: poller publico /fapi/v1/aggTrades cada 1 s con dedup por id y
  huecos durables, mas medicion de deriva de reloj. Sonda de 8 min: 16 313 trades
  persistidos, 0 huecos, 0 errores REST.
- Estimador de flujo verificado contra el registro propio: OFI -0.5381 vs -0.5380.
- Economia: V1 net -21.15, V2 -9.23, V3 -14.14 USDT sobre 100 eventos de un dia;
  mejor gross +0.73 bps/trade contra 13 bps de costo. Ningun piso de promocion.
- Shadow no activado; Demo no alcanzable. Sin NO_PASS economico: muestra
  insuficiente para refutar el mecanismo.
- Evidencia: [docs/gates/b27/B27_1_ORDER_FLOW_SPRINT_2026-07-30.md](../docs/gates/b27/B27_1_ORDER_FLOW_SPRINT_2026-07-30.md).

## [2026-07-30] mission | B27.2: shadow prospectivo congelado en marcha

- Rama:
esearch/b27-2-prospective-shadow; base 1473d03.
- Candidatos congelados en docs/gates/b27/B27_2_FROZEN_CANDIDATES.json
  (SHA-256 12655b2bdb4da8737f6b4bf2ce66e2586bf34d64db3d7caada6b639bba01a00b),
  con las formulas y umbrales del piloto B27.1 sin retuning.
- Colector reiniciado desde main; una sola instancia escritora con el poller
  publico de trades agregados.
- Shadow durable y restart-safe: 27flow/prospective.py, journal, snapshots y
  ledger append-only con fsync, atribucion del horizonte de 4 h por union de
  snapshots 16 bordes despues, cero ordenes y cero llamadas autenticadas.
- Muestra minima congelada: 72 h operativas y 1 000 eventos validos; sin
  evaluacion ni promocion antes de alcanzarla.
- Operacion: python -m b27flow status y, al completar la muestra,
  python -m b27flow decide.
- Estado: B27_2_PROSPECTIVE_SHADOW_RUNNING. Demo bloqueado.

## [2026-07-30] mission | B27.2R: reparación de integridad prospectiva

- Autoridad: mandato USER
  [`docs/missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md`](../docs/missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md).
- El shadow pre-reparación no puede probar época, causalidad en milisegundos,
  reconciliación ni escritor real; no es evidencia promocionable y se preserva
  completo en cuarentena sin editar JSONL.
- La reparación añade época inmutable, backfill acotado, estados explícitos de
  salida, autoridad JSONL estricta, reconciliación económica recomputada,
  cobertura consecutiva, conteo único, supervisión de proceso y decisión
  terminal exactamente una.
- V1/V2/V3 y sus costos siguen congelados. Demo, órdenes, credenciales,
  VALIDATION, TEST y OOS permanecen bloqueados.
- Evidencia focal: `tests/test_b27_2r_integrity.py` y
  `tests/test_b27_2_prospective_shadow.py`. Estado vivo:
  `python -m b27flow status`.

## [2026-07-30] research | B28: tres familias sin PASS económico

- Sólo WARMUP+TRAIN público 2019-09→2024-12; BTC/ETH/BNB/SOL, siete folds
  expanding purgados, next-open→4h y costos taker explícitos.
- H principal: gross −33.40, net +134.58 por funding favorable; falla gross,
  concentración y muestra.
- S principal: gross +20.16, net −389.96, adverso −592.50 y PF 0.9074.
- L principal: gross −815.95, net −1,533.52, adverso −1,886.46 y DD 2,020.60.
- Resultado `B28_ECONOMIC_NO_PASS`; sin freeze, shadow, Demo, credenciales ni
  órdenes. B27.2R no se tocó ni se usó para selección.
- Evidencia: [`B28_HISTORICAL_RESULT.json`](../docs/evidence/B28_HISTORICAL_RESULT.json).

## [2026-07-30] research | B29: mecanismo event-level sin PASS transversal

- Fuente: 280,466,704 aggTrades Binance spot/USD-M, BTC/ETH, 42 días UTC
  régimen-balanceados y reloj causal 5 s; cero uso de outcomes B27.2R o
  splits sellados.
- Arquitectura única: Hawkes marcado estable → filtro Student-t de seis
  estados → CUSUM → posterior económico → stopping causal 2–8h.
- Fixed 8h: net +19.44, adverso +18.49 y ambos símbolos positivos, pero 27
  trades frente al mínimo 30.
- Stopping final: 32 trades, gross +12.08, net +7.89, adverso +6.85, PF 1.78
  y DD 2.72; BTC −3.90 al remover ETH.
- Resultado `B29_ECONOMIC_NO_PASS`; sin freeze, shadow, Demo, credenciales ni
  órdenes. Evidencia:
  [`B29_HISTORICAL_RESULT.json`](../docs/evidence/B29_HISTORICAL_RESULT.json).

## [2026-07-30] research | B30: la escala se predice, la deriva no se demuestra

- Fuente: panel event-level B29 `b29_event_5s_a4aa3c39ed7fa465` leído sólo de
  lectura; 20,244 decisiones causales en rejilla de 5 min, horizonte primario 8h
  fijado de antemano por geometría de costos. Sin splits sellados ni outcomes
  B27.2R.
- Cronología anidada: parámetros en meses previos, selección de componentes en
  2026-03/04, evaluación económica única en 2026-05/06/07. 36 diseños se
  puntuaron en selección, así que esas economías están seleccionadas.
- Escala: `R²` fuera de muestra 0.62–0.66 en varianza realizada futura;
  cobertura 50%=0.549 y 90%=0.939 en evaluación.
- Teorema de paro opcional: una política de barreras sobre un martingala tiene
  esperanza bruta cero, así que un pronóstico de volatilidad no puede pagar por
  sí mismo; sólo puede condicionar asequibilidad, tamaño y barreras.
- Único canal de deriva vivo: momentum condicionado por volatilidad, −0.16 bps
  (t=−0.04) en estado tranquilo contra +46.75 bps (t=3.98) en estado activo, 8h.
- Rechazados: reversión de basis y de premium, funding carry, lead-lag
  spot-perpetuo y reversión tras choque de flujo (el precio continúa, +32.59 bps
  t=2.81). El borde aparente de premium es 100% sesgo direccional.
- Evaluación limpia: 45 trades, gross +6.543, net +0.694, adverso −0.705, PF
  1.046; incumple cuatro pisos predeclarados.
- Límite vinculante: 252 ventanas independientes de 8h disponibles contra ~1,166
  necesarias para t=2 contra 13 bps de costo.
- Resultado `B30_ECONOMIC_NO_PASS`; sin freeze, shadow, Demo, credenciales ni
  órdenes. Evidencia:
  [`B30_HISTORICAL_RESULT.json`](../docs/evidence/B30_HISTORICAL_RESULT.json) y
  [`B30_RESULT.md`](../docs/missions/B30_RESULT.md).

## [2026-07-30] research | B31: la dirección de B30 refutada; el costo es el muro

- Acelerador decisivo: el panel B24 WARMUP+TRAIN ya estaba en disco (40 símbolos,
  15m, 2019-09…2024-12, universo point-in-time). Ninguna campaña económica previa
  lo había usado para probar una hipótesis direccional intradía: da ~190,000
  ventanas independientes de 8h contra las 252 de B30.
- Panel de ejecución propio adquirido: klines 1m oficiales públicos de BTC/ETH,
  2020-01…2024-12, 2,630,880 minutos, cobertura 1.000, cero huecos, cada archivo
  verificado contra su CHECKSUM publicado.
- **B30 refutado con alta potencia.** El momentum condicionado por volatilidad es
  negativo: −13.70 bps (t=−4.03) a 4h en el decil superior de volatilidad, y
  −30.95 bps (t=−3.20) en el percentil 90. Los 42 días de B29/B30 se muestrearon
  por extremos de retorno mensual, lo que selecciona mecánicamente días con
  tendencia. El muestreo por extremos de régimen queda `REJECT_HARMFUL`.
- La recíproca (reversión a 4h del movimiento de 1h en volatilidad extrema) mide
  +27.77 bps (t=5.41) en BTC+ETH con fills al cierre de barra, es más fuerte en
  los símbolos más líquidos y sobrevive 30 minutos de retraso.
- **No sobrevive la ejecución real.** Con fills de un minuto, un minuto de
  latencia, stop duro con orden intrabar, flat diario obligatorio y costos
  escalados por volatilidad: bruto +20.81 bps contra 18.26 bps de costo, t=0.19.
- El muro es costo contra excursión: cosechar ~20 bps exige soportar −274 bps de
  excursión adversa media. El stop de 300 bps que protege 250 USDT se activa en
  34% de los trades y borra ~7 bps de los ~20. El borde bruto por cuartil de
  volatilidad dentro del gate es **no monótono** (+32.6, −6.5, +10.8, +63.7), así
  que la super-linealidad que justificaba la tesis no se sostiene.
- Los seis candidatos predeclarados tuvieron neto adverso negativo en selección;
  el congelado `dfb5cf0219b6a410…` falló confirmación 2024 (61 trades, net
  −7.197, adverso −28.477 USDT, PF 0.899). Confirmación consumida una vez y
  preservada antes de cualquier análisis.
- Hallazgo transversal: los fills instantáneos al precio de cierre de la barra de
  señal son la mayor fuente de borde ilusorio encontrada en el proyecto.
- Resultado `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`; sin freeze
  promovido, shadow, Demo, credenciales ni órdenes. Evidencia:
  [`B31_FINAL_RESULT.json`](../docs/evidence/B31_FINAL_RESULT.json) y
  [`B31_RESULT.md`](../docs/missions/B31_RESULT.md).

## [2026-07-31] research | B32: trend rentable en punto, no producto estable

- Opinión preregistrada: trend multiday de baja rotación como mecanismo
  primario, momentum cross-sectional como alternativa, relative value acotado
  y volatilidad sólo como filtro de riesgo.
- Sólo B24 WARMUP+TRAIN: DEVELOPMENT 2020–2022 y SELECTION 2023–2024; 1,600
  trials preservados, 636 survivors y diez finalistas en replay exacto.
- Mejor trend adverso: +16,057.34 USDT, PF 1.473, pero DD 8,194.13, ES diario
  801.56, 4/8 trimestres positivos y riesgo de ruina 19.1%.
- Mejor cross-sectional adverso: +13,704.77, PF 1.345, pero DD 5,335.55, ES
  626.13, 4/8 trimestres y ruin 14.7%. Relative value fue negativo.
- `eligible_count=0`; CONFIRMATION no fue adquirida ni abierta. Sin freeze,
  leverage, shadow, Demo, credenciales u órdenes.
- Resultado:
  [`B32_RESULT.md`](../docs/missions/B32_RESULT.md); evidencia externa
  hash-bound en
  [`B32_ARTIFACT_MANIFEST.json`](../docs/evidence/B32_ARTIFACT_MANIFEST.json).

## [2026-07-31] research | B33: artefacto NO_PASS emitido, autoridad exacta degradada

- La campaña histórica registró 18,930 objetos oficiales verificados, diez
  perpetuos USD-M y 481,824 barras de cinco minutos por símbolo.
- El estudio de mecanismo encontró que el desapalancamiento forzado rebota
  +25…+57 bps a 1–12h, pero el incremento mediano sobre condicionar sólo por
  precio fue 1.9…4.4 bps frente a 16 bps de viaje redondo adverso.
- Se emitió `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`: 2,664 trials,
  40 supervivientes, doce finalistas y `eligible_count=0`; CONFIRMATION quedó
  sin abrir.
- La auditoría adversarial de archivo reprodujo tres defectos materiales del
  replay: `latency_bars` no afecta la ejecución, los costos adversos se cargan
  dentro del fill y vuelven a restarse, y los controles nulos sólo sustituyen
  `entry` mientras conservan estado del candidato. Por ello el artefacto NO_PASS
  se preserva como hecho histórico, pero su autoridad económica exacta queda
  `INCONCLUSIVE_REPLAY_DEFECTS`.
- La inferioridad frente al control OHLCV y los fallos de multiplicidad y
  concentración siguen siendo evidencia negativa sugerente, no una medición
  económica exacta. No se repara ni reejecuta B33.

## [2026-08-20] maintenance | cierre documental del master y capa de navegación

- Alineada la capa derivada con el canon archivado: `CURRENT_PROJECT_STATE.md` y
  `RESEARCH_INDEX.md` afirmaban que el shadow público B27.2R seguía operando,
  cuando [`docs/CURRENT_STATE.md`](../docs/CURRENT_STATE.md) declara colector y
  shadow detenidos. Corregido en ambas páginas.
- Añadidos B27 (`NO_PASS`) y B33 (`INCONCLUSIVE_REPLAY_DEFECTS`) al
  [índice de campañas](20_wiki/campaigns/CAMPAIGN_INDEX.md); B27 al
  [registro `NO_PASS`](20_wiki/campaigns/NO_PASS_REGISTRY.md), con nota explícita
  de que B33 no es un NO_PASS definitivo y por eso no aparece en esa tabla.
- Nueva capa de navegación, sin mover ni renombrar páginas existentes:
  [mapa de contenido](MOC.md), [pipeline de investigación](20_wiki/RESEARCH_PIPELINE.md),
  [métodos](20_wiki/methods/RESEARCH_METHODS_INDEX.md),
  [backtesting](20_wiki/backtesting/BACKTESTING_INDEX.md),
  [validación estadística](20_wiki/validation/STATISTICAL_VALIDATION_INDEX.md),
  [capacidades preservadas](20_wiki/capabilities/PRESERVED_CAPABILITIES_INDEX.md)
  y [travesía de investigación](40_research/RESEARCH_JOURNEY.md).
- `00_HOME`: estado derivado actualizado al cierre archivado; guía de Obsidian
  corregida (la bóveda ya no está en OneDrive ni se llama `Trading/`); los seis
  documentos `PLAN_ONLY` de la migración llevan banner histórico sin alterar su
  contenido.
- Sin cambios científicos: ningún resultado, cifra, veredicto, freeze ni
  clasificación fue modificado. `profitable_strategy_demonstrated=false`.

## [2026-08-20] archive | canon definitivo de investigación y toolbox

- Recuperada genealógicamente la rama B23 cerrada fuera de `main`: causalidad
  next-open, nueve ledgers y evidencia TRAIN `B23_NO_PASS`. Dos fallos de test
  eran sólo CRLF/LF; los cinco pares JSON son semánticamente idénticos.
- Recuperada la rama B33 y su artefacto terminal local antes de archivarla. La
  auditoría adversarial reproduce latencia inoperante, doble costo y nulls
  contaminados; se preserva el NO_PASS emitido y se mantiene
  `INCONCLUSIVE_REPLAY_DEFECTS` como autoridad exacta.
- Creado `50_final_canon/` como router por mecanismo, clase de fallo, near-miss,
  capacidad, dataset, activos subutilizados, historia y procedencia.
- Estado final: `ARCHIVED_RESEARCH_AND_TOOLBOX_CANON`. No se abrió holdout, no
  se ejecutó investigación nueva y no se tocó dinero real/mainnet.

## [2026-08-20] archive maintenance | global prior-art gate

- Corregido el sucesor obsoleto `crypto-futures-autonomous-alpha`: el único frontier
  activo es `btc-futures-autonomous-alpha`.
- Instalado el gate global de recuperación/PREWORK en ambos contratos de agente.
- Sin cambios científicos: resultados, freezes, splits sellados, datos, runtime y
  economía permanecen intactos. Tag de mantenimiento:
  `archive-final-20260820-global-memory`.

## [2026-08-29] maintenance | bibliography move and vault reconciliation

- 54 libros/papers movidos fuera del working tree hacia la biblioteca externa
  `GlobalKnowledge/00_RAW_SOURCES` (2 rastreados vía `git rm`, 52 sin rastrear),
  con hash verificado en ambos extremos y cero duplicados.
- `CONFLICT-BIB-001` resuelto: `bibliografia/README.md` y `sources_manifest.csv`
  coinciden ahora en 27 filas (23 open_access + 4 official).
- `docs/DOCS_INDEX.md`: conteo de documentos canónicos corregido 25 → 37,
  verificado contra `docs/CANONICAL_DOCS.json` (37 entradas, todas existentes).
- `INDEX.md` enlaza ahora `50_templates/`.
- Auditado externamente contra `GlobalKnowledge/20_CROSS_REPO_AUDITS/Repo_01_.../AUDITORIA_01_CRYPTO_FUTURES_QUANT_LAB_CANONICA.md`
  (cycle AF-0015 del proyecto sucesor); doce enlaces de índice verificados,
  cero páginas huérfanas, cero duplicados semánticos nuevos.
- Sin cambios científicos: ningún resultado, veredicto, freeze ni clasificación
  fue modificado.

## [2026-09-19] maintenance | PASS 2 structural normalization

- Sucesor corregido de `crypto-futures-autonomous-alpha` a
  `btc-futures-autonomous-alpha` en cinco páginas que aún lo enrutaban mal,
  incluida la canon `docs/NEXT_MISSION.md`. La corrección de 2026-08-20 llegó al
  canon pero nunca se propagó a la capa derivada.
- Etiqueta de estado corregida de `ARCHIVED_LABORATORY` a
  `ARCHIVED_RESEARCH_AND_TOOLBOX_CANON` y corte de 2026-07-31 a 2026-08-20 en
  `docs/DOCS_INDEX.md`, `00_HOME/CURRENT_STATE.md` y
  `20_wiki/authority/CURRENT_PROJECT_STATE.md`.
- `NO_PASS_REGISTRY.md` ya no se contradice: la prosa afirmaba que B33 no
  aparecía en la tabla en la que sí aparece. Se conserva el matiz de que B33 no
  es un `NO_PASS` definitivo sino `INCONCLUSIVE_REPLAY_DEFECTS`.
- `50_final_canon/CAPABILITY_CATALOG.md` citaba `b25lab/` y `b26lab/`, que nunca
  existieron; las rutas reales son `b25engine/` y `b26engine/`.
- Retirado el enlace muerto `obsidian://open?vault=crypto-futures-autonomous-alpha`
  de `PROJECTS/crypto-futures-quant-lab/LEGACY_FINAL_STATE.md`.
- `validate_knowledge.py` comprueba ahora dos aserciones cruzadas contra el canon
  (nombre del sucesor y etiqueta de estado), derivadas en tiempo de ejecución de
  `docs/CURRENT_STATE.md`. Estructura validada no es semántica validada: esa fue
  la causa de que la reconciliación de 2026-08-29 dejara cuatro contradicciones
  en pie.
- Sin cambios científicos: ningún resultado, veredicto, freeze, hash ni
  clasificación fue modificado.
