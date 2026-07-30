# Estado canónico actual

**Estado:** ACTIVE_CANONICAL
**Corte:** 2026-07-29
**Autoridad:** consolidación canónica intradía
**Sustituye para operación:** `docs/core/CURRENT_STATE.md`

## Veredicto operativo

- `profitable_strategy_demonstrated=false`.
- B25: `B25_TRAIN_NO_PASS`; baseline estadística preservada.
- B26: `B26_TRAIN_NO_PASS`; no mejora B25.
- VALIDATION y TEST de B24/B25/B26 permanecen sellados y no abiertos.
- No hay autorización de shadow de estrategia, Demo, mainnet autenticado,
  órdenes, margen, apalancamiento o dinero real.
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

La misión vigente es
[`missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md`](missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md),
autorizada por mandato USER 2026-07-29: la fundación prospectiva está construida,
la colección prospectiva no ha iniciado por el bloqueo del stream de trades
agregados, la confirmación prospectiva sigue sellada e intacta y la verificación
independiente de Codex está pendiente.
[`missions/INTRADAY_ALPHA_DISCOVERY.md`](missions/INTRADAY_ALPHA_DISCOVERY.md)
completó FASE 3 y no inició FASE 4.
El alcance autorizado y lo que sigue prohibido están en
[`NEXT_MISSION.md`](NEXT_MISSION.md), única autoridad de alcance.
