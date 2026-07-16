# Bibliografía anotada y política de evidencia

**Estado:** ACTIVE_CANONICAL
**Canónico para:** bibliografía anotada y límites de atribución
**Autoridad:** `references.bib`, DOI/fuentes oficiales y notas versionadas
**Última revisión:** 2026-07-14
**Sustituye:** `03_BIBLIOGRAPHY.md`
**No contiene:** garantía de cobertura total, decisiones ni resultados

**Versión:** post-G1 (consolidación experta, 2026-07-12) — 53 entradas: 28 de v1 recomprobadas contra Crossref/editoriales (1 corregida), 23 de derivados cripto (v1.2), Politis 2003 y Hull 2015 (auditoría manual)
**Notas de lectura:** `bibliografia/notes/` y `bibliografia/notes/manual/`; cobertura real por fuente en `docs/references/READING_LEDGER.md`
**Citas canónicas:** `references.bib`
**Procedencia de archivos:** `bibliografia/sources_manifest.csv`

## Cómo leer este documento

- **P0:** necesario antes de cerrar el protocolo cuantitativo.
- **P1:** necesario para la hipótesis o componente al que aplique.
- **P2:** extensión posterior; no bloquea la selección inicial.
- **VERIFICADO:** metadatos y contenido relevante consultados.
- **PARCIAL:** metadatos verificados y solo una versión/sección autorizada consultada.
- **PENDIENTE:** metadatos verificados, pero falta acceso legal al texto necesario.

[DECISIÓN] Una fuente documenta teoría, resultados o cautelas; no ratifica un mercado, estrategia ni parámetro. Las ecuaciones se implementarán únicamente desde texto consultado, con convención de unidades y prueba independiente.

## A. Fuentes canónicas indispensables

### Tsay — *Analysis of Financial Time Series* [@tsay2010analysis]

- **Referencia verificada:** Ruey S. Tsay, 3.ª ed., Wiley, 2010; ISBN impreso 978-0-470-41435-4, eISBN 978-0-470-64456-0; DOI `10.1002/9780470644560`.
- **Prioridad/acceso:** P0; adquisición legal manual, capítulos 1–3 suficientes para el primer gate.
- **Secciones/resultados:** hechos estilizados, retornos, dependencia serial, volatilidad condicional y diagnósticos.
- **Ecuaciones:** retornos simples/log, ACF y estadísticos de diagnóstico; los detalles no se transcriben hasta consultar la edición.
- **Supuestos/limitaciones:** convenciones, estacionariedad y especificación varían por modelo; un diagnóstico no genera una señal.
- **Aplicación:** contratos de datos, transformaciones, diagnóstico y riesgo.
- **Roles:** Codex implementa convenciones/pruebas; Claude Code audita índices, lags y unidades; Usuario ratifica modelo/diagnóstico.
- **Estado:** PENDIENTE de contenido; metadatos VERIFICADOS. Nota: `bibliografia/notes/tsay2010analysis.md`.

### Hyndman y Athanasopoulos — *Forecasting: Principles and Practice* [@hyndman2021fpp3]

- **Referencia verificada:** Rob J. Hyndman y George Athanasopoulos, 3.ª ed., OTexts, 2021; edición web abierta con actualización indicada por el sitio.
- **Prioridad/acceso:** P1; libro abierto oficial. Complementa a Tsay sin bloquear por sí solo el gate P0.
- **Secciones/resultados:** accuracy, time-series cross-validation, residuos y métodos benchmark.
- **Ecuaciones:** pérdidas y errores de pronóstico; evaluación rolling-origin.
- **Supuestos/limitaciones:** texto general de forecasting, no valida P&L, costos ni ejecución financiera.
- **Aplicación:** baseline, splits temporales y diagnóstico de errores.
- **Roles:** Codex implementa evaluación; Claude Code audita ventana/forecast origin; Usuario elige pérdida relevante.
- **Estado:** VERIFICADO; acceso oficial web.

### López de Prado — *Advances in Financial Machine Learning* [@lopezdeprado2018advances]

- **Referencia verificada:** Marcos López de Prado, Wiley, 2018; hardcover ISBN 978-1-119-48208-6, e-book 978-1-119-48210-9.
- **Prioridad/acceso:** P0; adquisición legal selectiva de capítulos 7, 11, 12 y 14.
- **Secciones/resultados:** cross-validation financiera, leakage, backtesting y evaluación de estrategias.
- **Ecuaciones:** purga/embargo y métricas específicas deben extraerse de la copia legal; no se infieren del índice.
- **Supuestos/limitaciones:** técnicas dependientes de labels/solapamiento; no sustituyen un protocolo ex ante ni evidencia prospectiva.
- **Aplicación:** trial registry, splits, backtest governance.
- **Roles:** Codex implementa; Claude Code audita solapamientos y accesos; Usuario ratifica esquema temporal.
- **Estado:** PENDIENTE de contenido; metadatos/capítulos VERIFICADOS. Nota: `bibliografia/notes/lopezdeprado2018advances.md`.

### Bailey et al. — pseudo-matemáticas y MinBTL [@bailey2014pseudo]

- **Referencia verificada:** David H. Bailey, Jonathan M. Borwein, Marcos López de Prado y Qiji Jim Zhu, *Notices of the AMS* 61(5), 2014, 458–471; DOI `10.1090/noti1105`.
- **Prioridad/acceso:** P0; PDF oficial open access descargado.
- **Secciones/resultados:** multiplicidad, track records cortos y Minimum Backtest Length como condición necesaria.
- **Ecuaciones:** MinBTL relaciona Sharpe observado, longitud y número de configuraciones; usar convención/páginas de la nota P0.
- **Supuestos/limitaciones:** aproximaciones y supuestos distributivos; pasar MinBTL no prueba validez ni rentabilidad.
- **Aplicación:** presupuesto/registro de ensayos y advertencias del reporte.
- **Roles:** Codex registra N y calcula sensibilidad; Claude Code audita todos los trials; Usuario fija presupuesto.
- **Estado:** VERIFICADO. Nota: `bibliografia/notes/bailey2014pseudo.md`.

