# Contrato B11 — Cost-aware intraday reversal 2h–8h (freeze; no ejecutado)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato técnico y científico del gate B11 (dos etapas: viabilidad económica y ejecución pasiva).
**Autoridad:** mandato USER B11 2026-07-23; freeze `docs/gates/b11/decisions/B11_RESEARCH_FREEZE.md`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno (nuevo gate B11).
**Identidad:** `B11-COST-AWARE-INTRADAY-REVERSAL-2H-8H`.
**No contiene:** resultados, trials, backtests, descargas ni autorización de ejecución; VALIDATION/TEST/OOS quedan fuera.

## Motivación (HECHO)

B10 cerró `CLOSED_NO_PASS`, pero su familia M2 (reversal cross-sectional)
mostró **rank IC positivo** (+0.0074..+0.0299) destruido por los costos taker
al turnover requerido (≈1 000–3 800 en TRAIN). B11 ataca exactamente esa
brecha: **la misma señal con rotación estructuralmente menor** (horizontes
2h–8h, bandas anchas, histéresis, filtros) y, sólo si la etapa A lo justifica,
una investigación de **ejecución pasiva** con datos adecuados. No se promete
rentabilidad ni se fuerza PASS.

## Etapas (DECISIÓN)

- **B11-A — viabilidad económica** (`FROZEN_NOT_EXECUTED`): campaña TRAIN-only
  sobre el dataset B10 existente para medir si el reversal a 2h–8h conserva IC
  con turnover ≥60 % menor y pérdida neta sustancialmente reducida.
  **B11-A no puede pasar mediante maker** ni mediante el benchmark sin costos.
- **B11-B — ejecución pasiva** (`NOT_AUTHORIZED`): sólo puede autorizarse si
  ≥1 candidato B11-A cumple el gate cuantitativo congelado (abajo) y tras
  verificar disponibilidad de datos de ejecución
  ([requisitos](../gates/b11/decisions/B11_EXECUTION_DATA_REQUIREMENTS.md)).

## B11-A — freeze (DECISIÓN, congelado en config v1.0)

- **Datos:** dataset B10 `b10_multiasset_6d0133d5494d6aa2a3a0` (manifest
  SHA-256 `e43076bc…c658ca`), barras base 15m, **sólo TRAIN**; sin descargas
  nuevas; VALIDATION/TEST sellados intactos.
- **Señal:** reversal cross-sectional calculada **cada 1h**; horizontes 2h/4h/
  8h (principal 4h **sin privilegio en los gates**); rebalanceos 2h/4h/8h;
  forced-flat diario UTC; overnight bloqueado.
- **Costos:** TAKER_BASE y TAKER_ADVERSE obligatorios (modelo B10 heredado).
- **Universo:** el mensual point-in-time causal de B10
  (`survivorship_bias_fully_eliminated=false` se mantiene declarado).
- **Filtros congelados:** no-trade band 0.05; histéresis entrada |z|≥1.0 /
  salida |z|<0.25; liquidez (rel_quote ≥0.5, ADV ≥50 M USD); régimen (sin
  entradas con vol de mercado > percentil trailing 0.95); beta-neutralidad y
  límites de concentración B10 (peso ≤0.15, 4+4/2+2, gross ≤1, |net| ≤0.05).
- **Benchmarks:** FLAT, M2-B10 comparable, random ranks con seeds congelados,
  permutación de señal, no-cost sólo diagnóstico.
- **Validación:** walk-forward expanding purgado 8 folds; embargo = purge = 96
  barras 15m (≥ horizonte máximo 8h); preprocesado fold-local; seeds
  congelados (master 20260724).
- **Presupuesto:** **18 trials máximo** (≤6 por horizonte 2h/4h/8h), registro
  previo a ejecución, inmutable. **Stop condition:** si tras 9 trials ningún
  candidato tiene bruto>0 e IC medio>0, cierre anticipado.

## Gate de autorización de B11-B (DECISIÓN, cuantitativo y congelado)

B11-B sólo se autoriza si ≥1 candidato B11-A cumple **todo** simultáneamente:

1. retorno bruto > 0;
2. rank IC promedio > 0;
3. ≥60 % de folds con IC positivo;
4. **reducción de turnover ≥60 %** frente al M2 B10 comparable: turnover total
   TRAIN ≤ **420.0** (baseline congelado 1 049.0 del mejor M2 B10);
5. **pérdida TAKER_BASE «sustancialmente menor»** ≡ neto TAKER_BASE > **−0.10**
   (reducción ≥79 % de la pérdida frente al mejor M2 B10, −0.4783);
6. **costos «suficientemente cercanos» al edge bruto** ≡ costos totales ≤
   **1.25 ×** retorno bruto (un ahorro pasivo plausible del 40–60 % de los
   costos taker podría volver el neto positivo);
7. **«estabilidad mínima»** ≡ ≥60 % de meses TRAIN con IC positivo **y** ningún
   activo aporta >40 % del |P&L| bruto **y** ≥8 símbolos contribuyen;
8. cero leakage;
9. cero consumo de VALIDATION/TEST/OOS.

Si ningún candidato cumple: **`B11_A_CLOSED_NO_EXECUTION_CASE`** (sin relajar
criterios, sin trials extra, sin abrir VALIDATION).

## B11-B — alcance futuro no autorizado (DECISIÓN)

Modelo de ejecución pasiva con: post-only rejection, no-fill, partial fill,
timeout, cancel/replace, adverse selection, fallback taker limitado,
fees/rebates point-in-time, spread realista y oportunidad perdida. **No** se
estiman fill probability / time-to-fill / colas sólo con barras 15m; **no** se
afirma posición exacta de cola sin Level 3. **Un escenario maker optimista
nunca podrá producir PASS.** Fuentes por evaluar y disponibilidad de datos: ver
[`B11_EXECUTION_DATA_REQUIREMENTS.md`](../gates/b11/decisions/B11_EXECUTION_DATA_REQUIREMENTS.md).

## Invariantes

Se preservan `B8_DEMO_CANARY_CONSUMED_RECOVERED`, `B9_CLOSED_NO_PASS`,
`B10_CLOSED_NO_PASS`, B5/B5.1/B7, releases y VALIDATION/TEST/OOS sellados.
`profitable_strategy_demonstrated=false`. Este contrato **no autoriza**
campañas, backtests, descargas, shadow, Demo, mainnet ni dinero real; la
ejecución de B11-A exige un acto USER nuevo y separado.
