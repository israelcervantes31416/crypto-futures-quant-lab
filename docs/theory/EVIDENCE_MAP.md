# Mapa de evidencia

**Estado:** ACTIVE_CANONICAL
**Canónico para:** fuente → afirmación → decisión/requisito → módulo → prueba y nivel de lectura
**Autoridad:** `references.bib`, notas versionadas y ledger de lectura
**Última revisión:** 2026-07-14
**Sustituye:** `05_SOURCE_TRACEABILITY.md` y su trazabilidad operativa
**No contiene:** bibliografía completa, texto protegido ni decisiones nuevas

## Estados

`COMPLETE_ARTICLE` permite atribuir lo cubierto por una nota; `DIRECTED_READING` limita la atribución a secciones registradas; `METADATA_ONLY` permite identificación, no contenido; `PENDING_ACCESS` bloquea fórmulas; `VENUE_SNAPSHOT` exige revalidación fechada. La cobertura nunca se declara total.

## Mapa operativo

| Fuente | Evidencia/limitación | Cobertura | Decisión/requisito | Canon/módulo | Prueba o bloqueo |
|---|---|---|---|---|---|
| Tsay [@tsay2010analysis] | retornos/dependencia/volatilidad | DIRECTED_READING/P0 parcial | D-04; O-08/O-12/O-14 | `RESEARCH_METHODS`, data/risk | convenciones finas bloqueadas hasta capítulos requeridos |
| Hyndman [@hyndman2021fpp3] | evaluación temporal y benchmarks | AVAILABLE_OPEN_BOOK | D-05 | validation | rolling-origin y residuos |
| López de Prado [@lopezdeprado2018advances] | leakage, purging/embargo | DIRECTED_READING/PENDING | D-05/O-12 | validation/TrialRegistry | implementación definitiva bloqueada |
| Bailey DSR [@bailey2014deflated] | Sharpe y multiplicidad | COMPLETE_ARTICLE + nota | D-05/O-13 | metrics | casos límite N/T/skew/kurtosis |
| Bailey PBO [@bailey2017probability] | CSCV/PBO | COMPLETE_ARTICLE + nota | D-05/O-13 | validation/TrialRegistry | matriz sincronizada/combinaciones |
| Bailey MinBTL [@bailey2014pseudo] | longitud mínima y disciplina de trials | COMPLETE_ARTICLE + nota | D-05/O-13 | reporting | condición necesaria, nunca suficiente |
| White [@white2000realitycheck] | Reality Check | PENDING_ACCESS | D-05 | validation | bloqueado hasta texto primario |
| Hansen [@hansen2005spa] | SPA | COMPLETE_ARTICLE + nota | D-05 | validation | studentization/bootstrap |
| Politis–Romano [@politis1994stationary] | stationary bootstrap | PENDING_ACCESS | D-05/O-12 | validation | implementación bloqueada |
| Diebold–Mariano [@diebold1995comparing] | diferencial de pérdida | DIRECTED_READING | D-05 | validation | pérdida/horizonte/HAC explícitos |
| Harvey et al. [@harvey2016cross] | búsqueda colectiva | COMPLETE_ARTICLE + nota | D-05 | reporting | sensibilidad, no umbral mágico |
| Moskowitz [@moskowitz2012timeseries] | TSMOM histórico en futuros | COMPLETE_ARTICLE + nota | O-06/O-07 | candidato | réplica 4h cripto neta, no transferencia automática |
| Hurst [@hurst2017century] | tendencia histórica | COMPLETE_ARTICLE + nota | O-06/O-07 | candidato | reconstrucción/época/costos |
| Liu 2021 [@liu2021risks] | momentum spot cripto histórico | COMPLETE_ARTICLE + nota | O-06/O-07 | candidato | spot no prueba perpetuos; réplica reciente |
| Liu 2022 [@liu2022commonrisk] | factores spot/shorting | COMPLETE_ARTICLE + nota | O-10/O-11 | benchmark | point-in-time y short viable |
| He [@he2024perpetual] | pricing/anclaje perpetuo | COMPLETE_ARTICLE + nota | D-20/O-14 | funding/costs | reconciliar flujo con spec oficial |
| Schmeling [@schmeling2023cryptocarry] | basis de vencimiento/margin spirals | COMPLETE_ARTICLE + nota | O-06/O-16 | carry/risk | MUST separar basis de funding |
| Soska [@soska2021bitmex] | leverage/liquidaciones CEX | DIRECTED_READING | O-16 | LiquidationModel | escenarios, no calibración universal |
| Scaillet [@scaillet2020jumps] | saltos/order flow históricos | DIRECTED_READING | D-22/O-16 | risk | estrés; no señal 4h directa |
| Moreira [@moreira2017volatility] | vol scaling favorable | COMPLETE_ARTICLE + nota | O-16 | sizing | ablación con costos/lag |
| Cederburg [@cederburg2020performance] | contraevidencia OOS | COMPLETE_ARTICLE + nota | O-16 | sizing/validation | panel/subperiodos/sin escalado |
| Artzner [@artzner1999coherent] | axiomas de riesgo | COMPLETE_ARTICLE + nota | O-16 | risk | propiedades de medida, no límites |
| Kelly [@kelly1956new] | crecimiento con probabilidades conocidas | COMPLETE_ARTICLE + nota | O-16 | sizing | solo sensibilidad/cota |
| RiskMetrics [@longerstaey1996riskmetrics] | EWMA/VaR histórico | COMPLETE_ARTICLE + nota | O-16 | risk | λ pendiente, colas no gaussianas |
| Hull [@hull2015options] | futuros clásicos/margen | LOCAL_PROVENANCE_PENDING | D-20 contexto | domain | no autoridad de perpetuos |
| BIS/FSB/IOSCO [@bis2023cryptoecosystem; @fsb2025thematicreview; @iosco2023recommendations; @iosco2025thematic] | estructura/regulación | DIRECTED_READING | D-17 | due diligence | revalidar antes de G7/G9 |
| Documentación Binance/OKX | specs, datos y acceso fechado | VENUE_SNAPSHOT | D-21/O-14 | data/cost/liquidation | snapshot+hash; nunca permanente |

## Implementabilidad

- Puede especificarse ahora: modelo de dominio, contratos causales, esquema de datos, pruebas sintéticas y estado de gates.
- Permanece bloqueado: parámetros O-06…O-17; fórmulas operativas sin snapshot de venue; stationary bootstrap/Reality Check/purging fino sin lectura primaria; cualquier resultado.
- Toda implementación MUST enlazar un ID de requisito, una decisión y una fila de evidencia. Si una fuente está `METADATA_ONLY` o `PENDING_ACCESS`, no puede aportar ecuaciones ni magnitudes.

## Fuentes mutables

Documentación de venue, elegibilidad, fees, tiers, intervalos y endpoints MUST registrar URL, fecha de acceso, contenido normalizado/hash y símbolo. Una revalidación reemplaza el snapshot operativo, no reescribe historia.

## Detalle y bibliografía

La lista anotada está en [`../references/BIBLIOGRAPHY.md`](../references/BIBLIOGRAPHY.md); el grado real de lectura en [`../references/READING_LEDGER.md`](../references/READING_LEDGER.md); notas profundas en `../../bibliografia/notes/`. Estas fuentes delimitan afirmaciones, no garantizan desempeño.
