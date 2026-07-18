# Registro de decisiones cuantitativas y arquitectónicas

**Estado:** ACTIVE_CANONICAL
**Canónico para:** decisiones históricas D-01…D-40 y ADR B1 de Track B
**Autoridad:** ratificación humana; D-20/D-21/D-22 protegidas por el tag `g1-ratified`; D-23…D-40 por sus actos Track A; B1-ADR-01…05 por USER 2026-07-17
**Última revisión:** 2026-07-17
**Sustituye:** `02_DECISIONS.md`
**No contiene:** preguntas O-xx completas, estado operativo ni autorización implícita de gates

## Linaje histórico

Los paquetes firmados de G1 se preservan exclusivamente como evidencia no operativa en [`../archive/history/g1/`](../archive/history/g1/G1_RATIFICATION_TEMPLATE.md). La autoridad normativa actual es este ADR y el baseline Git `g1-ratified`.

**Versión:** G2 v2.1 ratificado/frozen en corrección técnica — G3/G4 cerrados — G5 bloqueado antes de N=1
**Fecha de corte:** 2026-07-16
**Convención:** `RATIFICADA` significa estable dentro del alcance documental actual; no autoriza dinero real. `PROPUESTA` requiere resolución posterior. Las cifras del material histórico no se heredan por defecto.

## D-01 — Objetivo profesional y criterio de éxito

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** definir éxito sin confundir un backtest favorable con valor profesional.
- **Alternativas:** maximizar rentabilidad aparente; construir un demo operativo; demostrar método reproducible y crítico.
- **Evidencia:** la literatura de multiplicidad muestra que seleccionar el mejor ensayo infla resultados [@bailey2014deflated; @bailey2017probability; @harvey2016cross].
- **Decisión:** [DECISIÓN] el valor principal será metodología, auditabilidad, reproducibilidad, control de riesgos y honestidad; una conclusión negativa puede ser exitosa.
- **Justificación:** es falsable, revisable y no depende de prometer alpha.
- **Consecuencias:** se publicarán trials fallidos, limitaciones e incertidumbre.
- **Riesgos:** sobre-documentación sin experimento útil; confundir transparencia con validez estadística.
- **Condición de reversión:** solo una redefinición explícita del objetivo por el usuario, conservando seguridad y trazabilidad.
- **Impacto arquitectónico:** provenance, configuración, reportes y artefactos serán componentes de primera clase.
- **Pruebas necesarias:** reproducción desde un entorno limpio; correspondencia entre reporte y artefactos.
- **Ratificación requerida:** ya ratificada por el encargo; el usuario ratifica métricas concretas después.

## D-02 — Alcance seguro y prohibición de dinero real

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** evitar que investigación incompleta pueda producir exposición financiera.
- **Alternativas:** live trading; paper desde el inicio; investigación → backtest → simulación → paper/shadow.
- **Evidencia:** requisito explícito del proyecto; no es una conclusión bibliográfica.
- **Decisión:** [DECISIÓN] dinero real, credenciales reales y órdenes live quedan fuera de alcance y bloqueados. El máximo alcance posterior es paper/shadow.
- **Justificación:** reduce daño y separa evidencia científica de despliegue.
- **Consecuencias:** no habrá adapters live ni rutas configurables que puedan activarse accidentalmente.
- **Riesgos:** un simulador no reproduce todos los efectos de ejecución real.
- **Condición de reversión:** no reversible dentro de este proyecto/fase; requeriría un mandato separado, nueva auditoría y controles independientes.
- **Impacto arquitectónico:** interfaces de ejecución deben admitir implementaciones nulas/simuladas y deny-by-default.
- **Pruebas necesarias:** ausencia de secretos; bloqueo de endpoints live; pruebas de configuración insegura.
- **Ratificación requerida:** ninguna adicional para mantener el bloqueo.

## D-03 — Separación de responsabilidades

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** prevenir acoplamiento que permita a señales alterar controles o a ejecución contaminar investigación.
- **Alternativas:** script monolítico; capas mínimas; módulos con contratos explícitos.
- **Evidencia:** requisito arquitectónico rescatado de los PDF tras revisión; coherente con auditabilidad, pero no prueba alpha.
- **Decisión:** [DECISIÓN] separar datos/linaje, features, estrategia, portafolio/sizing, riesgo, costos, backtesting, ejecución simulada, reconciliación, observabilidad y reporting.
- **Justificación:** permite pruebas unitarias, reemplazo de componentes y revisión independiente.
- **Consecuencias:** más contratos y fixtures; menor velocidad inicial, mayor trazabilidad.
- **Riesgos:** abstracción prematura y fronteras equivocadas antes de elegir mercado.
- **Condición de reversión:** fusionar módulos solo si perfiles y pruebas muestran complejidad sin beneficio, conservando contratos críticos.
- **Impacto arquitectónico:** arquitectura por puertos/adaptadores a definir después del protocolo.
- **Pruebas necesarias:** contratos, invariantes, integración y prohibición de que estrategia envíe órdenes directamente.
- **Ratificación requerida:** principio ratificado; interfaces concretas requieren revisión técnica posterior.

## D-04 — Reproducibilidad, datos y linaje

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** resultados irreproducibles por revisiones de datos, configuración o orden de ejecución.
- **Alternativas:** notebooks manuales; snapshots parciales; pipeline determinista y versionado.
- **Evidencia:** diagnósticos temporales requieren convenciones y disponibilidad bien definidas [@tsay2010analysis; @hyndman2021fpp3].
- **Decisión:** [DECISIÓN] versionar datos o sus hashes/manifests, timestamps, zona horaria, calendario, transformaciones, configuración, dependencias, código, semillas y artefactos.
- **Justificación:** permite atribuir diferencias y auditar leakage.
- **Consecuencias:** almacenamiento adicional y disciplina de metadatos.
- **Riesgos:** una ejecución determinista puede reproducir un error; licencias pueden impedir redistribuir datos.
- **Condición de reversión:** cambiar mecanismo de almacenamiento si mantiene equivalencia verificable y términos de licencia.
- **Impacto arquitectónico:** dataset registry, schema validation, run manifest y artifact store.
- **Pruebas necesarias:** hash estable; reconstrucción; monotonicidad y unicidad temporal; disponibilidad point-in-time; DST/calendario.
- **Ratificación requerida:** no para el principio; usuario/proveedor ratifican licencia y retención.

## D-05 — Protocolo anti-sobreajuste y registro de ensayos

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** selección repetida sobre el mismo historial y reporte del ganador.
- **Alternativas:** split único; cross-validation aleatoria; evaluación temporal registrada con multiplicidad explícita.
- **Evidencia:** DSR, PBO/CSCV, Reality Check, SPA y stationary bootstrap atienden aspectos diferentes y tienen supuestos propios [@bailey2014deflated; @bailey2017probability; @white2000realitycheck; @hansen2005spa; @politis1994stationary].
- **Decisión:** [DECISIÓN] preinscribir hipótesis, universo, costes, benchmarks y métricas; registrar todos los trials; usar divisiones cronológicas compatibles con la información; reservar una evaluación final de una sola apertura; complementar con evidencia prospectiva paper/shadow.
- **Justificación:** reduce grados de libertad ocultos y permite interpretar ajustes de multiplicidad.
- **Consecuencias:** el proceso puede rechazar resultados atractivos y exige disciplina antes de computar.
- **Riesgos:** falsa seguridad por aplicar una fórmula; N efectivo mal estimado; holdout contaminado; CSCV con pocas configuraciones.
- **Condición de reversión:** el método concreto puede cambiar si la estructura de datos invalida sus supuestos; nunca se elimina el registro completo de ensayos.
- **Impacto arquitectónico:** trial registry, split registry, acceso controlado al test y reportes de multiplicidad.
- **Pruebas necesarias:** no solapamiento/leakage; casos límite DSR; reconstrucción CSCV; sensibilidad de bootstrap; auditoría de acceso al holdout.
- **Ratificación requerida:** usuario ratifica hipótesis, grid/presupuesto de trials, umbrales y apertura del test.

## D-06 — Resultados netos de costos y benchmarks adecuados

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** desempeño bruto o benchmark inadecuado puede crear una ventaja ficticia.
- **Alternativas:** ignorar costos; haircut fijo; modelo desagregado y escenarios.
- **Evidencia:** el spread efectivo y su estimación dependen de supuestos de microestructura [@roll1984effective]; las fuentes de estrategia también advierten turnover y fricciones [@moskowitz2012timeseries; @gatev2006pairs].
- **Decisión:** [DECISIÓN] reportar bruto y neto; modelar, según mercado, comisiones, spread, slippage, impacto, financiación/borrow, roll y latencia; elegir benchmarks después de conocer exposiciones.
- **Justificación:** viabilidad y atribución requieren costos y comparadores coherentes.
- **Consecuencias:** se necesitan datos adicionales e intervalos, no un costo puntual universal.
- **Riesgos:** precisión falsa; doble conteo; capacidad no modelada; usar SPY como comparador universal.
- **Condición de reversión:** simplificar solo si se demuestra inmaterialidad conservadora para la escala simulada.
- **Impacto arquitectónico:** interfaz de costos versionada, attribution y escenarios.
- **Pruebas necesarias:** identidad P&L bruto–costos–neto; signos/unidades; estrés; monotonicidad del costo con turnover/tamaño.
- **Ratificación requerida:** usuario ratifica escenarios y benchmarks; datos/broker dependen de mercado.

## D-07 — Resiliencia operativa en simulación

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** paper/shadow puede producir estados inconsistentes aun sin dinero real.
- **Alternativas:** happy path; reintentos simples; máquina de estados idempotente y reconciliada.
- **Evidencia:** ideas rescatadas del expediente operativo; son requisitos de ingeniería, no evidencia de estrategia.
- **Decisión:** [DECISIÓN] diseñar idempotencia, deduplicación, reconciliación, heartbeats, stale-data detection, estados degradados y recuperación segura.
- **Justificación:** hace visibles los fallos y evita duplicación de acciones simuladas.
- **Consecuencias:** persistencia de eventos, identificadores y procedimientos de recovery.
- **Riesgos:** lógica excesiva antes de conocer semántica del proveedor; reintento no idempotente.
- **Condición de reversión:** adaptar la máquina de estados a la API elegida sin perder invariantes de seguridad.
- **Impacto arquitectónico:** event log, state store, reconciliation service y observability.
- **Pruebas necesarias:** desconexión, mensajes duplicados/fuera de orden, restart, clock skew, datos stale, partial fill simulado y recuperación.
- **Ratificación requerida:** usuario ratifica acciones de pausa/cierre simulado y tolerancias operativas.

## D-08 — Mercado, clase de activo e instrumentos

