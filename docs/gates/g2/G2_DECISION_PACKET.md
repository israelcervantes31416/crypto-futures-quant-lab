# Paquete integral de decisión humana para G2

**Estado:** ACTIVE_CANONICAL
**Canónico para:** propuesta operacional, alternativas, evidencia, riesgos y texto de ratificación de O-06…O-14
**Autoridad:** usuario; todas las propuestas permanecen abiertas
**Última revisión:** 2026-07-14
**Sustituye:** `docs/preregistration/G2_DECISION_PACKET.md` y propuestas G2 dispersas
**No contiene:** ratificación, resultados, datos, código de estrategia, hash de freeze ni autorización de G3

**Estado:** propuesta integral no ratificada · `G2_READY_FOR_HUMAN_RATIFICATION` · G2 no abierto · G3 bloqueado.

## Regla de lectura

Este paquete presenta una única especificación primaria para que el usuario pueda decidir las ocho O-xx en una sola revisión. `PROPUESTA` no significa `DECISIÓN`: cada sección conserva `PENDING_HUMAN_RATIFICATION`. Los valores 90 días, 30 días, 60/20/20, 99 %, 1 punto base y los percentiles de costos son elecciones ex ante propuestas, no resultados ni constantes heredadas. No se ha consultado mercado, ejecutado backtest ni calculado señal alguna.

Definiciones comunes de la propuesta:

- `L=90 días calendario`: lookback direccional; en 4h equivale a 540 intervalos esperados y en daily a 90.
- `V=30 días calendario`: ventana de volatilidad y liquidez, estrictamente rezagada.
- `H=30 días calendario`: horizonte de evaluación y bloque temporal mínimo.
- `r90(i,t)=ln(close(i,t)/close(i,t-L))`: retorno de tendencia; ambos cierres deben existir y ser conocidos en `t`.
- `sigma30(i,t)`: desviación estándar de log-retornos adyacentes disponibles en `V`, sin anualización ni relleno.
- `b(i,t)=fee_taker_round_trip(i,t)+shortfall_adverse_round_trip(i,t)`: banda adversa por símbolo y `decision_time`, expresada como retorno, con calibración disponible antes de la decisión y sin funding.
- Para cada bloque evaluado `k`, `t_k` es su primer `decision_time`, `E(t_k)` es el conjunto de símbolos elegibles en ese instante y `delta_k=max_{i in E(t_k)} b(i,t_k)`. Todos los `b(i,t_k)` deben tener provenance válida y estar congelados antes del bloque; sin símbolos elegibles o sin algún `b` requerido, el bloque no es evaluable.
- `delta_k` es un umbral de relevancia económica del portafolio. No es otro costo, no se vuelve a restar y no sustituye el descuento separado de fees, shortfall, funding y demás cashflows efectivos en el P&L neto.
- Todas las decisiones se toman después de que el cierre y sus metadatos estén disponibles; una posición nueva o modificada se ejecuta como pronto en el primer instante ejecutable de la barra siguiente.

## Auditoría de los dos materiales aportados por el usuario

`investigacion_completa_trading_futuros.md` e `indicadores_y_modelos_predictivos_trading_futuros.md` permanecen en `bibliografia/user_provided/inbox/`, local-only y fuera de Git. Son síntesis secundarias útiles para descubrir líneas de lectura, no evidencia canónica. Se eliminaron 32 parámetros `utm_source=chatgpt.com` de sus URL locales. Ninguna fuente nueva se promovió a `references.bib` porque no fue necesaria para sostener la propuesta y varias requieren verificación independiente.