## B. Fuentes especializadas por estrategia candidata

### Moskowitz, Ooi y Pedersen — time-series momentum [@moskowitz2012timeseries]

- **Referencia verificada:** Tobias J. Moskowitz, Yao Hua Ooi y Lasse Heje Pedersen, *Journal of Financial Economics* 104(2), 2012, 228–250; DOI `10.1016/j.jfineco.2011.11.003`.
- **Prioridad/acceso:** P1 si tendencia continúa; versión autorizada descargada.
- **Secciones/resultados:** evidencia de momentum temporal en futuros y diversificación entre mercados.
- **Ecuaciones:** señal por retorno pasado y escalado de exposición; la implementación exacta debe respetar lags y contratos.
- **Supuestos/limitaciones:** historia, universo, roll, volatilidad, costos y capacidad condicionan la réplica.
- **Aplicación:** hipótesis candidata y benchmark de réplica, no plantilla automática.
- **Roles:** Codex replica; Claude Code audita roll/leakage/costos; Usuario ratifica familia y variantes.
- **Estado:** COMPLETE_ARTICLE; nota: `bibliografia/notes/manual/moskowitz2012timeseries.md`; no ratifica TSMOM.

### Hurst, Ooi y Pedersen — evidencia secular de tendencia [@hurst2017century]

- **Referencia verificada:** Brian Hurst, Yao Hua Ooi y Lasse Heje Pedersen, *Journal of Portfolio Management* 44(1), 2017, 15–29; DOI `10.3905/jpm.2017.44.1.015`.
- **Prioridad/acceso:** P1 si tendencia continúa; versión de autor autorizada descargada.
- **Secciones/resultados:** reconstrucción histórica de trend following en múltiples clases.
- **Ecuaciones:** reglas reconstruidas y escalado; consultar versión descargada para convenciones.
- **Supuestos/limitaciones:** datos reconstruidos, costos históricos, publication/selection bias y menor relevancia operativa contemporánea.
- **Aplicación:** evidencia de robustez temporal a intentar falsar, no promesa de persistencia.
- **Roles:** Codex prueba subperiodos/recencia; Claude Code audita reconstrucción; Usuario juzga pertinencia.
- **Estado:** COMPLETE_ARTICLE; nota: `bibliografia/notes/manual/hurst2017century.md`; replicación propia pendiente.

### Menkhoff et al. — currency momentum [@menkhoff2012currency]

- **Referencia verificada:** Lukas Menkhoff, Lucio Sarno, Maik Schmeling y Andreas Schrimpf, *Journal of Financial Economics* 106(3), 2012, 660–684; DOI `10.1016/j.jfineco.2012.06.009`.
- **Prioridad/acceso:** P1 solo si forex sigue elegible; copia de repositorio institucional descargada. [ADVERTENCIA v1.1] Es una versión pre-publicación (City Research Online advierte que puede diferir de la versión final de JFE); ninguna cita de página o sección puede asumir la paginación editorial.
- **Secciones/resultados:** portfolios de momentum cross-sectional en divisas y relación con volatilidad global.
- **Ecuaciones:** ranking/portfolios y factores; deben reconstruirse point-in-time.
- **Supuestos/limitaciones:** spot/forwards, bid-ask, carry, disponibilidad y turnover; no sustenta siete pares USD ni un broker.
- **Aplicación:** alternativa específica de FX y prueba crítica de costos.
- **Roles:** Codex replica; Claude Code audita universo/spreads; Usuario decide si FX sigue en alcance.
- **Estado:** PARCIAL; fuente VERIFICADA, decisión abierta.

### Moreira y Muir — volatility-managed portfolios [@moreira2017volatility]

- **Referencia verificada:** Alan Moreira y Tyler Muir, *Journal of Finance* 72(4), 2017, 1611–1644; DOI `10.1111/jofi.12513`.
- **Prioridad/acceso:** P1 para sizing; versión autorizada descargada.
- **Secciones/resultados:** exposición inversa a volatilidad rezagada puede elevar Sharpe en ciertos portfolios.
- **Ecuaciones:** escalado por varianza/volatilidad realizada; lag y normalización son decisivos.
- **Supuestos/limitaciones:** turnover, estimación y condiciones de retorno; no justifica target de 10 % ni ventana fija.
- **Aplicación:** candidato de riesgo sujeto a comparación sin escalado y costos.
- **Roles:** Codex prueba sensibilidad; Claude Code audita lag/unidades; Usuario ratifica target si procede.
- **Estado:** DIRECTED_READING; nota: `bibliografia/notes/manual/moreira2017volatility.md`; parámetros abiertos.

### Cederburg et al. — evidencia crítica de volatility management [@cederburg2020performance]

- **Referencia verificada:** Scott Cederburg, Michael S. O’Doherty, Feifei Wang y Xuemin (Sterling) Yan, *Journal of Financial Economics* 138(1), 2020, 95–117; DOI `10.1016/j.jfineco.2020.04.015`.
- **Prioridad/acceso:** P1 crítico; [v1.1] versión editorial (JFE 138(1):95–117) alojada en la página del coautor Yan (Lehigh) descargada; paginación coincide con la cita canónica.
- **Secciones/resultados:** la mejora no es uniforme entre factores/portfolios; contrapeso a extrapolaciones universales.
- **Ecuaciones:** comparación de estrategias escaladas/no escaladas y estimación OOS; cotejadas en la nota manual.
- **Supuestos/limitaciones:** conjunto de portfolios y diseño empírico propios; no decide el caso futuro.
- **Aplicación:** control adversarial obligatorio si se propone volatility targeting.
- **Roles:** Codex reproduce comparación; Claude Code audita selección; Usuario decide si el beneficio es suficiente.
- **Estado:** COMPLETE_ARTICLE; nota: `bibliografia/notes/manual/cederburg2020performance.md`.

