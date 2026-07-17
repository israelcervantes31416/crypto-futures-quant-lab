# Decisión candidata de implementation shortfall v2

**Estado:** CANDIDATE_PENDING_HUMAN_RATIFICATION
**Canónico para:** fundamento pre-data del único conjunto de shortfall implementado
**Autoridad:** revisión de fuentes primarias/oficiales de 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** calibración con resultados, validation/test, turnover o P&L

**Disposición 2026-07-16:** O-21 fue ratificada por el USER como D-34 sin
resultados observados. Ver `../../ratifications/G2_V2_RATIFICATION_2026-07-16.md`.
Este paquete conserva evidencia y alternativas pre-ratificación; no autoriza trial.

## Definiciones y exclusiones

- Bid-ask spread: ask menos bid; si la referencia es mid, el costo mecánico
  one-way de cruzar top-of-book se aproxima con half-spread, no spread completo.
- Effective spread: métrica de dos lados basada en dos veces la distancia entre
  trade y mid; su mitad es la magnitud one-way comparable.
- Slippage: diferencia entre precio esperado y realizado por profundidad y
  movimiento durante ejecución.
- Market impact: componente del movimiento adverso atribuible a la orden.
- Latency: movimiento adverso entre decisión y primer instante ejecutable.
- Implementation shortfall: distancia adversa agregada entre reference price
  causal y fill; en esta v2 engloba half-spread, slippage, impacto pequeño y
  latencia. Fee y funding no forman parte de ella.

## Fuentes primarias y oficiales

1. Perold, *The Implementation Shortfall: Paper versus Reality* (1988), DOI
   [10.3905/JPM.1988.409150](https://doi.org/10.3905/jpm.1988.409150): establece
   el marco de comparar la cartera/ejecución real con la decisión de papel.
2. Dyhrberg, Foley y Svec, *How investible is Bitcoin?* (Economics Letters 171,
   2018), DOI
   [10.1016/j.econlet.2018.07.032](https://doi.org/10.1016/j.econlet.2018.07.032):
   con trades/quotes intradía en tres exchanges estadounidenses de Bitcoin,
   reporta average quoted spread de 0.54–7.80 bps y average effective spread de
   5.60–22.51 bps para tamaños retail.
3. Binance, documentación oficial de
   [market orders](https://academy.binance.com/en/articles/how-to-place-a-market-order-with-the-binance-api):
   el precio final depende de la liquidez y puede sufrir slippage; futures usa
   quantity y el fill estimado para margen/fees.
4. Binance, repositorio oficial
   [binance-public-data](https://github.com/binance/binance-public-data):
   documenta trades/aggTrades/futures públicos y checksums; la auditoría PR #7
   mostró que L1 histórico no cubre todo development.

La fuente 2 es cuantitativa pero no específica de perpetual, ETH ni el periodo
G3. Las fuentes 3/4 sostienen la mecánica y la limitación, no valores exactos.

## Metodología pre-data

Se usa el rango de effective spread como ancla conservadora de fricción de
ejecución para tamaño pequeño. Al ser una métrica de dos lados, se divide por
dos: rango one-way `2.80–11.255` bps. No se suma quoted spread por separado.

- base = 3 bps: techo entero de 2.80 bps;
- adverse = 6 bps: escalón fijo 2×base dentro del rango one-way;
- stress = 12 bps: techo entero por encima de 11.255 bps.

El resultado `3/6/12` es una escalera de política, no una estimación de
p50/p90/worst, ni una calibración de Binance, ni una inferencia de desempeño.
Se eligió antes de acceder a cualquier resultado v2; no se usaron turnover,
validation, test ni precios restringidos. BTC/ETH comparten valores porque no
hay fuente previa, homogénea e inequívoca para diferenciarlos.

## Aplicación exacta

Para tasa `s` del escenario:

- buy: `fill_price = reference_price × (1+s)`;
- sell: `fill_price = reference_price × (1-s)`;
- fee: `abs(quantity × fill_price × multiplier) × 0.0005`, una vez por fill;
- funding: cashflow G3 separado, una vez por settlement.

Entry, partial close y full close usan el escenario del recorrido. Un flip se
descompone en cierre y nueva entrada: dos fills, cada uno con shortfall y fee
propios, sin cargo duplicado dentro de cada fill. Liquidation usa stress y su
fee específica —si aplica el motor— permanece separada. La estrategia y el
benchmark reciben exactamente el mismo tratamiento.

## Riesgos de error

- Subestimación: stress fijo puede no capturar outages, colas, liquidaciones,
  shocks o tamaños no pequeños; la fuente académica no es perpetual.
- Sobreestimación: BTC/ETH USD-M suelen ser líquidos; aplicar un valor fijo a
  cada fill puede penalizar periodos calmados y el supuesto adverse 2×base es
  deliberadamente mecánico.
- Doble conteo: queda prohibido agregar spread, impact, slippage o latency por
  separado. Fee/funding sí se agregan porque están excluidos del shortfall.

## Alternativas descartadas

- 2/5/10 bps: stress menor que 11.255 bps one-way; insuficiente como techo de
  la evidencia base.
- 5/10/20 bps: defendible como stress extremo, pero carece de soporte
  comparable específico para duplicar el límite y eleva sobreestimación.

Solo 3/6/12 está en config candidata; las alternativas no pueden seleccionarse.

## Pregunta exacta de ratificación

**¿Ratifica el USER, sin haber observado resultados v2, el conjunto de
implementation shortfall one-way base `0.0003` (3 bps), adverse `0.0006`
(6 bps) y stress `0.0012` (12 bps), idéntico para BTCUSDT y ETHUSDT y separado
de la fee `0.0005` y del funding G3, como único conjunto de
`research_continuous_v2`; y autoriza preparar —sin ejecutar ni reservar el
selection trial— el freeze v2 para una auditoría independiente posterior?**
