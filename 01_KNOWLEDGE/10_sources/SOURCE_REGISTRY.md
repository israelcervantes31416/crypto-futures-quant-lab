---
id: source-registry
type: index
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: ["docs/START_HERE.md", "docs/DOCS_INDEX.md", "docs/CURRENT_STATE.md", "docs/engineering/PRESERVED_CAPABILITIES.md", "docs/consolidation/ACTIVE_CODE_SURFACE.json", "docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md", "bibliografia/README.md", "bibliografia/sources_manifest.csv"]
related: ["01_KNOWLEDGE/INDEX.md", "01_KNOWLEDGE/30_decisions/CONFLICT_LOG.md"]
tags: ["sources", "registry"]
aliases: ["Source Registry"]
---

# Registro de fuentes

## Fuentes internas de la foundation

| ID | Ruta | Autoridad | Uso |
|---|---|---|---|
| SRC-001 | [`docs/START_HERE.md`](../../docs/START_HERE.md) | canonical | límites e inicio |
| SRC-002 | [`docs/DOCS_INDEX.md`](../../docs/DOCS_INDEX.md) | canonical | routing documental |
| SRC-003 | [`docs/CURRENT_STATE.md`](../../docs/CURRENT_STATE.md) | canonical | estado vigente |
| SRC-004 | [`PRESERVED_CAPABILITIES.md`](../../docs/engineering/PRESERVED_CAPABILITIES.md) | canonical | capacidades/campañas |
| SRC-005 | [`ACTIVE_CODE_SURFACE.json`](../../docs/consolidation/ACTIVE_CODE_SURFACE.json) | canonical | arquitectura/imports |
| SRC-006 | [`REJECTED_ECONOMIC_COMPONENTS.md`](../../docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md) | canonical | estados `NO_PASS` |
| SRC-007 | [`bibliografia/README.md`](../../bibliografia/README.md) | source metadata | recuento declarado |
| SRC-008 | [`sources_manifest.csv`](../../bibliografia/sources_manifest.csv) | source manifest | recuento observado |

No se usaron más de ocho archivos internos para poblar la primera versión.

## Referencia conceptual externa

| ID | Estado | Autoridad | Propósito | Ubicación |
|---|---|---|---|---|
| EXT-001 | UNREVIEWED | external | patrón conceptual LLM Wiki | attachment aportado por el usuario; no copiado al workspace |

La nota Markdown ignorada de la raíz no es EXT-001; su revisión queda
`DEFERRED` y permanece intacta.
