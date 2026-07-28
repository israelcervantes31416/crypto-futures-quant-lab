# B25 — cierre exact-once de TRAIN: `B25_TRAIN_NO_PASS` (2026-07-28)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** clasificación terminal de TRAIN en B25 y frontera de promoción
**Autoridad:** contrato B25, protocolo congelado `f8ca9b71…e1bc6348` y corrida
TRAIN exact-once
**Última revisión:** 2026-07-28
**Sustituye:** estado B25 `PROTOCOL_FROZEN_TRAIN_NOT_CONSUMED`
**No contiene:** autorización para VALIDATION, TEST, shadow, Demo, mainnet o
dinero real, ni retuning posterior al resultado

Protocolo congelado: `f8ca9b713dd660b0fbcb050dd34d79ffc7d3e743890198785262ccd4e1bc6348`
Dataset: `b24_multiyear_c5837d35e1ebe8836e05` (40 símbolos, WARMUP+TRAIN, 187 104 barras de 15 min)
Escenario promocional congelado antes de seleccionar: `BASE_TAKER_EXECUTABLE`
Regla de selección congelada: mayor P&L neto en `FOLD_ISOLATED` entre los candidatos registrados
Candidato seleccionado: **`B25-H4-HIERARCHICAL-FULL`**

Veredicto: **`B25_TRAIN_NO_PASS`** — 15 de 33 criterios obligatorios fallidos.

VALIDATION **no se abre**. TEST **no se abre**. No hay shadow ni Demo B25.
`profitable_strategy_demonstrated` permanece `false`.

## 1. El hecho económico decisivo

| Concepto | Valor |
|---|---|
| Edge bruto | **+12.91 bps del notional operado** (+1 510.72 USDT) |
| Costo ejecutable | **12.52 bps del notional** (comisiones 1 170.05, ejecución 382.74, funding −88.38) |
| Neto | **+0.40 bps del notional** (+46.31 USDT en 3.5 años sobre 5 000 de equity) |
| Expectativa por operación | **+0.0099 USDT** |
| Profit factor | 1.0039 |
| Operaciones | 4 696 · días activos 1 190 · hit rate 48.81 % · payoff 1.053 |

El edge bruto es **real y positivo**. Es también **1.032 × el costo**. Todo el
resultado neto de tres años y medio cabe dentro del ruido de una comisión.

Esto es un avance frente a B22, donde el incumbent no tenía borde bruto en
absoluto (−2.34 bps contra 13.20 de costo). B25 sí lo tiene: +12.91 bps. No
alcanza.

## 2. Por qué no pasa

| Criterio | Observado | Requerido |
|---|---|---|
| Profit factor | 1.0039 | ≥ 1.10 |
| Folds independientes positivos | 3/7 = 0.429 | ≥ 0.60 |
| Mediana por fold | **−41.43 USDT** | > 0 |
| CSCV PBO | **0.757** | ≤ 0.50 |
| Deflated Sharpe Ratio | **0.271** | ≥ 0.90 |
| White Reality Check p | **0.829** | ≤ 0.10 |
| Drawdown máximo | 0.2433 | ≤ 0.20 |
| Turnover | 467.9 unidades de equity | ≤ 300 |
| Concentración anual | 0.520 | ≤ 0.50 |
| Neto sin el mejor mes | −253.03 | > 0 |
| Neto sin el mejor año | −558.76 | > 0 |
| Neto con costos ×1.5 | **−736.54** | > 0 |
| Neto con costos ×2 | −1 032.33 | ≥ −100 |
| Neto en escenario adverso | −563.87 | ≥ −100 |
| Capital continuo | **−12.56** | > 0 |

Los tres números que zanjan el asunto:

1. **Costos ×1.5 → −736.54.** Un 50 % más de costo no reduce el margen: lo
   invierte y lo multiplica. No hay colchón.
2. **CSCV PBO 0.757 con pendiente de degradación −0.818.** Elegir el mejor
   candidato dentro de muestra predice un desempeño *peor* que la mediana fuera
   de muestra. La pendiente negativa es la firma de la selección por ruido.
3. **DSR 0.271 con Sharpe observado 0.00223 diario frente a un máximo esperado
   bajo la nula de 0.0193.** El Sharpe observado está **por debajo** de lo que
   seis intentos producirían por azar. El bootstrap de bloques del neto diario lo
   confirma: media 0.036, intervalo al 90 % [−0.744, 0.828], P(media > 0) = 0.537.