| Fuente o grupo realmente relevante | Clase | O-xx | Uso en esta propuesta | Límite explícito |
|---|---|---|---|---|
| Moskowitz, Ooi y Pedersen [@moskowitz2012timeseries]; Hurst, Ooi y Pedersen [@hurst2017century] | artículos académicos con lectura registrada | O-06/O-07 | motivación histórica para TSMOM simple | futuros tradicionales y otras épocas; no prueban perps cripto 4h ni alpha actual |
| Liu y Tsyvinski [@liu2021risks]; Liu, Tsyvinski y Wu [@liu2022commonrisk] | working papers académicos con lectura dirigida | O-06/O-08/O-10 | contexto de momentum y factores spot cripto | spot histórico, shorting y universo distintos; no transferencia automática a perps |
| He et al. [@he2024perpetual] | preprint académico con lectura dirigida | O-14 | mecánica teórica del perpetuo/funding | no prescribe señal ni tarifas de un venue |
| Bailey/Prado y Hansen [@bailey2014pseudo; @bailey2014deflated; @bailey2017probability; @hansen2005spa] | artículos académicos con lectura registrada | O-11/O-13 | disciplina de multiplicidad y registro | con un solo trial de selección, DSR/PBO/SPA pueden ser no aplicables; no certifican rentabilidad |
| Documentación oficial del venue ratificado y fallback | documentación comercial oficial y mutable | O-08/O-14 | specs, listado, filtros, fees y funding point-in-time | exige snapshot fechado; no es evidencia de alpha ni de elegibilidad jurídica general |
| arXiv:1504.04254 y arXiv:1710.07470, citados en el material local | preprints no incorporados al ledger | O-10/O-14 | advertencia secundaria sobre precisión/bruto frente a costos | alta frecuencia y mercados distintos; metadatos/contenido no se verificaron aquí |
| arXiv:1904.04912 | preprint de deep momentum, no incorporado | O-06/O-13 | challenger futuro únicamente | red neuronal, conjunto de futuros y grados de libertad incompatibles con el MVP simple |
| arXiv:1011.6402, 2112.13213, 1808.03668 y 2403.09267 | artículos/preprints de order flow o Level 2 | O-06/O-14 | exclusión razonada de microestructura como señal primaria | acciones/L2/horizontes cortos; no se extrapolan a perps 4h y L2 no es requisito MVP |
| CME y CFTC citados por los materiales | documentación/informe oficial de futuros tradicionales | O-08/O-14 | contexto contractual general | curvas, COT, roll y microestructura CME no describen el perpetuo cripto elegido |
| TradingView y Wikipedia citados por los materiales | documentación comercial secundaria / fuente terciaria | O-06/O-07 | ninguna autoridad; solo descubrimiento de términos | fórmulas pedagógicas y resúmenes no sustentan decisiones canónicas |
| Preprints 2026 sobre foundation models y políticas end-to-end citados localmente | preprints recientes no verificados | O-06/O-13 | registro como posible investigación futura | posteriores/recientes, benchmarks generales o CME; no se convierten en hechos ni challengers de G2 |

También quedan fuera de la familia primaria opciones, COT, curvas Nelson–Siegel, Fibonacci/Elliott/Wyckoff, indicadores elegidos por popularidad, GARCH como señal direccional, ML/DL, modelos fundacionales y sentimiento. Pueden reabrirse solo mediante otra preinscripción/ADR y otro presupuesto de trials.

## O-06 — Familia de estrategia

1. **Pregunta:** ¿qué familia simple y falsable investigar primero bajo D-20/D-21/D-22?
2. **Alternativas:** (A) TSMOM/tendencia LONG/SHORT/FLAT; (B) breakout; (C) reversión; (D) funding/carry; (E) ML/DL/order flow; (F) no proceder.
3. **Evidencia disponible:** Moskowitz/Hurst motivan tendencia en futuros históricos y Liu aporta contexto spot cripto [@moskowitz2012timeseries; @hurst2017century; @liu2021risks]. He explica mecánica del perpetuo, no una señal [@he2024perpetual].
4. **Ventajas:** A usa precio rezagado, una sola escala, estados auditables y pocos grados de libertad; admite costos/funding sin convertirlos en predictores.
5. **Riesgos:** extrapolación de otros mercados/épocas, whipsaw, colas, funding adverso y falsa impresión de persistencia.
6. **Limitaciones:** no existe evidencia de rentabilidad actual; la interpretación del mecanismo será asociativa, no causal.
7. **Recomendación técnica:** **PROPUESTA A**: una sola familia primaria TSMOM de precio, 4h, LONG/SHORT/FLAT. Volatilidad solo normaliza pesos; funding solo entra como cashflow contractual. Breakout, reversión, carry, ML/DL, L2 y foundation models quedan fuera de v1.0.
8. **Opción que selecciona el usuario:** ratificar o rechazar íntegramente la PROPUESTA A; añadir otra familia exige nueva versión y aumenta el presupuesto de selección.
9. **Consecuencias para módulos/pruebas:** `StrategyCandidate` recibe cierres point-in-time; `PositionSizer` usa `sigma30`; se prueban lags, estados, prefijo causal y separación señal/funding.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-07 — Hipótesis falsable

