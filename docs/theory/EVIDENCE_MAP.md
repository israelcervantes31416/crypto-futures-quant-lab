# Mapa de evidencia

**Estado:** ACTIVE_CANONICAL
**Canónico para:** fuente → afirmación → decisión/requisito → módulo → prueba y nivel de lectura
**Autoridad:** `references.bib`, notas versionadas y ledger de lectura
**Última revisión:** 2026-07-14
**Sustituye:** `05_SOURCE_TRACEABILITY.md` y su trazabilidad operativa
**No contiene:** bibliografía completa, texto protegido ni decisiones nuevas

## Estados

Los estados del ledger son `COMPLETE_ARTICLE`, `RELEVANT_CHAPTERS_COMPLETE`, `DIRECTED_READING`, `PARTIAL`, `UNREADABLE`, `ACCESS_PENDING` y `VERIFIED_METADATA_ONLY`. `NOT_LEDGERED` significa que no existe cobertura registrada y prohíbe atribuir contenido; `VENUE_SNAPSHOT` se reserva para documentación operativa mutable fuera del ledger. La cobertura nunca se declara total.

## Mapa operativo

| Fuente | Evidencia/limitación | Cobertura | Decisión/requisito | Canon/módulo | Prueba o bloqueo |
|---|---|---|---|---|---|
| Tsay [@tsay2010analysis] | uso previsto: retornos/dependencia/volatilidad; contenido no atribuido | ACCESS_PENDING | D-04; O-08/O-12/O-14 | `RESEARCH_METHODS`, data/risk | bloqueado hasta acceso y lectura registrada |
| Hyndman [@hyndman2021fpp3] | uso previsto: evaluación temporal y benchmarks; contenido no atribuido aquí | NOT_LEDGERED | D-05 | validation | registrar cobertura/nota antes de atribuir o implementar |
| López de Prado [@lopezdeprado2018advances] | uso previsto: leakage, purging/embargo; solo metadatos/índice | ACCESS_PENDING | D-05/O-12 | validation/TrialRegistry | implementación definitiva bloqueada |
| Bailey DSR [@bailey2014deflated] | Sharpe y multiplicidad | COMPLETE_ARTICLE + nota | D-05/O-13 | metrics | casos límite N/T/skew/kurtosis |
| Bailey PBO [@bailey2017probability] | CSCV/PBO | COMPLETE_ARTICLE + nota | D-05/O-13 | validation/TrialRegistry | matriz sincronizada/combinaciones |
| Bailey MinBTL [@bailey2014pseudo] | longitud mínima y disciplina de trials | COMPLETE_ARTICLE + nota | D-05/O-13 | reporting | condición necesaria, nunca suficiente |
| White [@white2000realitycheck] | uso previsto: Reality Check; contenido no atribuido | ACCESS_PENDING | D-05 | validation | bloqueado hasta texto primario y nota |
| Hansen [@hansen2005spa] | SPA | COMPLETE_ARTICLE + nota | D-05 | validation | studentization/bootstrap |
| Politis–Romano [@politis1994stationary] | uso previsto: stationary bootstrap; contenido no atribuido | ACCESS_PENDING | D-05/O-12 | validation | implementación bloqueada hasta texto primario y nota |
| Diebold–Mariano [@diebold1995comparing] | uso previsto: comparación de pronósticos; extracción ilegible | UNREADABLE | D-05 | validation | bloqueado hasta versión textual legal y nota |
| Harvey et al. [@harvey2016cross] | búsqueda colectiva en las secciones registradas | DIRECTED_READING + nota | D-05 | reporting | sensibilidad, no umbral mágico |
| Moskowitz [@moskowitz2012timeseries] | TSMOM histórico en futuros | COMPLETE_ARTICLE + nota | O-06/O-07 | candidato | réplica 4h cripto neta, no transferencia automática |
| Hurst [@hurst2017century] | tendencia histórica | COMPLETE_ARTICLE + nota | O-06/O-07 | candidato | reconstrucción/época/costos |
| Liu 2021 [@liu2021risks] | momentum spot cripto en cuerpo/tablas registrados | DIRECTED_READING + nota | O-06/O-07 | candidato | spot no prueba perpetuos; réplica reciente |
| Liu 2022 [@liu2022commonrisk] | factores spot/shorting en cobertura selectiva | DIRECTED_READING + nota | O-10/O-11 | benchmark | point-in-time y short viable |
| He [@he2024perpetual] | pricing/anclaje perpetuo en §§2–6 y apéndices pertinentes | DIRECTED_READING + nota | D-20/O-14 | funding/costs | reconciliar flujo con spec oficial |
| Schmeling [@schmeling2023cryptocarry] | basis de vencimiento/margin spirals en cuerpo y apéndice dirigido | DIRECTED_READING + nota | O-06/O-16 | carry/risk | MUST separar basis de funding |
| Soska [@soska2021bitmex] | uso previsto: leverage/liquidaciones CEX; contenido no atribuido | ACCESS_PENDING | O-16 | LiquidationModel | acceso/nota antes de diseñar escenarios |
| Scaillet [@scaillet2020jumps] | lectura inicial de saltos/order flow históricos | PARTIAL | D-22/O-16 | risk | estrés cualitativo; no magnitud ni señal 4h directa |
| Moreira [@moreira2017volatility] | vol scaling en secciones registradas | DIRECTED_READING + nota | O-16 | sizing | ablación con costos/lag |
| Cederburg [@cederburg2020performance] | contraevidencia OOS | COMPLETE_ARTICLE + nota | O-16 | sizing/validation | panel/subperiodos/sin escalado |
| Artzner [@artzner1999coherent] | axiomas de riesgo en §§2–5 | DIRECTED_READING + nota | O-16 | risk | propiedades de medida, no límites |
| Kelly [@kelly1956new] | crecimiento con probabilidades conocidas | COMPLETE_ARTICLE + nota | O-16 | sizing | solo sensibilidad/cota |
| RiskMetrics [@longerstaey1996riskmetrics] | EWMA/VaR en cap. 4 y cap. 5 §§5.2–5.3 | DIRECTED_READING + nota | O-16 | risk | λ pendiente, colas no gaussianas |
| Hull [@hull2015options] | futuros clásicos/margen en secciones registradas; procedencia local pendiente | DIRECTED_READING + nota | D-20 contexto | domain | no autoridad de perpetuos; no redistribuir |
| BIS [@bis2023cryptoecosystem] | estructura del ecosistema en informe principal | COMPLETE_ARTICLE + nota | D-17 | due diligence | no sustituye regulación/venue fechados |
| FSB [@fsb2025thematicreview] | contexto regulatorio dirigido | PARTIAL | D-17 | due diligence | no base metodológica; revalidar antes de G7/G9 |
| IOSCO [@iosco2023recommendations; @iosco2025thematic] | uso previsto: recomendaciones/revisión temática; contenido no atribuido | ACCESS_PENDING | D-17 | due diligence | descarga oficial y nota antes de uso |
| Documentación Binance/OKX | specs, datos y acceso fechado | VENUE_SNAPSHOT | D-21/O-14 | data/cost/liquidation | snapshot+hash; nunca permanente |
| Perold [@perold1988implementation] | implementation shortfall compara decisión de papel y ejecución | PARTIAL + nota | D-34/D-35; G5V21-PORT-001 | `COST_AND_FUNDING_MODEL`, `g5eval/v2_1/portfolio.py` | shortfall agregado disjunto; no aporta bps ni venue exacto |
| Dyhrberg et al. [@dyhrberg2018investible] | spreads BTC spot intradía; rango transferido solo como ancla con límites explícitos | DIRECTED_READING + nota | D-34/D-35; G5V21-COST-ASSUMPTION-001 | paquete shortfall/config v2.1 | oráculos 3/6/12; MUST NOT afirmar perpetual/ETH/periodo G3 ni usarla como evidencia de funding |
| Binance market orders/public data [@binanceMarketOrders; @binancePublicData] | slippage depende de liquidez; datasets/checksums públicos y cobertura limitada | VENUE_SNAPSHOT + NOT_LEDGERED | D-34/D-35; G5V21-PART-001 | input builder/cost boundary | no calibra shortfall/fee histórica; hash/provenance y no-double-count |

## Implementabilidad

- Puede especificarse ahora: modelo de dominio, contratos causales, esquema de datos, pruebas sintéticas y estado de gates.
- Permanece bloqueado: parámetros O-06…O-17; fórmulas operativas sin snapshot de venue; stationary bootstrap/Reality Check/purging fino sin lectura primaria; cualquier resultado.
- Toda implementación MUST enlazar un ID de requisito, una decisión y una fila de evidencia. Si una fuente está `VERIFIED_METADATA_ONLY` o `ACCESS_PENDING`, no puede aportar ecuaciones ni magnitudes.

## Fuentes mutables

Documentación de venue, elegibilidad, fees, tiers, intervalos y endpoints MUST registrar URL, fecha de acceso, contenido normalizado/hash y símbolo. Una revalidación reemplaza el snapshot operativo, no reescribe historia.

## Detalle y bibliografía

La lista anotada está en [`../references/BIBLIOGRAPHY.md`](../references/BIBLIOGRAPHY.md); el grado real de lectura en [`../references/READING_LEDGER.md`](../references/READING_LEDGER.md); notas profundas en `../../bibliografia/notes/`. Estas fuentes delimitan afirmaciones, no garantizan desempeño.