- **Estado:** SUSTITUIDA por D-15; D-16 fue cerrada posteriormente por D-20. Se conserva íntegra como historia.
- **Advertencia de vigencia:** el texto de decisión que sigue refleja el estado de 2026-07-11 y **no es una decisión vigente**. La clase actual es D-15 y el contrato actual es D-20; FX queda como contexto histórico/no prioritario.
- **Fecha:** 2026-07-11 (sustituida 2026-07-12)
- **Problema:** los documentos heredados fijaban forex y siete pares; el PDF fijaba EWA/EWC retrospectivamente.
- **Alternativas:** forex, futuros, ETF, acciones, criptoactivos u otra clase elegible.
- **Evidencia:** BIS describe el mercado FX agregado, no una ventaja de estrategia [@bis2025fx]; EWA/EWC no queda validado por su selección histórica [@gatev2006pairs].
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] mantener todas las clases elegibles, incluidos los criptoactivos. La exclusión de cripto que constaba en v1 carecía de autoridad: la frase histórica «ignora esto» respondía a una propuesta concreta, no demostradamente a la clase de activo completa; su estado correcto es [PENDIENTE DE RATIFICACIÓN — AMBIGÜEDAD DEL HISTORIAL]. No ratificar instrumentos ni universo.
- **Justificación:** residencia, licencias, datos, shorting, costos y capacidad todavía son desconocidos.
- **Consecuencias:** broker, calendario, benchmarks y esquema de datos quedan abiertos.
- **Riesgos:** análisis demasiado amplio; disponibilidad aparente pero no point-in-time.
- **Condición de reversión:** ratificación del usuario tras due diligence comparativa y evidencia de acceso.
- **Impacto arquitectónico:** no fijar tipos específicos de venue/instrumento en el núcleo.
- **Pruebas necesarias:** matriz de disponibilidad, historia, survivorship, costos, shortability, timestamps y licencias.
- **Ratificación requerida:** usuario obligatoriamente.

## D-09 — Familia de estrategia

- **Estado:** PROPUESTA HISTÓRICA; la decisión vigente continúa abierta en O-06/O-07
- **Advertencia de vigencia:** el texto se conserva como origen de la comparación, pero la familia y la hipótesis solo pueden resolverse mediante O-06/O-07 en G2.
- **Fecha:** 2026-07-11
- **Problema:** TSMOM y pairs trading aparecían como si fueran decisiones.
- **Alternativas:** tendencia/momentum, pairs/cointegración, otra hipótesis simple o no continuar.
- **Evidencia:** existe evidencia académica para ambas familias, junto con limitaciones y sensibilidad [@moskowitz2012timeseries; @hurst2017century; @menkhoff2012currency; @engle1987cointegration; @gatev2006pairs; @gregory1996residual].
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] no escoger estrategia. Preparar una comparación por falsabilidad, disponibilidad, fricciones, complejidad y riesgo de selección.
- **Justificación:** una publicación histórica no prueba replicabilidad ni viabilidad para el universo futuro.
- **Consecuencias:** no hay señales, ventanas ni reglas congeladas.
- **Riesgos:** escoger después de observar demasiados resultados; declarar market neutrality sin medir exposiciones.
- **Condición de reversión:** usuario ratifica una hipótesis preinscrita; se reabre ante inviabilidad de datos o falsación temprana.
- **Impacto arquitectónico:** contrato de estrategia genérico, sin implementación productiva en esta fase.
- **Pruebas necesarias:** baseline, réplica, estabilidad, costos, subperiodos, exposiciones, falsificación y controles negativos.
- **Ratificación requerida:** usuario obligatoriamente.

## D-10 — Datos, frecuencia, calendario, proveedor y broker

- **Estado:** PARCIALMENTE SUSTITUIDA por D-21/D-22; se conserva íntegra como historia
- **Advertencia de vigencia:** el texto de decisión que sigue refleja el estado de 2026-07-11 y **no es vigente** en contrato, venue/fuente primaria ni frecuencia: D-20/D-21/D-22 ya los ratificaron. Permanecen abiertos únicamente detalles point-in-time, calendario operativo, calibración y proveedor complementario, gobernados por O-08/O-12/O-14.
- **Fecha:** 2026-07-11
- **Problema:** decisiones técnicas dependen del mercado y de la información realmente observable.
- **Alternativas:** datos diarios/intradiarios; proveedores gratuitos/comerciales; distintos brokers paper.
- **Evidencia:** la inferencia temporal cambia con frecuencia, dependencia y convenciones [@tsay2010analysis; @hyndman2021fpp3]. La documentación oficial solo es pertinente tras elegir jurisdicción y mercado.
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] no fijar frecuencia, calendario, fuente ni broker. Exigir evaluación point-in-time, timestamps, revisiones, corporate actions, cobertura, licencia, API y costo.
- **Justificación:** evita adaptar la hipótesis a una fuente cómoda pero inadecuada.
- **Consecuencias:** el esquema canónico se define después de due diligence.
- **Riesgos:** datos gratuitos con huecos/survivorship; API cambiante; timezone/leakage.
- **Condición de reversión:** ratificación después de D-08 y una prueba de calidad reproducible.
- **Impacto arquitectónico:** puertos de datos/ejecución, schemas versionados y calendar service.
- **Pruebas necesarias:** completeness, duplicados, orden, timezone/DST, revisiones, acciones corporativas, rate limits y fallos de red.
- **Ratificación requerida:** usuario para proveedor/broker/frecuencia; revisión legal de términos si aplica.

## D-11 — Construcción de portafolio y límites de riesgo

- **Estado:** PROPUESTA
- **Fecha:** 2026-07-11
- **Problema:** NAV 100 000, volatilidad 10 % y límites heredados carecen de calibración y ratificación.
- **Alternativas:** exposición fija; volatility scaling; optimización; reglas conservadoras simples.
- **Evidencia:** medidas coherentes formalizan propiedades, no tolerancias [@artzner1999coherent]; Kelly supone probabilidades conocidas [@kelly1956new]; EWMA y shrinkage son estimadores, no límites [@longerstaey1996riskmetrics; @ledoit2004honey]. Volatility management no mejora universalmente [@moreira2017volatility; @cederburg2020performance].
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] no fijar capital, target, leverage, drawdown, concentración ni kill switches numéricos. Exigir unidades, estimación, sensibilidad, estrés y límites externos.
- **Justificación:** las cifras dependen de utilidad, mercado, liquidez, error y propósito.
- **Consecuencias:** el futuro risk engine comienza con invariantes y parámetros explícitos no prellenados.
- **Riesgos:** optimización inestable; procyclicality; falsa precisión; usar Kelly sin incertidumbre.
- **Condición de reversión:** ratificación humana documentada; reabrir ante cambio de mercado/datos o evidencia de inestabilidad.
- **Impacto arquitectónico:** risk engine independiente, constraints, scenario analysis y audit log.
- **Pruebas necesarias:** unidades/signos, PSD, shocks, missing data, drawdown, límites simultáneos, lag estricto y escenarios extremos.
- **Ratificación requerida:** usuario obligatoriamente para capital hipotético y límites finales.

## D-12 — Grid, stack y backtester

- **Estado:** PROPUESTA
- **Fecha:** 2026-07-11
- **Problema:** un grid de 12 y una tecnología concreta fueron adelantados sin hipótesis congelada.
- **Alternativas:** motor propio mínimo; framework existente; combinación validada; grids discretos o modelos sin tuning.
- **Evidencia:** la multiplicidad depende de todos los ensayos, no del número que se reporta [@bailey2014deflated; @bailey2017probability; @bailey2014pseudo].
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] no congelar grid ni backtester. Primero especificar semántica temporal, ejecución, costos y presupuesto de investigación; después comparar herramientas.
- **Justificación:** evita que la herramienta defina silenciosamente la pregunta o el llenado de órdenes.
- **Consecuencias:** no se implementa backtester completo en esta fase.
- **Riesgos:** framework con leakage; motor propio defectuoso; grid diseñado tras mirar resultados.
- **Condición de reversión:** ADR posterior con prueba de concepto y casos de referencia.
- **Impacto arquitectónico:** interfaz mínima de simulación y golden datasets antes de seleccionar stack.
- **Pruebas necesarias:** no-lookahead, timestamps, fills, P&L, costos, acciones corporativas, cash/margin, reproducibilidad y parity test.
- **Ratificación requerida:** usuario ratifica grid; Codex propone stack; Claude Code audita semántica.

## D-13 — Benchmarks, aceptación y apertura del test final

- **Estado:** PROPUESTA
- **Fecha:** 2026-07-11
- **Problema:** SPY único, umbrales y fechas fijas pueden favorecer una conclusión elegida retrospectivamente.
- **Alternativas:** benchmark universal; comparadores por exposición; múltiples métricas descriptivas sin regla; protocolo confirmatorio ex ante.
- **Evidencia:** comparación predictiva y data-snooping requieren pérdida/benchmark/universo definidos [@diebold1995comparing; @white2000realitycheck; @hansen2005spa].
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] seleccionar benchmarks simples y exposición-específicos; fijar criterios y splits antes de abrir el test. Solo el usuario autoriza la apertura.
- **Justificación:** separa investigación exploratoria de evaluación confirmatoria.
- **Consecuencias:** resultados posteriores no podrán redefinir la regla de éxito sin registrar una nueva generación de hipótesis.
- **Riesgos:** test corto o no representativo; criterio multidimensional ambiguo; intervención manual.
- **Condición de reversión:** antes de abrir el test puede revisarse con nueva versión; después de abrirlo, cualquier cambio crea un nuevo protocolo y el bloque deja de ser confirmatorio.
- **Impacto arquitectónico:** policy de acceso, signed manifest y reporte de decisión.
- **Pruebas necesarias:** hash del protocolo/dataset, log de acceso, benchmark attribution, métricas netas y decisión reproducible.
- **Ratificación requerida:** usuario obligatoriamente para benchmarks, criterios, fechas y apertura.

## D-14 — Jerarquía de fuentes y control epistémico

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-11
- **Problema:** material secundario y referencias débiles sostenían afirmaciones importantes.
- **Alternativas:** conservar toda cita; priorizar popularidad; jerarquía primaria/oficial con estado de verificación.
- **Evidencia:** auditoría de `docs/references/BIBLIOGRAPHY.md`, PDFs permitidos y `references.bib`.
- **Decisión:** [DECISIÓN] priorizar artículos originales, libros canónicos, working papers autorizados y documentación oficial; marcar acceso parcial y rechazar blogs/Wikipedia/Medium/Scribd como fundamento.
- **Justificación:** reduce errores de transmisión y permite localizar supuestos/páginas.
- **Consecuencias:** algunas notas quedan pendientes hasta acceso legal.
- **Riesgos:** paywalls; confundir prestigio con aplicabilidad; sesgo de publicación.
- **Condición de reversión:** una fuente secundaria puede incluirse solo como contexto o localizador, nunca reemplazar una primaria disponible.
- **Impacto arquitectónico:** citas con claves estables, manifest, hashes, notas y trazabilidad.
- **Pruebas necesarias:** consistencia BibTeX/Markdown, DOI/ISBN, hashes y revisión periódica de documentación web.
- **Ratificación requerida:** ninguna para la política; usuario decide adquisiciones.