1. **Pregunta:** ¿qué proposición, dirección, horizonte y magnitud se probarán sin buscar parámetros retrospectivamente?
2. **Alternativas:** (A) signo de retorno pasado con umbral cero; (B) TSMOM con banda económica fija por costos; (C) combinación de indicadores; (D) no formular.
3. **Evidencia disponible:** la literatura registrada motiva, pero no determina, lookback, horizonte ni banda para perps cripto 4h [@moskowitz2012timeseries; @hurst2017century; @liu2021risks].
4. **Ventajas:** B crea una zona FLAT económicamente interpretable y evita un grid de indicadores; `L`, `H` y la banda quedan fijados antes de resultados.
5. **Riesgos:** el mecanismo de persistencia puede no existir; la banda depende de una calibración de costos válida; 90/30 días son elecciones de diseño y pueden tener baja potencia.
6. **Limitaciones:** no se identifica causalmente subreacción frente a prima de riesgo; no hay afirmación de alpha. La relevancia económica se evalúa por bloque y no mediante una constante global sin índices.
7. **Recomendación técnica:** para cada contrato elegible, calcular `r90` tras el cierre. Estado objetivo: LONG si `r90>b`, SHORT si `r90<−b`, FLAT en otro caso. Rebalanceo al primer instante ejecutable de la barra siguiente. Pesos entre estados no FLAT: `w(i,t)=[state(i,t)/sigma30(i,t)] / sum_j[1/sigma30(j,t)]`, de modo que la exposición bruta normalizada sea 1; esto es una unidad de investigación, no autorización de leverage. Si `sigma30` no es positiva/válida, el activo queda FLAT. El control daily repite la misma regla con 90 y 30 barras daily. No hay variantes de lookback, banda ni sizing en v1.0.
8. **Opción que selecciona el usuario:** hipótesis propuesta: “en BTCUSDT y ETHUSDT perpetuos elegibles, el signo del retorno de precio estrictamente rezagado de 90 días, filtrado por `b(i,t)`, produce durante horizontes de 30 días una media de retornos netos de portafolio mayor que cero, al menos igual a la media de los `delta_k` de los bloques evaluables y positiva bajo el escenario adverso”. Nula empírica: la media base es `<=0`; no alcanzar la media de `delta_k` o no resistir el escenario adverso impide un resultado positivo, pero no prueba por sí solo una media base negativa. La clasificación completa vive en O-11.
9. **Consecuencias para módulos/pruebas:** fija feature, reloj, posición, horizonte, ponderación y pruebas de look-ahead; un cambio de 90/30 días, fórmula, banda o sizing es material.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-08 — Universo point-in-time

