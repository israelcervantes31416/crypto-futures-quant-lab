> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Propuesta de arquitectura documental

> **HISTÓRICO / SUPERADO.** Registra la decisión documental v1.1; no es la arquitectura operativa actual. La jerarquía vigente está en `AGENTS.md` y `README.md`.

**Versión:** investigación v1.1 — revisión independiente de Claude Code
**Fecha:** 2026-07-11
**Propósito:** comparar alternativas de estructura documental, seleccionar una y registrar la migración.
**Consumidor:** usuario, Codex, Claude Code y revisores externos.
**Autoridad:** decisión documental de Claude Code; reversible; no afecta decisiones cuantitativas.

## 1. Inventario al inicio de la revisión v1.1

| Archivo | Propósito v1 | Problema detectado |
|---|---|---|
| `00_AUDIT_REPORT.md` | hallazgos de la auditoría inicial de Codex | ninguno estructural; es evidencia histórica valiosa |
| `00_RESEARCH_MERGE_PLAN.md` | plan de la fusión v1 | plan ya ejecutado; su contenido vigente está duplicado en changelog y auditoría |
| `01_EXECUTIVE_SUMMARY.md` | resumen ejecutivo | contiene una decisión sin autoridad (criptoactivos "rechazados") |
| `02_DECISIONS.md` | registro ADR (D-01…D-14) | D-08 hereda el mismo error de autoridad sobre criptoactivos |
| `03_BIBLIOGRAPHY.md` | bibliografía anotada | estados de verificación inconsistentes con el manifest |
| `04_OPEN_DECISIONS.md` | 18 preguntas bloqueantes | declara criptoactivos como "RATIFICADA: no se incorporará"; O-01 los omite |
| `05_SOURCE_TRACEABILITY.md` | fuente → decisión → módulo → prueba | ninguno estructural |
| `CHANGELOG_RESEARCH_V1.md` | cambios de la fase v1 | ninguno; se congela como histórico |
| `references.bib` | citas canónicas | 1 DOI erróneo detectado (Gregory–Hansen) |
| `bibliografia/README.md` | guía de la carpeta | ninguno |
| `bibliografia/sources_manifest.csv` | procedencia y hashes | prioridades/estados en conflicto con `03` |
| `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md` | validación v1 | superado por la validación v1.1; se archiva como evidencia |
| `bibliografia/validate_research.py` | validador reproducible | conteos rígidos; requiere extensión v1.1 |
| `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md` | solicitudes de compra/acceso | requiere actualización tras nuevas descargas |
| `bibliografia/notes/*.md` (6) | extracción P0 | fieles; tres siguen PENDIENTE por acceso |
| PDF originales (2) + `_baseline_original_…/` | historia inmutable | intocables |

No existía índice principal, ni handoff, ni documento de propuestas.

## 2. Alternativas evaluadas

### Alternativa A — conservadora (numeración actual + documentos v1.1 requeridos)

Mantener `00–05`, añadir `06_CLAUDE_REVIEW_REPORT.md`, `07_REMEDIATION_LOG.md`,
`08_PROPOSALS_AND_RECOMMENDATIONS.md`, `README.md`, `VALIDATION_REPORT_RESEARCH_V1_1.md`,
`CHANGELOG_RESEARCH_V1_1.md`, `TRADING_RESEARCH_V1_1_HANDOFF.md`; archivar solo lo superado.

### Alternativa B — reorganización por flujo de trabajo

Carpetas `gobernanza/`, `evidencia/`, `historia/`, `propuestas/`; renumerar y mover todos los
documentos según su consumidor.

### Comparación

| Criterio | A (conservadora) | B (por flujo) |
|---|---|---|
| Claridad para un lector nuevo | media-alta con un `README.md` índice | alta |
| Riesgo de romper referencias internas existentes | bajo | alto (todas las rutas cambian) |
| Continuidad para Codex (que creó v1) | alta | baja; exigiría re-aprendizaje |
| Trazabilidad histórica v1 → v1.1 | directa (mismos nombres) | indirecta (mapa de renombres) |
| Mantenibilidad | alta | media; más carpetas que mantener |
| Riesgo de contradicción entre copias | bajo si se archiva lo superado | bajo |
| Esfuerzo/riesgo de la migración | bajo | medio-alto sin beneficio proporcional |

## 3. Decisión (ADR documental)

**Estado:** ADOPTADA (decisión documental de Claude Code, reversible).
**Decisión:** Alternativa A. La numeración v1 ya es estable, los agentes la conocen y el
problema real del expediente no era la estructura sino (i) la falta de índice, (ii) documentos
superados compitiendo por autoridad y (iii) inconsistencias de estado. Se corrigen esas tres
causas sin churn de rutas.
**Condición de reversión:** si el expediente supera ~25 documentos activos o incorpora código,
reevaluar la Alternativa B en un ADR nuevo.