## D-15 — Clase de activo: derivados/futuros de criptomonedas

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-12
- **Problema:** v1/v1.1 mantenían la clase de activo abierta y una ambigüedad histórica sobre criptoactivos (O-19).
- **Alternativas:** forex, futuros tradicionales, ETF, acciones, criptoactivos spot, derivados de criptomonedas.
- **Evidencia:** decisión explícita del usuario (2026-07-12): el proyecto se orienta a derivados/futuros de criptomonedas; aclaró que el «ignora esto» histórico solo descartaba aquella propuesta concreta, no la clase, los exchanges, las APIs ni los venues. No es una conclusión bibliográfica.
- **Decisión:** [DECISIÓN] la clase de activo objetivo es derivados/futuros de criptomonedas. La investigación debe poder representar posiciones LONG, SHORT y FLAT. O-19 queda RESUELTA; los criptoactivos dejan de estar en ambigüedad.
- **Justificación:** autoridad del usuario sobre clase de activo; cierra el espacio de búsqueda y habilita due diligence específica.
- **Consecuencias:** `docs/theory/DOMAIN_MODEL.md` y `docs/specs/DATA_CONTRACT.md` especializan mercado/datos/venue en cripto; otras clases quedan como contexto metodológico.
- **Riesgos:** mercado 24/7 con microestructura propia, funding, liquidaciones y riesgo regulatorio; la evidencia académica de otras clases no se traslada automáticamente.
- **Condición de reversión:** solo por decisión explícita del usuario; la reversión reabre O-01 y invalida la due diligence específica.
- **Impacto arquitectónico:** el dominio debe modelar contratos, margen, funding, mark/index price y liquidación como conceptos de primera clase.
- **Pruebas necesarias:** las futuras pruebas de dominio usan contratos cripto (especificaciones de venue) y P&L de derivados verificado contra documentación oficial.
- **Ratificación requerida:** ninguna adicional; ratificada por el usuario.

## D-16 — Subtipo de contrato de futuros cripto

- **Estado:** CERRADA en G1 por D-20 (perpetuo lineal USDT ratificado); se conserva como historia de la comparación
- **Fecha:** 2026-07-12
- **Problema:** «futuros de criptomonedas» no determina el subtipo: perpetuos vs con vencimiento, lineales vs inversos, margen en stablecoin vs en cripto, margen aislado vs cruzado.
- **Alternativas:** perpetuo lineal (USDT/USDC-margined); perpetuo inverso (coin-margined); futuro con vencimiento lineal o inverso; combinaciones de modo de margen.
- **Evidencia:** comparación técnica migrada a `docs/theory/DOMAIN_MODEL.md` (funding, contrato inverso y requisitos de simulación).
- **Decisión:** [PENDIENTE DE RATIFICACIÓN] no se congela subtipo. Candidato principal del MVP propuesto: perpetuo lineal con margen en stablecoin, por simplicidad de P&L y de simulación; el usuario ratifica tras leer la comparación.
- **Justificación:** el subtipo cambia P&L, colateral, datos necesarios (funding/mark price), riesgo de liquidación y complejidad del backtester.
- **Consecuencias:** el modelo de costos y el motor de simulación dependen de esta elección; los golden datasets deben cubrir el subtipo elegido.
- **Riesgos:** elegir por familiaridad y no por comparación; subestimar la convexidad de contratos inversos; ignorar el costo de funding en perpetuos.
- **Condición de reversión:** ratificación del usuario; reabrible si la due diligence de datos muestra que el subtipo elegido no tiene histórico suficiente.
- **Impacto arquitectónico:** `LiquidationModel`, `CostModel` y `ExecutionSimulator` parametrizados por especificación de contrato, no hardcodeados.
- **Pruebas necesarias:** P&L de contrato lineal e inverso contra ejemplos oficiales del venue; conciliación funding contra histórico oficial.
- **Ratificación requerida:** usuario, tras la matriz de contratos.

## D-17 — Jurisdicción declarada y verificación por venue

- **Estado:** RATIFICADA (como restricción declarada, no como asesoría legal)
- **Fecha:** 2026-07-12
- **Problema:** la elegibilidad de venues, derivados y KYC depende de la residencia.
- **Alternativas:** no registrar jurisdicción; asumir elegibilidad global; registrar y verificar por venue.
- **Evidencia:** el usuario declara residencia en México y experiencia previa de trading manual; considera viable operar desde México.
- **Decisión:** [DECISIÓN] México queda registrado como jurisdicción declarada. Toda afirmación de disponibilidad/elegibilidad/KYC/restricción por venue debe respaldarse con documentación oficial vigente y fecha de consulta; el expediente no emite asesoría legal concluyente.
- **Justificación:** separa el dato declarado (residencia) de las verificaciones factuales por venue, que cambian con el tiempo.
- **Consecuencias:** la matriz de exchanges incluye columna de aceptación de residentes mexicanos con fuente oficial y fecha; distingue disponibilidad técnica, aceptación formal, KYC y restricciones de producto.
- **Riesgos:** cambios regulatorios (México o el venue) pueden invalidar la matriz; mitigación: fechar toda verificación y repetirla antes de cada gate operativo.
- **Condición de reversión:** cambio de residencia declarado por el usuario o cambio regulatorio documentado.
- **Impacto arquitectónico:** ninguno directo en esta fase; en fases operativas, los adapters se limitan a venues verificados.
- **Pruebas necesarias:** revalidación fechada de términos de servicio antes de G7 (testnet) y G9 (revisión de producción).
- **Ratificación requerida:** ninguna adicional para el registro; el usuario decide venue en O-18.

## D-18 — Presupuesto operativo y política de libros

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-12
- **Problema:** la due diligence de datos/herramientas necesita una restricción presupuestaria explícita.
- **Alternativas:** sin presupuesto; presupuesto por proyecto; presupuesto mensual con libros aparte.
- **Evidencia:** decisión del usuario (2026-07-12): hasta 1,000 MXN mensuales para datos, herramientas o infraestructura; la compra de libros va aparte y está dispuesta a realizarse; primero muchas pruebas; sin dinero real en esta fase.
- **Decisión:** [DECISIÓN] presupuesto inicial ≤ 1,000 MXN/mes para datos/herramientas/infraestructura; libros fuera de ese tope y sujetos a solicitud específica (`bibliografia/manual_acquisition/`). Cualquier conversión a USD debe citar fuente y fecha del tipo de cambio, nunca un valor recordado.
- **Justificación:** restringe el espacio de proveedores de datos de forma verificable y evita compromisos financieros implícitos.
- **Consecuencias:** la matriz de proveedores marca cada opción como dentro/fuera de presupuesto; el plan de datos del MVP prioriza fuentes gratuitas oficiales.
- **Riesgos:** un plan gratuito puede degradar la calidad point-in-time; mitigación: auditoría cruzada de dos fuentes y registro de huecos.
- **Condición de reversión:** el usuario puede ampliar o reducir el tope; el cambio se registra aquí con fecha.
- **Impacto arquitectónico:** el pipeline de datos debe funcionar con descargas masivas gratuitas (archivos oficiales) sin depender de un plan de pago.
- **Pruebas necesarias:** verificación mensual del gasto comprometido contra el tope (proceso, no código).
- **Ratificación requerida:** ninguna adicional.

## D-19 — Dedicación, ritmo y producción condicionada

- **Estado:** RATIFICADA
- **Fecha:** 2026-07-12
- **Problema:** el roadmap necesita capacidad real y una frontera explícita hacia producción.
- **Alternativas:** proyecto sin horizonte; producción implícita; producción condicionada a gate independiente.
- **Evidencia:** decisión del usuario (2026-07-12): dedicación de tiempo completo ≈ 40 h/semana; quiere avanzar lo antes posible sin omitir validaciones bloqueantes; objetivo estratégico posterior: producción si la evidencia y la operación son sólidas.
- **Decisión:** [DECISIÓN] el roadmap se planifica para ~40 h/semana. El alcance vigente sigue siendo investigación → backtest → simulación → testnet/paper/shadow. La producción es un objetivo estratégico futuro condicionado a un gate independiente (G9/G10) con autorización humana explícita, revisión de seguridad, límites ratificados, evidencia prospectiva, procedimientos operativos, credenciales separadas y despliegue deny-by-default. El dinero real permanece PROHIBIDO en la fase actual.
- **Justificación:** registra la ambición sin abrir ninguna ruta operativa ahora; la velocidad no elimina gates.
- **Consecuencias:** `docs/core/ROADMAP.md` usa 40 h/semana como capacidad, no calendario, y define G9/G10 como compuertas duras.
- **Riesgos:** presión de velocidad contra rigor; mitigación: criterios de salida por gate no negociables.
- **Condición de reversión:** cambio de disponibilidad declarado por el usuario; la prohibición de dinero real solo se revisa en G9/G10 con mandato nuevo.
- **Impacto arquitectónico:** interfaces de ejecución siguen siendo simuladas/nulas; ninguna ruta live configurable en esta fase.
- **Pruebas necesarias:** verificación en cada gate de ausencia de credenciales/endpoints live (escaneo de secretos del validador).
- **Ratificación requerida:** ninguna adicional para el registro; G9/G10 exigirán mandato explícito nuevo.

## D-20 — Contrato del MVP: perpetuo lineal USDT-margined

- **Estado:** RATIFICADA; G1 cerrado (tag `g1-ratified`; evidencia firmada en la sección de linaje).
- **Fecha:** 2026-07-12
- **Problema:** D-16 dejó abierto el subtipo de contrato (O-20): perpetuo/vencimiento, lineal/inverso, moneda y modo de margen.
- **Alternativas:** perpetuo lineal USDT; perpetuo lineal USDC; perpetuo inverso coin-margined; futuro con vencimiento lineal; futuro con vencimiento inverso.
- **Evidencia:** matriz comparativa del paquete G1 (§5) sobre la due diligence v1.2 §1 (19 fuentes oficiales) y la verificación directa del 2026-07-12 de la cadena de datos del perpetuo USDT (klines/mark/index/premium/funding/metrics en Binance Data Vision).
- **Decisión:** [DECISIÓN] el contrato del MVP es el **perpetuo lineal USDT-margined**, con **isolated margin** para simulación/backtesting conceptual. Alternativa documentada: USDC-margined si el usuario decide reducir exposición al emisor USDT.
- **Justificación:** P&L lineal, sin roll, compatible con LONG/SHORT/FLAT, menor complejidad que los inversos, datos oficiales disponibles, trazabilidad para golden datasets y funding tratable como costo explícito de primer orden.
- **Consecuencias:** `CostModel`/`LiquidationModel`/`ExecutionSimulator` se parametrizan con specs de perp lineal USDT; los golden datasets de G3–G4 replican P&L y liquidación oficiales del venue; el funding entra al modelo de costos por intervalo oficial.
- **Riesgos:** riesgo del emisor USDT (aceptado, con alternativa USDC); funding dominante en posiciones sostenidas (escenarios de estrés en O-14); ADL/insurance fund como colas operativas.
- **Condición de reversión:** decisión explícita del usuario; el cambio a USDC es de bajo costo; el cambio a inverso/dated exige rehacer costos/liquidación y golden datasets.
- **Impacto arquitectónico:** especificación de contrato como parámetro del dominio (no hardcode); mark price como precio de liquidación en el simulador.
- **Pruebas necesarias:** P&L largo/corto contra ejemplos oficiales; conciliación de funding aplicado vs histórico oficial; liquidación evaluada con mark price y tiers.
- **Ratificación requerida:** completada por el usuario (2026-07-12); D-16 queda cerrada por esta ADR. No autoriza dinero real ni live trading.

