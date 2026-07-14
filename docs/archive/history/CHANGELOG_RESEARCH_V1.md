> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/CURRENT_STATE.md`.

# Changelog — investigación y bibliografía v1

## 2026-07-11

### Protección y auditoría

- Confirmado el directorio del proyecto y el inventario inicial.
- Confirmada la ausencia de repositorio Git; no se inicializó uno.
- Creado `_baseline_original_20260711_111802/` con los seis archivos iniciales.
- Calculado SHA-256 de cada original; valores registrados en `00_AUDIT_REPORT.md`.
- Leídos íntegramente los tres Markdown, `references.bib` y las 32 páginas de los dos PDF; los PDF originales no se modificaron.
- Creado `00_AUDIT_REPORT.md` con matriz de contradicciones, riesgos, parámetros no sustentados y mapa canónico.

### Bibliografía y acceso legal

- Verificados metadatos contra editoriales, revistas, DOI y repositorios institucionales/autorizados.
- Creada la estructura `bibliografia/` y el manifest con URL, acceso, fecha, hash, tamaño, prioridad y uso.
- Descargadas 15 fuentes legales: 13 versiones open access/autorizadas y 2 documentos oficiales.
- Registrados fallos o acceso restringido en `manual_acquisition/ACQUISITION_REQUESTS.md`; no se usaron mirrors dudosos.
- Corregidos, entre otros, ISBN/DOI de Tsay y López de Prado, páginas de Diebold–Mariano, DOI de PBO y edición/autoría del documento RiskMetrics.

### Extracción P0

- Creadas seis notas P0 con los 18 campos requeridos.
- Revisadas formulaciones de DSR, PBO/CSCV y MinBTL sobre los textos descargados.
- Marcadas como pendientes, sin rellenar por inferencia, las secciones protegidas/no disponibles de Tsay, López de Prado y Politis–Romano.

### Fusión documental

- Creado `00_RESEARCH_MERGE_PLAN.md`.
- Reescrito `01_EXECUTIVE_SUMMARY.md` para retirar mercado, estrategia y parámetros no ratificados.
- Reescrito `02_DECISIONS.md` como ADR cuantitativo con estado, reversión, arquitectura, pruebas y ratificación.
- Reescrito `03_BIBLIOGRAPHY.md` con jerarquía, utilidad operativa, limitaciones, roles y fuentes rechazadas.
- Normalizado `references.bib`; eliminadas entradas no utilizadas y duplicados.
- Creado `04_OPEN_DECISIONS.md` con preguntas que cambian realmente el diseño.
- Creado `05_SOURCE_TRACEABILITY.md` con trazabilidad fuente → resultado → decisión → módulo → prueba.
- Creado un reporte de consistencia bibliográfica reproducible.

### Cambios conceptuales relevantes

- Se mantienen: exclusión de dinero real, objetivo profesional, reproducibilidad, costos netos, separación de responsabilidades, revisión adversarial, idempotencia, reconciliación y modos degradados.
- Se reabren: mercado, instrumentos, universo, estrategia, frecuencia, datos, broker, benchmarks, capital, límites, grid, splits y criterios de aceptación.
- Se rechazan como decisiones: EWA/EWC retrospectivo, SPY universal, neutralidad no demostrada, forex/TSMOM/OANDA y cifras heredadas sin ratificación.
- Se aclara que DSR/PBO/Reality Check/SPA complementan, pero no sustituyen, la higiene de datos, un protocolo ex ante ni una evaluación prospectiva.

### Archivos preservados

- `Marco de investigación a fondo.pdf` y `MVP Trading Cuantitativo en Python.pdf` permanecen byte a byte sin cambios.
- El contenido inicial de los cuatro archivos editables y ambos PDF permanece recuperable en el respaldo con hashes.

### Fuera de alcance

- No se implementó bot, estrategia productiva, backtester completo, adapter, órdenes, paper execution ni conexión a cuenta.