1. **Pregunta:** ¿qué contratos son candidatos y cuándo es elegible cada uno sin survivorship ni liquidez futura?
2. **Alternativas:** (A) BTCUSDT solo; (B) BTCUSDT+ETHUSDT; (C) panel dinámico; (D) B ahora y panel en otra versión.
3. **Evidencia disponible:** factores spot ilustran el riesgo de construcción de universo, pero no prescriben perps [@liu2022commonrisk]; specs/listings del venue serán la autoridad point-in-time.
4. **Ventajas:** D aporta una comprobación transversal mínima sin convertir el MVP en búsqueda de panel.
5. **Riesgos:** historia desigual, incidentes del venue, sesgo de supervivencia, faltantes tratados como FLAT y capacidad no verificable sin O-15.
6. **Limitaciones:** no se ha materializado cobertura; Binance sigue condicionado y OKX es fallback según D-21. El símbolo se mapea al contrato equivalente del venue activo sin mezclar mercados.
7. **Recomendación técnica:** **PROPUESTA D**. Candidatos fijos: BTCUSDT y ETHUSDT, perpetuos lineales USDT del venue D-21. El estudio comienza en el primer `decision_time` 4h donde ambos acumulan 90 días calendario de historia utilizable. En cada `decision_time`, un contrato es elegible solo si: (i) el spec oficial conocido lo marca activo; (ii) existen los cierres exactos `t` y `t−90d`; (iii) al menos 99 % de las 180 barras esperadas en los últimos 30 días es válido, sin ffill; (iv) precio y volumen cotizado son positivos/no stale; y (v) todo fee/funding requerido para P&L puede trazarse. La mediana diaria de `quote_volume` de los 30 días previos debe ser positiva. Tras O-15, el nocional hipotético además debe ser `<=1` punto base de esa mediana; de lo contrario no hay afirmación de capacidad.
8. **Opción que selecciona el usuario:** listings empiezan solo después de cumplir todas las reglas; delistings cesan en el último instante operable conocido, sin eliminación retroactiva. Warm-up insuficiente produce ineligibilidad. Un faltante crítico posterior invalida el intervalo, no se convierte oportunistamente en FLAT. Si tras el inicio uno queda ineligible, el otro puede continuar con peso bruto normalizado 1; si ambos quedan ineligible, el estado es FLAT/no evaluable según la causa. No entran activos nuevos en v1.0.
9. **Consecuencias para módulos/pruebas:** snapshots point-in-time, mapping Binance/OKX, listing/delisting, future-volume mutation, missingness, warm-up y capacidad.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-10 — Benchmarks y controles

1. **Pregunta:** ¿qué comparaciones separan exposición de mercado, filtro económico y alineación espuria?
2. **Alternativas:** benchmark único; conjunto cerrado simple; factores/modelos complejos; controles seleccionados tras resultados.
3. **Evidencia disponible:** Liu et al. aporta contexto de factores spot, pero sus restricciones impiden usarlos como benchmark primario mecánico [@liu2022commonrisk].
4. **Ventajas:** un conjunto cerrado controla beta, asignación, filtro y sincronización sin abrir nuevas familias.
5. **Riesgos:** exposiciones/calendarios no comparables, semillas escogidas y factores con leakage.
6. **Limitaciones:** cash se define con retorno cero porque no existe una fuente point-in-time de rendimiento de colateral ratificada; no se atribuye costo de oportunidad inventado.
7. **Recomendación técnica:** ejecutar y reportar siempre: (1) FLAT/cash de retorno cero; (2) LONG permanente de cada contrato elegible, neto de fees/funding; (3) portafolio LONG permanente BTC+ETH con los mismos pesos inversos a `sigma30`; (4) señal `sign(r90)` sin banda; (5) control negativo que permuta circularmente bloques de 30 días de la trayectoria objetivo por símbolo. El benchmark (4) conserva exactamente universo, reloj, `sigma30`, ponderación inversa a volatilidad, normalización bruta, costos y elegibilidad de la estrategia primaria; su única diferencia es retirar `b(i,t)`: LONG si `r90>0`, SHORT si `r90<0` y FLAT solo si `r90=0`, el activo es ineligible o `sigma30` es inválida. No se añade un benchmark equal-weight. El control usa como seed los primeros 64 bits de `SHA-256("G2-CRYPTO-PERP-MVP|O-10|<symbol>|v0.2")`; no se prueban otras seeds. Daily es control de frecuencia con la misma regla, no otra estrategia. Factores cripto quedan fuera de v1.0.
8. **Opción que selecciona el usuario:** ratificar el conjunto 1–5 y el control daily; todos usan universo, reloj, ventanas y costos comparables. Ninguno se usa para sustituir la especificación primaria tras observar resultados.
9. **Consecuencias para módulos/pruebas:** `Benchmark`, `ControlGenerator` y `Reporting` deben demostrar reproducibilidad, igual cronología y conciliación de exposiciones/costos.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-11 — Función objetivo, métricas y umbrales

