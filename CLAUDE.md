@AGENTS.md

# Claude Code

- Usa Plan Mode para cambios que afecten más de un documento canónico o módulo.
- Lee `docs/DOCS_INDEX.md` y solo los documentos asignados por la matriz de routing.
- No cargues `docs/archive/` salvo petición explícita o investigación de linaje.
- Los procedimientos reutilizables viven en `.claude/skills/`.
- En G4 solo se permiten fixtures mecánicos sintéticos; G5, datos reales en el motor, señales y test final siguen bloqueados.