## 3. Todo el conjunto de intentos

| Intento | Bruto | Neto | Ops | PF | Folds+ | Mediana fold | maxDD |
|---|---|---|---|---|---|---|---|
| H1 baseline simple | 189.26 | −362.67 | 2 009 | 0.9501 | 0.57 | +31.16 | 0.2010 |
| H2 espacio de estados | 964.00 | −376.74 | 4 270 | 0.9658 | 0.29 | −130.26 | 0.1780 |
| H3 microestructura/carry | 384.52 | −690.62 | 3 542 | 0.9230 | 0.29 | −20.70 | 0.2474 |
| **H4 jerárquico completo** | **1 510.72** | **+46.31** | 4 696 | 1.0039 | 0.43 | −41.43 | 0.2433 |
| A1 = H2 sin espacio de estados | 822.50 | −394.67 | 3 862 | 0.9607 | 0.29 | −44.63 | 0.2818 |
| A2 = H4 con escala constante | 1 456.28 | +32.60 | 4 574 | 1.0025 | 0.29 | −38.25 | 0.1919 |

Ningún candidato pasa. La auditoría independiente es `valid = True` en los seis,
con error de recomputación **exactamente 0** en gross, comisiones, ejecución,
funding y participación, e identidad del ledger a 1.1·10⁻¹¹ USDT.

### Las ablaciones confirman la escalera de complejidad, y confirman que no basta

- **El bloque de espacio de estados sí aporta**: H2 contra A1 gana +141.50 de
  bruto y +17.93 de neto. El filtro de Kalman conmutado no es decoración.
- **La escala condicional HAR sí aporta**: H4 contra A2 gana +54.44 de bruto y
  +13.71 de neto.

Ambas mejoras son correctas en signo y **despreciables en magnitud** frente a los
1 424.42 USDT de costo total. La complejidad se pagó a sí misma y nada más.

## 4. Los centinelas funcionaron, y eso importa

| Centinela | Resultado | Interpretación |
|---|---|---|
| Permutación de labels por bloques | neto −331.13, PF 0.825, criterios núcleo **no** superados | el arnés no encuentra señal en ruido |
| Features desplazadas una barra al futuro | neto **+34 693.55** en 15 935 operaciones | el arnés **sí** ve un edge cuando existe |

El segundo es el que hace creíble el `NO_PASS`. Un arnés incapaz de detectar
fuga tampoco podría detectar alpha, y cualquier resultado negativo sería
inconcluyente. Con fuga deliberada el motor produce 750 veces el neto del
candidato real. El `NO_PASS` no es un artefacto de medición: es la respuesta.

## 5. Calibración: esto sí pasó

| Métrica | Valor | Nominal |
|---|---|---|
| Cobertura central 90 % | **0.8984** | 0.90 |
| Cobertura por cuantil | 0.0446 / 0.2336 / 0.4795 / 0.7338 / 0.9430 | 0.05 / 0.25 / 0.50 / 0.75 / 0.95 |
| Error de calibración esperado | 0.0420 | ≤ 0.06 |
| Brier | 0.2530 | — |
| Coeficiente de información | **0.0391** | — |
| `se_mu` medio | **41.2 bps** | — |
| `sigma` medio | **436.7 bps** | — |

606 596 oportunidades de evaluación. La ley conformal entrega su cobertura
nominal; las probabilidades están calibradas; el sesgo medio del pronóstico es
−5.17 bps sobre un MAE de 311.5 bps.

Y ahí está el resultado científico de la misión: **la separación de
incertidumbres es correcta, y demuestra que el problema no es el modelo.** Con
`se_mu = 41 bps` y `sigma = 437 bps`, un límite inferior sobre el *resultado*
exigiría ~718 bps de media condicional —inexistente— mientras que el límite sobre
la *media condicional* exige ~41 bps contra un costo de 12.5 bps. El criterio de
B24 no era ninguno de los dos, y por eso su gate no tenía contenido estadístico.

El IC de 0.0391 es real, no cero. Simplemente no paga 12.52 bps por vuelta.

## 6. Lo que sí funcionó operativamente

- Duración media 9.37 h, mediana 6.0 h, máxima **exactamente 23.0 h**. La banda
  1–23 h se respeta y el tope absoluto no se viola nunca.
- Salidas: 78.8 % por deterioro del valor de acción, 17.5 % por tope de 23 h,
  3.5 % por stop, 10 por frontera de fold. La política **sí** cierra antes cuando
  el edge se deteriora.
