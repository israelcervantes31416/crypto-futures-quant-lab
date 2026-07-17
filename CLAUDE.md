@AGENTS.md

# Claude Code

- Usa Plan Mode para cambios que afecten más de un documento canónico o módulo.
- Lee `docs/DOCS_INDEX.md` y solo los documentos asignados por la matriz de routing.
- No cargues `docs/archive/` salvo petición explícita o investigación de linaje.
- Los procedimientos reutilizables viven en `.claude/skills/`.
- G4 cerrado (fixtures sintéticos). G5 autorizado e implementado, pero su `selection_trial` está bloqueado pre-consumo (G5-BLK-001/002/003): datos reales como input económico, señales y test final siguen bloqueados.