1. **Pregunta:** ¿qué jerarquía clasifica la evidencia como positiva, negativa o inconclusa?
2. **Alternativas:** (A) retorno neto con intervalo y margen económico; (B) utilidad multiobjetivo; (C) Sharpe u otra razón única.
3. **Evidencia disponible:** DSR/PBO/SPA son diagnósticos condicionados y no sellos de validez [@bailey2014deflated; @bailey2017probability; @hansen2005spa]. Con un trial de selección no se fuerzan métodos cuya multiplicidad mínima no existe.
4. **Ventajas:** A separa efecto, incertidumbre, relevancia económica y riesgo; evita elegir la métrica más favorable.
5. **Riesgos:** potencia baja, dependencia residual, bootstrap mal implementado y convertir métricas secundarias en criterios post hoc.
6. **Limitaciones:** los umbrales de drawdown/leverage pertenecen a O-15/O-16; aquí se reportan, no se inventan. El método de intervalo debe superar pruebas independientes antes de G5. `delta_k` no se remuestrea como si fuera retorno ni se vuelve a cargar al P&L.
7. **Recomendación técnica:** objetivo primario = media aritmética observada de retornos simples netos del portafolio en bloques no solapados de 30 días, frente a FLAT, bajo escenario base. Para cada bloque evaluable se calcula `delta_k` al inicio; el criterio agregado compara la media base observada con la media aritmética de sus `delta_k` correspondientes. El moving-block bootstrap opera sobre la serie cronológica de retornos simples netos 4h: (i) bloques contiguos de 180 retornos; (ii) muestreo de bloques con reemplazo hasta alcanzar al menos la longitud original `N`; (iii) concatenación y truncamiento exacto a `N`; (iv) dentro de cada réplica, composición geométrica `R*_k=product_{j=1}^{180}(1+r*_{180(k-1)+j})-1` para grupos consecutivos no solapados de 180, descartando únicamente una cola incompleta; (v) media aritmética de esos `R*_k`; (vi) 10 000 réplicas; (vii) percentiles 2.5/97.5; y (viii) seed determinista ya definida, derivada de `SHA-256("G2-CRYPTO-PERP-MVP|O-11|v0.2")`. Está prohibido promediar directamente retornos 4h cuando el estimando declarado es la media de retornos simples de 30 días. Si el bootstrap no supera verificación/oracle, faltan datos/provenance o hay menos de 12 bloques completos evaluables, el resultado es inconcluso y el método no se reemplaza después de ver resultados.
8. **Opción que selecciona el usuario:** **POSITIVO** exige simultáneamente límite inferior 95 % base `>0`, media base observada `>=media(delta_k)` y media adversa `>0`. **NEGATIVO** exige límite superior 95 % base `<=0`. **INCONCLUSO** cubre todo otro caso, incluidos: base estadísticamente positiva pero media base `<media(delta_k)`; base positiva pero media adversa `<=0`; menos de 12 bloques; o datos, costos, bootstrap/provenance insuficientes. El escenario adverso puede impedir POSITIVO, pero por sí solo no convierte evidencia base positiva en NEGATIVO. Stress es diagnóstico y nunca mejora la clasificación. Métricas secundarias obligatorias: bruto/neto y atribución por fee/spread-slippage/funding, retorno acumulado, volatilidad, Sharpe, Sortino, Calmar, máximo drawdown, tiempo bajo agua, ES, turnover, exposición, número/duración de estados, resultados por activo, subperiodo y daily. DSR/PBO/SPA se reportan `NOT_APPLICABLE_N=1` salvo nueva versión con más trials.
9. **Consecuencias para módulos/pruebas:** `Metrics`, `Validation` y `Reporting` implementan la jerarquía sin fallback oportunista; las validaciones documentales deben rechazar media directa de 4h, bloque distinto de 180, falta de composición geométrica, benchmark con ponderación distinta, regla negativa basada solo en adverso o umbral global sin índices.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-12 — Particiones temporales y test bloqueado

