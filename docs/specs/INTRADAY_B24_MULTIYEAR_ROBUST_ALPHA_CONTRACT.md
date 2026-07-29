# Contrato B24 — alpha robusto multianual y candidato Demo final

**Estado:** ACTIVE_CANONICAL
**Canónico para:** alcance, datos, replay, protocolo económico y gates B24
**Autoridad:** mandato USER B24 de 2026-07-28
**Última revisión:** 2026-07-28
**Sustituye:** alpha económico B21/B22/B23 rechazado
**No contiene:** resultados todavía no observados, autorización mainnet ni
promesa de rentabilidad

## Objetivo y frontera

B24 busca una estrategia intradía de futuros USDⓈ-M económicamente nueva sobre
la plataforma técnica B21.3.4. Usa B23 sólo como fuente auditada de herramientas
de investigación. El máximo es tres familias completas. VALIDATION y TEST
permanecen sellados hasta sus gates exact-once; shadow y Demo son condicionales
a toda la cadena anterior.

Mainnet, dinero real, martingale, averaging down, grid sin stop, resize-up,
adds to losers y aumento de leverage para recuperar pérdidas están prohibidos.
No se importa el alpha, señales ni thresholds rechazados de B21/B22/B23.

## B24-001…006 — contención y linaje

- `B24-001`: B21.3.4 MUST estar flat, sin órdenes normales/Algo ni unknowns,
  con reconciliación dual y protección PASS antes de detenerlo.
- `B24-002`: parada MUST ser graceful; journal, checkpoint, campaign id,
  baseline y rollback MUST preservarse.
- `B24-003`: su Startup MUST quedar desactivado de forma recuperable durante
  B24.
- `B24-004`: la base B24 MUST ser el HEAD verificado
  `ba79b8b8dc43254f81bae61b9edee792eb18a88c`.
- `B24-005`: B23 MUST permanecer sin merge; cada herramienta reutilizada lleva
  path y SHA-256 de procedencia.
- `B24-006`: ninguna política o señal B23 rechazada MAY entrar en B24.

Evidencia:
[`../gates/b24/evidence/B24_INCUMBENT_CONTAINMENT_2026-07-28.json`](../gates/b24/evidence/B24_INCUMBENT_CONTAINMENT_2026-07-28.json)
y
[`../gates/b24/evidence/B24_B23_TOOL_PROVENANCE.json`](../gates/b24/evidence/B24_B23_TOOL_PROVENANCE.json).

## B24-007…012 — datos y universo

- `B24-007`: sólo fuentes públicas allowlisted de Binance; cero credenciales.
- `B24-008`: cada ZIP de Data Vision MUST coincidir con su checksum oficial.
- `B24-009`: CORE es OHLCV 15m, volumen/taker buy, mark, index, premium y
  funding; no se sintetizan huecos.
- `B24-010`: los artefactos grandes viven sólo en el root externo B24.
- `B24-011`: el universo mensual usa exclusivamente listing observado,
  cobertura/actividad y liquidez trailing anteriores a la decisión.
- `B24-012`: contratos deslistados configurados se conservan mientras sus datos
  observados los hagan elegibles; nunca se usan antes del listing observado.

La ventana es `[2019-09-01, 2026-07-01)` UTC. El económico TRAIN es
`[2020-01-01, 2025-01-01)`; VALIDATION es 2025 y TEST es H1-2026. El config
machine-readable es
[`../../configs/track_b/b24_data_v1.0.json`](../../configs/track_b/b24_data_v1.0.json).
La fuente pública y sus límites están documentados en
[`../gates/b24/evidence/B24_PUBLIC_ARCHIVE_SOURCES_2026-07-28.md`](../gates/b24/evidence/B24_PUBLIC_ARCHIVE_SOURCES_2026-07-28.md).
El resumen versionado de cobertura, hashes, ausencias y universo está en
[`../gates/b24/evidence/B24_DATASET_INVENTORY_SUMMARY.json`](../gates/b24/evidence/B24_DATASET_INVENTORY_SUMMARY.json).