### Engle y Granger — cointegración [@engle1987cointegration]

- **Referencia verificada:** Robert F. Engle y Clive W. J. Granger, *Econometrica* 55(2), 1987, 251–276; DOI `10.2307/1913236`.
- **Prioridad/acceso:** P1 si pairs continúa; acceso manual.
- **Secciones/resultados:** representación y estimación de sistemas cointegrados; procedimiento residual.
- **Ecuaciones:** orden de integración, relación cointegrante y error correction.
- **Supuestos/limitaciones:** especificación, valores críticos y estabilidad; una relación histórica no implica tradability.
- **Aplicación:** fundamento estadístico, no regla de selección automática.
- **Roles:** Codex implementa tests desde fuente; Claude Code audita causalidad/lags; Usuario ratifica especificación.
- **Estado:** PENDIENTE de texto; metadatos VERIFICADOS.

### Gatev, Goetzmann y Rouwenhorst — pairs trading [@gatev2006pairs]

- **Referencia verificada:** Evan Gatev, William N. Goetzmann y K. Geert Rouwenhorst, *Review of Financial Studies* 19(3), 2006, 797–827; DOI `10.1093/rfs/hhj020`.
- **Prioridad/acceso:** P1 si pairs continúa; versión institucional/autorizada descargada.
- **Secciones/resultados:** regla de distancia y formación/trading en acciones estadounidenses.
- **Ecuaciones:** normalización, distancia y reglas de apertura/cierre del estudio.
- **Supuestos/limitaciones:** shorting, delistings, costos, universo y período; no selecciona EWA/EWC ni prueba neutralidad.
- **Aplicación:** benchmark replicable y objeto de falsación.
- **Roles:** Codex replica point-in-time; Claude Code audita delistings/costos; Usuario decide familia.
- **Estado:** PARCIAL; working paper de Yale consultado; replicación propia pendiente.

### Gregory y Hansen — cointegración con cambio de régimen [@gregory1996residual]

- **Referencia verificada:** Allan W. Gregory y Bruce E. Hansen, *Journal of Econometrics* 70(1), 1996, 99–126; DOI `10.1016/0304-4076(69)41685-7`.
- **Prioridad/acceso:** P1 adversarial para pairs; versión de autor/institucional descargada.
- **Secciones/resultados:** pruebas residuales con ruptura de régimen desconocida.
- **Ecuaciones:** estadísticos sobre posibles breakpoints y especificaciones de ruptura.
- **Supuestos/limitaciones:** una ruptura, trimming y valores críticos específicos; detectar ruptura no salva una estrategia.
- **Aplicación:** diagnóstico de estabilidad y criterio de rechazo.
- **Roles:** Codex implementa/valida; Claude Code audita búsqueda de breakpoint; Usuario define consecuencia.
- **Estado:** UNREADABLE con extracción normal (escaneo sin capa útil); no se usa para ecuaciones ni conclusiones; OCR diferido por prioridad post-G1.

## C. Validación y prevención de sobreajuste

### Bailey y López de Prado — Deflated Sharpe Ratio [@bailey2014deflated]

- **Referencia verificada:** David H. Bailey y Marcos López de Prado, *Journal of Portfolio Management* 40(5), 2014, 94–107; DOI `10.3905/jpm.2014.40.5.094`.
- **Prioridad/acceso:** P0; versión autorizada descargada.
- **Secciones/resultados:** corrige la significación del Sharpe por selección múltiple y no normalidad.
- **Ecuaciones:** DSR/PSR usa Sharpe observado, benchmark de máximo esperado, T, skewness y kurtosis; el caso N=1 se trata separadamente.
- **Supuestos/limitaciones:** aproximación asintótica; N efectivo y dependencia entre trials son difíciles; no corrige datos/costos/leakage.
- **Aplicación:** métrica complementaria después de registrar el universo completo de ensayos.
- **Roles:** Codex implementa casos límite; Claude Code audita N/T/momentos; Usuario ratifica interpretación.
- **Estado:** VERIFICADO. Nota: `bibliografia/notes/bailey2014deflated.md`.

### Bailey et al. — Probability of Backtest Overfitting [@bailey2017probability]

- **Referencia verificada:** David H. Bailey, Jonathan M. Borwein, Marcos López de Prado y Qiji Jim Zhu, *Journal of Computational Finance* 20(4), 2017, 39–69; DOI `10.21314/JCF.2016.322`.
- **Prioridad/acceso:** P0; versión autorizada descargada.
- **Secciones/resultados:** CSCV estima la frecuencia con que el mejor IS queda bajo la mediana OOS y la degradación relativa.
- **Ecuaciones:** particiones combinatorias de una matriz T×N sincronizada, ranking OOS y logit.
- **Supuestos/limitaciones:** exige todas las variantes y observaciones comparables; con N pequeño la sensibilidad es limitada; PBO no valida costos ni corrección.
- **Aplicación:** diagnóstico de proceso, no objetivo de optimización ni umbral universal de 0.5.
- **Roles:** Codex conserva matriz/trials; Claude Code reproduce combinaciones; Usuario ratifica presupuesto.
- **Estado:** VERIFICADO. Nota: `bibliografia/notes/bailey2017probability.md`.

### White — Reality Check [@white2000realitycheck]