## D-21 — Venue y datos G1: Binance condicionado, OKX fallback

- **Estado:** RATIFICADA; G1 cerrado. Condición de verificación manual Binance-MX activa.
- **Fecha:** 2026-07-12
- **Problema:** O-18 exigía venue/API/datos verificados para un residente en México dentro del presupuesto D-18.
- **Alternativas:** Binance, OKX, Bybit, Deribit, Kraken Futures, Bitget, Coinbase; proveedores de pago (Tardis/Kaiko/CoinAPI) vs datos oficiales gratuitos.
- **Evidencia:** matrices del paquete G1 (§6, §12): OKX re-verificado directo (2026-07-12) como elegible para México; testnet de Binance y Data Vision re-verificados directo; Bybit/Deribit heredados de v1.2 con fecha; Coinbase no verificable para el caso.
- **Decisión:** [DECISIÓN] **venue principal: Binance, CONDICIONADO** a la verificación manual final de elegibilidad para México (fuente oficial o sesión del usuario). **Venue alternativo: OKX.** **Regla de fallback:** si Binance no queda verificable oficialmente, OKX pasa a principal sin cambio de arquitectura. **Fuente primaria de datos:** datos oficiales gratuitos del venue (si Binance se confirma: Data Vision + endpoints oficiales). **Auditoría cruzada:** OKX/Bybit/Deribit según disponibilidad equivalente. **Tardis.dev:** opción futura post-G4/G5, no dependencia inicial.
- **Justificación:** única cadena de datos completa y gratuita verificada de primera mano; testnet documentado idéntico al live; fallback verificado que elimina el punto único de fallo regulatorio.
- **Consecuencias:** G3 descarga de la fuente primaria con checksums y auditoría cruzada; el `ExchangeAdapter` (G7) nace contra el testnet del venue confirmado; las velas OHLCV no habilitan scalping (requeriría trades/L2/latencia/presupuesto adicional).
- **Riesgos:** elegibilidad formal de Binance pendiente (mitigada por fallback); cambios de términos/fees (revalidación fechada antes de G7/G9); calidad point-in-time de datos gratuitos (checksums + cruce independiente).
- **Condición de reversión:** activación automática del fallback si la verificación falla; cualquier otro cambio de venue exige nueva ratificación.
- **Impacto arquitectónico:** puertos de datos/ejecución neutrales al venue; specs por contrato parametrizadas.
- **Pruebas necesarias:** verificación de checksums de descargas; cruce Data Vision vs API REST; comparación con muestras independientes; revalidación fechada de términos antes de G7.
- **Ratificación requerida:** completada por el usuario (2026-07-12). **Ningún venue queda aprobado para live trading**; alcance: datos históricos y futuro testnet.

## D-22 — Frecuencia del MVP: 4h primaria, daily secundaria

- **Estado:** RATIFICADA; G1 cerrado.
- **Fecha:** 2026-07-12
- **Problema:** O-09 exigía elegir frecuencia ex ante (por datos/costos/operación), sin optimizarla sobre el histórico que después evaluará la estrategia.
- **Alternativas:** daily, 4h, 1h, 15m, 5m, event-based/scalping.
- **Evidencia:** matriz G1 consolidada en `docs/theory/DOMAIN_MODEL.md` y `docs/specs/DATA_CONTRACT.md`: 4h/daily son compatibles con el plan $0 y 4h se alinea en UTC con eventos de funding separados.
- **Decisión:** [DECISIÓN] **frecuencia primaria del MVP: 4h; secundaria de control: daily.** Excluidas del MVP: 1h, 15m, 5m y scalping/event-based. **Scalping solo reabrible en v2** con: datos propios de trades/L2 ≥3–6 meses, presupuesto ampliado, simulación de microestructura realista, G5 cerrado y nueva ratificación humana.
- **Justificación:** balance entre potencia estadística, costos modelables con OHLCV+funding, realismo de fills, alineación con funding y capacidad operativa de 40 h/semana con revisión humana.
- **Consecuencias:** el pipeline de G3 descarga klines 4h/1d (+funding/mark/index/metrics); la señal debe sobrevivir en ambas frecuencias como control de robustez; sin infraestructura 24/7 en el MVP.
- **Riesgos:** menor número de observaciones que intradía fino (mitigado con historia larga y panel si O-08 lo admite); tentación de bajar de frecuencia tras ver resultados (bloqueada: requeriría nueva ratificación y cuenta como trials).
- **Condición de reversión:** nueva ratificación humana; bajar a 1h exige incorporar trades tick y recalibrar costos (condición del paquete §10).
- **Impacto arquitectónico:** reloj de simulación en barras de 4h con eventos de funding en timestamps oficiales; contratos temporales de G3 definidos a 4h/1d.
- **Pruebas necesarias:** alineación exacta de barras 4h con intervalos de funding del venue; no-anticipación en el remuestreo diario; golden datasets en ambas frecuencias.
- **Ratificación requerida:** completada por el usuario (2026-07-12).

## D-23 — Familia primaria G2: TSMOM de precio

- **Estado:** RATIFICADA; resuelve O-06; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** G2 debía elegir una sola familia primaria antes de observar resultados y separar señal de costos contractuales.
- **Alternativas:** TSMOM/seguimiento de tendencia; breakout; reversión; funding/carry; indicadores combinados; ML/DL; L2; sentiment; foundation models.
- **Evidencia:** propuesta íntegra en `../gates/g2/G2_PREREGISTRATION_TEMPLATE.md` v0.3-draft, límites de transferencia del paquete G2 y declaración humana en `../gates/g2/ratifications/G2_RATIFICATION_2026-07-15.md`.
- **Decisión:** [DECISIÓN] la única familia primaria v1.0 es TSMOM de precio LONG/SHORT/FLAT. Funding es cashflow contractual observado, no feature ni señal primaria; las demás familias quedan fuera de v1.0.
- **Justificación:** reduce grados de libertad y conserva una hipótesis simple, causalmente auditable y falsable.
- **Consecuencias:** `StrategyCandidate` usa únicamente cierres point-in-time; volatilidad solo pondera y funding solo entra al ledger de costos.
- **Riesgos:** la evidencia histórica puede no transferir a perpetuos cripto ni persistir; un resultado negativo o inconcluso se conserva.
- **Condición de reversión:** nueva preinscripción y ADR ratificado antes de observar otro resultado; cualquier familia adicional consume selección nueva.
- **Impacto arquitectónico:** separación obligatoria entre señal de precio, `PositionSizer` y `CostModel`.
- **Pruebas necesarias:** lags, estados LONG/SHORT/FLAT, invariancia por prefijo y separación señal/funding.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-24 — Hipótesis y falsación G2

- **Estado:** RATIFICADA; resuelve O-07; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** la hipótesis, el horizonte, la banda y la regla de falsación debían fijarse antes de medir desempeño.
- **Alternativas:** horizontes o parámetros abiertos; señal binaria sin banda; múltiples objetivos; especificación única 90/30 con resultado trivalente.
- **Evidencia:** contrato operacional íntegro de §§4/7/9 de la preinscripción v0.3-draft y registro humano G2.
- **Decisión:** [DECISIÓN] usar retorno logarítmico de precio estrictamente rezagado de 90 días, banda `b(i,t)` por símbolo, estados LONG/SHORT/FLAT, ponderación inversa a volatilidad y evaluación en bloques de 30 días. `delta_k` es el umbral de relevancia del portafolio, no un costo que se reste dos veces. La clasificación es POSITIVO/NEGATIVO/INCONCLUSO según D-27.
- **Justificación:** fija ex ante una afirmación falsable y evita optimizar horizontes, banda o sizing sobre resultados.
- **Consecuencias:** cambiar 90/30, fórmula, banda, ponderación o clasificación es un cambio material.
- **Riesgos:** baja potencia, estimación imperfecta de fricción y no estacionariedad pueden producir INCONCLUSO.
- **Condición de reversión:** nueva versión ratificada y holdout nuevo/prospectivo antes de ejecutar una especificación distinta.
- **Impacto arquitectónico:** feature, reloj, decisión, sizing y P&L deben conservar provenance y disponibilidad temporal.
- **Pruebas necesarias:** no anticipación, close→barra siguiente, fórmula de `b(i,t)`, `delta_k` y clasificación conjunta.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-25 — Universo point-in-time G2

- **Estado:** RATIFICADA; resuelve O-08; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** un universo elegido retrospectivamente introduciría sesgo de selección y supervivencia.
- **Alternativas:** BTCUSDT solo; BTCUSDT+ETHUSDT; panel amplio; selección dinámica por desempeño.
- **Evidencia:** reglas completas de inclusión/exclusión/listing/delisting en §5 de la preinscripción v0.3-draft y registro humano G2.
- **Decisión:** [DECISIÓN] el conjunto candidato v1.0 es BTCUSDT+ETHUSDT, perpetuos lineales USDT del venue activo según D-21, reconstruido point-in-time con mapping trazado si se activa OKX. No se añaden símbolos y no se imputan historias faltantes.
- **Justificación:** un conjunto fijo pequeño permite auditar elegibilidad, disponibilidad, costos y supervivencia sin seleccionar sobre retornos futuros.
- **Consecuencias:** snapshots por `decision_time`, warm-up de 90 días y reglas de completitud/liquidez/provenance determinan peso cero o invalidez según la causa.
- **Riesgos:** cobertura insuficiente, mapping imperfecto y dependencia de pocos activos reducen potencia y generalización.
- **Condición de reversión:** nueva preinscripción y ADR antes de ampliar, reducir o sustituir el conjunto candidato.
- **Impacto arquitectónico:** `UniverseSelector` debe ser point-in-time, neutral al venue y emitir razones auditables de elegibilidad.
- **Pruebas necesarias:** listing/delisting, warm-up, missingness, mutación de retornos/volumen futuros y fallback Binance/OKX.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; D-21 mantiene Binance condicionado y fallback OKX.

## D-26 — Benchmarks y controles G2

