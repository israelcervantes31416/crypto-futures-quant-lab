# Contrato de evaluación G5 — protocolo congelado sobre el motor G4

**Estado:** ACTIVE_CANONICAL
**Canónico para:** requisitos normativos de la evaluación preinscrita G5 (G5-001…G5-012)
**Autoridad:** `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`, la transición D-34/D-35 y el frozen v2.1; D-23…D-33 permanecen protegidas
**Sustituye:** para v2.1, G5-005/G5-007 v1 quedan reemplazados por los costos continuos ratificados de D-34/D-35
**Última revisión:** 2026-07-16
**No contiene:** resultados, señales sobre datos reales, cierre de G5 ni autorización de G6

## Alcance

`g5eval/` implementa exactamente el protocolo congelado (TSMOM 90/30, banda
`b(i,t)`, `sigma30`, pesos inversos a volatilidad, benchmark sin banda,
escenarios D-30, bootstrap estructural D-27 y clasificación trivalente) y lo
integra con el motor cerrado de G4 sin reimplementar reloj, riesgo, fills,
fees, funding, posiciones, ledger, margen ni conciliación. Los datos económicos
solo pueden proceder del dataset cerrado de G3 (`g3run-2026-07-15-376ec39840`)
bajo un `PartitionGuard` fail-closed. El detalle fórmula-por-fórmula vive en
[`G5_PROTOCOL_IMPLEMENTATION_MAP.md`](G5_PROTOCOL_IMPLEMENTATION_MAP.md).

## Partición autorizada

Según D-28 y el roadmap canónico (G5 = baseline+hipótesis; G6 = validación y
apertura única del test), la única partición evaluable en G5 es **development
(60 %)**, con warm-up de 90 días como estado no puntuable. `validation` y
`test` permanecen bloqueadas por barrera técnica con log de accesos
append-only; `test_final_locked=true` hasta el acto humano único de G6.

## Requisitos normativos

