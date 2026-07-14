> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Registro de remediación — revisión v1.1 de Claude Code

**Fecha:** 2026-07-11/12
**Hallazgos de origen:** `06_CLAUDE_REVIEW_REPORT.md`. Todo cambio es reversible contra `_pre_claude_review_20260711_202904/` (manifest SHA-256 incluido).

| ID | Hallazgo | Archivo | Cambio aplicado | Justificación | Evidencia | Estado |
|---|---|---|---|---|---|---|
| R-01 | H-01 | `01_EXECUTIVE_SUMMARY.md` | «[RECHAZADO] criptoactivos…» → `[PENDIENTE DE RATIFICACIÓN — AMBIGÜEDAD DEL HISTORIAL]` con remisión a O-01/O-19 | el «ignora esto» histórico no demuestra descarte de la clase de activo | instrucción del usuario; ausencia de ratificación en el expediente | APLICADO |
| R-02 | H-01 | `02_DECISIONS.md` (D-08) | cripto añadido a alternativas; «descartado explícitamente» → ambigüedad pendiente; fila nueva en el registro de decisiones reabiertas | una decisión de clase de activo exige ratificación humana | ídem R-01 | APLICADO |
| R-03 | H-01 | `04_OPEN_DECISIONS.md` | O-01 amplia clases (incl. cripto y «ninguna por ahora»); nueva **O-19**; retirada la línea «[RATIFICADA] No se incorporará la línea descartada de criptoactivos» | la exclusión figuraba como ratificada sin serlo | ídem R-01 | APLICADO |
| R-04 | H-02 | `references.bib` (`bis2025fx`) | título exacto con «OTC»; `note` = «Preliminary results, September 2025; final … December 2025» | el PDF es la publicación preliminar de sep. 2025 | portada del PDF; página oficial BIS (verificación de agente, Crossref no aplica) | APLICADO |
| R-05 | H-02 | `03_BIBLIOGRAPHY.md` (BIS) | «resultados finales» → corrección explícita v1.1; prioridad unificada P2 condicional | exactitud y H-04 | ídem R-04 | APLICADO |
| R-06 | H-02 | `bibliografia/official_documents/` + manifest | renombrado `BIS_2025_Triennial_FX_Turnover_Final.pdf` → `..._September_2025_Preliminary.pdf`; fila del manifest actualizada (título, condición, ruta; hash intacto) | el nombre afirmaba «Final» falsamente | SHA-256 sin cambio: `81838344…78E25D` | APLICADO |
| R-07 | H-03 | `03_BIBLIOGRAPHY.md` | RiskMetrics, Kelly y Artzner: VERIFICADO → PARCIAL con motivo; estados híbridos «PARCIAL/VERIFICADO» normalizados (Moskowitz, Gatev, Gregory–Hansen, Diebold–Mariano, Harvey) | el estado más débil prevalece con lectura dirigida o versión no editorial | manifest v1; definición de estados del propio `03` | APLICADO |
| R-08 | H-05 | `bibliografia/sources_manifest.csv` | Menkhoff: tipo/condición advierten versión pre-publicación; Hurst: «publisher-formatted reprint hosted by AQR»; Kelly: recomposición LaTeX con permiso de AT&T | clasificación exacta de versiones | auditoría de contenido de los PDF (páginas 1–2) | APLICADO |
| R-09 | H-05 | `03_BIBLIOGRAPHY.md` (Menkhoff) | advertencia: ninguna cita de página puede asumir paginación de JFE | la copia difiere de la versión final | portada City Research Online | APLICADO |
| R-10 | — | `references.bib` | nueva entrada `politis2003impact` (Statistical Science 18(2):219–230, DOI `10.1214/ss/1063994977`) | registrar la fuente compañera descargada | Crossref + Project Euclid (páginas y acceso abierto) | APLICADO |
| R-11 | — | `bibliografia/sources_manifest.csv` | 3 filas nuevas: Hansen SPA (UNC CDR), Cederburg (Lehigh), Politis 2003 (UCSD), con SHA-256, tamaño, procedencia y condición | descargas legales v1.1 | hashes: `E6F45856…33A1D`, `5F826897…29919`, `8FA928EE…4F5D39` | APLICADO |
| R-12 | — | `03_BIBLIOGRAPHY.md` | Hansen SPA y Cederburg: PENDIENTE → PARCIAL; nueva subsección Politis 2003 (no sustituto); Ledoit: URL legal de UZH documentada; White/Roll: intentos v1.1 registrados | reflejar acceso real | descargas verificadas por contenido | APLICADO |
| R-13 | — | `05_SOURCE_TRACEABILITY.md` | filas de Hansen/Cederburg actualizadas; fila nueva `politis2003impact`; BIS anotado como preliminar; encabezado v1.1 | trazabilidad coherente con manifest | ídem | APLICADO |
| R-14 | — | `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md` | sección «Resueltas en v1.1»; entradas de Hansen y Cederburg retiradas; intentos v1.1 documentados en Politis/White/Engle–Granger/Roll/Ledoit | mantener solo solicitudes vigentes con rutas legales | bitácora de intentos en este log | APLICADO |
| R-15 | H-07 | `bibliografia/notes/bailey2017probability.md` | aclaración: la paginación citada es la del manuscrito de autor; sello de auditoría v1.1 | evitar citas de página incorrectas contra la revista | cotejo pp. 10–13 y 22 | APLICADO |
| R-16 | — | `bibliografia/notes/bailey2014deflated.md`, `bailey2014pseudo.md` | sello de auditoría matemática v1.1 (ecuaciones cotejadas) | dejar constancia de la verificación independiente | `06` §4 | APLICADO |
| R-17 | — | `bibliografia/notes/politis1994stationary.md` | intentos v1.1 documentados; compañía `politis2003impact` anotada como no sustitutiva | precisar qué falta exactamente | búsquedas UCSD/Stanford/T&F | APLICADO |
| R-18 | C-06 | `_archive_deprecated_20260712_013625/` | archivados `00_RESEARCH_MERGE_PLAN.md` y `BIBLIOGRAPHY_CONSISTENCY_REPORT.md` con `ARCHIVE_MANIFEST.md` (SHA-256, motivo, sustituto) | documentos superados que competían por autoridad y contenían la frase sin autoridad sobre cripto | manifest del archivo | APLICADO |
| R-19 | H-08 | `bibliografia/validate_research.py` | v1.1: excluye respaldos/archivo del barrido, verifica 19 decisiones abiertas, ausencia de archivos archivados en la estructura activa y manifiestos de respaldo | validación fiel a la estructura v1.1; sigue read-only | ejecución PASS reproducible | APLICADO |
| R-20 | — | `01/02/03/04/05`, `bibliografia/README.md` | encabezados actualizados a «investigación v1.1 — revisión independiente de Claude Code» | requisito de versionado del encargo | diff contra respaldo | APLICADO |
| R-21 | — | `README.md`, `06`, `07`, `08`, `VALIDATION_REPORT_RESEARCH_V1_1.md`, `CHANGELOG_RESEARCH_V1_1.md`, `TRADING_RESEARCH_V1_1_HANDOFF.md`, `DOCUMENTATION_ARCHITECTURE_PROPOSAL.md` | creados | entregables requeridos de la revisión | este expediente | APLICADO |

**No aplicado deliberadamente:** corrección del DOI de Gregory–Hansen (la sospecha se refutó: es el DOI oficial registrado en Crossref, H-09); cuarentena de Moskowitz/Cederburg (versiones del editor en páginas de autor: práctica habitual, observación sin retirada de autoridad, H-05); cambios a `_baseline_original_20260711_111802/`, PDF originales y `CHANGELOG_RESEARCH_V1.md` (historia intocable).
