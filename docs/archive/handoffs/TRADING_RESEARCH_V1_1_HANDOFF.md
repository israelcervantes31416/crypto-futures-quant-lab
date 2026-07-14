> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `AGENTS.md`.

# Handoff — investigación v1.1 (revisión independiente de Claude Code)

> **HISTÓRICO / SUPERADO.** Conservado como evidencia de entrega v1.1. No describe el estado operativo actual; usar `AGENTS.md`, `README.md` y `docs/preregistration/`.

**Fecha:** 2026-07-12
**Autosuficiencia:** este documento se entiende sin acceso al chat. Directorio del proyecto: `C:\Users\israe\OneDrive\Escritorio\Trading`.

## 1. Estado recibido (v1, Codex)

Expediente de investigación para un futuro sistema de trading cuantitativo en Python: 4 documentos canónicos reconstruidos, 5 de gobierno, 28 referencias BibTeX, 15 PDF descargados con manifest SHA-256, 6 notas P0, 14 ADR, 18 decisiones abiertas, baseline inmutable y validación `PASS` declarada. Sin Git, sin handoff, sin índice.

## 2. Verificación realizada (v1.1)

- Todas las afirmaciones numéricas de Codex se confirmaron con métodos independientes (conteos con regex propia, recomputo de SHA-256, re-ejecución del validador). Detalle: `06_CLAUDE_REVIEW_REPORT.md` §2.
- Las 28 referencias v1 se recomprobaron en línea (Crossref/editoriales/BIS): 27 correctas; 1 error real corregido (BIS: publicación preliminar de sep. 2025 etiquetada como «Final results»).
- El contenido de los 15 PDF v1 se auditó (título/autores/versión); las notas P0 se cotejaron ecuación por ecuación contra los PDF (DSR, PBO/CSCV, MinBTL): fieles, sin inferencias indebidas.
- Hallazgo crítico corregido: los criptoactivos figuraban como rechazados definitivamente sin autoridad; ahora son `[PENDIENTE DE RATIFICACIÓN — AMBIGÜEDAD DEL HISTORIAL]` con pregunta nueva O-19.

## 3. Cambios aplicados

Registro completo: `07_REMEDIATION_LOG.md` (R-01…R-21) y `CHANGELOG_RESEARCH_V1_1.md`. En síntesis: corrección de cripto (3 documentos), corrección BIS (bib + 03 + manifest + renombrado del PDF), normalización de estados de verificación, precisión de versiones de descargas, 3 descargas legales nuevas, nota compañera de Politis, validador extendido, e índice/reportes/propuestas/handoff creados.

## 4. Archivos

- **Creados:** `README.md`, `DOCUMENTATION_ARCHITECTURE_PROPOSAL.md`, `06_CLAUDE_REVIEW_REPORT.md`, `07_REMEDIATION_LOG.md`, `08_PROPOSALS_AND_RECOMMENDATIONS.md`, `VALIDATION_REPORT_RESEARCH_V1_1.md`, `CHANGELOG_RESEARCH_V1_1.md`, este handoff, `_pre_claude_review_20260711_202904/PRE_REVIEW_MANIFEST.txt`, `_archive_deprecated_20260712_013625/ARCHIVE_MANIFEST.md`.
- **Modificados:** `01_EXECUTIVE_SUMMARY.md`, `02_DECISIONS.md`, `03_BIBLIOGRAPHY.md`, `04_OPEN_DECISIONS.md`, `05_SOURCE_TRACEABILITY.md`, `references.bib`, `bibliografia/README.md`, `bibliografia/sources_manifest.csv`, `bibliografia/validate_research.py`, `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md`, 4 notas (`bailey2014deflated`, `bailey2017probability`, `bailey2014pseudo`, `politis1994stationary`).
- **Archivados (SUPERSEDED, con hash y sustituto):** `00_RESEARCH_MERGE_PLAN.md`, `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md` → `_archive_deprecated_20260712_013625/`.
- **Intocados:** `_baseline_original_20260711_111802/`, los dos PDF originales, `CHANGELOG_RESEARCH_V1.md`, `00_AUDIT_REPORT.md` (histórico).

## 5. Bibliografía