## 4. Estructura activa resultante

| Documento | Tema canónico único | Consumidor principal |
|---|---|---|
| `README.md` | índice y mapa operativo | todos |
| `01_EXECUTIVE_SUMMARY.md` | resumen del estado | usuario |
| `02_DECISIONS.md` | ADR: única fuente de decisiones | usuario y agentes |
| `04_OPEN_DECISIONS.md` | única fuente de preguntas abiertas | usuario |
| `03_BIBLIOGRAPHY.md` | bibliografía anotada y política de evidencia | agentes |
| `references.bib` + `bibliografia/sources_manifest.csv` | citas y procedencia | agentes |
| `bibliografia/notes/` | extracción detallada por fuente | agentes |
| `05_SOURCE_TRACEABILITY.md` | fuente → decisión → módulo → prueba | agentes |
| `00_AUDIT_REPORT.md` | hallazgos históricos de la auditoría v1 (congelado) | revisores |
| `06_CLAUDE_REVIEW_REPORT.md` | hallazgos de la revisión v1.1 | revisores |
| `07_REMEDIATION_LOG.md` | correcciones aplicadas en v1.1 | revisores |
| `08_PROPOSALS_AND_RECOMMENDATIONS.md` | propuestas (no decisiones) | usuario |
| `VALIDATION_REPORT_RESEARCH_V1_1.md` | validación reproducible vigente | todos |
| `CHANGELOG_RESEARCH_V1.md` / `CHANGELOG_RESEARCH_V1_1.md` | historia de cambios por fase | revisores |
| `TRADING_RESEARCH_V1_1_HANDOFF.md` | estado de entrega autosuficiente | siguiente agente |
| `DOCUMENTATION_ARCHITECTURE_PROPOSAL.md` | este documento | revisores |

## 5. Archivos a archivar (no destruir)

| Archivo | Estado | Sustituto | Motivo |
|---|---|---|---|
| `00_RESEARCH_MERGE_PLAN.md` | SUPERSEDED | `CHANGELOG_RESEARCH_V1.md` + `00_AUDIT_REPORT.md` | plan ya ejecutado; sus reglas vigentes viven en los ADR |
| `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md` | SUPERSEDED | `VALIDATION_REPORT_RESEARCH_V1_1.md` | reporte de validación v1 reemplazado por el v1.1; conserva además una frase sin autoridad sobre criptoactivos |

Destino: `_archive_deprecated_<timestamp>/` con manifest SHA-256. Ambos permanecen también,
byte a byte, en `_pre_claude_review_20260711_202904/`.

## 6. Mapa de migración de contenido

| Origen | Contenido | Destino |
|---|---|---|
| `00_RESEARCH_MERGE_PLAN.md` §2–§4 (conservar/corregir/eliminar) | reglas de fusión v1 | ya reflejadas en `02_DECISIONS.md` (D-01…D-14) y `00_AUDIT_REPORT.md` §8; no se duplica |
| `00_RESEARCH_MERGE_PLAN.md` §7 (gates de la fusión) | historia del proceso v1 | `CHANGELOG_RESEARCH_V1.md` ya lo registra |
| `BIBLIOGRAPHY_CONSISTENCY_REPORT.md` (conteos v1) | evidencia de validación v1 | citados en `06_CLAUDE_REVIEW_REPORT.md` (verificación de afirmaciones) |

## 7. Orden de lectura

- **Usuario:** `README.md` → `01` → `04` → `08` → `06`.
- **Codex:** `README.md` → `TRADING_RESEARCH_V1_1_HANDOFF.md` → `02` → `05` → `bibliografia/notes/`.
- **Claude Code (futuras sesiones):** `README.md` → `06` → `07` → `VALIDATION_REPORT_RESEARCH_V1_1.md`.
- **Revisor externo:** `README.md` → `00` → `06` → `03` → `VALIDATION_REPORT_RESEARCH_V1_1.md`.

## 8. Riesgos y reversión

- **Riesgo:** archivar algo aún citado. Mitigación: la validación v1.1 comprueba rutas
  mencionadas en documentos activos.
- **Riesgo:** que `06`/`07` dupliquen hallazgos. Mitigación: `06` registra el hallazgo,
  `07` solo la corrección aplicada; ninguno repite el texto del otro.
- **Reversión:** restaurar desde `_pre_claude_review_20260711_202904/` (manifest con SHA-256)
  o desde `_archive_deprecated_*/`.
