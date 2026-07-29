# B25 — límites conocidos y lo que no se construyó

**Estado:** ACTIVE_CANONICAL
**Canónico para:** alcance real de B25, feeds ausentes, modelos no construidos y
aproximaciones declaradas
**Autoridad:** implementación de `b25engine/*` y dataset CORE congelado por B24
**Última revisión:** 2026-07-28
**Sustituye:** ninguno
**No contiene:** trabajo autorizado, plan de misión posterior ni resultados

Este documento existe para que el alcance real no se confunda con el alcance
deseado de la misión. Todo lo listado aquí es una decisión declarada, no un
descuido silencioso.

## 1. Datos que no existen en el expediente

El dataset congelado por B24 contiene los cinco feeds **CORE**: klines de 15 min,
mark price, index price, premium index y funding rate. **No** se adquirieron
feeds ENHANCED: `aggTrades`, `bookTicker`, profundidad de libro, liquidaciones ni
open interest.

Consecuencia directa: los módulos que la misión menciona para microestructura
—procesos de Hawkes, procesos de puntos marcados, modelado de cola, persistencia
real de order flow, probabilidad de fill dependiente de la cola— **no pueden
evaluarse causalmente** y no se implementaron. `flow_imbalance_*` se deriva de
`taker_buy_quote` dentro de la kline, que es un proxy grueso de presión de
tomadores agregada a 15 minutos, no order flow.

No se inventó historia para feeds ausentes. La estrategia CORE se evalúa sobre el
periodo multianual completo disponible.

## 2. Modelos que no se construyeron y por qué

La misión autoriza una lista amplia. La regla que gobernó las omisiones es la
propia regla de la misión: **cada incremento de complejidad debe demostrar mejora
económica causal fuera de muestra frente a un baseline más simple.** Con el
diagnóstico de que la restricción vinculante es el **costo** y no la estructura
transversal, los siguientes no se implementaron:

- VAR disperso, VAR bayesiano, VECM, cointegración, modelos gráficos, DCC y
  cópulas de cola. La cartera admite como máximo 3 posiciones simultáneas con
  límites duros de dirección y beta agregada; un optimizador basado en covarianza
  añadiría error de estimación sobre un conjunto factible muy pequeño.
- ARFIMA, diferenciación fraccional, wavelets y análisis espectral.
- GARCH/GJR/EGARCH. Se comparó EWMA (baseline) contra HAR-RV (challenger) sobre
  pérdida QLIKE y calibración condicional; añadir una tercera familia sin una
  hipótesis económica diferenciada habría sido búsqueda indiscriminada.
- Reinforcement learning, POMDP y programación dinámica aproximada. La misión los
  autoriza sólo como challenger bajo condiciones estrictas; con una economía
  dominada por el costo, un challenger de RL aprendería casi con certeza a
  abstenerse, y la superficie de fuga y de artefactos del simulador no se
  justificaba.

## 3. Optimizador de cartera

No hay optimizador media-CVaR. La selección es voraz por valor de acción bajo
restricciones duras: máximo 3 posiciones, máximo 2 en la misma dirección, una
posición por símbolo, beta absoluta agregada ≤ 2.5 × equity, y los kills de
drawdown, pérdida diaria y racha. El CVaR entra en la **función de utilidad** de
cada acción (`U = μ_net − 0.06 · max(0, −ES₅%)`), no en una asignación conjunta.

Esta es una simplificación real frente a la Fase 7 de la misión y se declara como
tal.

## 4. Aproximaciones declaradas

- **Probabilidad de stop**: aproximación de primer paso browniano a una única
  barrera absorbente, evaluada a un horizonte de referencia fijo de 12 h. Se usa
  para *cribar* decisiones, nunca para contabilidad. El horizonte exacto por fold
  se elige después y difiere; el efecto sobre un criba es de segundo orden.
- **Validez conformal**: el conformal split supone intercambiabilidad. Con
  dependencia temporal la validez es aproximada. Por eso la cobertura realizada
  se **mide y se reporta** en la ventana de evaluación en lugar de suponerse.
- **Fill maker híbrido**: sorteo determinista por hash con probabilidad de fill
  constante, timeout y fallback taker. No es un modelo de cola. Escenario
  explícitamente **no promocional**.
- **Spread**: proxy rango/número de operaciones acotado a [0.5, 25] bps. No hay
  spread observado en el expediente.

## 5. Costos de diseño asumidos a cambio de validez

- La media condicional se ajusta **sólo** en la ventana de ajuste interna, de modo
  que no ve los ~125 días previos a cada ventana de evaluación (120 de ventana
  interna + 25 h de purga). Se pierde frescura de señal a cambio de una
  calibración genuinamente fuera de muestra.
- La muestra de ajuste se acota a 20 000 barras de decisión por fold mediante
  paso uniforme (≈800 000 observaciones agrupadas). Decisión congelada antes de
  ver resultados.
- El `flat` forzado en la frontera de fold es un artefacto de evaluación que
  trunca posiciones dos veces por fold. Está etiquetado (`FOLD_FORCED_FLAT`) y
  contado en las razones de salida.

## 6. Lo que no se implementó de los otros dos bots

El bot de horizonte corto/scalping y el bot swing **no** se implementaron. No se
usó el término HFT: no existe colocación, latencia extremadamente baja, datos
completos de libro, modelado de cola ni infraestructura dedicada.

## 7. Fronteras que siguen cerradas

VALIDATION, TEST, shadow, Demo, testnet fuera de su gate, mainnet y dinero real.
`profitable_strategy_demonstrated` permanece `false`.