- **Estado:** RATIFICADA; resuelve O-10; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** la comparación debía controlar beta, asignación, banda y sincronización sin introducir variantes seleccionables.
- **Alternativas:** solo cash; buy-and-hold único; equal-weight; conjunto cerrado con sizing y costos comparables.
- **Evidencia:** §8 de la preinscripción v0.3-draft, paquete G2 y registro humano G2.
- **Decisión:** [DECISIÓN] reportar FLAT/cash, LONG permanente por activo, portafolio LONG BTC+ETH, señal `sign(r90)` sin banda y control negativo determinista. La señal sin banda conserva idéntico universo, reloj, `sigma30`, ponderación inversa a volatilidad, normalización bruta, costos y elegibilidad; no se añade equal-weight.
- **Justificación:** aísla el efecto de la banda y evita comparaciones con exposiciones o sizing incompatibles.
- **Consecuencias:** cada benchmark paga sus fees y funding efectivos y reporta exposición y turnover; la seed del control es única y determinista.
- **Riesgos:** cash con retorno cero no representa costo de oportunidad; los controles no prueban causalidad ni rentabilidad futura.
- **Condición de reversión:** nueva preinscripción/ADR antes de añadir o cambiar benchmarks seleccionables.
- **Impacto arquitectónico:** el motor de evaluación comparte universo, reloj, sizing y ledger entre candidato y controles.
- **Pruebas necesarias:** igualdad de configuración salvo banda, seed reproducible, costos por trayectoria y ausencia de seed shopping.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-27 — Objetivo, bootstrap y clasificación G2

- **Estado:** RATIFICADA; resuelve O-11; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** G2 necesitaba fijar el estimando neto, la incertidumbre, la relevancia económica y los resultados posibles antes del test.
- **Alternativas:** métricas múltiples sin jerarquía; media directa 4h; umbral solo estadístico; contrato único neto a 30 días con clasificación trivalente.
- **Evidencia:** contrato bootstrap y umbrales completos de §9 de la preinscripción v0.3-draft y registro humano G2.
- **Decisión:** [DECISIÓN] el objetivo es la media aritmética de retornos simples netos de portafolio en bloques no solapados de 30 días. La incertidumbre usa moving-block bootstrap de retornos netos 4h con bloques de 180, composición geométrica a 30 días y 10 000 réplicas. POSITIVO exige límite inferior base `>0`, media observada `>=media(delta_k)` y media adversa `>0`; NEGATIVO exige únicamente límite superior base `<=0`; lo demás es INCONCLUSO.
- **Justificación:** alinea estimando, remuestreo y relevancia económica y evita convertir un fallo adverso aislado en evidencia negativa.
- **Consecuencias:** se requieren al menos 12 bloques completos; stress es diagnóstico; DSR/PBO/SPA no son gate con `N=1`.
- **Riesgos:** pocos bloques, dependencia serial o provenance insuficiente pueden impedir una conclusión.
- **Condición de reversión:** nueva preinscripción/ADR antes de modificar estimando, bootstrap, percentiles o reglas de clasificación.
- **Impacto arquitectónico:** `MetricEngine` y reporting deben componer 30 días dentro de cada réplica y conservar todos los resultados trivalentes.
- **Pruebas necesarias:** oracle de composición, longitud/truncado, seed, prohibición de media directa 4h y límites POSITIVO/NEGATIVO.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-28 — Partición temporal y test bloqueado G2

- **Estado:** RATIFICADA; resuelve O-12; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** reutilizar o inspeccionar el holdout destruiría su función confirmatoria.
- **Alternativas:** random split; múltiples aperturas; partición cronológica sin control; 60/20/20 con test bloqueado y una apertura humana.
- **Evidencia:** §10 de la preinscripción v0.3-draft, disciplina temporal del paquete G2 y registro humano G2.
- **Decisión:** [DECISIÓN] después del warm-up común se usa partición cronológica 60 % development, 20 % validation y 20 % test; validation es expanding con purga/embargo según label 30d. El test permanece inaccesible hasta G6 y solo puede abrirse una vez mediante acto humano con timestamp y log.
- **Justificación:** preserva orden temporal y separa desarrollo, validación y confirmación.
- **Consecuencias:** un cambio material tras abrir convierte v1 en exploratorio y exige preinscripción v2 con holdout nuevo/prospectivo.
- **Riesgos:** un solo holdout puede tener baja potencia o representar un régimen particular.
- **Condición de reversión:** solo una preinscripción posterior ratificada con un holdout no contaminado.
- **Impacto arquitectónico:** ACL/estado deny-by-default para test, calendarios point-in-time y logs de apertura append-only.
- **Pruebas necesarias:** fronteras 60/20/20, warm-up fuera de score, purga/embargo, bloqueo y apertura única.
- **Ratificación requerida:** completada por el usuario; esta ratificación no abre el test final.

## D-29 — Presupuesto y taxonomía de ensayos G2

- **Estado:** RATIFICADA; resuelve O-13; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** la multiplicidad real no puede auditarse sin un presupuesto y un registro previo de cada intento.
- **Alternativas:** trials no acotados; grid; varios candidatos; exactamente un trial de selección con robustez y controles no seleccionables.
- **Evidencia:** §11 de la preinscripción v0.3-draft, literatura de multiplicidad trazada en el paquete y registro humano G2.
- **Decisión:** [DECISIÓN] v1.0 dispone exactamente de un `selection_trial`. Base/adverso/stress, subperiodos, activos y daily son `mandatory_robustness`; el control determinista es `control_replica`; reintentos técnicos solo conservan esa categoría si no exponen desempeño utilizable ni cambian entradas lógicas.
- **Justificación:** limita grados de libertad y hace visible todo intento, fallo, resultado negativo o inconcluso.
- **Consecuencias:** `TrialRegistry` es append-only; exceder el presupuesto detiene selección y exige nueva ratificación/preinscripción.
- **Riesgos:** errores mal clasificados o ejecución informal pueden ocultar multiplicidad.
- **Condición de reversión:** nueva versión ratificada antes de reservar otro trial de selección.
- **Impacto arquitectónico:** cada corrida futura requiere `trial_id`, categoría, hashes, seed, autorización, estado y artifacts antes de computar.
- **Pruebas necesarias:** taxonomía cerrada, append-only, detección de huecos y rechazo de un segundo `selection_trial`.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-30 — Costos point-in-time y fallback conservador G2

- **Estado:** RATIFICADA; resuelve O-14; congelada en G2 v1.0.
- **Fecha:** 2026-07-14 (acto registrado 2026-07-15T04:56:30Z).
- **Problema:** el desempeño bruto no informa viabilidad y una reconstrucción optimista de fees/funding/shortfall sesgaría el resultado.
- **Alternativas:** costo cero; maker/rebates; tarifa actual aplicada al pasado; schedules mezclados; modelo point-in-time con un único fallback conservador.
- **Evidencia:** §12 de la preinscripción v0.3-draft, `../specs/COST_AND_FUNDING_MODEL.md`, documentación oficial mutable exigida por D-21 y registro humano G2.
- **Decisión:** [DECISIÓN] aplicar fees taker, funding por timestamp/signo, filtros de contrato y shortfall point-in-time en escenarios base/adverso/stress. El único fallback de tarifa es `CONSERVATIVE_FEE_BACKFILL`: mayor taker no-VIP oficialmente documentada del mismo venue/producto, con provenance; nunca se mezclan schedules Binance/OKX. Si afecta más de 20 % del turnover del tramo, el resultado es INCONCLUSO; ausencia total de documentación oficial invalida el neto.
- **Justificación:** impide tarifas retrospectivas favorables y separa costo efectivo, banda `b(i,t)` y relevancia `delta_k` sin doble conteo.
- **Consecuencias:** cada fill conserva fee/funding/shortfall, snapshot y etiqueta; capacidad fuera de calibración invalida P&L neto.
- **Riesgos:** cobertura histórica incompleta, L1 insuficiente y cambios de venue pueden producir tramos inválidos o inconclusos.
- **Condición de reversión:** nueva preinscripción/ADR antes de cambiar fallback, cuantiles, capacidad o composición de escenarios.
- **Impacto arquitectónico:** `CostModel` y `Ledger` deben conciliar bruto→neto por componente y fallar cerrados ante provenance/capacidad insuficiente.
- **Pruebas necesarias:** signos/timestamps de funding, no doble conteo, cuantiles congelados, trazabilidad del fallback y aislamiento por venue.
- **Ratificación requerida:** completada por el usuario sin observar resultados, backtests ni señales; no constituye freeze ni autorización G3.

## D-31 — Capital hipotético y unidad de exposición G4

- **Estado:** RATIFICADA; resuelve O-15; perfil G4 v1.0.
- **Fecha:** 2026-07-15.
- **Problema:** el motor mecánico requiere moneda contable, capital hipotético y una convención de exposición antes de redondear qty, margen y costos.
- **Alternativas:** capital no fijado; capital derivado de resultados; capital y unidad versionados ex ante.
- **Evidencia:** acto humano G4 en `../gates/g4/authorizations/G4_AUTHORIZATION_2026-07-15.md`; D-20 y specs point-in-time gobiernan unidades contractuales. No es evidencia de capital real ni de alpha.
- **Decisión:** [DECISIÓN] capital exclusivamente simulado de **10,000 USDT**, con `wallet_balance` inicial 10,000 USDT, sin posiciones, P&L, cashflows pendientes, depósitos/retiros posteriores, rendimiento de colateral, intereses ni préstamos. Una unidad bruta equivale a nocional igual a 100 % de la equity reconciliada inmediatamente anterior a la decisión. `target_qty=target_notional/(executable_price×contract_multiplier)`; qty se redondea hacia cero, aplica step point-in-time, precio adverso al tick y valida min qty/notional sin aumentar exposición para alcanzar mínimos.
- **Justificación:** fija unidades antes de cualquier fixture y separa simulación de capacidad financiera del usuario.
- **Consecuencias:** resultados G4 se expresan en USDT y unidades normalizadas; cambiar capital exige nueva decisión/config y nunca puede optimizarse según resultados.
- **Riesgos:** mínimos contractuales pueden vetar una intención; el capital simulado no demuestra viabilidad real.
- **Condición de reversión:** ADR humano nuevo y versión de perfil distinta, antes de usar resultados afectados.
- **Impacto arquitectónico:** `PositionSizer`, Ledger y manifest consumen capital/config inmutables; no existe depósito real.
- **Pruebas necesarias:** qty/tick/step/minimums, escala USDT/unidades, capital inmutable y rechazo de aumento por min notional.
- **Ratificación requerida:** completada por el usuario en el mandato G4; no autoriza depósitos, cuentas, testnet ni dinero real.

## D-32 — Límites de exposición, margen y drawdown G4