- **Referencia verificada:** Halbert White, *Econometrica* 68(5), 2000, 1097–1126; DOI `10.1111/1468-0262.00152`.
- **Prioridad/acceso:** P1; acceso restringido/manual. [v1.1] Reintentado: no existe copia abierta legalmente defendible (el autor falleció en 2012 y no hay página de autor vigente; los únicos PDF hallados son mirrors personales de terceros, rechazados por política).
- **Secciones/resultados:** prueba si el mejor modelo entre muchos supera un benchmark tras data snooping.
- **Ecuaciones:** máximo de performance diferencial y distribución bootstrap bajo la nula.
- **Supuestos/limitaciones:** universo de reglas y bootstrap importan; alternativas pobres reducen potencia; dependencia temporal exige tratamiento correcto.
- **Aplicación:** contraste confirmatorio si hay una colección definida de reglas.
- **Roles:** Codex implementa desde texto; Claude Code audita centering/bootstrap; Usuario ratifica universo/benchmark.
- **Estado:** PENDIENTE de texto; metadatos VERIFICADOS.

### Hansen — Superior Predictive Ability [@hansen2005spa]

- **Referencia verificada:** Peter R. Hansen, *Journal of Business & Economic Statistics* 23(4), 2005, 365–380; DOI `10.1198/073500105000000063`.
- **Prioridad/acceso:** P1; [v1.1] manuscrito aceptado de autor descargado del repositorio institucional de UNC-Chapel Hill (Carolina Digital Repository); la paginación editorial (365–380) sigue siendo la canónica.
- **Secciones/resultados:** prueba SPA con studentization y menor influencia de alternativas claramente malas.
- **Ecuaciones:** máximo estandarizado de pérdidas relativas y bootstrap.
- **Supuestos/limitaciones:** especificación de pérdida, benchmark y dependencia; no elimina selection bias del universo.
- **Aplicación:** comparación adversarial con Reality Check.
- **Roles:** Codex implementa; Claude Code audita variants/bootstrap; Usuario ratifica pérdida.
- **Estado:** COMPLETE_ARTICLE; nota: `bibliografia/notes/manual/hansen2005spa.md`.

### Politis — revisión del bootstrap para series temporales [@politis2003impact]

- **Referencia verificada:** Dimitris N. Politis, *Statistical Science* 18(2), 2003, 219–230; DOI `10.1214/ss/1063994977`; acceso abierto en Project Euclid.
- **Prioridad/acceso:** P2; copia alojada por el autor (UCSD) descargada en v1.1.
- **Secciones/resultados:** panorámica de bootstrap por bloques y estacionario, escrita por el coautor del método original.
- **Ecuaciones:** presentación de métodos de remuestreo dependiente a nivel de revisión.
- **Supuestos/limitaciones:** es una revisión; **no sustituye** al artículo primario de 1994 para congelar la formulación exacta ni los teoremas.
- **Aplicación:** apoyo de lectura mientras el artículo de 1994 permanece restringido; verificación cruzada de convenciones.
- **Roles:** Codex consulta; Claude Code contrasta contra el primario cuando esté disponible; Usuario no requiere acción.
- **Estado:** PARCIAL; descargada, lectura dirigida pendiente.

### Politis y Romano — stationary bootstrap [@politis1994stationary]

- **Referencia verificada:** Dimitris N. Politis y Joseph P. Romano, *Journal of the American Statistical Association* 89(428), 1994, 1303–1313; DOI `10.1080/01621459.1994.10476870`.
- **Prioridad/acceso:** P0; acceso manual; descarga editorial bloqueada, sin mirror sustituto. [v1.1] Reintentado sin éxito: la página de publicaciones de Politis (UCSD) no enlaza PDF para este artículo, la página de Romano (statweb.stanford.edu) está caída y Taylor & Francis mantiene el paywall. Como compañía se descargó la revisión abierta [@politis2003impact], que no sustituye al primario.
- **Secciones/resultados:** remuestreo con bloques de longitud geométrica para series estacionarias débiles.
- **Ecuaciones:** probabilidad de reinicio/longitud esperada de bloque y construcción circular; extracción pendiente.
- **Supuestos/limitaciones:** estacionariedad y elección de longitud; no preserva cualquier no estacionariedad o cambio de régimen.
- **Aplicación:** intervalos/pruebas bajo dependencia cuando sea compatible.
- **Roles:** Codex implementa fixtures; Claude Code audita índices y seed; Usuario ratifica bloque/sensibilidad.
- **Estado:** PENDIENTE de contenido; metadatos VERIFICADOS. Nota: `bibliografia/notes/politis1994stationary.md`.

### Diebold y Mariano — precisión predictiva [@diebold1995comparing]

- **Referencia verificada:** Francis X. Diebold y Roberto S. Mariano, *Journal of Business & Economic Statistics* 13(3), 1995, 253–263; DOI `10.1080/07350015.1995.10524599`.
- **Prioridad/acceso:** P1; working paper NBER autorizado descargado; paginación canónica editorial.
- **Secciones/resultados:** contraste de igualdad de precisión mediante diferencial de pérdida.
- **Ecuaciones:** media del diferencial y estimación de varianza de largo plazo.
- **Supuestos/limitaciones:** elección de pérdida, HAC/horizonte y tamaño muestral; no es una prueba universal de estrategia.
- **Aplicación:** comparación de pronósticos/baselines si existe variable y pérdida bien definidas.
- **Roles:** Codex implementa; Claude Code audita alineación/HAC; Usuario ratifica pérdida.
- **Estado:** UNREADABLE con extracción normal (working paper escaneado); no se usa para ecuaciones ni conclusiones; buscar versión textual legal antes de implementarlo.

### Harvey, Liu y Zhu — múltiple testing en retornos [@harvey2016cross]

- **Referencia verificada:** Campbell R. Harvey, Yan Liu y Heqing Zhu, *Review of Financial Studies* 29(1), 2016, 5–68; DOI `10.1093/rfs/hhv059`.
- **Prioridad/acceso:** P1; versión autorizada descargada.
- **Secciones/resultados:** el umbral t convencional es insuficiente cuando se prueban muchos factores.
- **Ecuaciones:** ajustes de multiplicidad y estimación del número de pruebas históricas.
- **Supuestos/limitaciones:** contexto cross-sectional/factor zoo; traslado a una estrategia temporal requiere justificación.
- **Aplicación:** disciplina de evidencia y sensibilidad a multiplicidad.
- **Roles:** Codex reporta ajustes; Claude Code audita conteo; Usuario ratifica umbral.
- **Estado:** DIRECTED_READING; nota: `bibliografia/notes/manual/harvey2016cross.md`.

