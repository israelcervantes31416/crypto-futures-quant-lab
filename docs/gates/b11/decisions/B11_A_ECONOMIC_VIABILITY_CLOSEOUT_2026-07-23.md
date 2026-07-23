# B11-A — Cierre de viabilidad económica (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen de la campaña TRAIN B11-A (etapa A del gate B11).
**Autoridad:** mandato USER B11-A 2026-07-23 (`B11_A_EXECUTION_MANDATE.md`); freeze `B11_RESEARCH_FREEZE.md`; config congelado v1.0.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** VALIDATION/TEST/OOS, maker, shadow, Demo ni autorización de B11-B.

## Dictamen: `B11_A_CLOSED_NO_EXECUTION_CASE`

La campaña TRAIN de `B11-COST-AWARE-INTRADAY-REVERSAL-2H-8H` cerró **sin ningún
candidato elegible** para justificar la investigación B11-B. Se ejecutaron
**9 de 18 trials** pre-registrados (3 por horizonte, todo el brazo lookback 1h)
y la **stop condition congelada** cerró la campaña anticipadamente: tras 9
trials ningún candidato tuvo retorno bruto > 0 e IC medio > 0 simultáneamente.
Los trials 10–18 (brazo lookback 4h) quedan `PLANNED` sin ejecutar; no se
consumen, no se reactivan y no existe trial 19. No se relajó ningún criterio.

## Resultado (HECHO)

- **Los 9 brutos fueron negativos** (−0.0309 mejor, −0.0955 peor): el primer
  criterio del gate (bruto > 0) falló en todos; el neto TAKER_BASE también
  falló en todos (mejor −0.2544, gate exigía > −0.10).
- **El rank IC se conservó pero decae con el horizonte** (lookback 1h):
  +0.0294 a 2h, +0.0220 a 4h, +0.0050 a 8h (folds IC+ 100 %/100 %/37.5 %;
  meses IC+ 100 %/75 %/67 %). La señal relativa M2 existe y es consistente con
  B10 (+0.0074..+0.0299), pero **no se traduce en P&L bruto positivo** a
  rotación 2h–8h.
- **La reducción de turnover congelada SÍ se logró**: 310 total en R=8h
  (−70 % vs 1 049 del mejor M2 B10, bajo el cap 420 del gate) y el neto mejoró
  de −0.4783 a −0.2544; ambos avances son irrelevantes ante bruto < 0.
- **Diagnóstico sin costos (nunca justifica PASS): −0.094.** El mejor candidato
  pierde incluso con costo de transacción cero. La premisa de B11-B —"un ahorro
  pasivo de 40–60 % de los costos taker podría volver el neto positivo"— queda
  **refutada en TRAIN**: no hay edge bruto que rescatar a estos horizontes.
- **Benchmarks:** random ranks −0.348 medio; permutación de señal −0.323; la
  señal real (−0.254 en R=8h) apenas los supera; FLAT (0) domina a todos.
- **Integridad:** 26 símbolos contribuyentes por trial; concentración por
  activo ≤ 0.225 (≤ 0.40 exigido); cero violaciones overnight; cero acceso a
  sellados (`b10_artifacts_unmodified=true`); cero descargas; cero maker;
  determinismo por seed 20260724.

## Interpretación (LIMITACIÓN)

El hallazgo central es **decaimiento del alpha de reversal**: el IC de la señal
M2 se concentra en horizontes ≤ 4h y casi desaparece a 8h; capturarlo exige la
rotación 1h–4h cuyo costo ya demostró ser destructivo en B10. Al reducir la
rotación (bandas anchas, histéresis, retención 2h–8h, forced-flat diario), la
captura bruta se vuelve negativa antes de considerar costos. Con TAKER
obligatorio y sin overnight, **no existe punto intermedio rentable en esta
superficie**. Limitaciones: trials con horizonte ≤ rebalanceo colapsan a la
misma cartera (6 configuraciones de P&L distintas entre las 9 corridas); el
brazo lookback 4h no se ejecutó (stop condition); TRAIN-only sin evidencia
fuera de muestra; survivorship declarado del universo B10.

## Consecuencias (DECISIÓN)

- **B11-B (ejecución pasiva) no se investiga ni implementa**: el gate
  cuantitativo congelado no encontró caso económico y la etapa B permanece
  `NOT_AUTHORIZED`. Reabrirla exigiría un acto USER nuevo con una hipótesis
  distinta (no una relajación de este gate).
- `profitable_strategy_demonstrated=false`. Sin producción, live, mainnet,
  Demo, shadow ni dinero real.
- VALIDATION/TEST/OOS permanecen sellados e intactos; presupuestos sin reservar.
- Se preservan sin cambios B5/B5.1/B7/B8/B9/B10, sus métricas y releases.
- El registry inmutable (18 PLANNED + 9 COMPLETE + 1 EARLY_STOP) queda
  versionado en la evidencia.

Evidencia legible por máquina:
[`../evidence/B11_A_ECONOMIC_VIABILITY_RESULT_2026-07-23.json`](../evidence/B11_A_ECONOMIC_VIABILITY_RESULT_2026-07-23.json);
registry: [`../evidence/B11_A_TRIAL_REGISTRY.jsonl`](../evidence/B11_A_TRIAL_REGISTRY.jsonl).