1. **Pregunta:** ¿cómo separar desarrollo, validación y test sin random split ni fechas escogidas por eventos?
2. **Alternativas:** corte único; rolling; expanding walk-forward; random split (prohibido).
3. **Evidencia disponible:** el canon exige cronología, `available_time`, warm-up fuera de score, purga de labels y una sola apertura humana; la formulación fina de López de Prado sigue pendiente.
4. **Ventajas:** una regla porcentual materializa fechas sin mirar retornos y expanding usa solo pasado.
5. **Riesgos:** pocos bloques, fronteras convenientes, contaminación de labels, reapertura del test y recalibración con test.
6. **Limitaciones:** las fechas exactas dependen de cobertura verificada futura; la regla, no las fechas, se decide en G2.
7. **Recomendación técnica:** tras el warm-up común de O-08, ordenar todos los `decision_time` 4h completos y dividir 60 % development, 20 % validation y 20 % test bloqueado. Cada frontera se mueve al primer 00:00 UTC no anterior al percentil. Development calibra únicamente datos/costos, nunca selecciona variantes. Validation se recorre en bloques consecutivos completos de 30 días con origen expanding; el residuo menor a 30 días queda como gap no puntuado y no se transfiere al test. Para cada bloque, toda observación de entrenamiento cuyo label de 30 días alcance el inicio evaluado se purga. Las observaciones de un bloque evaluado permanecen embargadas 30 días antes de poder entrar en una calibración expanding posterior. Warm-up nunca entra en métricas.
8. **Opción que selecciona el usuario:** test final = último 20 %, inaccesible hasta un único acto humano en G6. No se usan sus datos, metadata de rendimiento ni métricas para cambios. Tras abrirlo, cualquier cambio material vuelve exploratorio ese resultado y exige preinscripción v2 más un holdout nuevo/prospectivo; el test v1 nunca se “resetea”.
9. **Consecuencias para módulos/pruebas:** calendario determinista, no random split, label overlap, embargo, warm-up exclusion, access log y state machine del holdout.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-13 — Presupuesto de trials

1. **Pregunta:** ¿cuántas especificaciones pueden influir en la selección y cómo se registran robustez, controles y fallos?
2. **Alternativas:** un trial totalmente fijado; grid pequeño; múltiples familias; presupuesto decidido después de resultados.
3. **Evidencia disponible:** el número efectivo debe incluir todo resultado que pudo influir [@bailey2014pseudo; @bailey2014deflated; @bailey2017probability].
4. **Ventajas:** un único trial maximiza falsabilidad y hace innecesaria una búsqueda de hiperparámetros.
5. **Riesgos:** esconder variantes como robustez, corregir tras resultados, seleccionar seeds o no registrar fallos.
6. **Limitaciones:** el protocolo puede ser poco potente o estar mal especificado; ese riesgo se acepta en vez de optimizarlo retrospectivamente.
7. **Recomendación técnica:** presupuesto v1.0 = **1 `selection_trial` total**, exactamente la especificación O-06/O-07/O-08/O-11 ratificada; cero grids, subpresupuestos o variantes. Benchmarks O-10, daily, BTC/ETH por separado, subperiodos y escenarios base/adverso/stress son `mandatory_robustness`; el control permutado es `control_replica`. Un `technical_retry` no consume solo si el fallo se registra antes de exponer desempeño utilizable y no cambia datos lógicos, hipótesis ni configuración. Todo cambio de familia, universo, feature, 90/30 días, banda, ponderación, benchmark decisorio, objetivo, split o costo motivado por resultados es `material_change`, excede el presupuesto y exige nueva preinscripción/ADR; no reemplaza v1.
8. **Opción que selecciona el usuario:** TrialRegistry append-only desde el primer experimento futuro, incluidos fallos/negativos/inconclusos. Campos mínimos: `trial_id`, categoría, parent, hipótesis/protocolo/versión, hashes de config/datos/universo/código/environment, seed/generador, tiempos, estado, autorización de gate, motivo, resultado, error y referencia de artifacts. Un reintento que mostró desempeño se conserva como trial y no cabe en v1.
9. **Consecuencias para módulos/pruebas:** taxonomía cerrada, reconciliación uno-a-uno con configs/artifacts, append-only, prohibición de huecos y `N=1` verificable.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-14 — Costos y escenarios