## D. Riesgo y construcción de portafolio

### Artzner et al. — medidas coherentes de riesgo [@artzner1999coherent]

- **Referencia verificada:** Philippe Artzner, Freddy Delbaen, Jean-Marc Eber y David Heath, *Mathematical Finance* 9(3), 1999, 203–228; DOI `10.1111/1467-9965.00068`.
- **Prioridad/acceso:** P1; versión de autor autorizada descargada.
- **Secciones/resultados:** axiomas de monotonía, subaditividad, homogeneidad positiva e invariancia por traslación.
- **Ecuaciones:** definición axiomática y representación; no fija un nivel tolerable.
- **Supuestos/limitaciones:** marco estático y convenciones de signo; coherencia no equivale a estimabilidad/robustez.
- **Aplicación:** invariantes del risk engine y revisión crítica de métricas.
- **Roles:** Codex implementa property tests; Claude Code audita signos; Usuario elige medida/límite.
- **Estado:** DIRECTED_READING; nota: `bibliografia/notes/manual/artzner1999coherent.md`; la paginación del preprint puede diferir.

### Kelly — crecimiento logarítmico [@kelly1956new]

- **Referencia verificada:** John L. Kelly Jr., *Bell System Technical Journal* 35(4), 1956, 917–926; DOI `10.1002/j.1538-7305.1956.tb03809.x`.
- **Prioridad/acceso:** P1 conceptual; versión oficial/abierta descargada.
- **Secciones/resultados:** relación entre tasa de información y crecimiento óptimo bajo probabilidades conocidas.
- **Ecuaciones:** maximización de crecimiento log esperado.
- **Supuestos/limitaciones:** probabilidades/distribución conocidas, repetición y utilidad log; error de estimación y drawdown hacen peligroso el uso directo.
- **Aplicación:** límite teórico/sensitivity study, no sizing final.
- **Roles:** Codex prueba fraccional/error; Claude Code audita dominios; Usuario decide si se usa.
- **Estado:** COMPLETE_ARTICLE; nota: `bibliografia/notes/manual/kelly1956new.md`.

### RiskMetrics — EWMA/VaR [@longerstaey1996riskmetrics]

- **Referencia verificada:** Jacques Longerstaey y Martin Spencer, *RiskMetrics—Technical Document*, 4.ª ed., J.P. Morgan/Reuters, 1996.
- **Prioridad/acceso:** P1; documento técnico oficial descargado.
- **Secciones/resultados:** convenciones y modelo EWMA/VaR histórico.
- **Ecuaciones:** recursión de varianza/covarianza con decay factor.
- **Supuestos/limitaciones:** parámetros históricos y normalidad/linealización en partes; no justifica lambda ni límite universal.
- **Aplicación:** baseline reproducible y comparación con estimadores alternativos.
- **Roles:** Codex implementa recursión; Claude Code audita inicialización/unidades; Usuario ratifica parámetros.
- **Estado:** DIRECTED_READING; nota: `bibliografia/notes/manual/longerstaey1996riskmetrics.md`; no se leyó el documento completo. Longerstaey y Spencer figuran en portada y los emisores son J.P. Morgan/Reuters.

### Ledoit y Wolf — shrinkage de covarianza [@ledoit2004honey]

- **Referencia verificada:** Olivier Ledoit y Michael Wolf, *Journal of Portfolio Management* 30(4), 2004, 110–119; DOI `10.3905/jpm.2004.110`.
- **Prioridad/acceso:** P2; acceso manual. [v1.1] Copia de autor localizada y verificada en el servidor de la Universidad de Zúrich (`https://www.econ.uzh.ch/dam/jcr:ffffffff-961c-1dd9-ffff-ffffb4762fbf/honey.pdf`); la descarga automatizada agotó el tiempo de espera — descargable manualmente.
- **Secciones/resultados:** combinación óptima asintótica entre covarianza muestral y target estructurado.
- **Ecuaciones:** intensidad de shrinkage y matriz resultante.
- **Supuestos/limitaciones:** elección de target, dimensión/muestra y criterio; no evita todos los errores OOS.
- **Aplicación:** extensión si el portafolio multiactivo lo necesita.
- **Roles:** Codex compara con librería/referencia; Claude Code audita PSD; Usuario ratifica complejidad.
- **Estado:** PENDIENTE de texto; metadatos VERIFICADOS.

## E. Microestructura, datos y ejecución

### Roll — spread efectivo [@roll1984effective]

- **Referencia verificada:** Richard Roll, *Journal of Finance* 39(4), 1984, 1127–1139; DOI `10.1111/j.1540-6261.1984.tb03897.x`.
- **Prioridad/acceso:** P1; acceso manual, descarga editorial bloqueada. [v1.1] Reconfirmado: Wiley respondió HTTP 402 a la descarga automatizada; si la página lo marca "Free Access", la descarga manual desde navegador puede funcionar.
- **Secciones/resultados:** relación entre bid–ask bounce, covarianza serial y spread efectivo implícito.
- **Ecuaciones:** estimador basado en covarianza negativa de cambios de precio.
- **Supuestos/limitaciones:** eficiencia, trade direction y covarianza negativa; puede ser indefinido/no informativo y no sustituye quotes.
- **Aplicación:** baseline/diagnóstico de costo cuando los datos lo permitan.
- **Roles:** Codex implementa casos límite; Claude Code audita signos/unidades; Usuario decide pertinencia.
- **Estado:** PENDIENTE de texto; metadatos VERIFICADOS.

### Almgren y Chriss — ejecución e impacto [@almgren2001optimal]