- **Estado:** RATIFICADA; resuelve O-16; perfil simulado v1.0.
- **Fecha:** 2026-07-15.
- **Problema:** G4 necesita límites numéricos de riesgo verificables sin que la señal pueda amplificar exposición.
- **Alternativas:** leverage objetivo; crédito por diversificación; límites externos conservadores y monotónicos.
- **Evidencia:** acto humano G4, D-03/D-07/D-20 y mecánica de `RISK_POLICY.md`; los valores son tolerancias humanas, no inferencias de desempeño.
- **Decisión:** [DECISIÓN] objetivo y hard gross, hard absolute net, hard per-symbol y suma absoluta BTC+ETH son **1.00× equity**; correlación de stress BTC/ETH=1 y sin crédito de diversificación. Effective exposure leverage=`gross_notional/reconciled_equity` con hard max 1.00×. El isolated margin leverage setting es 2.00× y nunca autoriza nocional >1.00× equity; isolated conceptual, sin cross ni pérdidas compartidas. Tras una orden: free collateral≥25 % equity, maintenance coverage=`equity/maintenance_requirement`≥4.0 y liquidation distance respecto de mark≥25 %, incluyendo fees estimadas y funding adverso conocido. El motor reduce qty hacia cero y veta si ninguna cantidad cumple. Drawdown desde equity reconciliada: `<10 %→1.00×`; `[10,15) %→0.75×`; `[15,20) %→0.50×`; `≥20 %→0`, `PAUSED`, intención de salida y rearme humano. RiskEngine solo reduce/veta, nunca cambia signo ni amplifica; sin pyramiding, averaging down discrecional, Kelly operativo o martingale.
- **Justificación:** separa exposure leverage de margin setting y fija buffers simultáneos antes de cualquier resultado.
- **Consecuencias:** faltantes/stale de spec, tier, costo, mark o funding crítico vetan; receipts favorables no amplían riesgo; escenarios base/adverse/stress permanecen separados.
- **Riesgos:** el modelo venue-agnostic no reproduce ADL ni partial liquidation sin snapshot; un límite conservador puede rechazar fixtures válidos contractualmente.
- **Condición de reversión:** ADR humano nuevo y nueva versión del perfil; G7/G9 requieren ratificación propia.
- **Impacto arquitectónico:** `RiskEngine` consume snapshot reconciliado e inmutable, aplica caps antes de margin/liquidation check y conserva motivos de recorte/veto.
- **Pruebas necesarias:** `abs(output)≤abs(input)`, límites simultáneos, boundaries 9.99/10/15/20 %, buffers, correlación uno, rounding y missing/stale.
- **Ratificación requerida:** completada por el usuario para investigación simulada; no es política de testnet/producción.

## D-33 — Fallos, pausa, kill switch y recuperación G4

- **Estado:** RATIFICADA; resuelve O-17; máquina G4 v1.0.
- **Fecha:** 2026-07-15.
- **Problema:** idempotencia y recuperación requieren distinguir warnings no críticos, pausa de riesgo y fallos que invalidan la corrida.
- **Alternativas:** reintento silencioso; estado binario; máquina cerrada con evidencia append-only.
- **Evidencia:** acto humano G4 y principios D-02/D-07; es una decisión operativa, no conclusión bibliográfica.
- **Decisión:** [DECISIÓN] estados mínimos `READY`, `RUNNING`, `DEGRADED`, `PAUSED`, `FAILED_CLOSED`, `COMPLETED`. `DEGRADED` solo admite metadata opcional/evidencia secundaria que no afecta datos, specs, costos, mark, margen o ledger y registra causa. `PAUSED/NO_NEW_RISK` bloquea nueva exposición ante stale/missing bar/mark/spec/tier/costo/funding, fill ambiguo, artifact incompleto, distancia insuficiente, drawdown≥20 % o límite; una intención de salida nunca presume fill. `FAILED_CLOSED` detiene y conserva registry/artefactos ante gate/hash/manifest inválido, mezcla de venue, desorden/time travel, duplicado, ledger/equity no conciliable, Decimal inválido, modelo imposible/no soportado presentado como válido, determinismo roto, traversal, secreto/endpoint privado, dato real, G5/validation/test final o cualquier invariant breach. Kill switch bloquea nuevas intenciones y puede emitir `EXIT_INTENT`, sin mutar posición ni borrar eventos. Rearme requiere causa documentada, corrección, verificación, acto humano, nueva entrada TrialRegistry y nueva ejecución/`technical_retry`; nunca es automático por tiempo.
- **Justificación:** los errores críticos no pueden degradarse a warning ni devolver resultados parciales válidos.
- **Consecuencias:** fallos conservan hash chain y exposición no resuelta; una posición solo es FLAT tras fill y reconciliación.
- **Riesgos:** fail-closed puede abortar más corridas mecánicas; se acepta frente a continuidad silenciosa.
- **Condición de reversión:** ADR humano nuevo con nueva taxonomía; el error original nunca se elimina.
- **Impacto arquitectónico:** `Gatekeeper`, `SimulationClock`, EventLog, Ledger, TrialRegistry y artefactos comparten errores tipados y transiciones explícitas.
- **Pruebas necesarias:** fault injection de cada clase crítica, kill switch sin fill, rearme sin autoridad, technical retry, truncamiento, atomicidad y preservación del error.
- **Ratificación requerida:** completada por el usuario en el mandato G4; no autoriza testnet/live.

## D-34 — Shortfall fijo y perfil continuo de investigación v2

- **Estado:** RATIFICADA; resuelve O-21; v2.0 frozen preservada y fallida en auditoría independiente.
- **Fecha:** 2026-07-16.
- **Problema:** v1 no pudo ejecutar su contrato de costos/specs point-in-time; una v2 separada requiere un único supuesto de shortfall fijado antes de observar resultados y sin simular precisión de venue inexistente.
- **Alternativas:** 2/5/10 bps; 3/6/12 bps; 5/10/20 bps; diferenciación por símbolo; mantener v1 no ejecutable.
- **Evidencia:** paquete `../gates/g2/candidates/v2/G2_V2_SHORTFALL_DECISION_PACKET.md`, límites de transferencia allí declarados y acto USER versionado en `../gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md`.
- **Decisión:** [DECISIÓN] para `research_continuous_v2`, implementation shortfall one-way es exactamente base `0.0003`, adverse `0.0006` y stress `0.0012`, idéntico para BTCUSDT/ETHUSDT y aplicado solo al precio de fill. Fee taker `0.0005` por lado y funding G3 exact-once son componentes separados. Quantity/notional usan `Decimal` continuo; tick/step/minQty/minNotional/rounding exactos se difieren a G7 testnet. Estrategia, universo, frecuencia, r90, sigma30, inverse-vol, benchmark, split, clasificación y N=1 no cambian.
- **Justificación:** fija ex ante una escalera única, trazable y adversa sin seleccionar por resultados ni presentar una reconstrucción histórica exacta que la evidencia disponible no soporta.
- **Consecuencias:** v2.0 puede ratificarse y congelarse; permanece no ejecutable hasta auditoría independiente posterior y autorización USER separada del trial. V1 conserva su frozen, cierre y N=1.
- **Riesgos:** valores fijos no modelan régimen, participación, diferencias por símbolo ni venue exactness; pueden sobre/subestimar fricción y no son percentiles calibrados.
- **Condición de reversión:** ADR humano nuevo y versión de protocolo nueva antes de cualquier resultado; v2.0 frozen no se edita.
- **Impacto arquitectónico:** config final y `CostModel` separan shortfall de fee/funding; guards exigen hash frozen, auditoría independiente y autorización del trial; G7 conserva specs reales.
- **Pruebas necesarias:** hashes draft/final/frozen; schema de ratificación; fee/shortfall/funding exact-once; ausencia de doble conteo; Decimal continuo; invariantes v1/estrategia/N=1; ocho acciones fail-closed.
- **Ratificación requerida:** completada por el USER sin observar resultados económicos; no autoriza pretrial freeze G5, trial, validation/test, G6, testnet ni live.

## D-35 — Transición v2.0 fallida a v2.1 causal y ejecutable

- **Estado:** RATIFICADA por mandato USER; gobierna exclusivamente v2.1.
- **Fecha:** 2026-07-16.
- **Problema:** la auditoría independiente de v2.0 registró ocho BLOCKER y cuatro MATERIAL: objetivo contradictorio, mark no ratificado, fill anticipado, funding no event-driven, fuga física de particiones, READY falsificable, ausencia de runner/writer y cartera continua multisímbolo incompleta, además de escenarios funding, guard, hashes y evidencia insuficientes.
- **Alternativas:** abandonar G5 con N=1 intacto; editar v2.0 frozen; usar `mark=last`; adquirir otra serie y cambiar G3; crear una versión gobernada v2.1 que preserve v1/v2.0 y use únicamente semánticas deterministas autorizadas.
- **Evidencia:** `../audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md`, mandato USER SHA-256 `1939c0565a934135f4139f48be2d854f677aa0b4b83479cd2cf8eb90470f5057`, D-23…D-34 y contratos G3/G4.
- **Decisión:** [DECISIÓN] v2.1 conserva estrategia, universo, frecuencias, r90, sigma30, inverse-vol, banda, benchmarks, split, D-27, N=1 y costos D-34. `decision_time=bar.available_time`; el reference price es el close del primer evento de barra cuyo `event_time>decision_time`; el fill ocurre no antes de su disponibilidad y solo incorpora shortfall. Features usan únicamente barras cerradas con `available_time<=decision_time`. Mark-to-market y liquidación usan el último `mark_price` no nulo del `funding_settlement` G3 con `event_time<=valuation_time`; no existe proxy `mark=last`. Sin mark causal, el intervalo es no evaluable, bloquea riesgo nuevo y nunca se convierte en FLAT favorable.
- **Decisión de funding:** cada settlement G3 es evento independiente exact-once sobre la posición inmediatamente anterior; base/adverse/stress comparten la misma secuencia/rates/marks y solo cambia shortfall. No existen receipt floors, p90/p99 ni funding stress en v2.1.
- **Decisión de cartera/riesgo:** BTCUSDT y ETHUSDT comparten reloj global estable, ledger por símbolo y equity/margen agregados. Quantity/notional son `Decimal` continuos, gross emitido por riesgo no supera 1× equity y no existe rounding/spec histórica. El perfil conceptual usa isolated setting 2×; sin inventar tiers, maintenance de investigación es cero y liquidación total se activa cuando `isolated_equity=abs(qty)·entry/2+UPnL(mark)<=0`, con el primer evento ejecutable posterior y shortfall stress. No se afirma réplica contractual de venue.
- **Decisión de seguridad:** el loader económico solo abre el bundle sellado `0057d85…`, cuya allowlist incluye warmup/development y eligibility listing/delisting; el runtime no reconstruye desde G3. Cada acceso queda persistido hash-chained y se rechazan traversal/reparse/cambios de identidad. State machine y TrialRegistry son un único `control.json` atómico; reserva+`N1_RESERVED` y resultado+`TRIAL_EXECUTED` no pueden divergir. `COMPLETED` requiere los ocho artefactos exactos, las 42 réplicas, coherencia de conteos/accesos y reclasificación D-27 independiente. Ningún booleano/string READY es aceptado. Se permite como máximo un `technical_retry` del mismo `trial_id`, exclusivamente por `TechnicalFailure` de I/O del result store posterior a verificar inputs, sin salida económica, mismo commit/hashes y ausencia de bundle; el claim se limpia incluso si falla su fsync inicial.
- **Decisión D-25/D-26/D-27 ejecutable:** nocional por símbolo≤`0.0001×` mediana daily quote-volume estrictamente rezagada; el control negativo permuta pesos target primarios solo en ≥2 bloques 30d completos con offset `1 + int(SHA256(seed exacta)) mod (B-1)`, sin wrapper/sufijo; retornos/bootstrap conservan timestamps y nunca cruzan gaps.
- **Objetivo:** D-27 es la única autoridad: media aritmética del retorno simple neto de portafolio en bloques no solapados de 30 días frente a FLAT=0. El benchmark sin banda es control, no estimando alternativo.
- **Justificación:** corrige ejecutabilidad y trazabilidad sin editar frozen previos, observar resultados para elegir parámetros ni introducir una serie mark o specs no presentes en G3.
- **Consecuencias:** cuatro auditorías independientes v2.1 dieron FAIL antes de N=1. Sus hallazgos requieren corrección, nuevo freeze/hash y otra auditoría fresh/read-only cero BLOCKER/MATERIAL antes de pretrial/reserva. Validation, test final, G6, testnet, live y dinero real permanecen bloqueados.
- **Riesgos:** G3 solo contiene mark no nulo al final de development; los intervalos anteriores son no evaluables y pueden forzar INCONCLUSIVE por menos de 12 bloques. Mark de settlement es más esporádico que mark bars; el perfil conceptual no modela tiers/ADL/liquidation fee ni exactitud de venue.
- **Condición de reversión:** nueva ADR y versión antes de cualquier cambio económico; v1 y v2.0 son inmutables. El freeze preliminar v2.1 se reemplaza solo para resolver hallazgos pre-trial sin cambiar economía; la versión re-auditada queda inmutable.
- **Impacto arquitectónico:** `g5eval/v2_1/`, configs/schemas v2.1, state machine, input bundle físico, runner, registry y result writer únicos.
- **Pruebas necesarias:** prefix/future invariance, fill estrictamente posterior, sentinels validation/test, funding sin intents/exact-once, Decimal/equity, multisímbolo, event order, benchmark parity, READY falso, segunda reserva/ejecución, hashes corruptos, source mismatch, writer atómico y transiciones sin saltos.
- **Ratificación requerida:** completada por el USER sin observar resultados v2.1 mediante el mandato de cierre definitivo; incluye freeze/auditoría/pretrial/reserva/una ejecución/cierre, condicionados a auditoría pretrial PASS.

