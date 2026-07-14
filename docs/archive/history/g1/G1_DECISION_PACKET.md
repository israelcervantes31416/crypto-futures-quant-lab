> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/DECISIONS.md`.

# Paquete de decisión — Gate G1: contrato, venue/datos y frecuencia

**Rama:** `gate/g1-market-contract-venue` · **Commit base:** `429516f` (tag `v1.2`) · **Fecha:** 2026-07-12
**Propósito:** dar al usuario todo lo necesario para ratificar O-20, O-18 y O-09 en una sola sesión. **Este documento NO ratifica nada**; la ratificación se registra en `G1_RATIFICATION_TEMPLATE.md` y solo después se actualiza `02_DECISIONS.md`.

## 1. Resumen ejecutivo

Tres decisiones bloquean G2–G4: subtipo de contrato (O-20), venue+datos (O-18) y frecuencia (O-09). La evidencia (due diligence v1.2 + revalidación de hoy) apunta a un paquete coherente: **perpetuo lineal USDT · Binance como venue de datos/testnet (con una verificación formal pendiente que solo tú puedes hacer) u OKX como alterno ya verificado · datos oficiales gratuitos con auditoría cruzada · frecuencia 4h con control diario**. Se presentan además una alternativa conservadora y una agresiva. Costo del paquete recomendado: $0/mes en datos (dentro de D-18).

## 2. Estado del proyecto

v1.2 congelada en `main` (tag `v1.2`), repo privado con remoto; validador en PASS (52 refs, 25 descargas, 19 ADR, 20 filas de decisión/6 resueltas). Sin código de trading; dinero real bloqueado; producción condicionada a G9/G10.

## 3. Ya ratificado (no se rediscute aquí)

D-15 clase de activo = futuros cripto L/S/F · D-17 México declarado (verificación oficial fechada por venue) · D-18 ≤1,000 MXN/mes (≈57 USD) · D-19 40 h/sem, producción condicionada. Principios D-01…D-07/D-14.

## 4. Decisiones G1 pendientes

| ID | Pregunta | Candidato del paquete |
|---|---|---|
| O-20 | subtipo de contrato + moneda de margen + modo de margen inicial | perpetuo lineal USDT, margen aislado |
| O-18 | venue principal/alterno + fuente primaria de datos + auditoría cruzada | Binance (condicional) / OKX; Data Vision; Bybit+muestras Tardis |
| O-09 | frecuencia primaria/secundaria/excluidas | 4h / daily / (1h,15m,5m,scalping fuera del MVP) |

## 5. Matriz O-20 — subtipo de contrato

Base técnica completa: `../research/CRYPTO_FUTURES_DUE_DILIGENCE.md` §1 (19 fuentes oficiales).

| Criterio | A. Perp lineal USDT | B. Perp lineal USDC | C. Perp inverso coin-M | D. Dated lineal | E. Dated inverso |
|---|---|---|---|---|---|
| P&L | lineal en USD | lineal | no lineal (convexidad) | lineal | no lineal |
| Colateral | USDT (estable; riesgo emisor USDT) | USDC (estable; menor liquidez de pares) | BTC/ETH (volátil; doble exposición) | stablecoin | cripto |
| Funding / basis | funding 8h, descargable | ídem (menos historia por par) | funding + convexidad | sin funding; basis+roll | basis+roll+convexidad |
| Datos históricos $0 | **máximos** (BTCUSDT perp dic-2019+; funding/mark/index/premium en Data Vision, verificado hoy) | menores (contratos más recientes) | buenos (COIN-M) pero P&L complejo | por vencimiento; exige serie continua | ídem + convexidad |
| Complejidad de backtest honesto | **baja-media** | baja-media | media-alta | media (roll = fuente clásica de errores) | alta |
| Riesgo de liquidación | vs mark; colateral estable | ídem | mayor en caídas | vs mark, sin funding drift | el mayor |
| Golden datasets | simples (funding discreto verificable) | simples | requieren valuación de colateral | requieren calendario/roll sintético | los más complejos |
| Explicabilidad | alta | alta | media | media | baja |
| Compatible L/S/F, 4h/daily, presupuesto | sí | sí | sí con costo extra | sí | sí con costo extra |
| Idoneidad MVP | **1.º** | 2.º | 4.º | 3.º | 5.º |

**Recomendación O-20:** **A — perpetuo lineal margined en stablecoin (USDT como base por liquidez/historia)**, con **margen aislado** al inicio (pérdida acotada por posición; más simple de razonar y de simular). **Alternativa:** B (USDC) si prefieres reducir exposición al emisor USDT aceptando menos historia. No es la recomendación por inercia: la sostienen (i) la verificación de hoy de que el ciclo de datos completo del perp USDT es gratuito y profundo, (ii) la ausencia de roll/serie continua (menos errores sutiles de simulación), y (iii) P&L lineal que hace verificables los golden datasets de G3. Riesgo aceptado: el funding es un costo de primer orden y se modela como tal (`COST_MODEL_SPEC.md` fila 9).

## 6. Matriz O-18 — venue, API y datos

### 6.1 Venues (matriz completa: due diligence §2; revalidación de hoy en §12)

| Venue | MX derivados | Testnet/demo | Datos masivos $0 | Fees base | Nota G1 |
|---|---|---|---|---|---|
| **Binance** | técnico sí; **formal NO VERIFICADO** (lista oficial exige sesión) | sí — `demo-fapi.binance.com` / `demo-fstream.binance.com` (**re-verificado hoy**) | **sí** — Data Vision (**re-verificado hoy vía S3**: klines, trades, aggTrades, mark/index/premium klines, fundingRate, metrics, bookDepth/bookTicker) | 0.02/0.05 (v1.2; página actual exige login → confirmar al ratificar) | candidato principal condicionado a tu verificación formal |
| **OKX** | **sí — re-verificado HOY** (derivados restringidos solo AU/KR/UK; MX ausente; ojo: la página ya no coincide 1:1 con la matriz v1.2 que incluía BR → confirma el riesgo de cambio) | demo sobre la MISMA API (`x-simulated-trading: 1`) | sí — portal histórico (ticks 2021-09+, funding 2022-03+, L2 2023-03+) | 0.02/0.05 (v1.2) | alterno con elegibilidad mejor verificada |
| Bybit | v1.2: MX no listado; **fetch directo bloqueado hoy** (ECONNRESET) | demo API + testnet | sí — ticks en public.bybit.com | 0.02/0.055 (v1.2) | auditoría cruzada |
| Deribit | v1.2: MX no restringido; **403 hoy** | test.deribit.com (API idéntica) | API histórica sin portal CSV | 0.00/0.05; **cambia esquema 2026-08-01 (fee liquidación 1%)** | auditoría cruzada secundaria |
| Kraken Futures | v1.2: MX elegible | demo idéntico a prod | API sin portal masivo | 0.02/0.05 (v1.2) | demo de respaldo |
| Bitget | v1.2: MX no prohibido | demo por API | sin portal masivo | 0.02/0.06 (v1.2) | sin ventaja diferencial |
| Coinbase | **excluido**: perps retail para MX NO VERIFICADOS en doc pública; INTX es institucional por solicitud y su sandbox requiere account team | — | no | NO VERIFICADO | no aplica seriamente al caso |

### 6.2 Datos

| Rol | Elección propuesta | Costo | Justificación |
|---|---|---|---|
| **Fuente primaria (MVP)** | Binance Data Vision (klines 1m–1d + markPrice/indexPrice/premiumIndex klines + fundingRate mensual + metrics/OI 5m + trades) con verificación de CHECKSUM | $0 | única cadena completa de datos de perp verificada hoy carpeta a carpeta |
| **Auditoría cruzada** | (a) Data Vision vs API REST de Binance (integridad); (b) muestras gratuitas de Tardis (día 1 de cada mes) como fuente independiente; (c) ticks de Bybit para plausibilidad (mercado distinto: solo sanity check, nunca igualdad) | $0 | dos mecanismos independientes + regla anti-confusión de mercados |
| **Profesional futuro (post G4/G5)** | Tardis.dev (L2 tick + liquidaciones históricas multi-venue, ~$700/mes) | fuera de presupuesto actual | única vía práctica a scalping honesto y liquidaciones históricas |
| **Recolector propio (desde G3)** | WebSocket read-only de liquidaciones (`forceOrder`) y top-of-book; VPS ~$5–10/mes | dentro de D-18 | construye hacia adelante el dataset que nadie vende barato |

**Qué falta para simular scalping honestamente:** L2 histórico con secuencia de eventos, liquidaciones históricas, latencia medida y modelo de cola — nada de eso existe a $0. **Qué basta para el MVP 4h/daily:** klines + funding + mark/index + metrics (todo verificado disponible gratis).

**Recomendación O-18:** **Binance principal** para datos/testnet **CONDICIONADO** a que confirmes formalmente (con tu sesión o soporte) que México no está en su lista de países prohibidos; si no puedes o el resultado es adverso, **OKX pasa a principal** sin cambio de arquitectura (adapter por puerto; su elegibilidad quedó re-verificada hoy en documento oficial). Alterno: el que no sea principal. Auditoría cruzada: Bybit + muestras Tardis.

## 7. Matriz O-09 — frecuencia

Base: `../research/MVP_STRATEGY_AND_FREQUENCY.md` §1 (comparación ex ante por datos/costos/operación; prohibido elegir frecuencia por desempeño histórico).

| Criterio (resumen) | Daily | **4h** | 1h | 15m | 5m | Scalping |
|---|---|---|---|---|---|---|
| Obs./año | ~365 | ~2,190 | ~8,760 | ~35k | ~105k | ~10⁶ |
| Honesta con datos $0 | sí | **sí** | límite | no | no | no |
| Costo/turnover vs señal | bajo | bajo-medio | medio | alto | muy alto | dominante |
| Realismo de fills hoy | alto | **alto** | medio-alto | medio | bajo | muy bajo |
| Riesgo de sobreajuste | medio | medio | medio-alto | alto | muy alto | extremo |
| Compatible 40 h/sem + revisión humana | sí | **sí** | parcial | no | no | no |
| Alineación con funding 8h | parcial | **exacta (2 barras/intervalo)** | 8 barras | — | — | — |

**Recomendación O-09:** **primaria 4h; secundaria daily** (control de robustez: la señal debe sobrevivir en ambas); **excluidas del MVP:** 1h/15m/5m y scalping. **Condición para reabrir scalping en v2:** (i) recolector propio de L2/liquidaciones con ≥3–6 meses acumulados, (ii) presupuesto de datos ampliado o acceso a L2 histórico, (iii) G5 cerrado con evidencia de que la señal sobrevive costos crecientes, y (iv) ratificación explícita nueva.

## 8. Recomendación principal (paquete coherente)

**Perpetuo lineal USDT, margen aislado · Binance (datos+testnet; condicionado a tu verificación formal de MX) · Data Vision $0 con auditoría Bybit/Tardis · 4h primaria + daily control.** Es el paquete con la cadena de datos más profunda verificada, la menor complejidad de simulación honesta y costo $0.

## 9. Alternativa conservadora

**Perpetuo lineal USDT en OKX** (elegibilidad MX re-verificada hoy en documento oficial; demo sobre la misma API), **frecuencia primaria daily** (menos trades, menor sensibilidad a costos, más simple de auditar), datos del portal OKX + Binance Data Vision como cruce. Cede potencia estadística (365 obs/año) a cambio de mínima superficie de riesgo operativo y regulatorio.

## 10. Alternativa agresiva (dentro de lo honesto)

Paquete principal + **panel BTC+ETH** desde el inicio (universo de 2 contratos, sujeto a O-08) + preparación de extensión a 1h condicionada a incorporar trades tick en G5. **No incluye scalping ni 15m/5m** — la honestidad de simulación no se negocia. Aumenta multiplicidad: exige presupuesto de trials más estricto en O-13.

## 11. Riesgos del paquete

1. **Verificación formal Binance-MX pendiente** (única tarea externa del usuario); mitigación: OKX intercambiable sin rehacer arquitectura.
2. **Términos/fees cambian** (Deribit ya anunció cambio 2026-08-01; OKX mostró hoy texto distinto al de la matriz v1.2): toda cifra se revalida con fecha al ratificar y antes de G7/G9.
3. **Riesgo emisor USDT** (colateral del contrato A): documentado; alternativa B (USDC) disponible.
4. **Liquidaciones históricas inexistentes a $0**: limitación explícita del MVP; recolector propio desde G3.
5. **Funding como costo dominante** en posiciones sostenidas: se modela como costo de primer orden y con escenario de estrés (O-14).

## 12. Fuentes oficiales — revalidación de HOY (2026-07-12) y vigencia

| Fuente | URL | Afirmación sustentada | Resultado hoy | Revalidar |
|---|---|---|---|---|
| OKX Risk & Compliance Disclosure | okx.com/help/risk-compliance-disclosure | MX no restringido; derivados restringidos AU/KR/UK | **re-verificado directo** (texto difiere de v1.2 que incluía BR → página cambia) | antes de ratificar y G7 |
| Binance USDS-M General Info | developers.binance.com/docs/derivatives/usds-margined-futures/general-info | testnet REST `demo-fapi.binance.com`, WS `demo-fstream.binance.com` | **re-verificado directo** | G7 |
| Binance Data Vision (API S3) | s3-ap-northeast-1.amazonaws.com/data.binance.vision (prefijos `data/futures/um/daily|monthly/`) | carpetas klines/trades/aggTrades/mark-index-premium klines/fundingRate/metrics/bookDepth/bookTicker | **re-verificado directo, carpeta a carpeta** | G3 (al descargar, con checksums) |
| Bybit Service Restricted Countries | bybit.com/en/help-center/article/Service-Restricted-Countries | MX no listado | fetch bloqueado hoy (ECONNRESET) → **VERIFICACIÓN HEREDADA de v1.2 (2026-07-12)** | antes de usar Bybit |
| Deribit Restricted Jurisdictions / fees | support.deribit.com (25944487427741, 25944746248989) | MX no restringido; cambio de fees 2026-08-01 | 403 hoy → **HEREDADA de v1.2** | antes de usar Deribit; tras 2026-08-01 |
| Binance fee schedule | binance.com/en/fee/futureFee y FAQ 360033544231 | 0.02/0.05 base | página actual exige login → **HEREDADA de v1.2** | al ratificar (manual) |
| Resto de la matriz v1.2 (Kraken, Bitget, Coinbase, OKX portal de datos, proveedores) | ver due diligence §2–§3 | — | consultadas 2026-07-12 (v1.2) | antes de G7 |

Riesgo de cambio: ALTO en fees/términos (meses), MEDIO en elegibilidad, BAJO en mecánica de contratos. Todo lo marcado HEREDADA debe reconfirmarse antes de que el venue correspondiente entre en uso real (G7) y en la revisión G9.

## 13. Qué debes ratificar tú (y solo tú)

En `G1_RATIFICATION_TEMPLATE.md`: contrato y moneda de margen (O-20), modo de margen inicial, venue principal y alterno (O-18) — con tu confirmación previa de Binance-MX si eliges Binance —, fuente primaria de datos y auditoría cruzada, frecuencia primaria/secundaria (O-09) y qué queda explícitamente descartado. Sin esa plantilla firmada, `02_DECISIONS.md` no se toca.

## 14–17. Impactos de la recomendación principal

- **Arquitectura (14):** `LiquidationModel`/`CostModel`/`ExecutionSimulator` se parametrizan con las specs del perp lineal USDT del venue elegido; el `ExchangeAdapter` (futuro, G7) nace contra el testnet re-verificado; sin cambios al blueprint.
- **Datos (15):** G3 descarga Data Vision (klines 4h/1d + funding + mark/index/premium + metrics) con checksums; arranca el recolector read-only de liquidaciones/top-of-book; auditoría cruzada mensual con muestras Tardis.
- **Costos (16):** modelo del MVP = taker fee + spread conservador + funding por intervalo oficial + fee de liquidación en escenarios; maker fills NO se asumen (sin L2 no son verificables).
- **Pruebas (17):** golden datasets de G3-G4 deben replicar los ejemplos oficiales de P&L y liquidación del venue (due diligence §1) y la identidad P&L neto = bruto − Σ costos con funding discreto.

## 18. Checklist G1 → G2

- [ ] Usuario confirma formalmente Binance-MX (o designa OKX principal).
- [ ] Usuario llena y firma `G1_RATIFICATION_TEMPLATE.md`.
- [ ] Agente actualiza `02_DECISIONS.md` (D-16 → RATIFICADA con lo elegido; D-20/D-21 nuevos si procede) y `04_OPEN_DECISIONS.md` (O-20/O-18/O-09 → RESUELTAS).
- [ ] Revalidación fechada de fees del venue elegido en el momento de la ratificación.
- [ ] Commit del gate en la rama y merge a `main` **por el usuario**.
- [ ] G2 arranca: preinscripción de hipótesis (O-06/O-07) y universo point-in-time (O-08) sobre el contrato/venue/frecuencia ratificados.
