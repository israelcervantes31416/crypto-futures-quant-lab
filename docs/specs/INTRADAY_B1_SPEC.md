# Especificación B1 — mercado, horizonte, ejecución y riesgo intradía

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato narrativo único de B1 para Track B
**Autoridad:** ratificación USER 2026-07-17; B1-ADR-01…B1-ADR-05; apertura B2 USER 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** decisiones B1 abiertas en el charter y roadmap
**No contiene:** alpha, resultados, implementación, datos adquiridos, credenciales ni autorización de gates posteriores

## Alcance y semántica de estado

Este documento formaliza B1 de Track B sin reinterpretar el mandato humano ni
alterar D-20…D-40, que permanecen como historia normativa de Track A. El espejo
legible por máquina es [`../../configs/track_b/b1_v1.0.json`](../../configs/track_b/b1_v1.0.json),
validado por [`../../schemas/track_b_b1.schema.json`](../../schemas/track_b_b1.schema.json).
El acto de autoridad está en
[`../gates/b1/ratifications/B1_RATIFICATION_2026-07-17.md`](../gates/b1/ratifications/B1_RATIFICATION_2026-07-17.md).

- **RATIFIED:** decisión humana cerrada en B1; cambiarla exige nuevo acto USER y
  nueva versión antes de observar desempeño.
- **PROVISIONAL:** cifra fijada para poder entrar en B2, pero cuya recalibración
  causal está prescrita antes del freeze de estrategia; no es un parámetro libre.
- **DEFERRED_TO_B2:** detalle técnico que B1 deliberadamente no inventa y que B2
  debe resolver con fuentes oficiales, datos o pruebas sintéticas.

La formalización no afirma alpha, rentabilidad esperada ni viabilidad operativa.
Al ratificarse B1, la elegibilidad de Binance estaba pendiente. El USER la
confirmó mediante el
[`registro de apertura B2 del 2026-07-18`](../gates/b2/authorizations/B2_OPENING_2026-07-18.md):
`b2_authorized=true`, `next_allowed_gate="B2"` y
`data_acquisition_authorized=true` exclusivamente para datos públicos. Backtest,
señales, validation/test, testnet, shadow, live y dinero real siguen sin autorización.

## Mercado, venue y universo — RATIFIED

- Instrumento: perpetuo lineal USDT-margined, LONG/SHORT/FLAT, con isolated
  conceptual. Las especificaciones BTCUSDT y ETHUSDT se validarán contra
  `exchangeInfo` oficial antes de cualquier uso.
- Venue primario: Binance USDⓈ-M, estado `ELIGIBILITY_CONFIRMED`. La elegibilidad
  desde México, el acceso a Futures y la disponibilidad de Gestión de API fueron
  confirmados por el USER el 2026-07-18, sin crear ni compartir una clave API.
  No hay fallback operativo automático en B1.
- BTCUSDT es el único símbolo de discovery. ETHUSDT es réplica locked de la
  configuración BTC congelada: sin retuning ni selección independiente. ETH
  puede excluirse por inviabilidad; BTC puede continuar solo si satisface sus
  propios gates.

## Datos y resolución temporal

**RATIFIED.** B2 deberá obtener klines base 1m, construir causalmente 15m como
frecuencia primaria y permitir 5m solo como challenger preinscrito. 1m no puede
ser frecuencia primaria de señal. Señales ordinarias usan barras confirmadas;
entradas y reversals ocurren después del cierre observado. Las salidas de riesgo
pueden activarse intrabar sin convertir información futura en señal.

El conjunto mínimo B2 es: klines 1m; best bid/ask L1; `aggTrades`; mark price;
index price; funding rate, timestamp e intervalo; timestamps de exchange y de
recepción; y `exchangeInfo` con filtros contractuales. L2 es
**DEFERRED_TO_B2** y solo se vuelve obligatorio si se modela maker, resting/queue,
partials pasivos, una señal de profundidad o impacto material más allá de L1.

## Horizonte, reloj y actividad

**RATIFIED.** El holding ordinario mínimo es 15 minutos. El rango típico de
30 minutos a 3 horas es descriptivo, no un gate. El time stop es 4 horas
**PROVISIONAL** y el holding máximo es 6 horas. La precedencia de cierre es:
kill/risk stop → hard daily/DD → cierre de sesión → señal/estructura → time stop.
`overnight_allowed=false`.

