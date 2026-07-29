---
id: system-map
type: component
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: ["docs/consolidation/ACTIVE_CODE_SURFACE.json", "docs/engineering/PRESERVED_CAPABILITIES.md"]
related: ["00_HOME/WORKSPACE_MAP.md", "01_KNOWLEDGE/20_wiki/execution/EXECUTION_INDEX.md"]
tags: ["architecture", "entrypoint"]
aliases: ["System Map"]
---

# Mapa de sistema

Router de alto nivel; no documenta cada módulo.

| Superficie | Rutas principales | Estado |
|---|---|---|
| Collector público y durabilidad | `b26engine/`, `scripts/`, `runtime/` | única operación permitida, sin credenciales ni órdenes |
| Baseline técnica | `b21_3bot/` y dependencias B21.2 → B20 → B13 → B8 | preservada, inactiva |
| Baseline estadística | `b25engine/` | preservada, `NO_PASS`, inactiva |
| Tooling histórico | `b22lab/`, `tools/` | preservado, inactivo |
| Track A | `g3data/`, `g4sim/`, `g5eval/`, `g5evidence/`, `g6eval/` | pausado/cerrado según estado canónico |
| Contratos y verificación | `configs/`, `schemas/`, `tests/`, `docs/` | versionados y preservados |

El grafo verificable está en
[`ACTIVE_CODE_SURFACE.json`](../../../docs/consolidation/ACTIVE_CODE_SURFACE.json).
No mover packages: sus imports y tests son transversales.
