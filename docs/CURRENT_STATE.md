# Estado canónico actual

**Estado:** ARCHIVED_RESEARCH_AND_TOOLBOX_CANON
**Corte:** 2026-08-20
**Autoridad:** cierre final legado + arqueología Git/adversarial 2026-08-20
**Sustituye para operación:** `docs/core/CURRENT_STATE.md`

## Veredicto operativo

- `profitable_strategy_demonstrated=false`.
- Todas las campañas y procesos están detenidos; B27 terminó `NO_PASS` con
  muestra incompleta y reconciliación fallida.
- No hay shadow, Demo, live ni nueva misión activa. Toda investigación nueva
  continúa en `btc-futures-autonomous-alpha` después del gate global de prior art.
- B33 se preserva como `INCONCLUSIVE_REPLAY_DEFECTS`: no es PASS ni NO_PASS
  definitivo y su replay no debe copiarse. Sus 12 finalistas exactos están
  congelados para reproducción sin retuning en un motor nuevo.
- El estado reproducible, los punteros de datos y los contratos reutilizables
  viven en [`../artifacts/legacy_final_export/`](../artifacts/legacy_final_export/).
- B25: `B25_TRAIN_NO_PASS`; baseline estadística preservada.
- B26: `B26_TRAIN_NO_PASS`; no mejora B25.
- B28: `B28_ECONOMIC_NO_PASS`; H/S/L rechazadas y ningún shadow iniciado.
- B29: `B29_ECONOMIC_NO_PASS`; el mecanismo event-level integrado no superó
  la estabilidad transversal y ningún shadow fue iniciado.
- B30: `B30_ECONOMIC_NO_PASS`; la ley distribucional de trayectorias está bien
  calibrada y el canal de deriva es positivo en estimación puntual, pero no
  alcanza los pisos económicos en meses no usados para seleccionar componentes.
  Ningún freeze y ningún shadow B30 iniciado.
- B31: `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`; la síntesis final
  refutó el momentum condicionado por volatilidad de B30 con alta potencia y
  probó su recíproco (reversión), que no sobrevive fills reales de un minuto,
  stop duro obligatorio y costos escalados por volatilidad. Confirmación
  consumida una sola vez; ningún freeze promovido ni shadow B31 iniciado.
- B32: `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`; 1,600 trials
  DEVELOPMENT y diez finalistas SELECTION probaron trend de baja rotación,
  momentum cross-sectional y relative value exclusivamente en futuros. Varios
  finalistas tuvieron PnL adverso positivo, pero todos fallaron estabilidad
  cronológica y/o supervivencia; `eligible_count=0`. CONFIRMATION permaneció
  sin adquirir y sin abrir; ningún freeze, leverage o shadow B32 fue iniciado.
- B33 emitió el artefacto histórico
  `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`: 2,664 trials y doce
  finalistas, `eligible_count=0`; CONFIRMATION no fue abierta ni consumida y no
  hubo freeze, leverage o shadow. La auditoría final reprodujo que
  `latency_bars` no cambia los fills, que spread/slippage/impact se incorporan
  al fill y luego vuelven a restarse, y que los controles nulos conservan estado
  del candidato. Por tanto, las magnitudes y comparaciones del resultado no son
  economía exacta y la clasificación canónica permanece
  `INCONCLUSIVE_REPLAY_DEFECTS`. El artefacto NO_PASS se preserva como
  procedencia, no como una prueba exacta reparada.
- VALIDATION y TEST de B24/B25/B26 permanecen sellados y no abiertos.
- B27.2R ya no autoriza continuidad: colector y shadow están detenidos. Demo,
  mainnet autenticado, órdenes, margen, apalancamiento y dinero real siguen
  bloqueados.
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

## B27.2R — estado histórico final

El shadow B27.2 pre-reparación no es evidencia promocionable: su build no
registró una época inmutable ni podía probar causalidad en milisegundos,
reconciliación completa o autoridad de proceso. Su estado debe preservarse
íntegro en cuarentena; ningún registro se corrige o elimina selectivamente.

La época B27.2R terminó `NO_PASS`, con muestra incompleta y reconciliación
fallida. Colector y shadow están detenidos y no hay procesos activos. La
economía V1/V2/V3 permanece congelada; no reiniciar la campaña ni interpretar
su runtime preservado como autorización operativa o Demo.

## Campañas económicas cerradas B28–B32

Cada una conserva su autoridad propia; aquí sólo el veredicto y el enlace.

| Campaña | Estado terminal | Resultado económico decisivo | Autoridad |
|---|---|---|---|
| B28 | `B28_ECONOMIC_NO_PASS` | H sin gross edge; S gross +20.16 insuficiente; L neto −1,533.52 | [`evidence/B28_HISTORICAL_RESULT.json`](evidence/B28_HISTORICAL_RESULT.json) |
| B29 | `B29_ECONOMIC_NO_PASS` | stopping neto +7.89 pero dependiente de ETH; fixed 8h con 27/30 trades | [`evidence/B29_HISTORICAL_RESULT.json`](evidence/B29_HISTORICAL_RESULT.json) |
| B30 | `B30_ECONOMIC_NO_PASS` | evaluación limpia: 45 trades, net +0.694, adverso **−0.705 USDT** | [`missions/B30_RESULT.md`](missions/B30_RESULT.md) |
| B31 | `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS` | confirmación 2024: 61 trades, net −7.197, adverso **−28.477 USDT**, PF 0.899 | [`missions/B31_RESULT.md`](missions/B31_RESULT.md) |
| B32 | `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH` | 10 finalistas, 0 elegibles; mejor adverso +16,057.34 pero DD 8,194.13, ES 801.56, 4/8 trimestres y ruin 19.1% | [`missions/B32_RESULT.md`](missions/B32_RESULT.md) |

Ninguna abrió VALIDATION/TEST, promovió freeze, inició shadow ni habilitó Demo.
B32 tampoco abrió su CONFIRMATION declarada.

Dos hallazgos cambian la dirección del proyecto y no deben re-litigarse:

- **La volatilidad se predice, la dirección no.** `R²` fuera de muestra 0.62–0.66
  en varianza realizada futura; pero por paro opcional una política de barreras
  sobre un martingala tiene esperanza bruta exactamente cero, así que un
  pronóstico de volatilidad sólo condiciona asequibilidad, tamaño y barreras.
- **El momentum condicionado por volatilidad de B30 era un artefacto de
  muestreo.** Con 1,706 días independientes es −13.70 bps (t=−4.03) a 4h en el
  decil superior de volatilidad. Su recíproco, la reversión, es real en bruto y
  aun así insuficiente: +20.81 bps contra 18.26 bps de costo, exigiendo −274 bps
  de excursión adversa media. El cuello de botella es costo contra excursión, no
  señal ni potencia estadística.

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

No existe misión, campaña u operación activa en este repositorio. B27, B31 y
B32 están cerradas `NO_PASS`; B33 permanece `INCONCLUSIVE_REPLAY_DEFECTS`. Las
prohibiciones se enrutan desde [`NEXT_MISSION.md`](NEXT_MISSION.md) y toda
investigación nueva continúa en `btc-futures-autonomous-alpha`.