## B24-013…020 — replay, forecast y costos

- `B24-013`: cada decisión usa sólo un cierre 15m confirmado en `t`.
- `B24-014`: toda entrada/salida discrecional ejecuta como mínimo en
  `open[t+1]`; el stop puede ejecutar intrabar de forma adversa o igual.
- `B24-015`: features, forecast, incertidumbre e intent son funciones
  compartidas, deterministas y reutilizables por runtime.
- `B24-016`: el modelo MUST pronosticar retorno real 4h/8h/12h, nunca un score
  arbitrario presentado como expected return.
- `B24-017`: OPEN exige
  `abs(expected_return)-uncertainty > round_trip_cost+safety_margin`.
- `B24-018`: HOLD exige valor neto esperado de mantener superior a salir.
- `B24-019`: fees, spread, slippage, impacto, funding, partial/missed fills,
  quantization y min notional se contabilizan; maker no puede fabricar PASS.
- `B24-020`: stop obligatorio, hard cap 23h, 0.35% de equity en riesgo por
  posición, máximo tres posiciones y cero adds/resize-up.

El escenario de promoción es `BASE_EXECUTABLE`; también se congelan
`OPTIMISTIC_EXECUTABLE`, `ADVERSE_EXECUTABLE`, costos ×1.5 y ×2.

## B24-021…026 — protocolo y TRAIN

- `B24-021`: folds expanding de seis meses usan 18 meses mínimos de
  calibración, purga 92 barras y embargo 8.
- `B24-022`: A y B se registran antes de resultados; C sólo puede ejecutarse
  bajo la condición y parámetros ya congelados.
- `B24-023`: no hay retuning post-resultado, cuarta familia ni rerun TRAIN.
- `B24-024`: el ledger MUST reconciliar bruto, fees, slippage, funding y neto
  con error máximo `1e-9`.
- `B24-025`: stress, ablations, permutation, future shift y placebo MUST
  ejecutarse antes del dictamen.
- `B24-026`: TRAIN PASS exige conjuntamente bruto/neto/expectancy positivos,
  PF≥1.10, ≥60% folds positivos, mediana positiva, PBO≤0.50, neto positivo a
  ×1.5, estabilidad/concentración/muestra y cero leakage.

Los límites numéricos completos y hashes viven en
`docs/gates/b24/evidence/B24_PROTOCOL_FREEZE.json`, que MUST existir antes de
la primera corrida de candidatos.

## B24-027…030 — gates posteriores y resultado

- `B24-027`: sin TRAIN PASS la clasificación terminal es `B24_NO_PASS` y
  VALIDATION no se abre.
- `B24-028`: VALIDATION se ejecuta una vez sobre candidato/código/costos/hash
  congelados; su fallo produce `B24_VALIDATION_FAIL` y bloquea TEST.
- `B24-029`: TEST se ejecuta una sola vez sólo tras VALIDATION PASS; su fallo
  produce `B24_TEST_FAIL`.
- `B24-030`: shadow y Demo sólo existen tras todos los PASS previos y paridad;
  shadow no tiene transmisión y Demo usa host exacto, isolated, riesgo pequeño
  y máximo 2×. `profitable_strategy_demonstrated` permanece false.

Las únicas clasificaciones finales autorizadas son `B24_NO_PASS`,
`B24_VALIDATION_FAIL`, `B24_TEST_FAIL`, `B24_SHADOW_CANDIDATE_RUNNING` y
`B24_DEMO_CANDIDATE_RUNNING`.

## Trazabilidad

El mapa requisito→evidencia→prueba es
[`../gates/b24/B24_REQUIREMENT_TEST_MAP.json`](../gates/b24/B24_REQUIREMENT_TEST_MAP.json).
Este contrato no abre ningún split ni autoriza operación.
