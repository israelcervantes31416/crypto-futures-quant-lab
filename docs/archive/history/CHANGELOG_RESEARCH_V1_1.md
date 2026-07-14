> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/core/CURRENT_STATE.md`.

# Changelog — investigación v1.1 (revisión independiente de Claude Code)

## 2026-07-11 / 2026-07-12

### Protección

- Creado `_pre_claude_review_20260711_202904/` con los 37 archivos activos y `PRE_REVIEW_MANIFEST.txt` (SHA-256, tamaño, fecha por archivo) antes de cualquier modificación.
- Verificado por SHA-256 que los dos PDF originales y el baseline de Codex permanecen intactos. No se inicializó Git (no existía y no hay autorización).

### Cambios de ambigüedad (criptoactivos)

- Retirada la exclusión sin autoridad de criptoactivos en `01_EXECUTIVE_SUMMARY.md`, `02_DECISIONS.md` (D-08) y `04_OPEN_DECISIONS.md`; estado nuevo: `[PENDIENTE DE RATIFICACIÓN — AMBIGÜEDAD DEL HISTORIAL]`.
- Criptoactivos incluidos en las clases elegibles de O-01; añadida la pregunta neutral **O-19** (¿el «ignora esto» descartaba la propuesta concreta o toda la clase?). Total de decisiones abiertas: 18 → 19.
- Fila nueva en el registro de decisiones históricas reabiertas de `02_DECISIONS.md`. Esta corrección no selecciona ni descarta criptoactivos.

### Cambios bibliográficos

- Recomprobadas en línea las 28 referencias v1 (Crossref/editoriales/BIS): 27 correctas; corregida `bis2025fx` (era la publicación **preliminar** de septiembre de 2025, no «Final results»; título exacto restaurado). PDF renombrado a `BIS_2025_Triennial_FX_Turnover_September_2025_Preliminary.pdf` (hash intacto).
- Refutada la sospecha sobre el DOI de Gregory–Hansen: `10.1016/0304-4076(69)41685-7` es el DOI oficial registrado (anomalía PII heredada de Elsevier); sin cambio.
- Recomputados SHA-256/tamaño/cabecera de las 15 descargas v1: íntegras. Auditado el contenido real de las 15 (título, autores, versión).
- Clasificaciones de versión precisadas en el manifest: Menkhoff (copia de repositorio pre-publicación; advertencia de paginación), Hurst (reimpresión del editor alojada por AQR), Kelly (recomposición LaTeX con permiso de AT&T).
- Estados normalizados al criterio conservador en `03_BIBLIOGRAPHY.md` (VERIFICADO→PARCIAL en RiskMetrics/Kelly/Artzner; eliminados los híbridos «PARCIAL/VERIFICADO»); prioridad del BIS unificada a P2 condicional.
- Nueva entrada `politis2003impact` en `references.bib` (29 entradas totales).

### Fuentes descargadas (nuevas, con procedencia y SHA-256 en el manifest)

- Hansen (2005), SPA — manuscrito aceptado, repositorio institucional UNC-Chapel Hill.
- Cederburg et al. (2020) — versión editorial JFE 138(1):95–117, página del coautor Yan (Lehigh).
- Politis (2003), revisión de bootstrap — copia del autor (UCSD); compañía explícitamente no sustitutiva de Politis–Romano (1994).
- Manifest: 15 → 18 filas.

### Cambios metodológicos y de notas

- Auditoría matemática de las notas P0 contra los PDF: DSR (eqs. 1–2), PBO/CSCV (Def. 2.2, Alg. 2.3, logit, advertencia N≫10) y MinBTL (eqs. 3–6, Teorema 2) verificados símbolo a símbolo; sellos de auditoría añadidos.
- Nota PBO: aclarado que las páginas citadas son del manuscrito de autor, no de la revista.
- Nota Politis–Romano: documentados los intentos de adquisición v1.1 y la compañía 2003; sigue `PENDIENTE` sin inferencias.

### Cambios de gobierno

- Ningún ADR ratificado fue degradado ni ascendido; D-08 corregido solo en su alcance (cripto elegible pendiente). Ninguna decisión humana fue ratificada; no se seleccionó mercado, estrategia, broker, capital, límites, grid ni splits.

### Cambios de estructura

- Creados: `README.md` (índice), `DOCUMENTATION_ARCHITECTURE_PROPOSAL.md`, `06_CLAUDE_REVIEW_REPORT.md`, `07_REMEDIATION_LOG.md`, `08_PROPOSALS_AND_RECOMMENDATIONS.md`, `VALIDATION_REPORT_RESEARCH_V1_1.md`, este changelog y `TRADING_RESEARCH_V1_1_HANDOFF.md`.
- Archivados con hash y sustituto en `_archive_deprecated_20260712_013625/` (estado SUPERSEDED): `00_RESEARCH_MERGE_PLAN.md` y `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md`. Ningún documento fusionado; ninguno destruido.
- `bibliografia/validate_research.py` extendido a v1.1 (excluye respaldos del barrido, verifica 19 decisiones abiertas, archivo controlado y manifiestos de respaldo; sigue read-only).
- Encabezados de `01/02/03/04/05` y `bibliografia/README.md` actualizados a la versión v1.1.

### Solicitudes de adquisición

- Resueltas: Hansen SPA y Cederburg (descargadas); Ledoit–Wolf con URL legal verificada (UZH) para descarga manual.
- Reintentadas sin éxito y documentadas: Politis–Romano 1994 (único P0 de artículo sin texto), White 2000, Engle–Granger 1987, Roll 1984 (Wiley 402/403 a descargas automatizadas).

### Pendientes (humanos)

- Ratificar Gate 1 (O-01…O-05, O-19) y después Gates 2–4.
- Adquirir legalmente: Politis–Romano 1994 (P0), Tsay caps. 1–3 (P0), López de Prado caps. 7/11/12/14 (P0); opcionales P1/P2 según `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md`.

### Fuera de alcance (confirmado)

- No se implementó bot, estrategia, backtester, adapter, órdenes, ejecución paper/shadow ni conexión alguna a APIs o cuentas.
