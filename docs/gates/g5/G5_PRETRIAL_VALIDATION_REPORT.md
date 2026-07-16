# Reporte de validación pretrial (G5)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** evidencia de la validación pretrial de la implementación G5
**Autoridad:** suite offline del repositorio y validadores canónicos
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** resultados de mercado ni pruebas sobre datos reales

## Alcance

Valida la implementación `g5eval/` (protocolo congelado, particiones, loader,
integración G5→G4, registry N=1, preflight y CLI) con fixtures sintéticos y
oráculos independientes, sin exponer la estrategia a precios reales. Como el
preflight bloqueó el trial (ver
[`G5_SELECTION_TRIAL_REPORT.md`](G5_SELECTION_TRIAL_REPORT.md)), **no existe
pretrial freeze**: el freeze exige por código un veredicto READY
(`build_freeze_payload` lanza `GateBlockedG5` con veredicto BLOCKED, probado).

## Suites (offline, deterministas)

| Suite | Cobertura principal |
|---|---|
| `tests/test_g5_protocol_math.py` | r90/warm-up/endpoints, LONG/SHORT/FLAT, banda permite/veta/sin hysteresis, sigma30 (oracle `statistics.stdev`), pesos inverse-vol (1 y 2 activos, inelegibles), provenance de banda fail-closed, seeds congeladas |
| `tests/test_g5_bootstrap_classification.py` | contrato estructural del bootstrap (composición geométrica, truncado, seed, prohibición de media 4h, percentiles), clasificación trivalente exacta (incl. <12 bloques y backfill>20 % ⇒ INCONCLUSO forzado) |
| `tests/test_g5_partitions_access.py` | materialización 60/20/20 por timestamps, fronteras 00:00 UTC, `PartitionLocked` FAILED_CLOSED con log, cadena del access log, loader (cutoff, gaps, corrupción, OKX, identidad fijada), split manifest real recomputado |
| `tests/test_g5_engine_parity.py` | G5→G4 sintético: no same-close, lag, available_time, fee/funding exact-once, signos de funding y escenarios, shortfall adverso, flips/cierres/reducciones, caps 1×, anti-pyramiding (motor pausa; planner suprime), fronteras de drawdown D-32, equity/ledger, mark vs fill, prefijo invariante, mismo hash lógico |
| `tests/test_g5_registry_trial.py` | N=1 (segundo selection_trial imposible), benchmark/escenarios sin consumo extra, retry técnico válido/inválido, NEGATIVO/INCONCLUSO sin retry, cadena append-only, CLI sin comandos/opciones prohibidos, ejecución fail-closed |
| `tests/test_g5_preflight_gates.py` | bloqueo real (exactamente G5-BLK-001/002/003 y todo lo demás en verde), raíz sintética READY, corrupción/frozen/G4 abiertos ⇒ BLOCKED, freeze irrepetible, source tree hash detecta mutación post-freeze, sin red/endpoints/secretos/testnet/live, invariantes de estado G5/G4, datos y artefactos fuera de Git |

Mapa caso-por-caso de las 60 pruebas pretrial del mandato:
`configs/g5/g5_requirement_test_map.json`.

## Resultados

- Suite completa del repositorio (G2 guards + G3 + G4 + G5 + canon):
  **370 pruebas, OK** (3 skips = pruebas de red G3 opt-in), ejecutada tres
  veces con resultado idéntico (evidencia en el reporte final del mandato).
- `validate_research.py --mode repo`: PASS.
- `validate_research.py --mode local-full`: PASS WITH WARNINGS (única
  advertencia preaceptada: procedencia local pendiente del PDF de Hull).
- `git diff --check`: limpio. `py_compile`: todos los módulos.
- Frozen G2 verificado al inicio y al final:
  `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`.

## Nota sobre la suite G4

Las 249 pruebas del cierre G4 siguen en la suite y en verde; `g4sim/` no fue
modificado por G5 (el espejo de riesgo del adaptador usa las funciones
públicas del motor sin tocarlas).