1. **Pregunta:** ¿cómo obtener P&L neto point-in-time sin inventar tarifas ni asumir ejecución gratuita?
2. **Alternativas:** un costo fijo genérico; maker optimista; taker+funding+ejecución calibrada con tres escenarios; omitir resultado neto si faltan datos.
3. **Evidencia disponible:** documentación oficial mutable define specs/fees/funding; He aporta teoría de perpetuos [@he2024perpetual]. Schmeling estudia principalmente basis dated, no el cashflow de funding del MVP [@schmeling2023cryptocarry].
4. **Ventajas:** taker evita asumir queue/maker; la calibración development-only y tres escenarios hacen visible incertidumbre sin usar resultados de estrategia.
5. **Riesgos:** ausencia de histórico de fees/L1, doble conteo, tier o backfill incorrecto, receipts de funding favorables, impacto fuera del bucket y redondeo beneficioso.
6. **Limitaciones:** hoy no existen valores calibrados. Ausencia total de documentación oficial verificable del venue/producto invalida el resultado neto; nunca se sustituye por cero ni por cifras del material local.
7. **Recomendación técnica:** cada fill usa prioritariamente la tasa taker oficial point-in-time del tier hipotético documentado. Si una tarifa histórica no puede verificarse, el único fallback permitido es la mayor tarifa taker no-VIP oficialmente documentada entre todos los snapshots verificables del mismo venue y producto: cada fill se etiqueta `CONSERVATIVE_FEE_BACKFILL`, conserva URL, fecha de consulta, hash y justificación, y se reportan por separado proporción de fills y turnover afectado. No se mezclan schedules Binance/OKX; la regla se aplica independientemente al venue activo. No hay maker/rebate ni tarifa inferior inferida, el fallback no puede mejorar resultados ni ser feature. Si supera 20 % del turnover de un tramo evaluado, ese tramo es INCONCLUSO; sin documentación oficial verificable, el neto es inválido. Funding usa settlement real por símbolo, signo, notional y timestamp contractual; no se interpola y estimate/premium nunca lo sustituyen ni forman señal. Spread+slippage se contabilizan una sola vez como implementation shortfall agregado respecto del mid disponible en el primer instante ejecutable, calibrado solo con muestra pública read-only L1/trades de development por símbolo, bucket UTC 4h y bucket de participación. No se requiere L2. Impacto no se presume cero: queda incluido solo dentro del bucket calibrado; fuera de él, o sin calibración, no hay afirmación de capacidad ni resultado neto válido. Tick/step/min-notional se aplican adversamente sin aumentar exposición; liquidation fee solo sigue a un evento de liquidación.
8. **Opción que selecciona el usuario:** escenario **base** = fee taker oficial o su backfill conservador permitido + funding observado + percentil 50 de shortfall one-way; **adverso** = misma fee + receipts de funding llevados a cero, pagos al máximo entre observado y percentil 90 de magnitud pagadora disponible + percentil 90 de shortfall; **stress** = misma fee + receipts cero, pagos al máximo entre observado y percentil 99 disponible + peor shortfall disponible. Los cuantiles se estiman sin resultados de estrategia y se congelan para cada bloque de 30 días usando solo development y bloques anteriores ya liberados por el embargo; no se recalibran dentro del bloque ni con futuro. `b(i,t)` usa ida+vuelta adversa de fee y shortfall por símbolo/decisión y excluye funding; `delta_k` es el máximo de esos `b(i,t_k)` para símbolos elegibles, no un costo adicional. Los tres escenarios se reportan como robustez, nunca seleccionan otra variante.
9. **Consecuencias para módulos/pruebas:** `CostModel`, `Ledger`, `PositionSizer` y reporting deben conciliar signos/timestamps, evitar doble conteo, fallar por provenance/capacidad y reproducir cuantiles congelados.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## Tabla final para una sola revisión