- `references.bib`: 29 entradas (28 v1 + `politis2003impact`), 0 duplicados, 0 huérfanas, 0 sin usar.
- `bibliografia/sources_manifest.csv`: 18 descargas con procedencia, condición de acceso, SHA-256 y tamaño verificados.
- **Nuevas descargas v1.1:** Hansen SPA 2005 (manuscrito aceptado, repositorio UNC), Cederburg et al. 2020 (versión editorial, página del coautor en Lehigh), Politis 2003 (revisión, página del autor en UCSD; compañía no sustitutiva del primario de 1994).

## 6. Fuentes que el usuario debe adquirir o subir (a `bibliografia/user_provided/`)

| Fuente | Prioridad | Qué se necesita | Ruta legal |
|---|---|---|---|
| Politis y Romano (1994), *The Stationary Bootstrap*, JASA 89(428) | **P0** | artículo completo (11 pp.) | biblioteca/T&F; sin copia abierta legal (intentos documentados) |
| Tsay (2010), *Analysis of Financial Time Series*, 3.ª ed. | **P0** | caps. 1–3 (cap. 11 condicional) | compra Wiley o biblioteca |
| López de Prado (2018), *Advances in Financial ML* | **P0** | caps. 7, 11, 12, 14 | compra Wiley o biblioteca |
| White (2000), Reality Check | P1 | artículo completo | Wiley/JSTOR/biblioteca |
| Engle y Granger (1987) | P1 (solo si pairs sigue) | artículo completo | JSTOR/biblioteca |
| Roll (1984) | P1 | artículo completo | Wiley lo marca Free Access: descarga manual desde navegador probablemente gratuita |
| Ledoit y Wolf (2004) | P2 | descarga manual | URL legal verificada: `https://www.econ.uzh.ch/dam/jcr:ffffffff-961c-1dd9-ffff-ffffb4762fbf/honey.pdf` |

## 7. Decisiones abiertas y propuestas

- 19 preguntas bloqueantes en `04_OPEN_DECISIONS.md` (Gate 1–4); la nueva O-19 resuelve la ambigüedad histórica de criptoactivos. Ninguna fue respondida por agentes.
- 15 propuestas priorizadas en `08_PROPOSALS_AND_RECOMMENDATIONS.md`. Recomendación principal: sesión de ratificación del Gate 1 con la matriz comparativa de clases de activo como insumo.

## 8. Riesgos

1. Politis–Romano 1994 (P0) sin texto bloquea la congelación del protocolo de bootstrap.
2. Tsay/López de Prado pendientes bloquean convenciones y purging/embargo definitivos.
3. El holdout 2021–2026 no es ciego en sentido fuerte (reconocido en el expediente; no debe olvidarse).
4. Tres descargas v1 con condición de enlace heredada no recomprobada (hashes sí): Gatev, Gregory–Hansen, Harvey.
5. Riesgo de sobre-documentación: el siguiente paso de valor es humano (Gate 1), no más escritura.

## 9. Validación

`VALIDATION_REPORT_RESEARCH_V1_1.md` — resultado **PASS WITH WARNINGS** (advertencias declaradas, ninguna bloquea el gate). Reproducir con:

```powershell
$env:PYTHONIOENCODING='utf-8'
python .\bibliografia\validate_research.py
```

Esperado: `PASS: 29 BibTeX entries; 29 cited keys; 18 downloads; 14 ADR; 6 P0 notes; 19 open decisions`, código 0.

## 10. Estado de respaldo (sin Git)

- No existe repositorio Git y no se inicializó (sin autorización). Tres puntos de restauración inmutables:
  - `_baseline_original_20260711_111802/` — los 6 archivos originales del usuario.
  - `_pre_claude_review_20260711_202904/` — los 37 archivos del estado v1 de Codex + `PRE_REVIEW_MANIFEST.txt` (37/37 hashes verificados).
  - `_archive_deprecated_20260712_013625/` — 2 documentos superados + `ARCHIVE_MANIFEST.md`.
- Cualquier cambio v1.1 puede compararse por diff contra el respaldo pre-review.

## 11. Próximo gate

**Ratificación humana del Gate 1** (`04_OPEN_DECISIONS.md`: O-01…O-05 y O-19). Hasta entonces: sin implementación de trading, sin selección de mercado/estrategia/broker, dinero real bloqueado. Tareas de agente no bloqueadas mientras tanto: matriz comparativa de clases de activo (PR-02), golden datasets (PR-07), threat model de leakage (PR-10).
