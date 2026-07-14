# Paquete de decisión humana para G2

**Estado:** ACTIVE_CANONICAL
**Canónico para:** alternativas y consecuencias que el usuario debe decidir en G2
**Autoridad:** usuario; todas las selecciones permanecen abiertas
**Última revisión:** 2026-07-14
**Sustituye:** `docs/preregistration/G2_DECISION_PACKET.md` y propuestas G2 dispersas
**No contiene:** ratificación, resultados, parámetros elegidos ni autorización de G3

**Estado:** propuestas no ratificadas · `G2_READY_FOR_HUMAN_RATIFICATION` · G2 no abierto.

**Regla:** ninguna recomendación resuelve una O-xx. Los parámetros, umbrales y variantes deben ser elegidos expresamente por el usuario antes del hash final; un resultado negativo o inconcluso es válido.

## O-06 — Familia de estrategia

1. **Pregunta:** ¿qué familia simple y falsable investigar primero bajo D-20/D-21/D-22?
2. **Alternativas:** (A) momentum/tendencia LONG/SHORT/FLAT; (B) breakout; (C) reversión; (D) funding/carry de perpetuo; (E) otra hipótesis simple formalizada; (F) no proceder si ninguna queda defendible.
3. **Evidencia disponible:** Liu documenta momentum en spot cripto histórico [@liu2021risks]; Moskowitz y Hurst estudian tendencia en futuros tradicionales/dated [@moskowitz2012timeseries; @hurst2017century]; He estudia el mecanismo del perpetuo [@he2024perpetual]. Schmeling trata principalmente basis/carry de futuros con vencimiento, no funding perpetuo directo [@schmeling2023cryptocarry].
4. **Ventajas:** A es simple, auditable y compatible con LONG/SHORT/FLAT; B también puede formalizarse; D tiene vínculo directo con el contrato pero exige evidencia y colas específicas; F evita forzar una pregunta débil.
5. **Riesgos:** extrapolar spot antiguo o futuros dated a perps actuales; selección retrospectiva de familia; confundir persistencia histórica con alpha; subestimar funding/costos.
6. **Limitaciones:** la evidencia es heterogénea y no demuestra rentabilidad actual; reversión fina, market making, order-flow y liquidaciones carecen hoy de soporte/datos suficientes para el MVP.
7. **Recomendación técnica:** presentar A como candidata primaria, con señal estrictamente rezagada y funding como costo; sigue siendo `PROPOSED`, no decisión.
8. **Opción que selecciona el usuario:** A/B/C/D/E/F, definición operacional y motivo ex ante.
9. **Consecuencias para módulos/pruebas:** determina `strategy_candidate`, features, baselines y tests de no anticipación, falsación, costos, subperiodos y estabilidad; una familia adicional consume trials.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-07 — Hipótesis falsable

1. **Pregunta:** ¿qué proposición, dirección, horizonte y magnitud refutar o apoyar sin definir éxito como “hallar parámetros rentables”?
2. **Alternativas:** (A) hipótesis direccional de tendencia; (B) hipótesis de reducción de riesgo; (C) hipótesis de carry; (D) no formularla hasta contar con evidencia adicional.
3. **Evidencia disponible:** la evidencia histórica de momentum puede motivar A, pero no prescribe señal, horizonte ni umbral para perps 4h; la disciplina DSR/PBO exige declarar alternativas y multiplicidad [@bailey2014deflated; @bailey2017probability].
4. **Ventajas:** A permite una prueba clara con posiciones LONG ante tendencia positiva, SHORT ante negativa y FLAT en zona neutral; B separa retorno de control de riesgo; D evita una hipótesis artificial.
5. **Riesgos:** tautología, umbral elegido después de resultados, horizonte retrospectivo, atribuir causalidad conductual sin identificación y tratar ausencia de rechazo como prueba de alpha.
6. **Limitaciones:** mecanismo candidato (subreacción/persistencia o prima de riesgo), horizonte `H` en barras 4h, zona FLAT y mínimo económico `δ` carecen todavía de ratificación; la interpretación será asociativa.
7. **Recomendación técnica:** si O-06=A, proponer: “una medida de tendencia estrictamente rezagada cambia en la dirección esperada el retorno futuro neto durante `H`, frente a baselines, por al menos `δ`”; refutar si no supera `δ`, falla controles temporales/estabilidad o solo aparece en variantes no preinscritas.
8. **Opción que selecciona el usuario:** mecanismo, variable, signo, `H`, regla LONG/SHORT/FLAT, `δ`, estimando e intervalo; resultado positivo, negativo o inconcluso según reglas explícitas.
9. **Consecuencias para módulos/pruebas:** fija labels, reloj, señal, estimador, tests de leakage y criterio de rechazo/inconclusión; ningún valor puede calibrarse mirando desempeño.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-08 — Universo point-in-time