| ID | Decisión propuesta | Justificación | Alternativa descartada | Riesgo principal | Efecto sobre gates | Texto exacto por decisión |
|---|---|---|---|---|---|---|
| O-06 | TSMOM simple LONG/SHORT/FLAT; funding no es señal | mínimo de grados de libertad e interpretación directa | breakout, reversión, carry, ML/DL/L2 | extrapolación y whipsaw | completa familia G2; no abre G3 | “Ratifico O-06: TSMOM de precio es la única familia primaria v1.0; funding es cashflow y las demás familias quedan fuera.” |
| O-07 | `r90`, `b(i,t)`, `delta_k`, horizonte 30d y sizing inverso a `sigma30` | separa señal, costo efectivo y relevancia de portafolio | umbral global ambiguo | baja potencia o banda mal calibrada | fija señal/label; sin implementación | “Ratifico O-07: adopto íntegramente la hipótesis, nula, reglas 90/30, `b(i,t)`, `delta_k`, LONG/SHORT/FLAT, ponderación y falsación propuestas.” |
| O-08 | BTCUSDT+ETHUSDT point-in-time, 99 %/30d, mapping D-21 | panel mínimo sin búsqueda transversal | BTC solo o panel dinámico | missingness/capacidad/historia desigual | fija UniverseBuilder futuro; G3 bloqueado | “Ratifico O-08: el universo v1.0 y sus reglas de listing, delisting, historia, liquidez, faltantes y fallback son las propuestas.” |
| O-10 | FLAT, LONG por activo, LONG portafolio, tendencia sin banda con igual sizing, permutación y daily | aísla la banda sin cambiar pesos | equal-weight simultáneo | comparabilidad o seed shopping | fija controles futuros | “Ratifico O-10: adopto el conjunto cerrado de benchmarks, incluida la señal sin banda con idéntica ponderación, el control determinista y daily.” |
| O-11 | retorno neto 30d compuesto, bootstrap 180×4h, media `delta_k` y clasificación asimétrica | separa evidencia negativa de falta de relevancia/robustez | media directa 4h o adverso como negativo | dependencia/pocos bloques | fija criterio G5/G6; no declara resultado | “Ratifico O-11: adopto objetivo, bootstrap por composición 30d, métricas, media de `delta_k` y reglas POSITIVO/NEGATIVO/INCONCLUSO propuestas.” |
| O-12 | 60/20/20, expanding 30d, purge/embargo 30d, test una vez | cronología determinista sin random split | cortes por eventos/rolling oportunista | test contaminado o muestra corta | conserva G6 bloqueado | “Ratifico O-12: adopto la partición, walk-forward, purga, embargo y política de única apertura propuestas.” |
| O-13 | un `selection_trial`; robustez/controles no seleccionan | elimina búsqueda ex post | grid o presupuesto posterior | variantes ocultas | fija TrialRegistry futuro; G3 bloqueado | “Ratifico O-13: el presupuesto v1.0 es un único trial de selección y adopto íntegramente su taxonomía/registro.” |
| O-14 | taker point-in-time, backfill conservador trazado, funding real y shortfall p50/p90/worst | costos completos sin cifras inventadas | maker, costo cero o tarifa inferior inferida | backfill excesivo/provenance | >20 % turnover backfilled es inconcluso; ausencia total invalida neto | “Ratifico O-14: adopto las tarifas point-in-time, el único fallback `CONSERVATIVE_FEE_BACKFILL`, las reglas `b(i,t)`/`delta_k` y escenarios propuestos.” |

## Texto único de ratificación humana

El texto siguiente es una propuesta de acto futuro; **no está pronunciado ni aceptado por el usuario en este commit**:

> Ratifico, sin haber observado resultados, backtests ni señales, las propuestas O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 descritas íntegramente en `docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md` versión 0.3-draft: TSMOM 90 días LONG/SHORT/FLAT con `b(i,t)` por símbolo, `delta_k` de portafolio y ponderación inversa a volatilidad; BTCUSDT+ETHUSDT point-in-time; benchmark sin banda con idéntico sizing y control determinista; objetivo neto a 30 días, moving-block bootstrap de 180 retornos 4h con composición geométrica y clasificación POSITIVO/NEGATIVO/INCONCLUSO; partición cronológica 60/20/20 y una única apertura humana del test; un trial de selección; y costos point-in-time base/adverso/stress con el único fallback `CONSERVATIVE_FEE_BACKFILL`. Autorizo registrar estas ocho decisiones y preparar una copia versionada para freeze. Esta ratificación no congela por sí sola el documento, no autoriza G3, no abre el test final y no autoriza datos, backtests, testnet, trading ni live.

## Condición de salida

Hoy las ocho decisiones siguen abiertas. Solo después de que el usuario emita el texto único y se registre timestamp/referencia podrán actualizarse el ADR y el JSON, crear una copia versionada y generar su manifest SHA-256. Ratificar no equivale a congelar; congelar no autoriza G3. Estado obligatorio mientras tanto: `ratified=false`, `frozen=false`, `g3_transition_authorized=false`, `g3_blocked=true`, `next_allowed_gate=null`.