| ID | Requisito | Autoridad congelada |
|---|---|---|
| G5-001 | Las particiones 60/20/20 se materializan solo con timestamps e índices, frontera al primer 00:00 UTC no anterior al percentil, y quedan registradas en un split manifest hasheado con conteos y límites inclusivos/exclusivos | frozen §10, D-28 |
| G5-002 | Todo acceso a particiones pasa por una barrera técnica: `validation`/`test` fallan cerrado (`PartitionLocked`) y cada acceso (concedido o denegado) queda en un access log append-only con hash encadenado | frozen §10, D-28, mandato G5 |
| G5-003 | La dirección usa exactamente `r90=ln(close(t)/close(t-540 barras 4h))` con endpoints exactos, warm-up de 90 días y estados LONG si `r90>b`, SHORT si `r90<-b`, FLAT en otro caso o con `sigma30` inválida; sin hysteresis ni sustitución de datos | frozen §4/§6/§7, D-24 |
| G5-004 | `sigma30` es la desviación estándar de 30 días de log-retornos (180 retornos 4h) sin winsorización ni floors; los pesos son `w=[state/sigma]/Σ[1/sigma]` sobre activos activos, con exposición bruta normalizada a 1, `abs(w)=1` con un solo activo y cero sin activos; inelegibles pesan cero | frozen §6/§7, D-24 |
| G5-005 | En research_continuous v2.1, `b=2×(0.0005+0.0006)=0.0022`; fee y shortfall fueron ratificados ex ante por USER, quedan separados y no se presentan como reconstrucción histórica exacta | frozen v2.1 §3/§6, D-34/D-35 |
| G5-006 | El benchmark sin banda usa `sign(r90)` y es idéntico en universo, reloj, `sigma30`, ponderación, costos y elegibilidad; los benchmarks/controles D-26 no son seleccionables y pertenecen al mismo trial | frozen §8, D-26 |
| G5-007 | Los escenarios base/adverse/stress conservan estrategia, datos, señales, sizing, fee y la misma serie funding G3 exact-once; únicamente cambia shortfall one-way entre 0.0003/0.0006/0.0012. No existe funding stress, piso p90/p99 ni receipts=0 | frozen v2.1 §6, D-34/D-35 |
| G5-008 | El bootstrap es exactamente el contrato estructural congelado: retornos netos simples 4h cronológicos, bloques contiguos de 180 con reemplazo, truncado a N, composición geométrica a 30d, media de bloques no solapados, 10 000 réplicas, percentiles 2.5/97.5, seed congelada y prohibición de media directa 4h | frozen §9, D-27 |
| G5-009 | La clasificación es POSITIVE/NEGATIVE/INCONCLUSIVE exactamente según el frozen: <12 bloques o backfill>20 % del turnover fuerzan INCONCLUSIVE (nunca NEGATIVE); un resultado adverso no habilita reintentos; la invalidez §13 se reporta aparte y sin maquillaje | frozen §4/§9/§13, D-27/D-30 |
| G5-010 | El TrialRegistry G5 es append-only con hash encadenado y presupuesto N=1: un solo `selection_trial` posible, benchmark/escenarios como `mandatory_robustness`/`control_replica` del mismo trial, y `technical_retry` solo tras fallo técnico demostrado sin salida económica válida | frozen §11, D-29 |
| G5-011 | La integración G5→G4 no reimplementa contabilidad: lag positivo (nunca same-close), fee y funding exact-once, equity del Ledger, y el perfil D-31/D-32 solo recorta o veta (incrementos en la misma dirección se suprimen y registran; el espejo de riesgo usa las mismas funciones públicas del motor) | BACKTEST_CONTRACT, D-31/D-32/D-33 |
| G5-012 | Un preflight fail-closed verifica frozen, cierres G3/G4, identidad del dataset (hashes/cutoff/venue/cuarentena), particiones, presupuesto y las fuentes point-in-time de costos; el veredicto BLOCKED impide por código freeze, reserva y ejecución, conservando N=1 | frozen §12/§13, mandato G5 |

## Frontera del motor G4 (vigente)

El motor cerrado solo acepta intents `synthetic_fixture` con clasificación
`MECHANICAL_FIXTURE_ONLY`. La paridad G5→G4 se prueba con fixtures sintéticos;
la vía de datos reales exige, además del desbloqueo de costos, una extensión
auditada de esa frontera (intents de evaluación etiquetados, funding en su
timestamp contractual real y procesamiento sin intent). Esa extensión es
trabajo pre-freeze de un mandato futuro y está detallada en
[`G5_LIMITATIONS.md`](G5_LIMITATIONS.md); no se realizó en éste porque el
preflight ya bloquea el trial por fuentes point-in-time ausentes.

## Decisiones técnicas no científicas

`TD-01` (ddof=1 en `sigma30`; los pesos son invariantes a reescalado),
`TD-02` (PRNG `sha256-counter-v1` para el seed congelado) y `TD-03`
(lag de orden 1000 ms y serialización alfabética con 2000 ms entre símbolos,
exigida por el orden causal estricto del log de eventos G4). Las tres son
deterministas, se fijaron antes de cargar datos reales, no alteran señales y
están probadas con fixtures sintéticos (`tests/test_g5_*`).

## Referencias

Protocolo: [`../g2/frozen/G2_PREREGISTRATION_v1.0.md`](../g2/frozen/G2_PREREGISTRATION_v1.0.md).
Motor: [`../g4/G4_IMPLEMENTATION_CONTRACT.md`](../g4/G4_IMPLEMENTATION_CONTRACT.md).
Datos: [`../g3/G3_ACQUISITION_CONTRACT.md`](../g3/G3_ACQUISITION_CONTRACT.md).
Cobertura de pruebas: `configs/g5/g5_requirement_test_map.json` y
[`../../specs/TEST_STRATEGY.md`](../../specs/TEST_STRATEGY.md).