1. **Pregunta:** ¿qué contratos son elegibles en cada timestamp y bajo qué reglas de inclusión/exclusión?
2. **Alternativas:** (A) BTCUSDT perpetual; (B) BTCUSDT+ETHUSDT; (C) panel amplio dinámico; (D) B como MVP y panel posterior mediante nueva versión/ADR.
3. **Evidencia disponible:** Liu–Tsyvinski–Wu ilustra construcción de panel spot y la necesidad de reglas point-in-time, pero no prescribe universo de perps [@liu2022commonrisk]; el venue ofrece metadatos de contrato que deberán versionarse en G3.
4. **Ventajas:** A maximiza simplicidad; B añade representatividad y una comprobación transversal mínima; D contiene complejidad; C diversifica pero aumenta datos, selección y multiplicidad.
5. **Riesgos:** survivorship bias, usar liquidez futura, ignorar listings/delistings, concentración BTC, historia desigual y crecimiento no contado del presupuesto de trials.
6. **Limitaciones:** no se ha verificado cobertura histórica en G3; faltan antigüedad/liquidez mínimas, faltantes, cambios de símbolo y activos sin warm-up suficiente.
7. **Recomendación técnica:** B como propuesta preliminar; D si el usuario desea reservar el panel como extensión controlada. No declarar el universo ratificado.
8. **Opción que selecciona el usuario:** A/B/C/D y regla ex ante completa de listings, delistings, historia, liquidez, faltantes y exclusiones.
9. **Consecuencias para módulos/pruebas:** define `UniverseBuilder`, snapshots point-in-time, tests de delisting/survivorship, ponderaciones, concentración y número de trials.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-10 — Benchmarks y controles

1. **Pregunta:** ¿qué comparaciones separan beta, funding, reglas técnicas y capacidad predictiva?
2. **Alternativas:** FLAT/cash; BTC buy-and-hold; ETH buy-and-hold si entra; LONG permanente por activo; portafolio long-only simple; señal de referencia simple/sin filtros; control negativo aleatorizado; factores cripto point-in-time solo si son reproducibles.
3. **Evidencia disponible:** Liu–Tsyvinski–Wu aporta contexto de factores spot, con restricciones de shorting que impiden traslado mecánico a perps [@liu2022commonrisk].
4. **Ventajas:** FLAT es control nulo; buy-and-hold/LONG permanente son benchmarks económicos; long-only simple controla asignación; señal sin filtros es baseline técnico; aleatorización es control negativo; factores son comparación auxiliar.
5. **Riesgos:** leakage en factores, benchmark único que oculte beta/carry, costos asimétricos o comparación con calendarios/exposiciones incompatibles.
6. **Limitaciones:** faltan convención cash/colateral, ponderaciones, rebalanceo, semillas y factibilidad point-in-time de factores.
7. **Recomendación técnica:** exigir FLAT, LONG permanente por activo, portafolio long-only si hay dos activos, señal sin filtros y control aleatorizado; factores solo como atribución secundaria verificable.
8. **Opción que selecciona el usuario:** conjunto, jerarquía, ponderaciones, reglas de rebalanceo y protocolo de semillas.
9. **Consecuencias para módulos/pruebas:** fija `benchmark`, `reporting`, mismas ventanas y costos/funding aplicables; tests de exposición, reproducibilidad y comparabilidad.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-11 — Función objetivo, métricas y umbrales