UTC es el reloj canónico de riesgo, P&L, conteos, particiones, timestamps y
reset diario; cualquier zona local es solo display. El schedule es
**PROVISIONAL**: última entrada 19:45 UTC, flat 23:45 UTC y reconciliación
23:45–00:15 UTC. Una posición residual después del cierre es incidente
operativo y activa halt. El schedule se recalibra con evidencia B2 antes del
freeze de estrategia y nunca después de abrir test final.

Máximo cuatro entradas nuevas por día UTC; un reversal cuenta como entrada.
FLAT es resultado válido. Quedan prohibidos pyramiding, addons, grid,
martingale, averaging loss y aumentar riesgo por pérdidas o ganancias intradía.

## Riesgo y exposición

Todos estos límites son **RATIFIED** y se calculan sobre equity reconciliada:

| Control | Contrato |
|---|---:|
| riesgo por trade | 0.25 % (`0.0025`) |
| riesgo abierto total | 0.50 % (`0.005`) |
| riesgo BTC+ETH alineado | 0.375 % (`0.00375`) |
| soft daily loss | 0.75 % (`0.0075`): no nuevas entradas |
| hard daily loss | 1.00 % (`0.01`): cancelar, cerrar y pausar |
| DD reduce | 3 %: riesgo por trade pasa a `0.00125` |
| DD halt | 6 %: cierre/pausa y rearme humano |
| gross exposure | 1.00× equity |
| exposición por símbolo | 0.75× equity |
| leverage setting máximo | 2.00×, sin elevar gross |
| posiciones simultáneas | 1 en discovery; 2 tras admitir ETH y respetar caps |

El riesgo por trade incluye la pérdida de stop estresada. Soft/hard daily
incluyen P&L realizado y no realizado, fees, funding y salida estimada. El
MaxDD OOS debe ser estrictamente menor que 6 %.

El stop responde a invalidación estructural. Su distancia, **PROVISIONAL**, es
al menos 1 ATR(14) de 15m y como máximo 2 ATR; si la estructura exige más de
2 ATR, no hay trade. El trigger usa mark causal y el fill posterior usa precio
ejecutable. El stop es reduce-only, nunca se amplía ni se elimina; liquidación
no es stop. No existe take-profit universal: momentum sale por señal,
estructura, time/EOD; mean reversion por VWAP/banda, stop, time/EOD. Trailing
queda deshabilitado en baselines y puede existir a lo sumo un challenger
momentum preinscrito; TP fijo solo puede ser challenger.

## Ejecución, costos y latencia

**RATIFIED.** El baseline supone taker a ambos lados. Se contabilizan por
separado fee de entrada/salida, half-spread, residual slippage, implementation
shortfall (IS), funding, latencia, impacto, adverse selection, partials,
cancels, errores y cierre forzado. No se presume BNB, VIP, rebate, maker ni fee
fija. Se usa la tarifa real de cuenta+símbolo cuando pueda verificarse; de lo
contrario, fallback oficial conservador documentado.

Para `side∈{-1,+1}`:

```text
IS_total = side * (fill - decision_mid)
half_spread = side * (exec_quote_at_arrival - arrival_mid)
residual = side * (fill - exec_quote_at_arrival)
IS_total = decision_to_arrival + half_spread + residual
```

El spread no se suma dos veces; fees y funding permanecen fuera de IS.
`maker_credit=false`: reabrir maker exige L2, resting/queue, partials, cancels,
latencia, adverse markout y selección adversa.

Son **PROVISIONAL** por lado: slippage residual BTC 1/3/8 bps y ETH 2/5/12 bps
para base/adverse/stress; latencia decisión→arrival 250/1000/5000 ms. B2 debe
capturar receipt time; ack/fill se difiere a B6. Exceder stress es incidente
operativo, no un escenario favorable. La sustitución empírica solo puede
hacerse antes del freeze.

## Kill switches

**RATIFIED.** Se pausa nueva exposición y se actúa fail-closed ante: soft/hard
daily loss; drawdown reduce/halt; datos stale; gaps sin resolver; clock skew;
stress de spread o IS; WebSocket caído; HTTP 429/418/503; orden desconocida;
orden duplicada; mismatch exchange/ledger; imposibilidad de verificar stop;
residual tras cierre; credenciales inválidas; rate limits incompatibles; o
reconciliación fallida. Los umbrales técnicos exactos de staleness, gaps,
clock, spread/IS, conectividad y reconciliación son **DEFERRED_TO_B2** (o al
gate B3/B6 expresamente indicado), sin relajar el evento de pausa.