## D-36 — Ratificación y freeze del preregistro G6

- **Estado:** RATIFICADA; resuelve O-22.
- **Fecha:** 2026-07-16.
- **Problema:** G5 cerró INCONCLUSIVE válido con N=1 consumido; G6 necesitaba un contrato preregistrado antes de cualquier implementación o apertura.
- **Alternativas:** dejar G6 en borrador; rediseñar el gate; abandonar tras el INCONCLUSIVE.
- **Evidencia:** `../gates/g6/G6_PREREGISTRATION_DRAFT.md`, cierre G5 y acto USER en `../gates/g6/ratifications/G6_RATIFICATION_2026-07-16.md`.
- **Decisión:** [DECISIÓN] el preregistro G6 (18 puntos: fase A de evaluabilidad no económica, diagnósticos en validation, apertura única del test D-28, herencia por hash de v2.1) se ratifica y congela como `docs/gates/g6/frozen/G6_PREREGISTRATION_v1.0.md` con manifest SHA-256 y cadena draft→ratified→frozen.
- **Justificación:** fija el contrato ex ante, sin observar datos nuevos ni resultados, preservando la apertura única del test.
- **Consecuencias:** solo procede auditoría independiente del freeze G6; nada económico queda autorizado; el motor G6 no existe todavía.
- **Riesgos:** la cobertura causal de mark puede forzar NON_EVALUABLE; el contrato lo acepta como cierre válido.
- **Condición de reversión:** nueva versión de protocolo G6 con ADR humano y re-freeze; el frozen v1.0 es inmutable.
- **Impacto arquitectónico:** futuro `g6eval/` (no implementado), configs/schemas g6, transición y status machine-readable.
- **Pruebas necesarias:** reproducibilidad de hashes frozen/config/ratificación; cadena de transiciones; invariantes de status; futuras pruebas del mapa G6 (planned).
- **Ratificación requerida:** completada por el USER 2026-07-16 sin observar resultados; no autoriza implementación, ejecución ni aperturas.

## D-37 — Presupuestos experimentales G6

- **Estado:** RATIFICADA; resuelve O-23.
- **Fecha:** 2026-07-16.
- **Problema:** G6 requiere presupuestos propios sin reutilizar el N=1 consumido de G5.
- **Alternativas:** presupuesto único combinado; presupuestos >1; sin límite explícito.
- **Evidencia:** acto USER 2026-07-16; cierre G5 con `budget_remaining=0`.
- **Decisión:** [DECISIÓN] `validation_budget=1` y `test_opening_budget=1`, independientes entre sí y del N=1 de G5; cada consumo exige acto humano previo y registro atómico; en esta tarea nada se reserva ni consume (`remaining=1`, `reserved=false` en ambos).
- **Justificación:** un intento por partición elimina selección adaptativa y preserva la apertura única del test.
- **Consecuencias:** cualquier segundo intento exige nueva versión de protocolo, ADR y auditoría.
- **Riesgos:** un fallo técnico podría costar el único intento; la política de retry técnico deberá preregistrarse en la implementación antes de consumir.
- **Condición de reversión:** ADR humano nuevo; los presupuestos no se amplían tras observar resultados.
- **Impacto arquitectónico:** futuro registry G6 atómico con budgets separados (no implementado).
- **Pruebas necesarias:** budgets atómicos single-use; segunda reserva rechazada; binding acto humano→consumo (planned).
- **Ratificación requerida:** completada por el USER 2026-07-16; no reserva ni consume.

## D-38 — Procedencia causal de la cobertura de mark

- **Estado:** RATIFICADA; resuelve O-24.
- **Fecha:** 2026-07-16.
- **Problema:** el INCONCLUSIVE de G5 provino de `causal_mark_unavailable`; existía tentación de proxies o reconstrucciones.
- **Alternativas:** `mark=last` como proxy; backfill sintético; reconstrucción favorable; aceptar solo datos causales.
- **Evidencia:** auditoría post-resultado G5 (`causal_mark_unavailable=7856`) y acto USER 2026-07-16.
- **Decisión:** [DECISIÓN] la cobertura de mark solo puede provenir de datos causales point-in-time con procedencia verificable y hash congelado. Quedan prohibidos proxies, `mark=last`, backfills sintéticos y reconstrucciones favorables. Si la cobertura no permite evaluar el protocolo, G6 cierra `NON_EVALUABLE` sin abrir test.
- **Justificación:** preserva la honestidad causal que motivó D-35 y evita convertir un límite de datos en resultado favorable.
- **Consecuencias:** una eventual densificación de mark exigiría adquisición G3 nueva con linaje propio, sin tocar frozen previos.
- **Riesgos:** puede no existir fuente causal suficiente; NON_EVALUABLE es entonces el cierre correcto.
- **Condición de reversión:** ADR humano nuevo; la prohibición de proxies es invariante.
- **Impacto arquitectónico:** futura fase A de `g6eval/evaluability.py` (no implementada).
- **Pruebas necesarias:** rechazo fail-closed de marks sin procedencia/hash; proyección de bloques sin retornos (planned).
- **Ratificación requerida:** completada por el USER 2026-07-16.

## D-39 — Condiciones de la apertura única del test

- **Estado:** RATIFICADA; resuelve O-25.
- **Fecha:** 2026-07-16.
- **Problema:** D-28 permite una sola apertura del test; había que fijar ex ante sus precondiciones.
- **Alternativas:** abrir test tras cualquier resultado de validation; abrirlo sin auditoría; exigir POSITIVE auditado.
- **Evidencia:** D-28, preregistro G6 §8 y acto USER 2026-07-16.
- **Decisión:** [DECISIÓN] el test reservado solo puede abrirse si validation demuestra previamente: ≥12 bloques 30d completos evaluables; mismas reglas causales, costos, funding, riesgo y elegibilidad congeladas; cero acceso anticipado al test; cero tuning adaptativo; y auditoría independiente con BLOCKER=0 y MATERIAL=0.
- **Justificación:** la apertura es irreversible; solo evidencia POSITIVE auditada la justifica.
- **Consecuencias:** FAIL/INCONCLUSIVE/NON_EVALUABLE en validation dejan el test cerrado y cierran G6.
- **Riesgos:** el holdout es reservado, no ciego (ROADMAP); G8 aporta evidencia prospectiva.
- **Condición de reversión:** ninguna que relaje condiciones tras observar resultados; solo ADR previo a toda observación.
- **Impacto arquitectónico:** futuro guard de apertura con acto humano timestampeado y log (no implementado).
- **Pruebas necesarias:** apertura rechazada sin cada precondición; unicidad de la apertura (planned).
- **Ratificación requerida:** completada por el USER 2026-07-16; la apertura misma exigirá otro acto humano.

## D-40 — Condición de autorización de G7

- **Estado:** RATIFICADA; resuelve O-26.
- **Fecha:** 2026-07-16.
- **Problema:** definir qué cierre de G6 permite considerar G7 (testnet).
- **Alternativas:** cualquier cierre auditado habilita G7; solo PASS habilita.
- **Evidencia:** ROADMAP §G7 y acto USER 2026-07-16.
- **Decisión:** [DECISIÓN] G7 solo puede autorizarse con G6 final PASS y auditoría post-resultado válida. FAIL, NON_EVALUABLE o INCONCLUSIVE mantienen G7 bloqueado. Todo caso exige además mandato humano nuevo y la verificación de elegibilidad México de D-21.
- **Justificación:** testnet solo tiene sentido tras evidencia positiva auditada en validation/test.
- **Consecuencias:** `g7_authorized=false` es invariante hasta ese doble requisito.
- **Riesgos:** ninguno económico; el costo es de calendario.
- **Condición de reversión:** ADR humano nuevo.
- **Impacto arquitectónico:** guard futuro `g7_never_auto_authorized` (no implementado).
- **Pruebas necesarias:** G7 nunca auto-autorizado; FAIL/NON_EVALUABLE/INCONCLUSIVE bloquean (planned).
- **Ratificación requerida:** completada por el USER 2026-07-16.

## B1-ADR-01 — Venue condicionado, universo y reloj de datos intradía

