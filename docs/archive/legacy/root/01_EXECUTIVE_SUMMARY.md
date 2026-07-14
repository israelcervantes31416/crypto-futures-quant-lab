> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/PROJECT_CHARTER.md`.

# Resumen ejecutivo

**Versión:** post-G1 — G0 y G1 cerrados (contrato, venue/datos y frecuencia ratificados); expediente consolidado para G2  
**Fecha de corte:** 2026-07-13
**Estado:** `G2_READY_FOR_HUMAN_RATIFICATION`, sin abrir G2: base documental reconciliada, evidencia autenticada sanitizada y preinscripción vacía verificable; diseño empírico concreto pendiente de decisión humana. Auditorías: `docs/audit/`. Due diligence: `docs/research/`.

## Objetivo

[DECISIÓN] Construir un proyecto profesional de trading cuantitativo en Python cuyo valor demostrable sea la calidad metodológica: evidencia trazable, backtests honestos, reproducibilidad, control de riesgos, arquitectura auditable y comunicación explícita de incertidumbre. No se promete rentabilidad.

## Alcance y exclusiones

- [DECISIÓN] La clase de activo objetivo son los **derivados/futuros de criptomonedas** (D-15, ratificada por el usuario el 2026-07-12); la investigación cubrirá posiciones LONG, SHORT y FLAT. La antigua ambigüedad histórica (O-19) quedó resuelta: el «ignora esto» solo descartaba una propuesta concreta, no la clase, los exchanges ni las APIs.
- [DECISIÓN] El alcance vigente se limita a investigación, backtesting, simulación y testnet/paper/shadow. La producción es un objetivo estratégico posterior condicionado a un gate independiente con mandato explícito (D-19).
- [DECISIÓN] El uso de dinero real está bloqueado en la fase actual.
- [DECISIÓN] Esta fase solo entrega investigación, bibliografía, decisiones, due diligence y arquitectura conceptual. No implementa bot, exchange adapters, órdenes, ejecución ni estrategias productivas.
- [DECISIÓN] Restricciones declaradas: jurisdicción México (verificación por venue con fuentes oficiales fechadas, D-17); presupuesto ≤ 1,000 MXN/mes para datos/herramientas con libros aparte (D-18); dedicación ≈ 40 h/semana (D-19). Contrato, venue/datos y frecuencia están ratificados (D-20/D-21/D-22); hipótesis, universo y protocolo continúan abiertos para G2 (O-06…O-14).

## Estado actual

[HECHO] Se auditaron los seis archivos iniciales, se preservaron en un respaldo con SHA-256 y se revisaron íntegramente ambos PDF. Se verificó la bibliografía núcleo, se descargaron únicamente copias legales o documentos oficiales, se documentaron las fuentes restringidas y se generaron notas operativas P0.

[HECHO medio] La base teórica permite diseñar un protocolo, pero todavía no existe evidencia empírica propia que justifique mercado, estrategia, parámetros o expectativa de desempeño.

[HECHO] La sesión autenticada del usuario mostró acceso práctico a Binance USDⓈ-M para investigación; la evidencia sanitizada está en `docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md`. No prueba elegibilidad legal general, no autoriza operaciones y no sustituye revalidaciones antes de G7/G9.

## Decisiones estables

1. [DECISIÓN] Separar en el futuro datos, investigación, estrategia, riesgo, ejecución, reconciliación y observabilidad.
2. [DECISIÓN] Exigir datos versionados, linaje, configuración inmutable, semillas y artefactos reproducibles.
3. [DECISIÓN] Registrar todos los ensayos y reportar resultados brutos y netos de costos.
4. [DECISIÓN] Aplicar revisión adversarial y pruebas de idempotencia, reconciliación, desconexión, recuperación y estados degradados.
5. [DECISIÓN] Mantener un test final bloqueado bajo autoridad del usuario; su existencia no sustituye una evaluación verdaderamente prospectiva.
6. [DECISIÓN] Distinguir siempre hechos, inferencias, supuestos, limitaciones y asuntos pendientes de ratificación.

## Decisiones abiertas

[G1 CERRADO Y RATIFICADO — 2026-07-12] Contrato (O-20: perpetuo lineal USDT, isolated), venue/datos (O-18: Binance condicionado a verificación manual MX, fallback OKX; datos oficiales gratuitos) y frecuencia (O-09: 4h primaria, daily control) quedaron resueltos; registro en D-20/D-21/D-22 y `docs/decisions/G1_RATIFICATION_TEMPLATE.md`. [PENDIENTE DE RATIFICACIÓN] Continúan abiertos: familia de estrategia e hipótesis (O-06/O-07), universo point-in-time (O-08), función objetivo/benchmarks/métricas (O-10/O-11), particiones y test bloqueado (O-12), presupuesto de ensayos (O-13), modelo de costos calibrado (O-14) — Gate G2 —; capital hipotético (O-15), límites incluido apalancamiento numérico (O-16) y taxonomía de fallos (O-17) — G4+. Detalle en `04_OPEN_DECISIONS.md`.

## Enfoque metodológico

El flujo previsto es: formular una hipótesis falsable; verificar disponibilidad y linaje de datos; preinscribir universo, transformaciones, costos, benchmarks y métricas; construir baselines simples; evaluar cronológicamente; registrar multiplicidad; aplicar diagnósticos compatibles con los supuestos; realizar análisis de sensibilidad y fallos; y solo entonces abrir una evaluación bloqueada.

## Filosofía anti-sobreajuste

- [DECISIÓN] Ninguna métrica aislada valida una estrategia.
- [DECISIÓN] DSR, PBO/CSCV, Reality Check, SPA y pruebas de precisión predictiva se usarán solo cuando sus insumos y supuestos sean defendibles; no como sellos automáticos.
- [DECISIÓN] El número y dependencia de todos los ensayos forman parte del resultado.
- [DECISIÓN] La separación temporal debe respetar disponibilidad real de información, labels, revisiones, acciones corporativas y latencias.
- [DECISIÓN] La evaluación debe incluir costos, capacidad, escenarios adversos, subperiodos y alternativas simples.
- [LIMITACIÓN] Un holdout deja de ser confirmatorio si se consulta repetidamente; paper/shadow prospectivo aporta evidencia distinta, aunque tampoco garantiza desempeño real.

## Entregables de esta fase

- auditoría y plan de fusión;
- resumen, ADR cuantitativos y decisiones abiertas;
- bibliografía verificada, BibTeX consistente, manifest de descargas y solicitudes de adquisición;
- notas P0 y trazabilidad fuente → resultado → decisión → módulo → prueba;
- changelog y reporte de consistencia.

## Riesgos principales

1. Data snooping y selección retrospectiva de universo o parámetros.
2. Look-ahead, leakage, survivorship bias y timestamps mal alineados.
3. Modelos de costos incompletos y capacidad no demostrada.
4. Regime shifts, degradación fuera de muestra y dependencia de una ventana histórica.
5. Inferencia inválida por autocorrelación, no normalidad, múltiple testing o trials no declarados.
6. Riesgo operativo incluso en simulación: datos obsoletos, duplicados, reconexión, estados inconsistentes y fallos silenciosos.
7. Complejidad arquitectónica prematura antes de congelar la pregunta científica.

## Expectativa honesta

[INFERENCIA] El resultado valioso puede ser una estrategia rechazada con rigor o un prototipo sin ventaja económica después de costos. El éxito de esta fase consiste en que cualquier conclusión —positiva, negativa o inconclusa— sea reproducible, falsable y revisable por terceros.

## Próximo gate

[PENDIENTE DE RATIFICACIÓN] Estado `G2_READY_FOR_HUMAN_RATIFICATION`, todavía no abierto: el usuario debe resolver O-06/O-07/O-08/O-10…O-14 y ratificar la plantilla sin observar resultados. Después se crea y hashea una copia frozen versionada; el digest vive fuera del documento. Ni la ratificación ni el freeze autorizan G3: esa transición requiere un acto humano posterior y separado. G3 permanece bloqueado.
