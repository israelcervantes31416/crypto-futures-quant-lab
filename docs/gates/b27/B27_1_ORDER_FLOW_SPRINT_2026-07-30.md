# B27.1 — sprint de order flow: colector reparado, alpha no probada (2026-07-30)

**Estado:** `B27_1_COLLECTOR_FIXED_ALPHA_NOT_YET_PROVEN`
**Mandato:** [`missions/B27_1_ORDER_FLOW_ALPHA_TO_DEMO_SPRINT.md`](../../missions/B27_1_ORDER_FLOW_ALPHA_TO_DEMO_SPRINT.md)
**Base:** `main = 3ce6fc6`
**No contiene:** promoción, shadow activo, Demo, ni afirmación de rentabilidad

## 1. Causa exacta de los streams ausentes

No era construcción de nombres, dispatch, esquema, timestamps, writer, rotación ni
desalineación de build. **La superficie WebSocket alcanzable desde este entorno no
entrega `aggTrade`, `markPriceUpdate` ni `forceOrder`.** Cuatro construcciones de
suscripción, 12 s cada una, mismo resultado:

| Variante | Eventos recibidos |
|---|---|
| combinada percent-encoded (código actual) | `bookTicker` 10 297, `depthUpdate` 220 |
| combinada sin encoding | `bookTicker` 9 067, `depthUpdate` 217 |
| stream único `/ws/btcusdt@aggTrade` | **0** |
| frame `SUBSCRIBE` sobre `/ws` | `bookTicker` 5 913, `depthUpdate` 217 |

Un stream único de aggTrade con cero eventos en 12 s es imposible en un mercado
vivo, y el mismo BTCUSDT reporta 4 097 794 trades en 24 h por REST. El colector
registra todo lo que recibe; el venue no envía esos tres streams aquí.

## 2. Corrección implementada

`b26engine/collector.py`:

- **`/fapi/v1/aggTrades` añadido a la allowlist REST** y poller de trades cada 1 s
  por símbolo, con `fromId` incremental, dedup por id agregado y registro durable
  de huecos (`AGG_TRADE_ID_GAP`) en lugar de silenciarlos.
- Cadencia separada: trades cada 1 s, open interest y premium index cada 60 s.
- **Deriva de reloj medida y durable** (`clock.jsonl`, `/fapi/v1/time`), que antes
  estaba allowlisted y nunca se llamaba.
- `quality-current.json` expone `agg_trades`, `agg_trade_gaps`, `clock_samples` y
  `agg_trade_last_id`.

`markPrice` se cubre funcionalmente con `premiumIndex` REST, que ya trae
`markPrice`, `lastFundingRate` y `nextFundingTime`. **`forceOrder` queda bloqueado**:
no existe endpoint público REST de liquidaciones y el stream no se entrega aquí;
`liquidation_intensity` sigue opcional y su ausencia se registra como faltante,
nunca como cero.

## 3. Evidencia de la sonda pública

Sonda de 8 minutos, sin credenciales, sin órdenes:

| Métrica | Valor |
|---|---|
| Mensajes persistidos | 432 429 |
| **aggTrade persistidos** | **16 313**, 0 huecos de id |
| bookTicker / depthUpdate | 406 862 / 9 236 |
| openInterest / premiumIndex | 16 / 2 |
| Muestras de reloj | 9, offset local−venue 91.7 ms |
| Gaps de profundidad detectados y registrados | 2 |
| Errores REST | 0 |
| Segmentos cerrados y hasheados | 1 (432 429 registros) |
| Último id agregado | BTC 3 397 493 803, ETH 3 034 988 877 |

Timestamps de exchange y de recepción presentes en cada fila; desconexión limpia
al cierre; reconnect y resync operativos.

**Verificación del estimador de flujo:** para un bucket de 5 min completamente
cubierto por mi propio registro de trades, el volumen taker publicado por el venue
coincide: compra 62.490 vs 62.490, venta 208.110 vs 208.048, OFI −0.5381 vs
−0.5380. Confirma la semántica del flag `m` y que el `timestamp` del bucket es su
inicio, de modo que el bucket que cierra en el borde es el de la ventana
preregistrada [t0−300 s, t0].

## 4. Muestra económica

