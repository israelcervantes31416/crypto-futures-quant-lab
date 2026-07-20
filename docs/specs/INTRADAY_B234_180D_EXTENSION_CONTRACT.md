# Contrato de extensión pública B2/B34 a 180 días

**Estado:** FROZEN_IMPLEMENTATION_CONTRACT
**Autoridad:** mandato USER de extensión de historia pública, 2026-07-19
**Canónico para:** única adquisición del prefijo TRAIN y nuevo dataset analítico 180d
**Última revisión:** 2026-07-19
**Sustituye:** ninguno; versiona sin reescribir los contratos 30d
**No contiene:** candidatos, señales, métricas económicas, VALIDATION/TEST, testnet, shadow, live o dinero real

## Alcance inmutable

La ventana es `[2026-01-19T00:00:00Z, 2026-07-18T00:00:00Z)`, exactamente
180 días, para `BTCUSDT` y `ETHUSDT`, Binance USD-M público, resolución fuente
`1m`. Debe haber 259,200 barras por símbolo y 518,400 en total. La extensión
solo adquiere el prefijo faltante `[2026-01-19, 2026-06-18)`; el sufijo
`[2026-06-18, 2026-07-18)` procede byte por byte de los datasets COMPLETE de
30 días ya verificados.

Fuentes permitidas: trade klines, mark-price klines, index-price klines y
funding rate, más los controles y snapshots públicos ya existentes. Quedan
fuera `aggTrades`, WebSocket, order book histórico, open interest,
liquidaciones, proveedores alternos, autenticación y credenciales. No se
rellenan gaps, no se interpola, no se ordena ni deduplica silenciosamente y no
se sobrescribe ningún artefacto.

## Adquisición y linaje

Los tres configs 180d y sus schemas exactos son nuevas versiones. Los configs,
manifests, evidencias y bytes de los datasets 30d permanecen congelados. Cada
runner verifica primero el manifest COMPLETE anterior y su SHA-256. La
paginación es secuencial, reanudable y atómica (`raw` → `progress`); solo hace
peticiones mientras el cursor esté antes de `2026-06-18T00:00:00Z`. Desde esa
frontera importa los raw anteriores sin cambiar sus bytes y publica el manifest
COMPLETE al final.

Funding no tiene conteo contractual fijo. Se conserva el payload real del
sufijo y se adquiere el prefijo como segmento cerrado independiente. Ambos
segmentos deben ser estrictamente ascendentes, únicos, estar dentro de su
ventana y terminar mediante página corta observada; no se sintetizan eventos.

## Dataset analítico

La agregación 15m reutiliza sin cambios las columnas, fórmulas, semántica de
funding, causalidad, costos y contrato técnico de B34 v1. El dataset nuevo debe
contener 17,280 barras por símbolo y 34,560 totales, con estos splits:

| Split | Ventana | Barras/símbolo | Consumo económico |
|---|---|---:|---|
| TRAIN | `[2026-01-19, 2026-07-06)` | 16,128 | permitido solo como historia, sin corrida candidata |
| VALIDATION | `[2026-07-06, 2026-07-12)` | 576 | false |
| TEST | `[2026-07-12, 2026-07-18)` | 576 | false |

El CSV completo del solapamiento de 30 días, y en particular las 1,152 filas
OOS por símbolo, debe ser idéntico en bytes canónicos, valores, orden y
`split_label` al dataset B34 anterior. La verificación read-only reconstruye
además, desde las fuentes B2 verificadas integralmente y con la misma
autoridad de agregación del build, las 17,280 barras por símbolo, y exige
igualdad byte por byte contra los CSV publicados (prefijo TRAIN, solapamiento,
VALIDATION y TEST; valores, orden, columnas, representación decimal y
`split_label`); regenera en memoria los reportes de calidad, splits y
preservación y exige igualdad exacta de objeto y de bytes canónicos, junto con
el header completo del manifest contra el config congelado. Sigue siendo
exclusivamente estructural: no calcula retornos, métricas, pantallas ni
selección.

## Cierre y gates

Calidad, conteos, continuidad, provenance, hashes, conjuntos exactos de
archivos y preservación OOS fallan cerrados. Los manifests son el último
archivo publicado. La extensión no consume slot: C01, C02 y C03 siguen
consumidos, el presupuesto B5 sigue 3/6 y sus resultados siguen
`TRAIN_SCREEN_FAIL`. C04 no se congela ni se ejecuta. VALIDATION y TEST siguen
sellados; B6–B10 permanecen bloqueados.