## Investigación, candidatos y benchmarks

**RATIFIED.** Momentum/breakout es la familia primaria; mean reversion a VWAP
es challenger. Volatilidad, régimen, liquidez y volumen solo son filtros.
Logistic fijo es benchmark. XGBoost/CatBoost, deep learning, RL, HFT, modelos
opacos, combinaciones masivas de indicadores y optimización masiva quedan fuera.

`candidate_budget=6`, cerrado y no reciclable:

1. hasta dos candidatos momentum 15m;
2. hasta dos candidatos VWAP 15m;
3. una traducción 5m de una familia ya fijada;
4. un logistic fijo.

Placebos no son seleccionables; la réplica ETH no es candidato; solo se elige
un candidato; no hay retuning ni reciclaje. Una familia nueva exige acto USER.
Benchmarks: FLAT/no-trade, signo del retorno previo, breakout simple, VWAP
simple, placebo aleatorio determinista con schedule/holding comparables y
logistic fijo. El P&L bruto sin costos es solo diagnóstico. Todos los
comparadores usan sizing, límites, costos y exits comparables.

## Métrica y clasificación económica

**RATIFIED con corrección USER.** La métrica primaria es el límite inferior del
IC95 de la **media diaria neta OOS** a riesgo fijo y costos completos, estimado
mediante block bootstrap sobre días UTC e incluyendo días sin trade. Debe
cumplirse simultáneamente expectancy neta por trade en R `>0`. Accuracy/hit
rate es descriptiva.

- **POSITIVE:** límite inferior IC95 de la media diaria neta OOS `>0`,
  expectancy R `>0`, punto adverse positivo, MaxDD `<6 %`, estabilidad y cero
  falla causal.
- **NEGATIVE:** límite superior IC95 `<=0`, o neto base negativo, o fallo
  económico estructural.
- **INCONCLUSIVE:** el intervalo cruza cero, o muestra/cobertura es insuficiente,
  o persiste incertidumbre de microestructura. Consume presupuesto, no permite
  retuning, no se etiqueta como NEGATIVE y no avanza.

Métricas secundarias: neto acumulado, expectancy/trade, profit factor, payoff,
MaxDD, Calmar, Sharpe, Sortino, expected shortfall, peor día, turnover,
costo/P&L bruto, tiempo en mercado, exposición, concentración, estabilidad por
fold/mes/hora/régimen, sensibilidad a costos, break-even cost, MFE/MAE,
discrepancia backtest-shadow y riesgo de ruina.

La estabilidad **PROVISIONAL** exige ≥75 % de folds positivos, ningún fold con
>50 % del P&L, top 5 % de trades con ≤50 % del P&L, sin cambio de signo en una
vecindad predefinida, base positiva, punto adverse positivo y DD <6 %. B2 debe
fijar folds y vecindad antes de evaluar.

Todo candidato se cierra sin retuning si no es POSITIVE, queda NEGATIVE o
INCONCLUSIVE, no permite fills simulables, presenta leakage/falla causal,
concentración o inestabilidad excesiva, costos irreales, DD indebido o
dependencia de maker. Una falla causal invalida el resultado.

Track B se pausa si se agotan los seis candidatos sin PASS; Binance es
inelegible y no hay venue alternativo ratificado; los datos críticos son
inviables; el backtester no representa la ejecución; persiste divergencia
backtest-ejecución; o existe un defecto de seguridad sin resolver. Abandonar el
track es acto exclusivamente humano y preserva infraestructura y evidencia.

## Entrada a B2 y autorizaciones

B1 queda formalizado y B2 **está autorizado**. Al ratificarse B1, la condición
4 seguía pendiente; el acto USER del 2026-07-18 la satisfizo y abrió B2. Las
condiciones conjuntas son:

1. spec, config, schema y ratificación B1 versionados y focal test PASS;
2. venue, universo, frecuencias y presupuesto fijados;
3. límites provisionales de riesgo/costos fijados y fuentes oficiales exigidas;
4. elegibilidad manual Binance-MX, Futures y API confirmada por USER;
5. estado canónico coherente y nuevo mandato que abra B2.

El registro de apertura documenta esas precondiciones sin datos personales ni
credenciales. B2 debe comenzar con endpoints públicos:
`b2_authorized=true`, `next_allowed_gate="B2"` y
`data_acquisition_authorized=true`. Las autorizaciones de backtest, señales,
validation/test, testnet, shadow, live y dinero real permanecen `false`.
