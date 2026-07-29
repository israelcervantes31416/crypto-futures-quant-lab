---
id: conflict-log
type: log
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: ["bibliografia/README.md", "bibliografia/sources_manifest.csv"]
related: ["01_KNOWLEDGE/10_sources/SOURCE_REGISTRY.md", "01_KNOWLEDGE/20_wiki/failures/FAILURE_REGISTRY.md"]
tags: ["conflicts", "entrypoint"]
aliases: ["Conflict Log"]
---

# Registro de conflictos

## CONFLICT-BIB-001 — recuento bibliográfico

- **Estado:** OPEN
- **Afirmación A:** `bibliografia/README.md` declara 18 entradas.
- **Afirmación B:** `bibliografia/sources_manifest.csv` contiene 27 filas
  lógicas observadas.
- **Acción:** conservar ambas fuentes y no elegir ni corregir
  automáticamente.
- **Pendiente humano:** revisar por qué el README y el manifest divergen.

Fuentes: [README bibliográfico](../../bibliografia/README.md) y
[manifest CSV](../../bibliografia/sources_manifest.csv).
