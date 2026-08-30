---
id: conflict-log
type: log
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-08-29
sources: ["bibliografia/README.md", "bibliografia/sources_manifest.csv"]
related: ["01_KNOWLEDGE/10_sources/SOURCE_REGISTRY.md", "01_KNOWLEDGE/20_wiki/failures/FAILURE_REGISTRY.md"]
tags: ["conflicts", "entrypoint"]
aliases: ["Conflict Log"]
---

# Registro de conflictos

## CONFLICT-BIB-001 — recuento bibliográfico

- **Estado:** RESOLVED (2026-08-29).
- **Afirmación A (histórica, 2026-07-28):** `bibliografia/README.md` declaraba
  18 entradas.
- **Afirmación B (histórica, 2026-07-28):** `bibliografia/sources_manifest.csv`
  contenía 27 filas lógicas observadas.
- **Resolución:** tras la reverificación del 2026-08-20 y el movimiento de la
  bibliografía a la biblioteca global (2026-08-29), `bibliografia/README.md`
  y `sources_manifest.csv` declaran el mismo recuento (27 filas: 23
  `open_access/` + 4 `official_documents/`, ahora consolidadas en
  `TradingArchive\GlobalKnowledge\00_RAW_SOURCES`). No queda divergencia entre
  ambas fuentes.
- **Pendiente humano:** ninguno; se conserva el conflicto original como
  memoria de que existió, marcado `HISTORICAL BELIEF, SUPERSEDED BY` el estado
  reverificado del README/manifest actuales.

Fuentes: [README bibliográfico](../../bibliografia/README.md) y
[manifest CSV](../../bibliografia/sources_manifest.csv).
