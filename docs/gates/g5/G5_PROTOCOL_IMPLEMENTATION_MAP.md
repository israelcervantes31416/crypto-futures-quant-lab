# Matriz de implementación del protocolo congelado (G5)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** trazabilidad requisito congelado → frozen → código → prueba → artefacto
**Autoridad:** `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md` y `G5_EVALUATION_CONTRACT.md`
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** resultados ni interpretaciones nuevas del protocolo

Cada fila cita la sección exacta del frozen. Ninguna fórmula fue reconstruida
de memoria; las constantes viven en `g5eval/protocol.py` con la cita en línea.

| Requisito congelado | Frozen | Implementación | Prueba | Artefacto de salida |
|---|---|---|---|---|
| `r90(i,t)=ln(close(i,t)/close(i,t−90d))`; 4h usa t y t−540 barras; daily t y t−90 | §4/§7 | `g5eval/direction.py::r90_log_return` (Decimal.ln, endpoints exactos, None si falta el rezago) | `test_g5_protocol_math.DirectionTests` | strategy intents |
| Warm-up 90 días fuera de métricas | §6/§10 | `DIRECTION_LOOKBACK_BARS`, partición `warmup` no puntuable | `test_warmup_90_days_returns_none`; `MaterializationTests` | split manifest |
| LONG si `r90>b`; SHORT si `r90<−b`; FLAT en otro caso o sigma inválida; sin hysteresis | §7 | `direction.py::state_from_r90` | `DirectionTests` (LONG/SHORT/FLAT/banda) | strategy intents |
| `sigma30`: desviación estándar 30d de log-retornos (180 retornos 4h); inválida ⇒ FLAT | §6/§7 | `g5eval/volatility.py::sigma30` (ddof=1, TD-01) | `SigmaTests` (oracle statistics.stdev) | métricas |
| Pesos `w=[state/σ]/Σ[1/σ]`; bruta=1; un activo ⇒ `abs(w)=1`; ninguno ⇒ 0; inelegible ⇒ 0 | §7 | `g5eval/weights.py::inverse_vol_weights` | `WeightTests` | strategy intents |
| `b(i,t)=fee_taker_round_trip+shortfall_adverse_round_trip`, sin funding, calibración congelada antes de `decision_time` | §4/§12 | `g5eval/band.py` (`FeeCalibration`, `ShortfallCalibration`, `band_value`; ausencia ⇒ `MissingPointInTimeSource`) | `BandProvenanceTests` | preflight/blocker report |
| Elegibilidad: spec conocido, 90d exactos, ≥99 % de 180 barras, precio/qv positivos, mediana qv 30d rezagada > 0, provenance fee/funding | §5 | `g5eval/eligibility.py::evaluate_eligibility` | paridad (FLAT por inelegibilidad) + `WeightTests` | access log/decisiones |
| Entrada al primer instante ejecutable de la barra posterior; prohibido same-close; flip = cierre+apertura separados | §7 | `engineadapter.py` (decision=available_time; lag 1000 ms del motor) + `strategy.py::plan_rebalance` | `CausalityAndCostTests`, `PlanUnitTests` | fills/orders |
| Rebalanceo tras cada cierre 4h; daily control no seleccionable | §7 | lazo de decisiones del runner (4h); daily reservado a reporte | paridad (decisiones por barra) | decisiones |
| Benchmark sin banda: `sign(r90)`, todo lo demás idéntico | §8 | `direction.py::benchmark_state_from_r90`, `variant="no_band"` | `BenchmarkParityTests` | benchmark intents |
| Benchmarks/controles D-26 (FLAT, LONG permanente, long-only, control permutado seed fija) | §8 | `g5eval/benchmark.py` | `SeedTests.test_control_seed…` + unit | resultados por benchmark |
| Escenarios: base=p50; adverse=receipts 0, pagos≥p90, shortfall p90; stress=receipts 0, pagos≥p99, peor shortfall | §12 | `g5eval/scenarios.py` | `ScenarioTests`, `FundingTests` | resultados por escenario |
| Fee taker point-in-time; único fallback `CONSERVATIVE_FEE_BACKFILL`; >20 % turnover ⇒ INCONCLUSO; ausencia total invalida el neto | §12 | `band.py::FeeCalibration` + `classification.py` + preflight `G5-BLK-001` | `BandProvenanceTests`, `ClassificationTests`, `RealRepoBlockerTests` | blocker report |
| Funding contractual exact-once por settlement, sin interpolación | §12 | motor G4 (`FundingBook`) vía `engineadapter._funding_for` | `FundingTests` | ledger/funding |
| Bloques de 30 días no solapados; residuo gap; `delta_k=max b(i,t_k)`; bloque no evaluable si `E(t_k)` vacío o sin provenance | §4/§12 | `g5eval/blocks.py` | unit (blocks) + `ClassificationTests` | métricas |
| Objetivo: media aritmética de retornos simples netos 30d, exceso vs FLAT, base | §9 | `g5eval/metrics.py::block_simple_returns` + `arithmetic_mean` | `test_g5_engine_parity` (equity) | métricas |
| Bootstrap estructural completo (bloques 180, truncado, composición geométrica, 10 000, 2.5/97.5, seed SHA-256, ≥12 bloques, prohibida media 4h) | §9 | `g5eval/bootstrap.py` | `BootstrapContractTests` | bootstrap |
| Clasificación POSITIVO/NEGATIVO/INCONCLUSO exacta | §9/§13 | `g5eval/classification.py::classify` | `ClassificationTests` | classification |
| Particiones 60/20/20 tras warm-up; frontera 00:00 UTC; test bloqueado hasta G6 | §10 | `g5eval/partitions.py` + `splitbuild.py` | `MaterializationTests`, `GuardTests`, `RealSplitManifestTests` | split manifest + access log |
| Presupuesto N=1; taxonomía D-29; registro de negativos/fallos | §11 | `g5eval/registry.py` | `RegistryBudgetTests` | TrialRegistry |
| Caps D-31/D-32: qty hacia cero, mínimos nunca aumentan exposición, gross ≤1×, riesgo solo reduce/veta | D-31/D-32 | motor G4 + espejo (`engineadapter`) + `plan_rebalance` | `RiskCompositionTests`, `PlanUnitTests` | risk decisions |
| Invalidez del experimento §13 (gate, provenance, tarifas, capacidad, test abierto, cambio material) | §13 | `preflight.py` + `classification.py::invalidity_flags` | `RealRepoBlockerTests`, `ClassificationTests` | preflight/blocker report |

Cobertura caso-por-caso de las 60 pruebas pretrial exigidas por el mandato:
`configs/g5/g5_requirement_test_map.json`.
