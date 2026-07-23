# B11 — Acta de freeze de investigación (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** acto de congelamiento pre-resultados del gate B11 en dos etapas.
**Autoridad:** mandato USER B11 2026-07-23.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados, trials, métricas ni autorización de ejecución.

## DECISIÓN — Freeze B11-A antes de observar resultados

Quedan congelados en
[`configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json`](../../../../configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json)
(validado por su schema fail-closed) y en el
[contrato B11](../../../specs/INTRADAY_B11_COST_AWARE_REVERSAL_CONTRACT.md):

1. **Dataset:** el B10 existente `b10_multiasset_6d0133d5494d6aa2a3a0`
   (manifest SHA-256 `e43076bc35b9af4b540602fde0548dcd2a06b929218700e1a6efe2d352c658ca`),
   barras base 15m, **sólo TRAIN**; sin descargas nuevas; sellados intactos.
2. **Señal:** reversal cross-sectional, cálculo **cada 1h**; horizontes
   2h/4h/8h; principal 4h **sin privilegio en gates**; rebalanceos 2h/4h/8h;
   forced-flat diario; overnight bloqueado.
3. **Costos:** TAKER_BASE y TAKER_ADVERSE obligatorios (modelo B10);
   **B11-A no puede pasar mediante maker** ni por el benchmark sin costos.
4. **Universo causal B10** mensual point-in-time (survivorship declarado).
5. **Filtros:** band 0.05; histéresis 1.0/0.25; liquidez (rel_quote ≥0.5,
   ADV ≥50 M); régimen (percentil 0.95 de vol de mercado); beta-neutralidad;
   límites de concentración B10.
6. **Benchmarks, seeds, walk-forward, purging, embargo:** los del config
   (8 folds, embargo=purge=96 barras, master seed 20260724).
7. **Stop conditions:** cierre anticipado si tras 9 trials ningún candidato
   tiene bruto>0 e IC>0.
8. **Presupuesto:** **máximo 18 trials** (≤6 por horizonte), registro previo,
   inmutable, sin repetición ni trial 19.

## DECISIÓN — Autorización de B11-B congelada cuantitativamente

B11-B (ejecución pasiva) **no está autorizada** y sólo podrá autorizarse si ≥1
candidato B11-A cumple simultáneamente los nueve criterios cuantitativos del
contrato/config, con estas definiciones **no discrecionales**:

- **«Sustancialmente menor»** = neto TAKER_BASE > **−0.10** (vs −0.4783 del
  mejor M2 B10 comparable: reducción ≥79 % de la pérdida).
- **«Suficientemente cercanos»** = costos totales ≤ **1.25 ×** retorno bruto
  (con bruto > 0).
- **«Estabilidad mínima»** = ≥60 % de meses TRAIN con IC positivo **y** ningún
  activo >40 % del |P&L| bruto **y** ≥8 símbolos contribuyen.
- **Reducción de turnover ≥60 %** = turnover total TRAIN ≤ **420.0**
  (baseline congelado 1 049.0, mejor M2 B10).

Si ningún candidato cumple: **`B11_A_CLOSED_NO_EXECUTION_CASE`**.

## Prohibiciones vinculadas

No cambiar este freeze tras el primer trial. No relajar criterios tras observar
resultados. Este freeze **no autoriza** ejecutar B11-A: la campaña exige un
acto USER nuevo. Sin campañas, backtests, descargas, shadow, Demo, mainnet,
dinero real ni VALIDATION/TEST/OOS en esta fase.
