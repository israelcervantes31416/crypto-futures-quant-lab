# Estado canónico actual

**Estado:** ACTIVE_CANONICAL
**Corte:** 2026-07-30
**Autoridad:** consolidación canónica intradía
**Sustituye para operación:** `docs/core/CURRENT_STATE.md`

## Veredicto operativo

- `profitable_strategy_demonstrated=false`.
- B25: `B25_TRAIN_NO_PASS`; baseline estadística preservada.
- B26: `B26_TRAIN_NO_PASS`; no mejora B25.
- B28: `B28_ECONOMIC_NO_PASS`; H/S/L rechazadas y ningún shadow iniciado.
- B29: `B29_ECONOMIC_NO_PASS`; el mecanismo event-level integrado no superó
  la estabilidad transversal y ningún shadow fue iniciado.
- B30: `B30_ECONOMIC_NO_PASS`; la ley distribucional de trayectorias está bien
  calibrada y el canal de deriva es positivo en estimación puntual, pero no
  alcanza los pisos económicos en meses no usados para seleccionar componentes.
  Ningún freeze y ningún shadow B30 iniciado.
- VALIDATION y TEST de B24/B25/B26 permanecen sellados y no abiertos.
- Sólo B27.2R autoriza shadow prospectivo de datos públicos, con cero órdenes,
  después de cumplir su época e invariantes reparados. Demo, mainnet
  autenticado, órdenes, margen, apalancamiento y dinero real siguen bloqueados.
- Track A permanece pausado; sus freezes y decisiones D-20…D-40 no cambian.
- Track A, sólo como referencia: G1 CERRADO Y RATIFICADO; G2
  `G2_CLOSED_G3_AUTHORIZED`; G3 CERRADO; G4 CERRADO; G5 CERRADO —
  INCONCLUSIVE; G6 sin resultado válido ni autorización.

## Baselines canónicas

| Superficie | Baseline | Estado |
|---|---|---|
| Runtime técnico | B21.3.4 `ba79b8b8…` | `CANONICAL_TECHNICAL_RUNTIME_BASELINE`; inactivo |
| Investigación estadística | B25 `d642cb2c…` | `CANONICAL_STATISTICAL_RESEARCH_BASELINE`; `NO_PASS` |
| Datos/durabilidad | B26 collector `4b9be7d1…` | `DATA_COLLECTOR_AND_DURABILITY_BASELINE` |
| Herramientas B22 | `8aa4ef21…` | históricas; no motor activo |

Detalles: [`engineering/CANONICAL_BASELINES.md`](engineering/CANONICAL_BASELINES.md).

## B27.2R — reparación prospectiva

El shadow B27.2 pre-reparación no es evidencia promocionable: su build no
registró una época inmutable ni podía probar causalidad en milisegundos,
reconciliación completa o autoridad de proceso. Su estado debe preservarse
íntegro en cuarentena; ningún registro se corrige o elimina selectivamente.

Sólo cuentan observaciones de una época B27.2R creada desde el código reparado
y un colector público coincidente. `python -m b27flow status` es la autoridad
operativa viva. La economía V1/V2/V3 permanece congelada y no existe resultado
económico B27.2R ni autorización Demo.

## B28 — descubrimiento matemático

B28 usó sólo WARMUP+TRAIN público, cuatro símbolos operables online y siete
bloques expanding purgados. VALIDATION/TEST/OOS y los resultados prospectivos
B27.2R no se abrieron ni usaron.

- H marked Hawkes: 19 trades, gross −33.404604, net +134.579147 por funding
  favorable, pero sin gross edge, concentrado en SOL y 3/7 periodos positivos.
- S state-space: 361 trades, gross +20.155926, net −389.962719, adverso
  −592.496972 y PF 0.907386; costos dominaron un gross casi nulo.
- L lead-lag: 628 trades, gross −815.954431, net −1,533.516723, adverso
  −1,886.460845, PF 0.769103 y drawdown 2,020.600609.

Resultado exacto: `B28_ECONOMIC_NO_PASS`. No hay familia seleccionada, freeze,
shadow B28 o elegibilidad Demo. Evidencia:
[`evidence/B28_HISTORICAL_RESULT.json`](evidence/B28_HISTORICAL_RESULT.json).

## B29 — intensidad latente event-level cross-market

B29 consumió 280,466,704 aggTrades oficiales spot/perpetuo de BTC/ETH en 42
días UTC preseleccionados por régimen, con reloj causal de 5 s y cinco folds
expanding. VALIDATION/TEST/OOS y outcomes B27.2R no se abrieron ni usaron.

- El modelo completo fixed 4h tuvo gross +5.154719, net +0.983943 y adverso
  −0.074977 USDT.
- El benchmark fixed 8h fue transversal (BTC +12.431329; ETH +7.005364),
  net +19.436693 y adverso +18.488033, pero cerró 27 trades frente al mínimo
  predeclarado 30.
- El stopping causal final 2–8h cerró 32 trades: gross +12.079099, net
  +7.886958, adverso +6.845870, PF 1.784569 y DD 2.724794. Dependió de ETH
  (+11.785134); BTC quedó −3.898176, por lo que remover el mejor símbolo borró
  el resultado.

