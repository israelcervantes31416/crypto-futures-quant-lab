---
id: knowledge-log
type: log
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-29
sources: []
related: ["01_KNOWLEDGE/INDEX.md"]
tags: ["log", "entrypoint"]
aliases: ["Knowledge Log"]
---

# Log de conocimiento

Registro append-only. Las entradas nuevas se añaden al final.

## [2026-07-28] foundation | Obsidian LLM Wiki foundation created

- Rama: `tooling/obsidian-knowledge-foundation`.
- Commit base: `868f20848f124e26c740b1cdad17ccf04191f129`.
- Documentos fuente: los ocho archivos enumerados en
  [`SOURCE_REGISTRY.md`](10_sources/SOURCE_REGISTRY.md).
- Páginas creadas: portal de workspace y 30 páginas bajo `01_KNOWLEDGE/`.
- Conflicto registrado: `CONFLICT-BIB-001`, estado `OPEN`.
- Validación ejecutada: `python scripts/validate_knowledge.py` — PASS inicial,
  34 páginas derivadas.

## [2026-07-28] lint | Foundation validation completed

- `validate_knowledge.py`: PASS, 35 páginas derivadas.
- `git diff --check`: PASS.
- `.obsidian/`: ignorado por `.gitignore`; Codex no escribió su configuración.
  `workspace.json` cambió concurrentemente por un proceso local y se conservó.
- Rutas canónicas/operativas: sin movimientos ni cambios detectados.

## [2026-07-29] gate | Allowlist canónica de Python reparada

- Rama: `maintenance/knowledge-validator-allowlist`; PR #75; merge `69e3491`.
- Causa: `scripts/validate_knowledge.py` entró en PR #74 sin registrarse en
  `EXPECTED_PYTHON_FILES`, único motivo de FAIL en `--mode repo`.
- Resultado: `validate_research.py --mode repo` PASS; sin tocar decisiones,
  gates ni superficie económica.

## [2026-07-29] mission | Misión intradía integrada, no ejecutada

- Rama: `docs/mission-intraday-alpha-discovery`; commit base `69e3491`;
  commit `d1a5fd4`; PR #76.
- Canon: [`docs/NEXT_MISSION.md`](../docs/NEXT_MISSION.md) pasa a
  `ECONOMIC_MISSION_MANDATED_NOT_STARTED` y enruta el mandato USER
  [`docs/missions/INTRADAY_ALPHA_DISCOVERY.md`](../docs/missions/INTRADAY_ALPHA_DISCOVERY.md).
- Consumidores actualizados por enlace: `docs/CURRENT_STATE.md`,
  `docs/DOCS_INDEX.md`, `docs/START_HERE.md`, `AGENTS.md`, `CLAUDE.md`.
- Wiki derivada actualizada: `INDEX.md`, `40_research/RESEARCH_INDEX.md`,
  `20_wiki/authority/CURRENT_PROJECT_STATE.md`.
- Ejecución económica: no iniciada. Ninguna fase de la misión se ejecutó y
  VALIDATION/TEST no se abrieron.
- Validación: `validate_research.py --mode repo` PASS;
  `unittest tests.test_canonical_docs` OK; `validate_knowledge.py` PASS;
  `git diff --check` limpio.

## [2026-07-29] research | B25 reproducido con diferencias explicadas

- Rama: `research/b25-reproduction`; commit base `4d8b37e`.
- Unidad: FASE 2 de la misión intradía, sólo preflight y reproducción.
- Resultado: `B25_REPRODUCED_WITH_EXPLAINED_DIFFERENCES`. Dos corridas
  independientes; una única diferencia en todo el payload: `protocol_sha256`.
- Diferencia 1: el digest del freeze cubre `created_utc`, así que cambia entre
  corridas; por contenido el protocolo es idéntico.
- Diferencia 2: `b25engine/replay.py` en `main` no es el archivo congelado
  (commit `a41c584`, `fix(b26)`); se restauró desde el baseline `d642cb2`. Las
  otras 20 fuentes económicas coinciden con `main`.
- Efecto económico del drift: no medido; pertenece a la atribución B25→B26.
- Evidencia: [`docs/gates/b25/reproduction/`](../docs/gates/b25/reproduction/B25_REPRODUCTION_2026-07-29.md);
  página derivada [`40_research/B25_REPRODUCTION.md`](40_research/B25_REPRODUCTION.md).
- Integridad: freeze externo, `B25_PROTOCOL_FREEZE.json` y
  `B25_TRAIN_RESULT.json` sin cambios; VALIDATION/TEST no se abrieron.