- Abstención 51.6 %. 437 946 rechazos por `NO_ADMISSIBLE_SIDE` y 66 074 por
  régimen no operable. La política **sí** se abstiene cuando no hay ventaja.
- LONG 2 920 / SHORT 1 776; participación de mercado media 1.22·10⁻⁴, máxima
  1.0·10⁻³ (en el tope). Concentración por símbolo 0.090, HHI 0.044.
- Error entre costo planificado y costo realizado: media 8.2·10⁻⁵ bps, p95 0.44
  bps. La decisión y el fill comparten función e insumos.
- Cero salidas a precio rancio, cero reintentos obligatorios, cero intents sin
  ejecutar, cero devengos de funding perdidos en huecos, máxima desviación de la
  rejilla de cantidad 4.7·10⁻¹⁰ pasos.

## 7. Dónde estaba el dinero, y dónde no

Neto por año: **2021 +605.07**, 2022 −462.27, 2023 −94.32, 2024 −2.17.

Todo el resultado vive en el segundo semestre de 2021 y se erosiona
monótonamente después. Eso es consistente con una hipótesis simple y desagradable:
el borde que el modelo captura era una ineficiencia de un mercado más joven y
menos competido, y se ha ido cerrando. Quitar 2021 deja −558.76.

Neto por fold: +605.07, −542.09, +79.82, −52.89, −41.43, +197.52, −199.69.

## 8. Defecto abierto encontrado *después* del resultado

`net_by_regime` muestra que **el 100 % de las operaciones ocurrió en régimen
`RANGE`**. La clasificación de tendencia nunca se activa: compara una media de
retornos del factor sobre 4 días contra una volatilidad EWMA **por barra**, de
modo que el cociente es del orden de `1/√384 ≈ 0.05` y prácticamente no puede
alcanzar el umbral de 0.35. En la práctica la capa de régimen actuó sólo como
filtro de `TRANSITION`/`UNKNOWN` (66 074 rechazos), no como discriminador
tendencia/rango.

Es un defecto de escala en mi propia capa de régimen. **No se corrige ni se
reejecuta**: hacerlo sería retuning posterior al resultado, que el protocolo
prohíbe. Queda registrado como defecto abierto para una misión posterior, con la
observación de que su corrección no cambia el hecho central —12.91 bps de bruto
contra 12.52 de costo— sino, como máximo, cómo se reparte.

## 9. Lectura honesta y frontera

El motor está bien construido y mide bien. La política se abstiene, dimensiona
por riesgo, respeta el reloj, cierra a tiempo, y su incertidumbre está calibrada.
Nada de eso produce dinero.

La conclusión que sostiene la evidencia es que **con los feeds CORE disponibles y
un costo taker ejecutable de ~12.5 bps por vuelta, las familias de señal
evaluadas no producen un borde neto defendible.** El margen bruto sobre costo es
del 3 %, y tres estimadores independientes de multiplicidad (PBO, DSR, Reality
Check) coinciden en que ese 3 % no se distingue de la suerte de haber elegido el
mejor de seis intentos.

Atacar la señal otra vez sobre los mismos datos es la línea de menor rendimiento.
Las dos direcciones que la evidencia señala son: **reducir el costo** (ejecución
maker con un modelo de cola real, que aquí ya mostró +179.26 frente a +46.31
aunque no puede promocionar; o menos vueltas por unidad de edge) y **adquirir los
feeds que faltan** (`aggTrades`, `bookTicker`, profundidad, liquidaciones, open
interest), sin los cuales la microestructura no es evaluable. Ambas son
decisiones de mandato, no de esta misión.

## 10. Estado

- Único worktree `archived-worktree-b25`, rama `research/b25-intraday-stochastic-alpha-engine`,
  base exacta B24 `243db20775fcc2c4807f3712bb4bb6f45897d36e`.
- B21.3.4 (`ba79b8b8dc43254f81bae61b9edee792eb18a88c`) y B24 sin modificar.
- Cuenta Binance Futures Demo plana, 4 996.30 USDT, 0 órdenes normales, 0 Algo,
  0 unknowns, reconciliación dual PASS. Ninguna campaña Demo iniciada.
- `sealed_splits_opened = []`. VALIDATION, TEST, shadow, Demo, testnet, mainnet y
  dinero real siguen bloqueados.
- `mainnet_authenticated = false`, `real_money = false`,
  `profitable_strategy_demonstrated = false`.
- Sin fusión. Sin nuevas ramas. Sin B26.
