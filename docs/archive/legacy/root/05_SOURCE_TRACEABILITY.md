> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/theory/EVIDENCE_MAP.md`.

# Trazabilidad de fuentes a pruebas futuras

**Versión:** post-G1 (G1 cerrado y ratificado: D-20 contrato · D-21 venue/datos · D-22 frecuencia)
**Fecha de corte:** 2026-07-13
**Convención:** una fuente sustenta un método o una cautela; no prueba que una estrategia futura funcione. Las fuentes cripto v1.2 completas están anotadas en `03_BIBLIOGRAPHY.md` §H; aquí se trazan las que ya sustentan decisiones o módulos.

| Fuente | Resultado relevante | Decisión relacionada | Documento | Módulo futuro | Prueba futura | Estado |
|---|---|---|---|---|---|---|
| Tsay, *Analysis of Financial Time Series* [@tsay2010analysis] | tratamiento de retornos, dependencia temporal, volatilidad y diagnósticos | D-04; D-08/D-10 solo históricas; detalles vigentes O-08/O-12/O-14 | 02, 03; nota `tsay2010analysis` | `data`, `diagnostics`, `risk` | convenciones de retornos, ACF/Ljung–Box, estabilidad y volatilidad | P0; metadatos verificados, contenido pendiente de acceso |
| Hyndman y Athanasopoulos [@hyndman2021fpp3] | evaluación temporal, residuos y benchmarks de pronóstico | D-05 | 02, 03 | `validation` | rolling-origin, benchmark ingenuo, diagnóstico de residuos | verificado; libro abierto |
| López de Prado [@lopezdeprado2018advances] | purga/embargo, leakage y organización de validación financiera | D-05 | 02, 03; nota P0 | `validation`, `trial_registry` | ausencia de solapamiento informativo; trazado de cada split | P0; capítulos pendientes de acceso legal |
| Bailey y López de Prado, DSR [@bailey2014deflated] | ajusta Sharpe observado por selección múltiple y no normalidad | D-05 | 02, 03; nota P0 | `validation`, `metrics` | casos límite, sensibilidad a número efectivo de trials, skew/kurtosis y longitud | P0 verificado y descargado |
| Bailey et al., PBO/CSCV [@bailey2017probability] | estima frecuencia de selección IS que queda bajo la mediana OOS | D-05 | 02, 03; nota P0 | `validation`, `trial_registry` | matriz sincronizada, combinaciones CSCV, logit y distribución de degradación | P0 verificado y descargado |
| Bailey et al., pseudo-matemáticas [@bailey2014pseudo] | MinBTL y cautela frente a multiplicidad/track records cortos | D-05 | 02, 03; nota P0 | `validation`, `reporting` | declarar N de ensayos y longitud mínima como condición necesaria, no suficiente | P0 verificado y descargado |
| White, Reality Check [@white2000realitycheck] | contrasta mejor regla frente a benchmark bajo data snooping | D-05 | 02, 03 | `validation` | bootstrap del máximo de performance diferencial y sensibilidad al universo de reglas | P1; metadatos verificados, texto pendiente |
| Hansen, SPA [@hansen2005spa] | mejora potencia y reduce influencia de alternativas pobres | D-05 | 02, 03 | `validation` | comparar SPA/Reality Check; studentization y bootstrap | P1; manuscrito aceptado descargado (repositorio UNC) en v1.1 |
| Politis y Romano [@politis1994stationary] | bootstrap de bloques de longitud aleatoria para series estacionarias débiles | D-05 | 02, 03; nota P0 | `validation` | dependencia preservada, sensibilidad a longitud esperada de bloque | P0; metadatos verificados, texto pendiente (reintentado en v1.1 sin copia legal) |
| Politis, revisión bootstrap [@politis2003impact] | panorámica de remuestreo por bloques/estacionario por el coautor del método | D-05 | 03 | `validation` | apoyo de lectura; toda fórmula se congela solo desde el primario de 1994 | P2; descargada en v1.1; no sustituye al primario |
| Diebold y Mariano [@diebold1995comparing] | contraste de igualdad de precisión predictiva | D-05 | 02, 03 | `validation` | diferencial de pérdida, estimación HAC y corrección por muestra finita si se adopta | P1; versión autorizada descargada |
| Harvey, Liu y Zhu [@harvey2016cross] | múltiple testing eleva el umbral de evidencia en factores | D-05 | 02, 03 | `validation`, `reporting` | sensibilidad a multiplicidad y comparación con umbral preregistrado | P1; versión autorizada descargada |
| Moskowitz, Ooi y Pedersen [@moskowitz2012timeseries] | evidencia histórica de time-series momentum en futuros | D-09 histórica; decisiones vigentes O-06/O-07/O-10 | 03 | `strategy_candidate`, `benchmark` | réplica sin leakage, neta de costos, subperiodos y clases de activo | P1; versión autorizada descargada |
| Hurst, Ooi y Pedersen [@hurst2017century] | evidencia de tendencia en larga historia; resultado dependiente de reconstrucción | D-09 histórica; decisiones vigentes O-06/O-07 | 03 | `strategy_candidate` | réplica, disponibilidad real de datos, escenarios de costos y subperiodos recientes | P1; versión autorizada descargada |
| Menkhoff et al. [@menkhoff2012currency] | momentum cross-sectional en divisas y relación con volatilidad | D-08/D-09 históricas; sin decisión vigente asociada | 03 | `historical_context` | ninguna para el MVP cripto; conservar advertencias de costos/turnover | P2 post-G1; FX no es clase elegible vigente y queda como contexto no prioritario |
| Moreira y Muir [@moreira2017volatility] | escalado por volatilidad puede cambiar Sharpe y exposición | D-11 abierta | 03 | `risk`, `sizing` | lag estricto, turnover/costos, sensibilidad de ventana y exposición | P1; versión autorizada descargada |
| Cederburg et al. [@cederburg2020performance] | evidencia crítica: volatility management no mejora universalmente | D-11 abierta | 03 | `risk`, `validation` | panel de estrategias, subperiodos, costos y comparación sin escalado | P1 crítico; versión editorial descargada (página del coautor, Lehigh) en v1.1 |
| Engle y Granger [@engle1987cointegration] | representación y prueba de cointegración bajo supuestos | D-09 histórica; solo aplicaría si O-06 elige esa familia | 03 | `strategy_candidate`, `diagnostics` | orden de integración, residuos, causalidad temporal y estabilidad | P1; metadatos verificados, acceso pendiente |
| Gatev et al. [@gatev2006pairs] | procedimiento histórico de selección/distancia para pairs trading | D-09 histórica; solo aplicaría si O-06 elige esa familia | 03 | `strategy_candidate` | réplica point-in-time, costos, shorting, delistings y sesgo de selección | P1; versión autorizada descargada |
| Gregory y Hansen [@gregory1996residual] | cointegración residual con cambio de régimen | D-09 histórica; solo aplicaría si O-06 elige esa familia | 03 | `diagnostics` | ruptura desconocida, sensibilidad a especificación y estabilidad OOS | P1; PDF ilegible por extracción normal; no usar ecuaciones hasta obtener texto legal |
| Artzner et al. [@artzner1999coherent] | axiomas de medidas coherentes de riesgo | D-11 abierta | 03 | `risk` | monotonicidad, subaditividad, homogeneidad y traslación en implementaciones | P1; versión autorizada descargada |
| Kelly [@kelly1956new] | crecimiento logarítmico bajo probabilidades conocidas | D-11 abierta | 03 | `sizing` | fracción cero/negativa, error paramétrico, drawdown y límites externos | P1; versión autorizada descargada; no prescribe sizing final |
| RiskMetrics [@longerstaey1996riskmetrics] | especificación EWMA/VaR y convenciones históricas | D-11 abierta | 03 | `risk` | recursión, unidades, inicialización, backtesting y estrés de lambda | P1; documento oficial descargado |
| Ledoit y Wolf [@ledoit2004honey] | shrinkage para estimación de covarianza | D-11 abierta | 03 | `risk`, `portfolio` | PSD, estabilidad, comparación OOS con covarianza muestral | P2; metadatos verificados, acceso pendiente |
| Roll [@roll1984effective] | relación entre covarianza serial y spread efectivo bajo supuestos fuertes | D-06; D-10 histórica; calibración vigente O-14 | 03 | `costs`, `data` | casos sin covarianza negativa, comparación con quotes y sensibilidad | P1; metadatos verificados, acceso pendiente |
| BIS Triennial Survey [@bis2025fx] | estructura y magnitud agregada del mercado FX en abril de 2025 | D-08 histórica; sin decisión vigente asociada | 03 | `historical_context` | ninguna para el MVP cripto | P2 post-G1; FX no es clase elegible vigente, contexto no prioritario |

## Fuentes cripto v1.2 con trazado a decisiones/módulos

| Fuente | Resultado relevante | Decisión relacionada | Documento | Módulo futuro | Prueba futura | Estado |
|---|---|---|---|---|---|---|
| He et al. [@he2024perpetual] | pricing sin arbitraje del perpetuo y anclaje por funding | D-20; O-14 | 03 §H; due diligence §1 | `costs` (funding), `LiquidationModel` | conciliación de funding aplicado vs histórico oficial | P1; arXiv descargado |
| Schmeling et al. [@schmeling2023cryptocarry] | basis/carry de futuros con vencimiento, límites de arbitraje y margin spirals; no funding perpetuo directo | O-06 (familia carry); O-16 (stress) | 03 §H; dossier C7 | `strategy_candidate`, `risk` | separar basis de vencimiento y funding; estrés de margen | P1; cuerpo del BIS WP leído completo |
| Liu y Tsyvinski [@liu2021risks] | momentum temporal spot histórico, sensible al bootstrap | O-06/O-07 | 03 §H; dossier C2 | `strategy_candidate` | réplica reciente sin leakage, neta de funding/fees | P1; NBER WP oficial con nota dirigida |
| Liu, Tsyvinski y Wu [@liu2022commonrisk] | factores spot históricos y restricciones de shorting | O-10/O-11 | 03 §H | `benchmark`, `reporting` | atribución point-in-time y sensibilidad a short viable | P1; working paper Yale con nota dirigida |
| Soska et al. [@soska2021bitmex] | distribución de apalancamiento y pérdidas por liquidación | O-16; contexto de D-20 | 03 §H | `LiquidationModel`, `LeveragePolicy` | escenarios de liquidación contra evidencia empírica | P1; ACM open, descarga manual |
| Gkillas y Katsiampa [@gkillas2018evt] | fuente candidata sobre EVT; contenido no consultado | O-16 | 03 §H | `risk` | ninguna hasta obtener texto legal | P2; metadatos/abstract solamente |
| Scaillet et al. [@scaillet2020jumps] | saltos agrupados predichos por order flow | D-22 (límites intradía ya ratificados); O-16 | 03 §H; estrategia §1 | `risk`, `execution_sim` | estrés de gaps/saltos en golden datasets | P2; arXiv descargado |
| BIS [@bis2023cryptoecosystem] / FSB [@fsb2025thematicreview] / IOSCO [@iosco2023recommendations; @iosco2025thematic] | estructura de mercado y estado regulatorio | D-17 (verificación por venue) | 03 §H; due diligence §2 | `market_due_diligence` | revalidación fechada antes de G7/G9 | P2; BIS/FSB descargados, IOSCO manual |
| Binance USDⓈ-M, sesión autenticada del usuario + documentación oficial fechada | acceso práctico observado a BTCUSDT Perpetual, mark/index/funding y panel LONG/SHORT; sin ejecución | D-21 se conserva condicionado; preparación de O-14 | `docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md`; preinscripción G2 | `market_due_diligence`, futuro `costs` | revalidación jurídica/operativa antes de G7/G9; specs y fees point-in-time antes de calibrar | USER_ATTESTED + AUTHENTICATED_UI_OBSERVATION; capturas fuera del repo; no prueba elegibilidad legal general |

## Fuentes aportadas por el usuario (auditoría 2026-07-12)

| Fuente | Resultado relevante | Decisión relacionada | Documento | Módulo futuro | Prueba futura | Estado |
|---|---|---|---|---|---|---|
| Hull, 9.ª ed. [@hull2015options] | mecánica de futuros, margen y valuación (contexto formativo, no autoridad sobre perpetuos) | D-20 (contexto), G2 | 03 §H | `market_due_diligence`, formación | ninguna directa; lectura previa a G2 | P1; ejemplar local (procedencia por confirmar) |

## Reglas de uso

- [DECISIÓN] Cada implementación futura deberá enlazar requisitos y pruebas a una fila de esta tabla o a una decisión explícitamente nueva.
- [DECISIÓN] Los estados `pendiente` impiden atribuir a la fuente detalles no leídos.
- [LIMITACIÓN] Las versiones de autor pueden diferir en paginación de la versión editorial; DOI y cita final se conservan como identificador canónico.
- [PENDIENTE DE RATIFICACIÓN] Antes de programar, el usuario debe convertir las decisiones abiertas relevantes en ADR ratificadas y congelar un protocolo de pruebas.
