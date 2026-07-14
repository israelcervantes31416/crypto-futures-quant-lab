> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/theory/DOMAIN_MODEL.md`.

# Due diligence — futuros de criptomonedas, exchanges y datos

**Versión:** v1.2 · fecha de consulta de todas las fuentes: **2026-07-12** · investigación con fuentes oficiales (URLs al final de cada sección).
**Estado:** [G1 CERRADO 2026-07-12] O-20/O-18/O-09 fueron ratificadas (D-20/D-21/D-22) usando este documento como insumo; se conserva como referencia técnica — fees/términos son instantáneas fechadas que exigen revalidación antes de G7/G9. **Nada aquí es una decisión ni asesoría legal/financiera.** Lo no confirmable en fuente oficial se marca `NO VERIFICADO`.
**Tipo de cambio de referencia:** 1 USD = 17.4963 MXN (open.er-api.com, 2026-07-12) ⇒ presupuesto D-18 ≈ **57 USD/mes**.

## 1. Tipos de contrato

### 1.1 Mecánica esencial

- **Perpetuos:** sin vencimiento; anclaje al spot mediante **funding rate** (pagos periódicos entre largos y cortos según la desviación del perpetuo respecto al índice). Sin roll.
- **Con vencimiento (dated):** anclaje por convergencia de la base a cero al vencimiento; liquidación en efectivo contra TWAP/promedio del índice (Binance: promedio por segundo de la última hora; Deribit: TWAP 30 min; CME: BRR de 16:00 Londres). Exigen **rolar** posición (costo de basis + spreads) o expirar.
- **Lineales (USDT/USDC-margined):** colateral y P&L en stablecoin; `PnL_largo = (P_salida − P_entrada) × Qty`. P&L lineal en USD.
- **Inversos (coin-margined):** colateral y P&L en la moneda base; `PnL_moneda(largo) = Tamaño_USD × (1/P_entrada − 1/P_salida)`. **Convexidad:** ejemplo oficial de Deribit — largo 1 BTC desde $8,000: a $10,000 gana 0.2 BTC; a $12,000 gana 0.3333 BTC (no 0.4). En caídas, la posición pierde y el colateral se deprecia a la vez: doble exposición que acerca la liquidación.
- **Funding (donde aplica):** típicamente cada 8 h (00/08/16 UTC) en Binance/Bybit/OKX (algunos símbolos 1/2/4 h; Deribit lo acredita de forma continua). Binance: `F = P + clamp(IR − P, ±0.05%)` con IR = 0.01%/8h y P = premium index promediado (muestras cada 5 s); cap típico ±3%. Positivo ⇒ largos pagan a cortos. Histórico por API oficial (`/fapi/v1/fundingRate`, Bybit v5, OKX v5).
- **Mark vs index vs last:** index = cesta spot; mark = valor justo (index + media de la base o combinación equivalente) — **liquidaciones y P&L no realizado se evalúan con mark price**; last = último trade (P&L realizado).
- **Liquidación:** se dispara cuando el colateral cae bajo el **maintenance margin** (tiers por tamaño nocional, no por leverage elegido); primero liquidación parcial (orden IOC), luego total; fee de liquidación; déficits los absorbe el **insurance fund**; último recurso: **ADL** (cierre forzoso de posiciones contrarias rentables, priorizando las más rentables/apalancadas).
- **Modos de margen:** aislado (riesgo por posición), cruzado (todo el balance respalda todo), portfolio margin (compensación por riesgo del portafolio; reglas propias).

### 1.2 Matriz comparativa (para O-20)

| | Perpetuo lineal | Perpetuo inverso | Dated lineal | Dated inverso |
|---|---|---|---|---|
| Anclaje | funding | funding | convergencia + settlement | convergencia |
| Colateral | stablecoin | moneda base (volátil) | stablecoin | moneda base |
| P&L | lineal en USD | no lineal (convexidad) | lineal | no lineal |
| Funding | sí | sí | no | no |
| Roll / serie continua | no | no | sí (fuente clásica de errores sutiles) | sí |
| Riesgo de liquidación | vs mark; colateral estable | mayor en caídas (posición+colateral) | vs mark | el mayor |
| Complejidad de simulación honesta | **baja-media** | media-alta | media | alta |
| Datos mínimos | OHLCV + funding + mark klines | ídem + valuación del colateral | OHLCV por vencimiento + settlement + regla de roll | todo lo anterior |

**Lectura objetiva (no decisión):** el **perpetuo lineal** minimiza la complejidad de simulación honesta: un símbolo con historia larga, sin roll, P&L lineal, y su única complejidad extra (funding discreto de 8 h) es descargable de APIs oficiales y de aplicación mecánica. Errores típicos a vigilar: ignorar funding (sesga al alza los largos con funding positivo persistente) y evaluar liquidaciones con last price en vez de mark.

**Fuentes §1:** Binance FAQ/API (perpetual-vs-quarterly d2a1afd5…, funding 360033525031, mark price 360033525071, liquidación 360033525271, ADL 360033525471, settlement quarterly a3401595…, COIN-M specs a4470430…, PnL 3a55a237…, `GET /fapi/v1/fundingRate`); Bybit (P&L inverso, funding, API v5 history-fund-rate); OKX (funding mechanism, márgenes 4411686631309/360053909592, docs-v5); Deribit (insights: inverse contracts con ejemplo numérico, perpetual funding continuo; support: settlement TWAP); CME (bitcoin-futures specs/BRR). Nota: dos artículos del help de Bybit dieron timeout al fetch directo; sus cifras se corroboraron con la fórmula inversa oficial de Deribit.

## 2. Exchanges/venues para un residente en México

### 2.1 Matriz (consulta 2026-07-12; "MX" = aceptación de residentes de México para derivados según documento oficial)

| Exchange | MX derivados | Perps | Testnet/demo público | Datos masivos gratis | Maker/Taker base | Calidad API |
|---|---|---|---|---|---|---|
| Binance | acceso autenticado del usuario desde México observado el 2026-07-13; no equivale a elegibilidad legal general y exige revalidación G7/G9 | sí (USDT-M/COIN-M) | sí (`demo-fapi.binance.com`) | **sí** (data.binance.vision) | cifras históricas; recalibrar O-14 desde fuente oficial/account tier | alta |
| Bybit | sí (no listado en "Service Restricted Countries", Service Agreement §11.3 act. 2026-05) | sí (lineal, inverso) | sí (demo API `api-demo.bybit.com` + testnet aparte) | sí (public.bybit.com, ticks) | 0.02%/0.055% | alta |
| OKX | **sí, verificación directa** (Risk & Compliance Disclosure: derivados restringidos solo AU/BR/KR/UK; ToS con entidad para México) | sí (lineal/inverso, dated, opciones) | sí (demo sobre la MISMA API con header `x-simulated-trading: 1`) | sí (portal historical-data: ticks 2021-09+, funding 2022-03+, L2 2023-03+) | 0.02%/0.05% | alta |
| Kraken Futures | sí (MX ausente de la lista de no elegibles) | sí (multi-colateral, inversos, dated) | sí (`demo-futures.kraken.com`, API idéntica) | no portal masivo (API sí) | 0.02%/0.05% | media-alta |
| Bitget | sí (MX ausente de Prohibited Countries del ToU) | sí | sí (demo por API) | no portal masivo | 0.02%/0.06% | media |
| Coinbase (INTX/Advanced) | `NO VERIFICADO` (lista de jurisdicciones elegibles no pública; INTX institucional por solicitud) | sí (USDC-settled) | sandbox con fondeo vía account team (poco útil individual) | no | `NO VERIFICADO` | media |
| Deribit | sí (Restricted Jurisdictions act. 2026-03-19 no incluye MX) | sí (inversos y USDC; líder en opciones) | sí (`test.deribit.com`, API idéntica) | no portal CSV; API pública histórica amplia | 0.00%/0.05% (perps) — **nuevo esquema con fee de liquidación 1% desde 2026-08-01** | alta |

Contexto regulatorio MX: reforma fintech en curso (2025–2026); los venues internacionales operan sin licencia local dedicada y ninguno de los auditados lista a México como restringido, salvo la incógnita de Coinbase. KYC obligatorio en todos. **Revalidar términos con fecha antes de G7 y de cualquier fase operativa (D-17).**

### 2.2 Propuesta (decisión del usuario en O-18)

- **Candidato principal: Binance** — portal masivo de datos gratuitos confirmado (klines/trades/aggTrades de futuros; funding/metrics listados en el repo oficial), testnet documentado y docs/SDKs maduros. El acceso práctico autenticado del usuario quedó evidenciado el 2026-07-13; no se interpreta como elegibilidad jurídica general. Fees, términos y acceso se revalidan point-in-time antes de calibrar O-14 y antes de G7/G9.
- **Alterno: OKX** — la aceptación de México mejor verificada hoy en documento oficial; demo sobre la misma API productiva; portal histórico con ticks/funding/L2.
- **Auditoría cruzada de datos: Bybit (public.bybit.com) y Deribit (API)**; Kraken Futures como demo de respaldo con API idéntica a producción.
- **Descartado por ahora: Coinbase** (elegibilidad MX no verificada; sandbox institucional).
- Sensibilidad de la recomendación: si el criterio dominante fuera "elegibilidad formal verificada hoy" ganaría OKX; si es "datos masivos $0 + testnet maduro", Binance. Ambos son intercambiables sin rehacer la arquitectura (adapter por puerto).

**Fuentes §2:** binance.com (futures UI es-MX, legal/list-of-prohibited-countries, fees 360033544231, developers.binance.com testnet), bybit.com (Service-Restricted-Countries, fee-rate, docs demo v5), okx.com (risk-compliance-disclosure, terms-of-service, docs-v5 demo, historical-data, fees), kraken (support 360023786632, 360024809011, fee-schedule), bitget.com (ToU 360014944032, fee, api-doc), coinbase (blog eligible non-US, docs INTX sandbox, application-qualification-faq), deribit (support restricted-jurisdictions 25944487427741, fees y aviso de cambio 2026-08-01, docs.deribit.com, test.deribit.com).

## 3. Proveedores de datos (presupuesto ≈ 57 USD/mes)

### 3.1 Matriz

| Proveedor | Derivados | Funding | OI | Liquidaciones | L2 | Historia | USD/mes | ¿Cabe? |
|---|---|---|---|---|---|---|---|---|
| Binance Data Vision | sí | sí | sí (`metrics` 5m, ≈2021+) | **no** (carpeta descontinuada, verificado vacía) | parcial (bookDepth snapshots/bookTicker) | BTCUSDT perp desde dic-2019 | $0 | sí |
| Bybit (bulk+API v5) | sí | sí | sí | no histórico (WS en vivo) | no bulk (ticks sí) | ticks ≈2019+ | $0 | sí |
| OKX (portal) | sí | sí (2022-03+) | API con límites | no | **sí** (2023-03+) | ticks 2021-09+ | $0 | sí |
| Tardis.dev | sí (50+ venues) | sí | sí | **sí (único con histórico)** | sí (tick incremental) | 2019+ | ~$700 (académico $350 suspendido); **día 1 de cada mes gratis** | no (salvo muestras) |
| Kaiko | sí | sí | sí | ? | sí | profunda | NO PUBLICADO (institucional) | no |
| CoinAPI | sí | sí | sí | ? | sí | variable | PAYG ($25 crédito inicial); Startup ~$79 (cifra vía reseñas; página bloqueó verificación) | límite |
| Coin Metrics Community | no (derivados = Pro) | no | no | no | no | limitada | $0 (CC BY-NC) | sí, sin derivados |
| CoinDesk Data (ex CryptoCompare) | sí | sí | sí | ? | ? | 2010+ (spot) | NO PUBLICADO; plan gratis retirado (fuente secundaria) | no |

**Punto ciego universal del nivel gratuito: liquidaciones históricas** (Binance descontinuó `liquidationSnapshot`; solo Tardis lo vende). **Licencias:** Data Vision sin términos restrictivos publicados (almacenamiento local sin problema); Coin Metrics Community es CC BY-NC (no comercial); Tardis sin redistribución documentada (asumir uso interno).

### 3.2 Estrategia de datos por etapas (propuesta)

1. **Etapa 0 — MVP a $0:** primaria Binance Data Vision (klines 1m–1d, mark/index/premium klines, funding mensual, OI 5m, trades) con verificación de CHECKSUM; secundaria Bybit/OKX. Liquidaciones: **limitación explícita del MVP**; mitigación: iniciar ya un recolector propio WebSocket read-only (Binance `forceOrder`, Bybit `allLiquidation`) para construir el dataset hacia adelante.
2. **Etapa 1 — ≤57 USD/mes:** VPS ~$5–10/mes para el recolector 24/7; muestras gratuitas de Tardis (día 1 de cada mes) como verificación independiente; CoinAPI PAYG solo para huecos puntuales.
3. **Etapa 2 — profesional (futura, fuera de presupuesto actual):** Tardis Solo ~$700/mes cuando una estrategia validada justifique L2/liquidaciones históricas multi-venue.
4. **Auditoría cruzada:** (a) Data Vision vs API REST del propio Binance (integridad), (b) Data Vision vs muestras Tardis (independencia real), (c) sanity check con Coin Metrics Community (solo uso no comercial). **Nunca** tratar Binance-vs-Bybit como el "mismo" mercado: base y funding difieren por diseño; sirven para plausibilidad, no igualdad.

**Fuentes §3:** data.binance.vision + github.com/binance/binance-public-data (S3 verificado), public.bybit.com + docs v5 (open-interest, history-fund-rate), okx.com/historical-data, tardis.dev (docs/faq billing), kaiko.com (sin precios), coinapi.io (pricing 403/FAQ), Coin Metrics community (gitbook), developers.coindesk.com/pricing, open.er-api.com (FX 17.4963, 2026-07-12).

## 4. Consecuencias directas para los gates

- **O-20:** la matriz §1.2 ordena la complejidad; candidato de simulación más simple = perpetuo lineal.
- **O-18:** Binance (principal, con verificación formal MX pendiente por el usuario) / OKX (alterno verificado) / Bybit+Deribit (auditoría cruzada).
- **O-09:** con datos $0, las frecuencias honestas hoy son daily y 4h (ver `MVP_STRATEGY_AND_FREQUENCY.md`); 15m/5m exigen ticks (disponibles gratis pero con más supuestos), scalping exige L2 (fuera de presupuesto).
- **G3 del roadmap:** arrancar el recolector de liquidaciones/top-of-book cuanto antes maximiza el dataset propio para v2.
