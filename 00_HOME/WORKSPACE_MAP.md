---
id: workspace-map
type: index
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-08-20
sources: ["docs/consolidation/ACTIVE_CODE_SURFACE.json", "docs/DOCS_INDEX.md"]
related: ["00_HOME/START_HERE.md", "01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md"]
tags: ["workspace", "architecture", "entrypoint"]
aliases: ["Workspace Map"]
---

# Mapa del workspace

La estructura física actual se conserva. La raíz del repositorio es también la
raíz de la bóveda de Obsidian.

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
| `00_HOME/` | Portal de la bóveda, más los registros históricos de la migración (con banner). |
| `01_KNOWLEDGE/` | Wiki Markdown derivada; nunca sustituye al canon. |
| `tools/` | Utilidades puntuales de auditoría histórica. |
| `.obsidian/` | Configuración portable de la bóveda; el estado de interfaz es local. |
| `.githooks/` | Protecciones locales de push. |
| `.agents/`, `.claude/` | Skills de gobernanza replicadas por runtime de agente. |

Los datos grandes, artefactos regenerables y respaldos locales viven fuera del
repositorio, bajo `TRADING_DATA_ROOT`; su resolución está en
[`docs/data/DATA_LOCATION.md`](../docs/data/DATA_LOCATION.md).

Para detalle técnico usar el
[mapa de sistema](../01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md), el
[mapa de contenido](../01_KNOWLEDGE/MOC.md) y la
[entrada canónica](../docs/START_HERE.md).
