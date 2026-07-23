# B12 — Cierre del descubrimiento autónomo de alpha (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen de la campaña TRAIN B12 (descubrimiento autónomo).
**Autoridad:** mandato USER B12 2026-07-23; config congelado v1.0; gate finalista congelado pre-resultados.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** VALIDATION/TEST/OOS, maker, shadow, Demo, apalancamiento como fuente de edge, ni autorización posterior alguna.

## Dictamen: `B12_CLOSED_NO_ROBUST_ALPHA`

**Cero finalistas** superan el gate congelado de 17 criterios. Se ejecutaron
**22 de 30 experimentos** pre-registrados (etapa 1: 12 de falsificación;
etapa 2: 10 de profundización sobre las familias promovidas). El criterio
decisivo fue **PBO = 0.429 > 0.25**: en el 43 % de las particiones simétricas
de folds, el mejor experimento in-sample quedó bajo la mediana out-of-sample —
la búsqueda secuencial muestra riesgo material de sobreajuste de selección y
el gate congelado no se debilita tras observar resultados.

## Hallazgo principal (HECHO) — primera superación de la barrera de costos

A diferencia de B5–B11, **la campaña encontró edge bruto que sobrevive costos
taker en TRAIN**. La familia `DAY_TSMOM` tardía (continuación del movimiento
del día decidida a las 16:00 UTC, tenencia hasta el cierre forzoso) y la
familia `VOL_COMPRESSION_BREAKOUT` produjeron netos positivos en BASE y
ADVERSE:

| Exp | Hipótesis | Bruto | Neto BASE | Neto ADV | Sharpe | DD | e/t (bps/u) |
|---|---|---|---|---|---|---|---|
| **E14** H16 z≥1.25 | continuación tardía selectiva | +0.556 | **+0.526** | **+0.481** | 2.00 | 0.119 | 34.1 |
| E05 H16 z≥1.0 | continuación tardía | +0.459 | +0.243 | +0.184 | 0.80 | 0.313 | 17.4 |
| E16 H18 z≥1.0 | continuación al cierre | +0.466 | +0.221 | +0.149 | 0.79 | 0.250 | 14.7 |
| E13 H16 w0.125 | amplitud 8 slots | +0.228 | +0.136 | +0.112 | 0.81 | 0.166 | 17.3 |
| E09 compresión 0.6× | ruptura tras compresión | +0.192 | +0.114 | +0.090 | 0.82 | 0.133 | 18.6 |
| E21 compresión w0.125 | amplitud | +0.105 | +0.068 | +0.058 | 0.94 | 0.069 | 19.7 |
| E12 short-offspring | corto ganadores 2h | +0.231 | +0.050 | +0.002 | 0.34 | 0.157 | 9.6 |

Eliminados en falsificación (bruto ≤0 o e/t <3 bps/u): H08 temprano, residual,
breakout largo sin compresión, ambas variantes de carry de funding. El
benchmark de días de entrada aleatorios rinde −0.19 neto (la estructura no
genera el edge por sí sola).

## El near-miss E14 (HECHO, no finalista)

`B12-E14-DAY_TSMOM-SYM-H16-Z125` pasa **16 de 17 criterios**, incluido
DSR = 0.928 (≥0.90), y falla **únicamente PBO**. Diagnósticos adversariales:
sobrevive el stress de costos spread×3/slippage×4 (neto +0.438); excluir su
símbolo dominante deja +0.444; es positivo en ambos regímenes de vol (alta
+0.357 / baja +0.092); ambas piernas pagan (L +0.312 / S +0.244); 24 símbolos,
concentraciones 0.14/0.21/0.08. Perturbaciones registradas: H18 y w0.125 y
z1.0 confirman la vecindad; **H14 y H12 no sobreviven costos** — el efecto es
específico de la ventana tardía 16:00–18:00 UTC. Sensibilidad de exposición
(capa de sizing, no edge): a 2× el DD simulado es 0.231 y el peor día −0.119;
a 5×, DD 0.525. Nada de esto convierte a E14 en finalista: el PBO de la
búsqueda global lo bloquea y esa es exactamente la función del criterio.

## Corrección técnica documentada (HECHO)

El primer cómputo de DSR devolvió 0.0 uniforme (incluido un candidato con
Sharpe 2.0): bug de unidades en el cierre (Sharpes anualizados pasados a una
función que compara Sharpes por barra; var_sr inflada ~35 000×). Corregido con
guard de regresión (`test_dsr_requires_per_bar_sharpe_units`); en B10 el mismo
patrón de uso no fue material (todos los Sharpe negativos). La corrección es
uniforme y previa a cualquier clasificación; el gate no cambió.

## Consecuencias (DECISIÓN)

- `B12_CLOSED_NO_ROBUST_ALPHA`; `profitable_strategy_demonstrated=false`.
- No se ejecutan los 8 experimentos restantes del presupuesto; no hay
  experimento 31; el registry queda inmutable y versionado.
- La vía canónica para el near-miss E14 sería una evaluación **VALIDATION**
  sellada bajo un acto USER nuevo y separado — este cierre **no** la autoriza,
  ni autoriza TEST/OOS/shadow/Demo/mainnet/dinero real.
- VALIDATION/TEST/OOS permanecen sellados; B10/B11 intactos; sin maker.

## Limitaciones (LIMITACIÓN)

TRAIN-only (341 d, un solo ciclo de mercado); la etapa 2 persiguió ganadores
de la etapa 1 (sesgo de selección secuencial que el PBO precisamente detecta);
el efecto DAY_TSMOM tardío es sensible al timing (H12/H14 fallan); costos
modelados (spread proxy + impacto), no medidos; survivorship declarado del
universo B10; el análisis de apalancamiento asume escalado lineal de costos
sin caps de participación ni liquidación intrabarra.

Evidencia legible por máquina:
[`../evidence/B12_DISCOVERY_RESULT_2026-07-23.json`](../evidence/B12_DISCOVERY_RESULT_2026-07-23.json);
registry: [`../evidence/B12_EXPERIMENT_REGISTRY.jsonl`](../evidence/B12_EXPERIMENT_REGISTRY.jsonl).
