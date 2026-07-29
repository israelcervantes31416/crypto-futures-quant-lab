---
id: workspace-map
type: index
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: ["docs/consolidation/ACTIVE_CODE_SURFACE.json", "docs/DOCS_INDEX.md"]
related: ["00_HOME/START_HERE.md", "01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md"]
tags: ["workspace", "architecture", "entrypoint"]
aliases: ["Workspace Map"]
---

# Mapa del workspace

La estructura física actual se conserva.

| Ruta | Función verificable |
|---|---|
| `b*/`, `g*/` | Código de campañas, dependencias y capacidades preservadas; la mayor parte está inactiva. |
| `docs/` | Canon, routing, contratos, historia y evidencia. |
| `configs/` | Configuración versionada de tracks y campañas. |
| `schemas/` | Esquemas versionados de contratos y artefactos. |
| `tests/` | Infraestructura de pruebas y protecciones de superficies preservadas. |
| `scripts/` | Operación del collector público, estado y protecciones locales. |
| `runtime/` | Estado esperado, sin credenciales, del collector permitido. |
| `artifacts/` | Evidencia sanitizada preservada; no mover. |
| `bibliografia/` | Fuentes, notas y manifests con política propia; no ingerir en lote. |
| `00_HOME/` | Portal, planificación y reporte de migración. |
| `01_KNOWLEDGE/` | Wiki Markdown derivada; nunca sustituye al canon. |

Para detalle técnico usar el
[mapa de sistema](../01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md) y la
[entrada canónica](../docs/START_HERE.md).