Retrospectiva de desarrollo, no la partición prospectiva de confirmación, que
sigue sellada. Libro y profundidad del registro durable del colector
(56 593 segundos por símbolo, 2026-07-29), flujo taker de 5 min del venue,
horizonte primario de 4 h, cierre intradía obligatorio.

100 eventos elegibles sobre 4 símbolos y **un solo día UTC**: la atrición viene de
huecos reales del registro (≈60 % de cobertura de segundos) y del filtro de spread.

## 5. Tabla económica compacta

Notional 250 USDT, taker en ambas patas, umbral fijo en el percentil 70 de la
distribución de señal (frecuencia fija, no ajustada contra los pisos).

| Variante | Trades | Gross bps/trade | Cost bps/trade | Net USDT | PF | Expectancy | maxDD | IC t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| V1 desbalance de flujo firmado | 30 | −14.71 | 13.48 | **−21.15** | 0.29 | −0.705 | 22.04 | −1.98 |
| V2 flujo sobre profundidad | 30 | **+0.73** | 13.04 | **−9.23** | 0.58 | −0.308 | 10.38 | +0.45 |
| V3 presión por spread y volatilidad | 29 | −6.14 | 13.36 | **−14.14** | 0.44 | −0.488 | 15.03 | −1.45 |

Descomposición de costos (V1): fees 7.50, slippage 1.50, impacto 0.75, medio
spread 0.36 USDT. **Los fees taker de 10 bps por round trip son el 74 % del costo.**

Concentración: ningún candidato sobrevive al excluir su mejor símbolo; con un solo
día en la muestra, la concentración diaria no puede descartarse.

## 6. Veredicto

Ningún candidato alcanza los pisos de promoción:

| Piso | V1 | V2 | V3 |
|---|---|---|---|
| Net positivo | no | no | no |
| PF > 1.05 | no | no | no |
| ≥30 trades | sí | sí | no |
| No explicado por un símbolo | no | no | no |
| No explicado por un día | imposible de evaluar: un solo día |

**No hay borde bruto detectable en esta muestra**: el mejor gross es +0.73
bps/trade, frente a 13 bps de costo. V1 y V3 tienen gross negativo en la dirección
preregistrada.

El signo negativo de V1 (t = −1.98) insinúa reversión a 4 h en lugar de
continuación, contrario a la hipótesis. **No se invierte el signo para fabricar un
resultado**: sería ajuste retrospectivo sobre la misma muestra de 100 eventos, un
día y tres variantes examinadas.

Tampoco se declara `B27_1_ECONOMIC_NO_PASS`: 100 eventos de un solo día, con la
media de retorno a 4 h en −0.107 % ese día, no pueden distinguir "sin borde" de
"muestra insuficiente". El mecanismo no ha sido probado de forma concluyente en
ninguna dirección.

## 7. Shadow y Demo

- **Shadow: no activado.** El protocolo existe y está probado, pero activarlo con
  un candidato que no pasa los pisos sólo produciría ruido operativo.
- **Demo: no alcanzable.** Requiere credenciales y transmisión de órdenes
  autenticadas, que este agente no ejecuta, además de un candidato positivo previo.

## 8. Comandos operativos

```powershell
python -m b27flow status
python -m b27flow status --json
python -m unittest tests.test_b27_1_collector_flow tests.test_b27_prospective_foundation
```

`status` sale con código 2 cuando la puerta de cobertura falla, el registro está
viejo o el colector no cuenta trades: hoy falla porque la **instancia en ejecución
sigue siendo el build anterior**, sin el poller de trades.

## 9. Siguiente acción única

Reiniciar el colector desde `main` con esta corrección para que el registro
prospectivo empiece a contener trades:

```powershell
scripts/collector_stop.ps1; scripts/collector_start.ps1; python -m b27flow status
```

Requiere actualizar el commit esperado que valida `collector_start.ps1` y acepta
una discontinuidad en el registro. Con trades persistidos de forma continua, la
siguiente unidad puede evaluar el mecanismo sobre varios días y decidir entre
shadow o `NO_PASS` con evidencia suficiente.

Evidencia machine-readable:
[`B27_1_PILOT_RESULT_2026-07-30.json`](B27_1_PILOT_RESULT_2026-07-30.json).