1. **Pregunta:** ¿qué jerarquía decide continuar, rechazar o declarar inconcluso sin convertir una métrica en sello de validez?
2. **Alternativas:** (A) retorno/esperanza neta con intervalo como criterio primario y restricciones de riesgo; (B) utilidad multiobjetivo explícita; (C) métrica ajustada por riesgo única, desaconsejada por pérdida de información.
3. **Evidencia disponible:** DSR, PBO, Reality Check y SPA tratan multiplicidad bajo supuestos concretos; no certifican estrategias [@bailey2014deflated; @bailey2017probability; @white2000realitycheck; @hansen2005spa].
4. **Ventajas:** A separa relevancia económica de riesgo y permite reporte amplio; candidatos descriptivos: retorno neto, Sharpe, Sortino, Calmar, drawdown máximo, volatilidad, turnover, hit rate secundario y exposición LONG/SHORT/FLAT; DSR/PBO/RC/SPA/bootstrap solo si son defendibles.
5. **Riesgos:** umbrales post hoc, escoger la métrica favorable, ignorar dependencia/no normalidad, tratar p-value como importancia económica o usar pruebas con supuestos inválidos.
6. **Limitaciones:** no hay base para umbrales numéricos; intervalos/bootstrap, número efectivo de trials y restricciones requieren ratificación y, algunos, lectura/datos posteriores.
7. **Recomendación técnica:** A con jerarquía explícita: criterio primario, restricciones duras de drawdown/riesgo, métricas secundarias, estabilidad/sensibilidad y regla de inconclusión.
8. **Opción que selecciona el usuario:** estructura A/B/C, métricas, estimador, intervalos y todos los umbrales numéricos dejados hoy como campos vacíos.
9. **Consecuencias para módulos/pruebas:** define `metrics`, `validation`, `reporting`, comparación con benchmarks, tests de multiplicidad y obligación de reportar métricas adversas.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-12 — Particiones temporales y test bloqueado

1. **Pregunta:** ¿cómo separar warm-up, desarrollo, validación y test final sin random split ni selección retrospectiva de fechas?
2. **Alternativas:** (A) corte cronológico fijo; (B) expanding/walk-forward para desarrollo/validación; (C) rolling window; todas con purging/embargo ligado al horizonte/holding y test final único.
3. **Evidencia disponible:** evaluación temporal y multiplicidad exigen separación cronológica; los capítulos finos de López de Prado siguen pendientes, por lo que no se inventa un embargo numérico.
4. **Ventajas:** B usa varios orígenes temporales y conserva causalidad; A es simple; C permite adaptación pero añade decisiones. Una regla porcentual/calendárica preinscrita puede materializar fechas tras verificar cobertura en G3.
5. **Riesgos:** mirar eventos/desempeño para escoger cortes, solapamiento de labels, warm-up dentro del score, reutilizar el test o abrirlo antes de G6.
6. **Limitaciones:** aún no se conoce cobertura exacta, `H`, holding, huecos ni longitud efectiva; por eso se congela ahora la regla y no fechas oportunistas.
7. **Recomendación técnica:** B para desarrollo/validación, warm-up separado, purging/embargo mecánico según solapamiento y test final bloqueado con una apertura humana en G6.
8. **Opción que selecciona el usuario:** A/B/C, regla de materialización de fechas, tamaños mínimos, purging, embargo y política posterior a la única apertura.
9. **Consecuencias para módulos/pruebas:** fija `validation`, calendario point-in-time, tests de no solapamiento/no random split y control criptográfico/operativo del holdout.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-13 — Presupuesto de trials

