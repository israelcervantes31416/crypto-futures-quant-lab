> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/theory/DOMAIN_MODEL.md`.

# Dossier de dominio — futuros de criptomonedas para trading cuantitativo

**Actualizado:** 2026-07-12 (post-G1) · **Propósito:** enseñar el dominio de forma integrada a cualquier agente o revisor, sin releer toda la bibliografía. Cada afirmación lleva etiqueta epistémica. Fuentes de detalle: `docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md` (URLs oficiales fechadas) y `bibliografia/notes/`.

## 1. Contratos

- [HECHO] Un **futuro con vencimiento** ancla al spot por convergencia al settlement (TWAP/promedio del índice en la ventana final); exige **roll** para mantener exposición. Un **perpetuo** no vence: ancla mediante **funding** periódico entre largos y cortos.
- [HECHO] **Lineal** (USDT/USDC-margined): colateral y P&L en stablecoin; `PnL_largo = (P_out − P_in)·Qty`. **Inverso** (coin-margined): P&L en moneda base, `PnL = Tamaño_USD·(1/P_in − 1/P_out)`; convexo (ejemplo oficial Deribit: largo desde $8k gana 0.2 BTC a $10k pero 0.3333 BTC a $12k) y con **doble exposición** en caídas (posición y colateral caen juntos).
- [DECISIÓN D-20] El MVP usa perpetuo lineal USDT con isolated margin; los demás subtipos quedan descartados para el MVP, no para siempre.
- [HECHO] Funding típico cada 8h (00/08/16 UTC) en Binance/Bybit/OKX (algunos símbolos 1/2/4h; Deribit continuo). Binance: `F = P + clamp(IR − P, ±0.05%)`, IR = 0.01%/8h, P = premium index promediado (muestras cada 5s), cap típico ±3%. Positivo ⇒ largos pagan. Paga solo quien tiene posición en el timestamp de funding.
- [LIMITACIÓN] Las fórmulas de funding/tiers son del venue y CAMBIAN: cualquier uso operativo exige revalidación fechada.

## 2. Precios y liquidación

- [HECHO] **Index price** = cesta spot; **mark price** = valor justo (index + media de la base o combinación equivalente) → con él se calculan P&L no realizado y **liquidaciones**; **last price** = último trade (P&L realizado). Simular liquidación con last price es un error conocido.
- [HECHO] Liquidación al caer el colateral bajo el **maintenance margin** (tiers por tamaño nocional, no por leverage elegido); primero parcial (orden IOC), luego total; hay fee de liquidación; los déficits los absorbe el **insurance fund**; último recurso: **ADL** (cierra posiciones contrarias ganadoras, priorizando las más rentables/apalancadas).
- [SUPUESTO de simulación] ADL se modela solo como escenario de estrés, no como evento medio.
- [HECHO] Margen: aislado (riesgo por posición) / cruzado (todo el balance) / portfolio margin (compensación por riesgo). [DECISIÓN D-20] MVP: aislado.

## 3. Riesgo específico de perpetuos

- [HECHO — schmeling2023cryptocarry] El **basis de futuros cripto con vencimiento** fue alto en su muestra y coexistió con segmentación, restricciones de margen y liquidaciones; no es evidencia directa del pago de funding en perpetuos ni dinero gratis.
- [HECHO — scaillet2020jumps, lectura parcial] Se documentan saltos agrupados en Mt.Gox 2011–2013. [INFERENCIA] La distancia a liquidación debe someterse a colas empíricas y stress, no depender solo de vol normal. [LIMITACIÓN] `gkillas2018evt` sigue en metadatos/abstract y no respalda ecuaciones o magnitudes.
- [INFERENCIA] Mercado 24/7 ⇒ no hay gap nocturno clásico, pero sí saltos por eventos; el de-risking no puede depender de "cierres de sesión".
- [DECISIÓN — LEVERAGE_AND_RISK_POLICY] El apalancamiento es salida restringida del risk engine (hard max, margin buffer, liquidation distance, funding stress, de-risking por drawdown); ningún número está fijado (O-16).

## 4. Datos (estado verificado 2026-07-12)

- [HECHO] Cadena $0 verificada carpeta a carpeta en Binance Data Vision (S3): klines 1m–1d, markPriceKlines, indexPriceKlines, premiumIndexKlines, `fundingRate` (mensual), `metrics` (OI 5m), trades/aggTrades, bookDepth/bookTicker. BTCUSDT perp desde dic-2019.
- [HECHO] Hueco universal del nivel gratuito: **liquidaciones históricas** (feed de Binance descontinuado; solo Tardis ~$700/mes las vende). Mitigación ratificable en G3: recolector propio read-only hacia adelante.
- [HECHO] Auditoría cruzada: Data Vision vs API REST (integridad) y vs muestras gratuitas de Tardis del día 1 de mes (independencia). [LIMITACIÓN] Binance-vs-Bybit NO es el mismo mercado (base/funding difieren por diseño): sirve para plausibilidad, nunca igualdad.
- [PENDIENTE] Verificación formal de elegibilidad de México en Binance (tarea del usuario; fallback OKX ya verificado, D-21/D-17).

## 5. Frecuencias y microestructura

- [DECISIÓN D-22] 4h primaria + daily control. [HECHO] 4h se alinea con funding de 8h (2 barras/intervalo) y es honesta con OHLCV+funding; scalping exige L2 histórico + cola + latencia — no evaluable honestamente con velas (los costos de primer orden viven dentro de la barra) — y queda fuera del MVP con condición de reapertura en v2.
- [HECHO — COST_MODEL_SPEC] 16 costos inventariados; con OHLCV+funding son modelables honestamente fees, funding, mantenimiento y colateral; spread/slippage solo con supuestos conservadores declarados; queue/impact exigen L2. Maker fills no se asumen sin L2.

## 6. Venues (instantánea 2026-07-12; TODO cambia — revalidar antes de usar)

- [HECHO] OKX: elegibilidad de México verificada en documento oficial (derivados restringidos solo AU/KR/UK ese día); demo sobre la misma API (`x-simulated-trading: 1`). Binance: testnet `demo-fapi.binance.com`/`demo-fstream.binance.com` (re-verificado); lista formal de países no renderizable sin sesión. Bybit/Deribit/Kraken/Bitget: ver due diligence. Deribit cambia fees el 2026-08-01.
- [LIMITACIÓN] Testnet ≠ live: fills/latencia/liquidez del testnet no son evidencia económica; sirven para contratos de API, reconciliación y resiliencia (G7).
- [HECHO] Contexto regulatorio: fragmentación e implementación desigual (FSB 2025, IOSCO 2023/2025); México en reforma fintech; nada de esto es asesoría legal (D-17).

## 7. Glosario mínimo

**Basis:** F−S (futuro vs spot). **Funding:** pago periódico que ancla el perpetuo. **Mark/Index/Last:** ver §2. **Maintenance margin:** margen mínimo para no ser liquidado. **Tiers:** MM creciente con el nocional. **ADL:** auto-deleveraging. **Insurance fund:** colchón del venue. **Isolated/Cross:** alcance del colateral. **OI:** open interest. **L2:** libro de órdenes con profundidad. **Reduce-only/Post-only:** flags de orden. **PSR/DSR/PBO:** ver playbook. **Point-in-time:** solo información disponible en t. **VoR:** version of record editorial.

## 8. Contradicciones y tensiones registradas (para diseño; ninguna resuelta por sí sola)

| # | Fuente A | Fuente B | Tensión | ¿Comparan lo mismo? | Implicación de diseño | Prueba futura |
|---|---|---|---|---|---|---|
| C1 | Moreira–Muir 2017 (vol targeting mejora Sharpe) | Cederburg et al. 2020 (no implementable en real-time de forma robusta) | utilidad del volatility management | no exactamente: spanning regressions vs implementabilidad OOS | vol targeting solo ACOTADO por límites duros; ablación con/sin escalado | comparación con costos y lag estricto en cripto 4h (G5) |
| C2 | Moskowitz/Hurst (TSMOM histórico) y Liu 2021 (spot cripto 2011–2018) | bootstrap más débil en Liu, shorting frágil en Liu et al. 2022 y período moderno no observado | ¿sobrevive hoy neto de funding? | no: universos, épocas, frecuencias y costos distintos | momentum es HIPÓTESIS a falsar en G2, no herencia | réplica point-in-time neta de funding/fees (G5) |
| C3 | Kelly 1956 (crecimiento óptimo) | error de estimación + colas/saltos cripto | Kelly pleno sobreapuesta con parámetros estimados | Kelly asume probabilidades conocidas | Kelly solo como cota/estudio de sensibilidad; jamás sizing operativo | simulación con error paramétrico y prob. de ruina (G5/G6) |
| C4 | RiskMetrics EWMA (λ histórico, normal condicional) | saltos cripto y cola aún insuficientemente cubierta | vol gaussiana puede subestimar extremos | EWMA es estimador de vol, no de cola | EWMA candidato; límites con stress/colas empíricas | distancia a liquidación bajo escenarios (G4/G5) |
| C5 | Hull (futuros tradicionales: convergencia, roll, entrega) | He et al. 2024 / venue docs (perpetuos: funding continuo) | teoría clásica ≠ mecánica del contrato del MVP | no: instrumentos distintos | del Hull transfieren margen/mark-to-market conceptual; NO transfieren roll/settlement | golden datasets replican ejemplos del venue, no fórmulas de Hull (G3/G4) |
| C6 | Literatura académica (datasets fijos) | documentación de venue (reglas que cambian) | los papers envejecen; las specs mutan | dominios temporales distintos | separar conocimiento estable (mecanismos) de instantáneas fechadas (fees/tiers) | revalidación fechada pre-G7/G9 |
| C7 | Schmeling et al. (basis de vencimiento grande) | margin spirals/liquidación en el mismo paper; perpetuo es otro mecanismo | carry puede pagar riesgo de cola y no equivale a funding | no exactamente: expiry/basis vs funding perpetuo | separar familias; carry perpetuo solo con evidencia y cola propias | estrés de basis, funding y margen por separado (v2) |
| C8 | OHLCV (barato, honesto a 4h) | microestructura (scaillet: order flow predice saltos) | señales intradía finas invisibles en velas | escalas distintas | el MVP no pretende capturar microestructura; scalping bloqueado | recolector L2 propio y reevaluación v2 |
| C9 | win rate alto "atractivo" | esperanza matemática | un win rate alto puede tener esperanza negativa | métrica ≠ objetivo | función objetivo multi-criterio preinscrita (O-11) | reporte que exige payoff/esperanza junto a win rate |
| C10 | backtest favorable | multiplicidad (Bailey et al.; Harvey et al.) | seleccionar el mejor trial infla resultados | sí | TrialRegistry desde el primer experimento; DSR/PBO como diagnósticos | conteo N real y deflación en G5/G6 |

## 9. Qué NO sabe todavía este proyecto

[PENDIENTE] Elegibilidad formal Binance-MX; texto completo de Politis–Romano 1994, Tsay caps. 1–3, López de Prado caps. 7/11/12/14 (P0 de compra); liquidaciones históricas; hipótesis concreta y su falsación (G2); universo point-in-time (O-08); función objetivo y umbrales (O-11); capital hipotético y límites numéricos incluido leverage (O-15/O-16); taxonomía de fallos (O-17).