Resultado exacto: `B29_ECONOMIC_NO_PASS`. No se relajaron pisos, no existe
freeze, shadow B29 o elegibilidad Demo. Evidencia:
[`evidence/B29_HISTORICAL_RESULT.json`](evidence/B29_HISTORICAL_RESULT.json).

## B30 — ley distribucional de trayectorias y control estocástico

B30 leyó sólo de lectura el panel event-level B29 `b29_event_5s_a4aa3c39ed7fa465`
(20,244 decisiones causales, rejilla 5 min, horizonte primario 8h fijado de
antemano por geometría de costos). Cronología anidada: parámetros en meses
previos, selección de componentes en 2026-03/04, evaluación económica única en
2026-05/06/07. VALIDATION/TEST/OOS y outcomes B27.2R no se abrieron ni usaron.

- Escala fuerte y calibrada: `R²` fuera de muestra 0.62–0.66; cobertura 50% =
  0.549 y 90% = 0.939.
- Por paro opcional, una política de barreras sobre un martingala tiene
  esperanza bruta cero: la volatilidad sola no puede pagar.
- Único canal de deriva vivo: momentum condicionado por volatilidad, −0.16 bps
  (t=−0.04) en estado tranquilo contra +46.75 bps (t=3.98) en estado activo.
- Evaluación limpia: 45 trades, gross +6.543, net +0.694, **adverso −0.705
  USDT**, PF 1.046; incumple cuatro pisos predeclarados.
- Límite vinculante: 252 ventanas independientes de 8h contra ~1,166 necesarias
  para t=2 frente a 13 bps de costo.

Resultado exacto: `B30_ECONOMIC_NO_PASS`. Sin pisos relajados, freeze, shadow
B30 ni elegibilidad Demo. Especificación, tablas y diagnóstico completo:
[`missions/B30_RESULT.md`](missions/B30_RESULT.md); evidencia:
[`evidence/B30_HISTORICAL_RESULT.json`](evidence/B30_HISTORICAL_RESULT.json).

## Resultado económico B26

La confirmación 2 consumida una sola vez terminó:

- gross P&L: **−220.91724258430054 USDT**;
- costos: **283.87458265946856 USDT**;
- net P&L: **−504.79182524376915 USDT**;
- profit factor: **0.7904797430245277**;
- folds positivos: **2/7**;
- gate: 18/47 PASS, 29/47 FAIL.

El MoE/régimen/router/selección mean-CVaR de B26 queda rechazado como propuesta
económica. El colector público, el almacenamiento durable, los locks, hashes,
manifests y recuperación sí quedan preservados.

La atribución controlada B25→B26 en TRAIN está completa. B26 ahorró
1 180.534363 USDT de costo total, pero perdió 1 731.639377 USDT de gross y
terminó 551.105014 USDT peor en net. El router aprendido fue el mayor bloque
perjudicial aislado (−581.074045 USDT). El promedio estructural y E1 sólo se
conservan como componentes de investigación, sin promoción. Autoridad:
[`gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md).

## Contención antes de consolidar

El colector B26 que corría como PID 30548 fue detenido limpiamente mediante
`CTRL_C`. Cerró WebSocket, liberó el lock y publicó el segmento final:

- 1,393,909 registros;
- 116,527,755 bytes;
- SHA-256
  `866c47ef9b91c46f6ea61e20c37f97ed20236129d185088a85e134aef87c475e`;
- hash, tamaño y conteo verificados contra el manifest;
- 7 gaps totales con resync solicitado, 1 cierre de socket de parada,
  0 errores REST;
- dos parciales históricos preservados, no borrados.

La conciliación Binance Futures Demo fue exclusivamente GET:

- equity/wallet/available: 4,996.30112853 USDT;
- unrealized P&L: 0;
- posiciones: 0;
- órdenes normales: 0;
- órdenes Algo: 0;
- unknowns: 0;
- conciliación dual: PASS;
- requests mutantes: 0.

## Recuperación

- Tags de hitos: ver [`ARCHIVE_INDEX.md`](ARCHIVE_INDEX.md).
- Bundle verificado:
  `C:\Users\israe\TradingData\archives\crypto-futures-quant-lab-pre-consolidation-20260728.bundle`
  (SHA-256
  `e378c329b8ab12fd680f2ef4fe0ce10e77b1cfe3d12a9aea7319efa11b214a15`).
- Procedencia: [`engineering/CODE_PROVENANCE.json`](engineering/CODE_PROVENANCE.json).
- Disposición de worktrees:
  [`consolidation/WORKTREE_DISPOSITION.json`](consolidation/WORKTREE_DISPOSITION.json).

## Siguiente alcance

B27.2R continúa sólo como operación prospectiva ya autorizada. B29 y B30 están
cerradas `NO_PASS` y no existe nueva misión económica. El alcance y las
prohibiciones se enrutan únicamente desde [`NEXT_MISSION.md`](NEXT_MISSION.md).