- **Referencia verificada:** Robert Almgren y Neil Chriss, *Journal of Risk* 3(2), 2001, 5–39; DOI `10.21314/JOR.2001.041`.
- **Prioridad/acceso:** P2 hasta elegir un mercado/escala; artículo del editor con acceso restringido.
- **Secciones/resultados:** frontera entre costo esperado de liquidación e incertidumbre bajo impacto temporal/permanente.
- **Ecuaciones:** trayectoria de ejecución bajo costo lineal y penalización de riesgo.
- **Supuestos/limitaciones:** liquidación, forma funcional de impacto y parámetros calibrables; no representa todos los venues/órdenes ni paper fills.
- **Aplicación:** marco para escenarios de impacto/capacidad, no para construir un ejecutor en esta fase.
- **Roles:** Codex implementaría solo tras mercado; Claude Code auditaría unidades/calibración; Usuario ratificaría utilidad/riesgo.
- **Estado:** metadatos VERIFICADOS; contenido completo PENDIENTE/manual.

[LIMITACIÓN] La bibliografía de microestructura se mantuvo mínima porque spread, slippage, impacto, borrow, órdenes y latencia dependen fuertemente del mercado. Se ampliará con fuentes primarias y documentación oficial solo después de D-08/D-10.

## F. Documentación oficial futura

### BIS — Triennial Central Bank Survey 2025 [@bis2025fx]

- **Referencia verificada:** Bank for International Settlements, *Triennial Central Bank Survey: OTC Foreign Exchange Turnover in April 2025*, publicación de septiembre de 2025. [CORRECCIÓN v1.1] Es la publicación **preliminar**: el propio BIS indica que los datos finales de turnover se publican con el *BIS Quarterly Review* de diciembre de 2025; v1 la etiquetaba erróneamente como "resultados finales".
- **Prioridad/acceso:** P2; sube a P1 únicamente si FX queda elegible tras O-01 (en v1 este documento y el manifest se contradecían: P1 vs P2).
- **Secciones/resultados:** estructura, instrumentos, contrapartes, monedas y magnitud agregada del mercado.
- **Ecuaciones:** agregación estadística; no contiene una señal de trading.
- **Supuestos/limitaciones:** encuesta trienal agregada; no informa spreads ejecutables, acceso minorista ni alpha.
- **Aplicación:** contexto de mercado si FX sigue elegible.
- **Roles:** Codex extrae requisitos de cobertura; Claude Code verifica versión; Usuario decide pertinencia.
- **Estado:** VERIFICADO; reemplaza cifras antiguas del survey 2022 cuando se hable del estado actual.

### Documentación de proveedor, broker, exchange y librerías

- **Referencia:** [PENDIENTE DE RATIFICACIÓN] todavía no existe una fuente aplicable porque mercado, residencia, datos y broker están abiertos.
- **Prioridad/acceso:** P0 después de D-08/D-10; únicamente documentación oficial, fechada y versionada.
- **Secciones/resultados:** schemas, timestamps, corporate actions, órdenes, fills, rate limits, reconexión, términos, fees y paper/live separation.
- **Ecuaciones:** reglas de precio, tick, lot, margen y comisiones específicas del venue.
- **Supuestos/limitaciones:** documentación web cambia; paper puede diferir de live.
- **Aplicación:** contratos de adapters y pruebas de integración.
- **Roles:** Codex implementa; Claude Code audita contra versión oficial; Usuario ratifica proveedor/broker.
- **Estado:** PENDIENTE por diseño; no se inventan citas anticipadas.

## G. Fuentes avanzadas para versiones posteriores

### Hamilton — *Time Series Analysis* [@hamilton1994timeseries]

- **Referencia verificada:** James D. Hamilton, Princeton University Press, 1994; ISBN 978-0-691-04289-3.
- **Prioridad/acceso:** P2; biblioteca/compra.
- **Secciones/resultados:** inferencia de series, no estacionariedad, VAR y cambios de régimen para consulta selectiva.
- **Ecuaciones:** dependen del problema ratificado.
- **Supuestos/limitaciones:** amplitud y nivel avanzado; no debe usarse para añadir modelos innecesarios.
- **Aplicación:** referencia cuando un diagnóstico concreto lo exija.
- **Roles:** Usuario ratifica formulación; Codex implementa; Claude Code verifica convenciones.
- **Estado:** metadatos VERIFICADOS; contenido no adquirido.

### Brockwell y Davis — *Introduction to Time Series and Forecasting* [@brockwell2016introduction]

- **Referencia verificada:** Peter J. Brockwell y Richard A. Davis, 3.ª ed., Springer, 2016; DOI `10.1007/978-3-319-29854-2`, eISBN 978-3-319-29854-2, hardcover 978-3-319-29852-8.
- **Prioridad/acceso:** P2; biblioteca/compra.
- **Secciones/resultados:** fundamentos, ARMA, forecasting y análisis espectral.
- **Ecuaciones:** solo se extraerán si añaden algo no cubierto por Tsay/Hyndman.
- **Supuestos/limitaciones:** texto general; posible redundancia.
- **Aplicación:** referencia pedagógica y verificación independiente.
- **Roles:** Codex consulta; Claude Code contrasta; Usuario decide necesidad.
- **Estado:** metadatos VERIFICADOS; adquisición opcional.

## H. Derivados de criptomonedas (v1.2)

Incorporadas el 2026-07-12 tras la ratificación de la clase de activo (D-15); metadatos verificados en Crossref/arXiv/SSRN u organismo oficial. Los preprints abiertos (SSRN/arXiv) pueden diferir de la versión editorial; ninguna cita de página asume la paginación de revista salvo que la fila del manifest lo indique.

### Perpetuos: pricing y funding