- **Estado:** RATIFICADA; Track B; no modifica D-20/D-21/D-22 de Track A.
- **Fecha:** 2026-07-17.
- **Problema:** B1 debía fijar mercado, universo, frecuencia y datos mínimos sin asumir elegibilidad operativa.
- **Alternativas:** venue abierto; Binance confirmado sin verificación; BTC/ETH simétricos; 1m/5m/15m como frecuencias primarias intercambiables.
- **Evidencia:** mandato humano B1 y registro `../gates/b1/ratifications/B1_RATIFICATION_2026-07-17.md`; no es evidencia de alpha ni elegibilidad legal.
- **Decisión:** [DECISIÓN] Binance USDⓈ-M queda condicionado a verificación manual México/Futures/API; BTCUSDT es discovery y ETHUSDT réplica locked sin retuning. Datos base 1m construyen 15m causal primaria; 5m es challenger y 1m no es primaria. UTC gobierna riesgo/P&L/conteos; el schedule 19:45/23:45/23:45–00:15 UTC es PROVISIONAL. El contrato completo vive en `../specs/INTRADAY_B1_SPEC.md`.
- **Justificación:** cierra grados de libertad de mercado y tiempo preservando el bloqueo externo real.
- **Consecuencias:** B2 permanece bloqueado mientras Binance no sea confirmado; si falla, un acto humano acotará otro venue.
- **Riesgos:** cambios de elegibilidad, gaps de datos y microestructura insuficiente; L2 condicionado se difiere a B2.
- **Condición de reversión:** nueva ADR USER y versión B1 nueva antes de observar desempeño.
- **Impacto arquitectónico:** adapters neutrales al venue; clock UTC; datasets 1m/L1/trades/mark/index/funding/specs con exchange y receipt time.
- **Pruebas necesarias:** schema/config focal, causalidad de barras futura y verificación oficial de venue en entrada B2.
- **Ratificación requerida:** completada por USER 2026-07-17; no autoriza B2.

## B1-ADR-02 — Horizonte, actividad, stops y límites de riesgo

- **Estado:** RATIFICADA con schedule, time stop y ATR marcados PROVISIONAL.
- **Fecha:** 2026-07-17.
- **Problema:** limitar pérdidas y exposición antes de implementar o medir candidatos.
- **Alternativas:** límites derivados del backtest; overnight; número de trades abierto; leverage como objetivo; stops universales.
- **Evidencia:** tolerancias humanas del mandato B1; no son estimaciones de distribución futura.
- **Decisión:** [DECISIÓN] máximo 4 entradas diarias; riesgo/trade 0.0025; riesgo abierto 0.005 y BTC/ETH alineado 0.00375; soft/hard daily 0.0075/0.01; DD reduce/halt 0.03/0.06; gross 1×, símbolo 0.75×, leverage setting 2×; una posición discovery y dos tras ETH. Holding mínimo 15m, time stop 4h PROVISIONAL, máximo 6h y overnight false. Stop estructural reduce-only, mark causal, 1–2 ATR(14) 15m PROVISIONAL, nunca ampliable; sin TP universal, pyramiding, grid, averaging loss ni martingale.
- **Justificación:** RiskEngine solo puede reducir/vetar y el contrato no puede ampliarse tras observar resultados.
- **Consecuencias:** soft bloquea entradas; hard/DD halt cancelan, cierran y exigen pausa/rearme humano; MaxDD OOS debe ser <6 %.
- **Riesgos:** ATR/schedule pueden no transferir; su recalibración causal ocurre antes del freeze, no después del test.
- **Condición de reversión:** nuevo acto USER/versionado previo a evaluación.
- **Impacto arquitectónico:** límites externos reconciliados, estado fail-closed y precedencia explícita de exits.
- **Pruebas necesarias:** boundaries, composición de pérdida diaria, caps simultáneos, no ampliación y cierre UTC.
- **Ratificación requerida:** completada por USER 2026-07-17; no autoriza exposición real.

## B1-ADR-03 — Costos, IS, maker y latencia

- **Estado:** RATIFICADA; slippage y latencia son PROVISIONAL.
- **Fecha:** 2026-07-17.
- **Problema:** impedir P&L optimista, doble conteo del spread y crédito maker no simulado.
- **Alternativas:** costo fijo; maker/rebates; fee actual retroactiva; spread más IS duplicado.
- **Evidencia:** corrección humana B1 y principios D-06; cifras provisionales son supuestos conservadores, no percentiles estimados.
- **Decisión:** [DECISIÓN] baseline taker a ambos lados; fees, half-spread, residual, IS, funding, latencia, impacto, adverse selection, partials/cancels/errores/cierre forzado separados. `IS=side*(fill-decision_mid)` y se descompone decision→arrival + half-spread + residual, sin sumar spread dos veces; fee/funding fuera de IS. Maker credit/rebate/BNB/VIP/fixed fee son false. Slippage BTC 1/3/8 y ETH 2/5/12 bps por lado; latencia 250/1000/5000 ms, ambos PROVISIONAL.
- **Justificación:** preserva una identidad bruto→neto auditable antes de datos.
- **Consecuencias:** maker solo se reabre con L2/queue/partials/cancels/markout/selección adversa; B2 reemplaza supuestos solo antes del freeze.
- **Riesgos:** L1 puede ser insuficiente y la tarifa real puede no reconstruirse; se usa fallback oficial conservador.
- **Condición de reversión:** nueva versión ratificada antes de evaluar; nunca selección por desempeño.
- **Impacto arquitectónico:** CostModel desagregado con timestamps de decisión, llegada y fill.
- **Pruebas necesarias:** signos/unidades, exact-once, no doble conteo y monotonicidad de estrés.
- **Ratificación requerida:** completada por USER 2026-07-17.

## B1-ADR-04 — Familias, benchmarks y presupuesto cerrado de candidatos

- **Estado:** RATIFICADA.
- **Fecha:** 2026-07-17.
- **Problema:** controlar multiplicidad y evitar búsqueda masiva intradía.
- **Alternativas:** candidatos ilimitados; familias/ML abiertas; ETH como nuevo trial; placebos seleccionables.
- **Evidencia:** mandato humano B1 y protocolo anti-sobreajuste D-05 como principio general.
- **Decisión:** [DECISIÓN] momentum/breakout primaria, VWAP mean reversion challenger y filtros de volatilidad/régimen/liquidez/volumen. Presupuesto exactamente 6: hasta 2 momentum15, 2 VWAP15, una traducción 5m de familia fija y un logistic fijo. Una selección; sin reciclaje/retuning. ETH locked y placebos no consumen ni pueden ganar. Benchmarks cerrados: flat, signo previo, breakout simple, VWAP simple, placebo determinista y logistic fijo; bruto sin costo solo diagnóstico.
- **Justificación:** hace observable y finita la multiplicidad antes de resultados.
- **Consecuencias:** XGBoost/CatBoost/deep/RL/HFT/opacos/mass optimization quedan fuera; familia nueva exige USER.
- **Riesgos:** seis candidatos pueden no contener una ventaja; agotarlos sin PASS pausa Track B.
- **Condición de reversión:** acto humano nuevo sin reciclar intentos ya observados.
- **Impacto arquitectónico:** registry append-only, slots tipados y controles no seleccionables.
- **Pruebas necesarias:** presupuesto 6, categorías exactas, no retune/recycle y réplica ETH separada.
- **Ratificación requerida:** completada por USER 2026-07-17; presupuesto aún no consumido.

## B1-ADR-05 — Métrica diaria OOS, clasificación y entrada condicionada a B2

- **Estado:** RATIFICADA; estabilidad/folds conservan componentes PROVISIONAL/DEFERRED_TO_B2.
- **Fecha:** 2026-07-17.
- **Problema:** una métrica ambigua o clasificación por punto permitiría reetiquetar incertidumbre y avanzar sin elegibilidad.
- **Alternativas:** accuracy/hit rate; retorno por trade primario; clasificación binaria; B2 automático al documentar B1.
- **Evidencia:** correcciones vinculantes del USER en el registro B1.
- **Decisión:** [DECISIÓN] métrica primaria = límite inferior IC95 de media diaria neta OOS, riesgo fijo/costos completos, block bootstrap por días UTC con no-trade days; expectancy/trade R>0 simultánea. Clasificación exacta POSITIVE/NEGATIVE/INCONCLUSIVE según `../specs/INTRADAY_B1_SPEC.md`; INCONCLUSIVE consume presupuesto, no retunea ni avanza. Estabilidad provisional ≥75 % folds positivos, concentración ≤50 %, base/adverse positivos, vecindad sin cambio de signo y DD<6 %, con folds/vecindad diferidos a B2.
- **Justificación:** protege la incertidumbre y jerarquiza el estimando económico correcto.
- **Consecuencias:** B1 queda completo pero `b2_authorized=false` y `next_allowed_gate=null` hasta verificación Binance y nuevo mandato; ninguna otra autorización cambia.
- **Riesgos:** baja potencia, muestra insuficiente o microestructura incierta pueden cerrar INCONCLUSIVE.
- **Condición de reversión:** nueva ADR USER antes de evaluación; un resultado observado nunca relaja la regla.
- **Impacto arquitectónico:** MetricEngine diario UTC, clasificación interval-based y guard B2 derivado de precondiciones.
- **Pruebas necesarias:** focal B1, schema/config, casos de borde IC y guards de autorización.
- **Ratificación requerida:** completada por USER 2026-07-17; no abre B2/testnet/live.

## DECISIONES BLOQUEANTES PENDIENTES DEL USUARIO

B1 quedó formalizado por B1-ADR-01…05. Persiste `B1-EXT-01`: verificación
manual USER de elegibilidad Binance-MX, Futures y API. Mientras esté pendiente,
B2 permanece bloqueado con `b2_authorized=false` y `next_allowed_gate=null`;
los detalles `DEFERRED_TO_B2` no son autorización ni parámetros libres.
O-22…O-26 y D-36…D-40 son historia Track A, con sus presupuestos sin reservar.

## Registro de decisiones históricas reabiertas o rechazadas

| Elemento heredado | Estado v1 | Motivo |
|---|---|---|
| forex spot y siete cruces USD | HISTÓRICA; D-08 sustituida por D-15/D-20 | FX no es clase elegible vigente; solo contexto no prioritario |
| TSMOM y volatilidad objetivo | HISTÓRICA; familia y parámetros viven en O-06/O-07/O-11/O-16 | evidencia general no determina implementación ni parámetros |
| OANDA | HISTÓRICA; venue/fuente primaria sustituidos por D-21 | no es venue vigente; Binance condicionado con fallback OKX |
| EWA/EWC | RECHAZADA como selección | elección retrospectiva sin protocolo point-in-time |
| SPY como único benchmark | RECHAZADA | no representa todas las exposiciones posibles |
| market neutrality declarada | RECHAZADA | neutralidad debe medirse en múltiples exposiciones y regímenes |
| NAV 100 000, vol 10 %, límites y grid 12 | RECHAZADA como decisión | números sin calibración ni ratificación |
| splits 2005–2026 y embargo fijo | SUSTITUIDA por D-05/D-13 | deben derivarse de datos, labels y fecha de preinscripción |
| criptoactivos "descartados explícitamente" (v1) | REABIERTA en v1.1 como ambigüedad; RESUELTA en v1.2 por aclaración del usuario | el «ignora esto» solo descartaba aquella propuesta concreta; la clase quedó RATIFICADA como objetivo en D-15 |
| D-08 (mercado/clase abierta) | SUSTITUIDA en v1.2/G1 | D-15 ratificó la clase y D-20 cerró el subtipo antes abierto en D-16 |
