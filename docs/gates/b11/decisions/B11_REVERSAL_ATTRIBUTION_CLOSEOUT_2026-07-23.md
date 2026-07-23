# B11 — Cierre del diagnóstico económico del reversal (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** atribución de la discrepancia entre rank IC positivo y retorno bruto negativo en B11-A.
**Autoridad:** mandato USER de diagnóstico 2026-07-23; evidencia B11-A congelada; reglas de clasificación pre-declaradas en `b11alpha/attribution.py`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** trials nuevos, tuning, campañas, correcciones aplicadas ni autorización de B11-B/B12.

## Clasificación: `PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE`

Las reglas congeladas (declaradas en código antes de observar resultados)
clasificaron el hallazgo como **destrucción del edge bruto por la construcción
del portafolio**: existe un spread de cola negociable positivo y estable antes
del portafolio, la captura cruda de la MISMA señal congelada es positiva, y
pasos concretos del waterfall la vuelven negativa. **Con una limitación
económica central (abajo): el edge bruto recuperable es ~100× menor que la
barrera de costos taker; esta clasificación NO implica que exista una
estrategia viable detrás de una mejor construcción.**

## Método (HECHO)

Replay determinista de 3 trials registrados (mejor bruto `B11A-002`, menor
turnover `B11A-007`, mejor IC `B11A-001`; todos lookback 1h) con verificación
exacta contra el registry: `pnl_series_sha256`, bruto, turnover y P&L por
símbolo reproducidos (reconstrucción de posiciones idéntica al motor,
incluida la regla de arranque de día flat y el escalado por participación).
Cero trials nuevos, cero tuning, cero descargas, sellados intactos. La
variante final del waterfall reproduce bit a bit los pesos congelados.

## Resultado (HECHO)

**1. La señal tiene spread bruto pequeño pero real a 2h.** Top-4 − bottom-4
(EW, forward 2h) = **+0.00021** por fila de señal; 52.3 % de filas positivas;
**7/8 folds positivos**; cuantiles monotónicos. A 4h el spread cae a +0.000059
(5/8 folds) y el cuantil extremo superior se vuelve negativo (no monotónico):
el reversal de los perdedores extremos deja de pagar más allá de ~2h. El edge
sobrevive a saltarse la primera hora (+0.000186 a 2h).

**2. La captura cruda de la señal es positiva; la construcción la destruye.**
La variante V1 (rebalanceo 1h, top4/bottom4 EW, overnight) rinde **+0.0433**
bruto en TRAIN. El waterfall hasta la construcción congelada:

| Paso | R=2h (002/001) | R=8h (007) |
|---|---|---|
| V1 captura cruda 1h EW overnight | +0.0433 | +0.0433 |
| V2 + forced-flat diario | −0.0253 → +0.0180 | −0.0253 → +0.0180 |
| V3 + grid de rebalanceo | **+0.4432** → +0.4612 | **−0.2997** → −0.2818 |
| V4 + histéresis/régimen | **−0.4267** → +0.0345 | −0.0166 → −0.2984 |
| V5 + retención por horizonte | ~0 | 0 |
| V6 + invvol/beta/caps | −0.045 → **negativo** | **+0.1793** → −0.1190 |
| V7 + banda 0.05 (congelado) | −0.028..−0.030 | +0.0236 → −0.0954 |

Componentes responsables del flip acumulado a ≤0: **V6 (sizing
invvol + neutralización de beta + caps)** en R=2h y **V3 (rebalanceo
discreto)** en R=8h. El **forced-flat** cuesta −0.025 de forma consistente.
Los deltas gigantes y opuestos de V3/V4 entre cadencias (+0.44/−0.43 en 2h;
−0.30 en 8h) muestran que a estos niveles el efecto de la construcción está
dominado por la varianza de fase, otra evidencia de que el edge subyacente es
diminuto frente al ruido.

**3. La pierna LONG destruye sistemáticamente.** En los 3 trials congelados:
LONG (comprar perdedores extremos) pierde −0.231/−0.234/−0.267 con hit rate
0.47–0.48; SHORT (vender ganadores extremos) gana +0.200/+0.192/+0.171 con hit
0.52–0.53 (orden 002/001/007). El payoff del reversal en la cola es asimétrico: sólo el lado corto
pagó en TRAIN.

**4. IC y P&L están estructuralmente desacoplados.** El fold IC fue positivo
en 8/8 folds y sin embargo el bruto del portafolio fue negativo en 4/8
(corr IC–bruto 0.02–0.53). El rank IC promedia toda la sección cruzada de ~12
nombres; el portafolio sólo negocia la cola |z|≥1 con 4+4 posiciones,
truncada por forced-flat (61 % de trades truncados en R=8h, retorno medio
−0.00016 vs +0.000065 en completos) y con exposición media 0.15 (caps).

**5. Aunque no se destruyera, el edge no paga costos.** La captura cruda
+0.0433 exige turnover 7 975: **0.054 bps por unidad de turnover**, contra una
barrera taker de ≥5.5 bps por lado (fee+spread+impacto). El edge bruto por
trade del mejor caso es ~100× menor que su costo de captura. Coherente con el
no-cost −0.094 del mejor candidato B11-A y con B10.

## Consecuencias (DECISIÓN)

- **No se corrige ni se reejecuta nada**: los componentes responsables quedan
  documentados; cualquier campaña nueva exigiría un acto USER con freeze
  previo. Este diagnóstico no la diseña ni la autoriza.
- **B11-B permanece `NOT_AUTHORIZED`** y sin caso: la limitación de costos
  (punto 5) es independiente de la construcción.
- Trials 10–18 siguen PLANNED sin ejecutar; sin trial 19; métricas históricas
  B10/B11-A intactas; `profitable_strategy_demonstrated=false`;
  VALIDATION/TEST/OOS sellados.

## Limitaciones (LIMITACIÓN)

TRAIN-only (341 d, 12 meses de universo); 3 de 9 trials analizados (los 3
seleccionados por categorías pre-declaradas; brazo lookback 4h sin ejecutar);
el spread de cola a 2h, aunque estable, es de +2 bps por señal y no constituye
evidencia de estrategia; la asimetría LONG/SHORT y los efectos de construcción
dependen de la cadencia y podrían no generalizar; survivorship declarado del
universo B10.

Evidencia legible por máquina:
[`../evidence/B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json`](../evidence/B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json).