- **He, Manela, Ross y von Wachter (2024)** [@he2024perpetual] — P1; arXiv descargado. Precio sin arbitraje del perpetuo, anclaje por funding y cotas con costos de transacción. DIRECTED_READING; nota manual.
- **Angeris, Chitra, Evans y Lorig (2023)** [@angeris2023primer] — P2; arXiv descargado (versión de *SIAM J. Financial Math.* 14(1)). Expresiones model-free del funding y replicación. PARCIAL.
- **Alexander, Choi, Park y Sohn (2020)** [@alexander2020bitmex] — P1; RESTRINGIDO (JFM); solicitud en adquisición manual. Price discovery y eficiencia del perpetuo de BitMEX.
- **BitMEX, Perpetual Contracts Guide** [@bitmex2016perpetual] — P2; documentación técnica oficial del mecanismo original; **no** es fuente académica.
- **Schmeling, Schrimpf y Todorov (2023)** [@schmeling2023cryptocarry] — P1; BIS WP 1087 descargado (versión de revista: *Management Science* 2026). Estudia principalmente basis/carry de futuros con vencimiento, límites de arbitraje y margin spirals; **no es evidencia directa del pago de funding de perpetuos**. DIRECTED_READING (cuerpo completo, apéndice dirigido); nota manual.

### Microestructura y eficiencia

- **Makarov y Schoar (2020)** [@makarov2020trading] — P1; preprint SSRN abierto (descarga manual; SSRN bloquea clientes automatizados). Segmentación entre exchanges y límites de arbitraje. PENDIENTE de descarga.
- **Baur y Dimpfl (2019)** [@baur2019pricediscovery] — P2; preprint SSRN. Price discovery spot vs futuros CME/CBOE (contrapunto a Alexander et al.). PENDIENTE de descarga.
- **Alexander y Heck (2020)** [@alexander2020unregulated] — P2; preprint SSRN. Dominio de derivados no regulados en el descubrimiento de precios. PENDIENTE de descarga.
- **Aleti y Mizrach (2021)** [@aleti2021microstructure] — P2; preprint SSRN. Microestructura comparada spot/futuros con datos de alta frecuencia. PENDIENTE de descarga.

### Liquidaciones y apalancamiento

