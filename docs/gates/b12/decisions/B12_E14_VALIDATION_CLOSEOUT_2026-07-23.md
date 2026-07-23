# B12-E14 — Cierre de la validación única (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen del consumo exact-once de VALIDATION para E14.
**Autoridad:** mandato USER 2026-07-23; freeze `B12_E14_VALIDATION_FREEZE.md`; config congelado v1.0.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** TEST, OOS, shadow, Demo, producción ni afirmación de rentabilidad demostrada.

## Dictamen: `B12_E14_VALIDATION_PASS`

`B12-E14-DAY_TSMOM-SYM-H16-Z125` (configuración exacta e inmutable del
registry B12, spec_sha256 `adfc4d9e…9585c`) se evaluó **una sola vez** sobre
VALIDATION [2025-12-08, 2026-03-28), 114 días, 10 944 barras 15m, con los
bares TRAIN usados únicamente como warmup causal. **Los 16 criterios del gate
congelado pasan** (`gate.failed = []`). Cero tuning, cero variantes, cero
benchmarks adaptativos, exposición base 1×, TAKER only.

## Resultado (HECHO)

| Métrica | TRAIN (341 d) | VALIDATION (114 d) |
|---|---|---|
| Bruto | +0.5563 | **+0.3952** |
| Neto TAKER_BASE | +0.5258 | **+0.4022** |
| Neto TAKER_ADVERSE | +0.4812 | **+0.3851** |
| Sharpe neto BASE | 2.00 | **4.15** |
| MaxDD BASE / ADVERSE | 0.119 / 0.122 | **0.059 / 0.063** |
| Turnover | 163 | 58 |
| Edge bruto / turnover | 34.1 bps/u | **68.1 bps/u** |
| Trades / hit rate | 326 / — | 116 / 0.560 |
| LONG / SHORT bruto | +0.312 / +0.244 | +0.257 / +0.138 |

Estabilidad VALIDATION: **7/8 bloques temporales positivos**; **3/4 meses
positivos** (dic −0.007, ene +0.206, feb +0.142, mar parcial +0.008); 16
símbolos contribuyentes, **13 positivos**; concentración por símbolo 0.231
(≤0.35); peor día −0.0176; ES diario 5 % −0.0142; costos BASE 0.0388; funding
−0.007; **cero violaciones overnight; conciliación exacta motor↔reconstrucción;
cero acceso a TEST/OOS**. Ratios diagnósticos (no vinculantes): neto
VAL/TRAIN 0.765 en 1/3 del tiempo (mejora por día), Sharpe ×2.07, DD −0.059.

## Exact-once (HECHO)

Marker append-only versionado
([`B12_E14_VALIDATION_CONSUMPTION.jsonl`](../evidence/B12_E14_VALIDATION_CONSUMPTION.jsonl)):
línea OPENED escrita antes del primer byte sellado (`attempts_started=1`,
`rerun_allowed=false`) y línea COMPLETED con el hash del resultado.
**El presupuesto VALIDATION de E14 queda consumido irreversiblemente**; una
segunda evaluación económica es estructuralmente rechazada. Snapshot
pre-apertura de los 70 sellados persistido sin leer barras
([`B12_E14_VALIDATION_PREOPEN_SNAPSHOT.json`](../evidence/B12_E14_VALIDATION_PREOPEN_SNAPSHOT.json)).
**TEST y OOS permanecen sellados e intactos.**

## Interpretación (LIMITACIÓN)

El PASS es la primera evidencia fuera de la muestra de entrenamiento de que la
continuación intradía tardía sobrevive costos taker — pero: son **114 días de
un solo régimen** (dic 2025–mar 2026, favorable al efecto: enero concentra
57 % del |P&L| mensual); la mejora vs TRAIN sugiere regimen-dependencia, no
superioridad estructural; los costos siguen siendo modelados (spread proxy +
impacto), no medidos; el candidato salió de una búsqueda cuyo PBO global fue
0.429 y una validación única no elimina ese riesgo — lo reduce.
`profitable_strategy_demonstrated=false` se mantiene.

## Consecuencias (DECISIÓN)

- El PASS **no** autoriza TEST, OOS, shadow, Demo, mainnet, dinero real ni
  producción; cualquier paso posterior exige un acto USER nuevo y separado.
- E14 no se modifica tras observar VALIDATION; no existen E14b ni variantes.
- El cierre histórico `B12_CLOSED_NO_ROBUST_ALPHA` de la campaña de
  descubrimiento no cambia: este acto es una validación posterior autorizada
  por mandato, no una reapertura de la campaña.

Evidencia legible por máquina:
[`../evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json`](../evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json).
