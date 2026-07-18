@AGENTS.md

# Claude Code

- Índice operativo y reglas en `AGENTS.md`. Empezar por
  `docs/core/CURRENT_STATE.md`, `PROJECT_CHARTER.md`, `REPOSITORY_MAP.md`,
  Track A/B y el roadmap intradía.
- Usa Plan Mode para cambios que afecten más de un documento canónico o módulo.
- Lee `docs/DOCS_INDEX.md` y solo los documentos asignados por routing; usa
  `rg` antes de abrir documentos largos; no releas todo el canon.
- No cargues `docs/archive/` salvo petición explícita o linaje.
- No crees subagentes por defecto; un objetivo por sesión; reporte corto; no
  ejecutes suites completas repetidas ni auditorías recursivas.
- Track A (TSMOM 4h, G0–G6) está PAUSADO; Track B (intradía automatizado) es el
  principal, aún sin implementar. Próximo paso: B1.
- Respeta gates irreversibles: no abras validation/test ni consumas
  presupuestos sin mandato USER. Procedimientos reutilizables en
  `.claude/skills/`.
