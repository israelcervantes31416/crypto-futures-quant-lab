# B12-E14 — Cierre del TEST final (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen del consumo exact-once de TEST para E14; cierre definitivo del candidato.
**Autoridad:** mandato USER 2026-07-23 (control técnico integral); freeze `configs/track_b/b12_e14_final_test_v1.0.json`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** tuning sobre TEST, variantes, reapertura de sellados ni bot.

## Dictamen: `E14_FINAL_TEST_FAIL` → `E14_REJECTED_AFTER_FINAL_TEST`

El E14 original e inmutable se evaluó **una sola vez** sobre TEST
[2026-03-28, 2026-07-19), 113 días, tras conciliación contable exacta de
VALIDATION (bruto − costos + funding = neto aritmético, diff 2.2e-7;
compounding verificado a 8.9e-16). **El gate congelado de 17 criterios falla
en 4**: Sharpe 0.702 < 0.75; bloques positivos 3/8 (0.375 < 0.55); símbolos
positivos 6 < 12; concentración por símbolo 0.358 > 0.35. No se ajusta, no se
reintenta, no se prueba ninguna variante: **E14 queda cerrado**.

## Resultado completo (HECHO)

| Métrica | TRAIN 341d | VALIDATION 114d | TEST 113d |
|---|---|---|---|
| Bruto | +0.5563 | +0.3952 | **+0.1367** |
| Neto BASE | +0.5258 | +0.4022 | **+0.0636** |
| Neto ADVERSE | +0.4812 | +0.3851 | **+0.0495** |
| Sharpe | 2.00 | 4.15 | **0.70** |
| MaxDD | 0.119 | 0.059 | 0.152 |
| Edge/turnover | 34.1 bps | 68.1 bps | **22.2 bps** |
| LONG / SHORT | +0.31/+0.24 | +0.26/+0.14 | **+0.111/+0.026** |
| Trades | 326 | 116 | 123 |

TEST: meses 3/4 positivos (jun −0.046); bloques [−0.011, +0.102, −0.020,
+0.031, +0.039, −0.056, −0.014, −0.001]; **SIRENUSDT aporta 35.8 % del
|P&L|** y con LABUSDT y ZECUSDT concentran lo esencial del bruto mientras
BTC/ETH/NEAR restan; peor día −0.0437; ES₅ −0.0225; cero overnight;
conciliación exacta; `attempts_started=1`, `rerun_allowed=false`,
`additional_oos_opened=false`.

## Interpretación (LIMITACIÓN → HECHO económico)

El neto positivo en ambos escenarios confirma que la continuación intradía
tardía **sobrevive costos también en TEST** (22 bps/u ≈ 4× la barrera), pero
el efecto es **régimen-dependiente y episódico**: la degradación monótona del
edge por unidad (68→22 bps), la muerte de la pierna SHORT y la migración del
P&L hacia 3 small-caps recientes son exactamente el perfil que el gate de
estabilidad/diversificación existe para rechazar. VALIDATION (dic–feb)
sobreestimó el efecto por régimen favorable; el gate final lo corrigió. **El
proceso funcionó: la evidencia se impuso al entusiasmo.**

## Consecuencias (DECISIÓN)

- **E14 cerrado sin tuning retrospectivo**; no existen E14b ni variantes; los
  parámetros quedan como referencia histórica.
- **TEST consumido irreversiblemente**: ya no existe ningún split sellado.
  Cualquier candidato futuro solo puede probarse fuera de muestra con
  **evidencia forward** (shadow prospectivo sobre datos posteriores a
  2026-07-19 / tiempo real), jamás reutilizando TEST como espacio de búsqueda.
- `profitable_strategy_demonstrated=false`. Sin bot, sin shadow E14, sin
  Demo, sin mainnet, sin dinero real.
- **Dirección de la siguiente generación** (diseño, no campaña): partir del
  único hecho robusto tri-muestra — el edge bruto tardío existe pero es débil
  y episódico —; imponer diversificación estructural en la construcción (caps
  por símbolo y por clase de liquidez dentro de la estrategia, no solo en el
  gate); exigir robustez multi-régimen en TRAIN+VALIDATION (ambos conocidos) y
  cerrar con shadow forward pre-congelado como única prueba fuera de muestra.
  Una campaña así exige su propio freeze y un acto USER nuevo.

Evidencia legible por máquina:
[`../evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json`](../evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json);
marker: [`../evidence/B12_E14_FINAL_TEST_CONSUMPTION.jsonl`](../evidence/B12_E14_FINAL_TEST_CONSUMPTION.jsonl);
snapshot: [`../evidence/B12_E14_FINAL_TEST_PREOPEN_SNAPSHOT.json`](../evidence/B12_E14_FINAL_TEST_PREOPEN_SNAPSHOT.json).