- **Soska et al. (2021)** [@soska2021bitmex] — P1; proceedings ACM (WWW '21) de acceso abierto; descarga manual pendiente. Distribución de apalancamiento y pérdidas por liquidación en BitMEX; insumo del `LiquidationModel`.
- **Qin et al. (2021)** [@qin2021defiliquidations] — P2; arXiv descargado. Mecánica e incentivos de liquidaciones DeFi; analogía, no calibración de CEX. COMPLETE_ARTICLE; nota manual.

### Momentum, factores y estacionalidad

- **Liu y Tsyvinski (2021)** [@liu2021risks] — P1; NBER WP 24877 oficial descargado. Evidencia histórica spot de momentum/atención con resultados sensibles al bootstrap; no prueba persistencia. DIRECTED_READING; nota manual.
- **Liu, Tsyvinski y Wu (2022)** [@liu2022commonrisk] — P1; working paper oficial de Yale descargado. Factores spot históricos y fuerte cautela de shorting/selección. DIRECTED_READING; nota manual.
- **Baur, Cahill, Godfrey y Liu (2019)** [@baur2019timeofday] — P2; RESTRINGIDO (FRL); preprint SSRN. Estacionalidad intradía/semanal **inestable entre submuestras**: solo como ablación controlada, nunca señal principal.
- **Caporale y Plastun (2019)** [@caporale2019dayofweek] — P2; RESTRINGIDO (FRL); preprint SSRN. Efecto día-de-semana frágil; misma cautela.

### Riesgo y volatilidad

- **Gkillas y Katsiampa (2018)** [@gkillas2018evt] — P2; RESTRINGIDO (Econ. Letters), metadatos/abstract solamente. Fuente candidata sobre EVT; **no se usa aún** para ecuaciones, magnitudes ni decisiones de margen.
- **Scaillet, Treccani y Trevisan (2020)** [@scaillet2020jumps] — P2; arXiv v2 descargado (paginación distinta de la editorial). Saltos frecuentes y agrupados, predichos por order flow y spread. PARCIAL.
- **Borri (2019)** [@borri2019tailrisk] — P2; preprint SSRN. CoVaR: riesgo de cola común del ecosistema (correlación de bloque para el PortfolioAllocator). PENDIENTE de descarga.
- **Katsiampa (2017)** [@katsiampa2017garch] — P2; RESTRINGIDO. Comparativa GARCH para BTC; baseline de volatilidad.

### Informes institucionales

- **BIS (2023)** [@bis2023cryptoecosystem] — P2; oficial descargado. Mapa institucional, riesgos y lagunas de datos; no evidencia de rendimiento. COMPLETE_ARTICLE; nota manual.
- **IOSCO (2023)** [@iosco2023recommendations] y **IOSCO (2025)** [@iosco2025thematic] — P2; URLs oficiales (el sitio devuelve 403 a clientes automatizados; descarga manual pendiente). Integridad de mercado y estado regulatorio por jurisdicción.
- **FSB (2025)** [@fsb2025thematicreview] — P2; oficial descargado. Fragmentación regulatoria; contexto para D-17. PARCIAL.

### Libros aportados por el usuario (auditoría 2026-07-12)

- **Hull (2015), *Options, Futures, and Other Derivatives*, 9.ª ed.** [@hull2015options] — **P1**; DIRECTED_READING de secciones de futuros, margen, hedging y pricing; ningún capítulo/libro se declara completo. Ejemplar local-only, procedencia del PDF pendiente; por ello sus contenidos no se promueven a fundamento canónico. Contexto clásico únicamente: no es autoridad sobre perpetuos cripto. Nota manual.
- **Aceptadas P2 (locales, aún NO canónicas; entrarán aquí cuando se usen):** Pascucci–Runggaldier 2012 (Springer, DOI 10.1007/978-88-470-2538-7), Rosazza Gianin–Sgarra 2013 (DOI 10.1007/978-3-319-01357-2; apoyo a O-16), Petters–Dong 2016 (DOI 10.1007/978-1-4939-3783-7), Brzeźniak–Zastawniak 1999 (DOI 10.1007/978-1-4471-0533-6). Registro completo: `bibliografia/user_provided/manifests/manual_bibliography_manifest.csv`.
- **No evidencia:** el material práctico/secundario/rechazado del inbox (chartismo, cursos, motivacional) queda clasificado por los manifests de `bibliografia/user_provided/` y **no puede citarse como fundamento**.

### Flujo para libros recomendados al usuario

Los libros que lleguen de grupos/videos NO se aceptan por recomendación: se depositan en `bibliografia/user_provided/inbox/` y se auditan según su README (edición/ISBN/autor/editorial, sesgos comerciales, contenido original vs fuentes académicas, prioridad, conservar/rechazar). Solo tras esa auditoría entran aquí, al BibTeX y al manifest.

## H.1. Ejecución e implementation shortfall de D-34/D-35

### Perold — implementation shortfall [@perold1988implementation]

- **Referencia verificada:** André F. Perold, *Journal of Portfolio Management* 14(3), 1988, 4–9; DOI `10.3905/jpm.1988.409150`.
- **Cobertura:** PARTIAL dirigida a la definición paper-versus-reality; nota `bibliografia/notes/manual/perold1988implementation.md`.
- **Uso:** marco conceptual para medir la distancia adversa entre decisión causal y ejecución; no fija bps, venue ni distribución.
- **Límite:** no es cripto/perpetual ni autoriza sumar spread/slippage/impacto por duplicado.

### Dyhrberg, Foley y Svec — liquidez BTC [@dyhrberg2018investible]

- **Referencia verificada:** *Economics Letters* 171, 2018, 140–143; DOI `10.1016/j.econlet.2018.07.032`.
- **Cobertura:** DIRECTED_READING de diseño y magnitudes spread reportadas; nota `bibliografia/notes/manual/dyhrberg2018investible.md`.
- **Uso:** ancla pre-data de dos lados que D-34 transforma explícitamente en política one-way 3/6/12 bps.
- **Límite material:** tres exchanges estadounidenses de BTC spot/intradía; no Binance USD-M, ETH, perpetual, periodo G3 ni calibración p50/p90/worst. Por ello la escalera es supuesto de investigación, no reconstrucción histórica.

### Binance — market orders y public data [@binanceMarketOrders; @binancePublicData]

- **Estado:** VENUE_SNAPSHOT/documentación oficial mutable consultada el 2026-07-16.
- **Uso:** market orders sustenta que el fill depende de liquidez/slippage; public-data sustenta disponibilidad de trades/aggTrades/checksums y la limitación de cobertura L1 histórica observada en G3/G5.
- **Límite:** mecanismo/provenance, nunca magnitud exacta de shortfall, fee histórica ni desempeño.

## H-bis. Fuentes rechazadas o no aptas como fundamento

| Fuente/categoría heredada | Estado | Motivo y acción |
|---|---|---|
| Wikipedia | RECHAZADA como fundamento | editable y secundaria; puede localizar términos, pero toda afirmación debe migrar a fuente primaria |
| Medium, blogs comerciales, SEO y tutoriales | RECHAZADA como fundamento | ausencia de revisión/estabilidad y posibles incentivos comerciales; se eliminan como autoridad |
| Scribd, mirrors y PDF no autorizado de libros | RECHAZADA | procedencia/licencia insuficiente; se solicita acceso legal manual |
| páginas comerciales como evidencia académica | RECHAZADA | sirven solo para specs oficiales del propio producto, nunca para probar estrategia |
| repositorios de terceros sin autorización identificable | RECHAZADA | no prueban autenticidad ni licencia; no se descargan |
| *Marco de investigación a fondo.pdf* | MATERIAL SECUNDARIO | plantilla genérica, no específica de trading; se rescata jerarquía de fuentes/estructura, no sus referencias débiles |
| *MVP Trading Cuantitativo en Python.pdf* | MATERIAL SECUNDARIO | mezcla buenas prácticas operativas con selección retrospectiva EWA/EWC, SPY único y parámetros sin sustento; solo se rescatan separación, revisión adversarial, idempotencia, reconciliación y modos degradados |
| Ernest Chan y manuales prácticos | NO CANÓNICA en v1 | pueden aportar intuición/implementación, pero no reemplazan Engle–Granger, Gatev ni pruebas de estabilidad; reingreso solo con uso explícito |
| EWA/EWC, SPY universal y “market neutral” | RECHAZADOS como conclusiones | son decisiones/afirmaciones, no fuentes; requieren protocolo, benchmarks y medición de exposiciones |

## Cobertura mínima y límites

| Área | Núcleo actual | Cobertura | Próximo requisito |
|---|---|---|---|
| teoría temporal | Tsay, Hyndman | suficiente para diseñar; Tsay pendiente | acceso a capítulos P0 |
| estrategia | tendencia y pairs, con crítica | alternativas, no elección | ratificar una hipótesis y recortar fuentes |
| validación | DSR, PBO, MinBTL, RC, SPA, bootstrap, DM | sólida conceptualmente | completar textos restringidos y preinscribir trials |
| riesgo | Artzner, Kelly, RiskMetrics, Ledoit, vol management | suficiente como mapa | ratificar medida, estimador y límites |
| costos/ejecución | Roll, Almgren–Chriss | deliberadamente básica | ampliar tras mercado/datos/escala |
| reproducibilidad | política del proyecto + fuentes temporales | requisito estable | especificación técnica posterior |

[LIMITACIÓN] Este catálogo no busca exhaustividad. Cualquier fuente nueva deberá añadir una decisión, supuesto, método o prueba identificable; acumular citas sin efecto operativo queda fuera de alcance.