1. **Pregunta:** ¿qué cuenta como trial de selección, qué se registra como robustez/réplica/reintento y cómo se gobiernan presupuesto y cambios?
2. **Alternativas:** (A) presupuesto por inventario explícito de especificaciones candidatas; (B) subpresupuestos por familia/universo antes de cualquier resultado; (C) límite humano fijo después del inventario. No se ratifica fórmula ni número en este paquete.
3. **Evidencia disponible:** DSR/PBO/MinBTL dependen del conjunto real de alternativas cuyo desempeño pudo influir en la selección, incluidos intentos no publicados [@bailey2014deflated; @bailey2017probability; @bailey2014pseudo].
4. **Ventajas:** distinguir selección de evaluación obligatoria evita inflar mecánicamente el número de estrategias sin ocultar multiplicidad; registrar réplicas y fallos conserva auditabilidad.
5. **Riesgos:** omitir una especificación inspeccionada; tratar una sensibilidad usada para elegir como simple robustez; seleccionar semillas; reclasificar como técnico un reintento que reveló desempeño.
6. **Limitaciones:** el total depende de O-06/O-08/O-11 y de los grados de libertad ratificados. No puede fijarse un entero honesto todavía.
7. **Recomendación técnica:** (i) **trial de selección** = especificación cuyo desempeño puede influir en la variante preferida; (ii) **robustez obligatoria** = escenarios/subperiodos/sensibilidades reportados para todas y no usados para escoger; (iii) **réplica/semilla** = réplica del mismo control salvo selección retrospectiva; (iv) **reintento técnico** = no consume solo si está registrado, es reproducible, no reveló desempeño utilizable y no cambia la hipótesis; (v) cambio material motivado por desempeño consume presupuesto y puede exigir nueva preinscripción/ADR.
8. **Opción que selecciona el usuario:** inventario, criterio de clasificación, presupuesto/subpresupuestos y regla para excederlos. Ninguna fórmula ni cifra queda ratificada aquí.
9. **Consecuencias para módulos/pruebas:** `TrialRegistry` append-only debe separar `selection_trial`, `mandatory_robustness`, `control_replica`, `technical_retry` y `material_change`, registrar resultados negativos y reconciliar clasificación/configuración.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## O-14 — Costos y escenarios

1. **Pregunta:** ¿qué costos point-in-time y escenarios aplicar al perpetuo lineal USDT sin inventar tarifas?
2. **Alternativas:** (A) base/adverso/estrés con maker/taker, spread, slippage, funding, redondeo e impacto si material; (B) un solo escenario, desaconsejado; (C) estructura ahora y valores mediante regla oficial en G3 cuando dependan de snapshots.
3. **Evidencia disponible:** fuentes Binance consultadas el 2026-07-13: [API catalog — Futures USDⓈ-M](https://developers.binance.com/en/docs/catalog), [Introduction — USDⓈ-M Futures](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/Introduction), [Public endpoints/common definitions](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/common-definition) y [Get Funding Rate History](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History). Alcance: producto, intervalos y filtros dinámicos; no se extrajeron tarifas numéricas.
4. **Ventajas:** A hace visible incertidumbre de ejecución; C evita falsos números y permite fijar una regla point-in-time antes de datos; funding explícito concilia cashflows por posición/signo/timestamp.
5. **Riesgos:** fees genéricas, doble conteo spread/slippage, fills incompatibles con 4h/daily, omitir redondeo, impacto o funding, y confundir funding de perpetuo con basis dated [@he2024perpetual; @schmeling2023cryptocarry].
6. **Limitaciones:** comisión efectiva/tier, filtros por símbolo, spread/slippage e impacto no están calibrados; permanecen `PENDING_OFFICIAL_VERIFICATION` y los multiplicadores carecen de ratificación.
7. **Recomendación técnica:** A+C: congelar componentes, signos, timestamps, fuentes y regla de actualización; completar cifras solo desde fuente oficial/autenticada fechada, sin consultar resultados.
8. **Opción que selecciona el usuario:** componentes, fuente de cada parámetro, regla de redondeo/materialidad y escenarios base/adverso/estrés; ningún valor numérico se aprueba aquí.
9. **Consecuencias para módulos/pruebas:** define futuro `CostModel`, conciliación de funding, identidad P&L neto, golden cases de redondeo y sensibilidad; specs/fees se revalidan antes de G7/G9.
10. **Estado:** `PENDING_HUMAN_RATIFICATION`.

## Condición de salida

El usuario debe resolver explícitamente las ocho preguntas, trasladar las selecciones a la plantilla, confirmar que no vio resultados, ratificar/fechar, actualizar el JSON y solo entonces generar/verificar el manifest SHA-256. Hasta completar esa secuencia, G2 sigue no abierto y G3 sigue bloqueado.
