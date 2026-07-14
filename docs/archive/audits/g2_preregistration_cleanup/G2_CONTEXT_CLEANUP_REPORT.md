> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/DOCS_INDEX.md`.

# Reporte de limpieza y consolidación del contexto G2

**Fecha:** 2026-07-14

**Base de limpieza:** commit `c304390` (`G2: corregir estados, congelacion y hash`)
**Alcance:** 79 archivos versionados al iniciar la fase; estructura `docs/`, enlaces Markdown e instrucciones activas. No se reauditaron fuentes ni decisiones científicas.

## 1. Método

1. Inventario con `git ls-files` y árbol de `docs/`.
2. Lectura completa de handoffs, propuestas y arquitectura documental candidatas a archivo.
3. Búsqueda de enlaces/referencias entrantes por ruta y nombre.
4. Clasificación por autoridad actual; movimiento solo mediante `git mv`.
5. Actualización de mapa, punto de entrada, referencias y políticas del validador.
6. Verificación de enlaces, estados, binarios y ambos modos del validador.

## 2. Inventario clasificado

| Clasificación | Archivos o patrones revisados | Tratamiento y motivo |
|---|---|---|
| `CANONICAL_ACTIVE` | `AGENTS.md`, `README.md`, `01_EXECUTIVE_SUMMARY.md`, `02_DECISIONS.md`, `03_BIBLIOGRAPHY.md`, `04_OPEN_DECISIONS.md`, `05_SOURCE_TRACEABILITY.md`, `references.bib` | Conservados. Una fuente operativa por contexto, mapa, resumen, ADR, preguntas, bibliografía y trazabilidad. |
| `CANONICAL_ACTIVE` | `docs/knowledge/G2_READINESS_BRIEF.md`, `docs/preregistration/{README.md,G2_PREREGISTRATION_TEMPLATE.md,G2_DECISION_PACKET.md,G2_PREREGISTRATION_STATUS.json}`, `docs/roadmaps/ROADMAP.md` | Conservados. Estado G2, formulario/decisión y secuencia de gates. |
| `ACTIVE_SUPPORTING` | `.gitignore`, `.gitattributes`, `bibliografia/{README.md,REDISTRIBUTION_POLICY.md,sources_manifest.csv,hash_preregistration.py,validate_research.py}`, `tests/test_hash_preregistration.py` | Conservados. Seguridad, reproducibilidad, hashing y validación. |
| `ACTIVE_SUPPORTING` | `bibliografia/notes/*.md` (6), `bibliografia/notes/manual/*.md` (16), `bibliografia/manual_acquisition/ACQUISITION_REQUESTS.md`, `bibliografia/user_provided/inbox/README.md`, `bibliografia/user_provided/manifests/{manual_bibliography_manifest.csv,rename_log.json}` | Conservados. Lectura, procedencia, adquisiciones y material local sin versionar. |
| `ACTIVE_SUPPORTING` | `docs/architecture/{SYSTEM_BLUEPRINT.md,COST_MODEL_SPEC.md,LEVERAGE_AND_RISK_POLICY.md}`, `docs/research/{CRYPTO_FUTURES_DUE_DILIGENCE.md,MVP_STRATEGY_AND_FREQUENCY.md}`, `docs/knowledge/{QUANT_CRYPTO_FUTURES_DOMAIN_DOSSIER.md,QUANT_RESEARCH_METHODS_PLAYBOOK.md,READING_LEDGER.md}`, `docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md` | Conservados. Soporte técnico/metodológico y evidencia vigente sin competir con el estado canónico. |
| `ACTIVE_SUPPORTING` | `docs/audit/bibliography_manual/MANUAL_BIBLIOGRAPHY_G2_RECOMMENDATIONS.md` | Conservado como recomendación de lectura referenciada por `AGENTS.md`; no ratifica G2. |
| `HISTORICAL_EVIDENCE` | `docs/decisions/{G1_DECISION_PACKET.md,G1_RATIFICATION_TEMPLATE.md}` | Conservados. Evidencia del cierre G1 y baseline del tag `g1-ratified`. |
| `HISTORICAL_EVIDENCE` | `docs/history/{CHANGELOG_RESEARCH_V1.md,CHANGELOG_RESEARCH_V1_1.md,CHANGELOG_RESEARCH_V1_2.md,CHANGELOG_POST_G1.md}` | Conservados. Cronología; no son instrucciones operativas. |
| `HISTORICAL_EVIDENCE` | `docs/history/{DOCUMENTATION_ARCHITECTURE_PROPOSAL.md,08_PROPOSALS_AND_RECOMMENDATIONS.md}` | Movidos desde rutas activas y marcados `HISTÓRICO / SUPERADO`; sus decisiones/propuestas pertenecen a v1.1. |
| `SUPERSEDED_HANDOFF` | `TRADING_RESEARCH_V1_1_HANDOFF.md`, `TRADING_RESEARCH_V1_2_HANDOFF.md` | Movidos de `docs/handoffs/` a `docs/history/` y marcados superados. `AGENTS.md` reemplaza su función operativa. |
| `AUDIT_RECORD` | `docs/audit/v1/`, `docs/audit/v1_1/`, `docs/audit/v1_2/`, `docs/audit/g1/`, `docs/audit/bibliography_manual/MANUAL_BIBLIOGRAPHY_AUDIT_REPORT.md`, este reporte | Conservados íntegros salvo actualización de una ruta en el reporte G1. Son evidencia, no estado vigente. |
| `OBSOLETE_DUPLICATE` | `00_RESEARCH_MERGE_PLAN.md`, `bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md` | Ya no estaban versionados/activos al iniciar; permanecen recuperables en historia Git y respaldos ignorados. No se efectuó eliminación adicional. |
| `REQUIRED_SOURCE_MATERIAL` | `docs/source_material/Marco de investigación a fondo.pdf`, `docs/source_material/MVP Trading Cuantitativo en Python.pdf` | Conservados byte a byte; son las dos excepciones históricas permitidas. |
| `LOCAL_ONLY_IGNORED` | `_baseline_original_*`, `_pre_claude_review_*`, `_archive_deprecated_*`, `_pre_v12_cleanup_*`, `_pre_expert_consolidation_*`, `bibliografia/open_access/`, `bibliografia/official_documents/`, `bibliografia/user_provided/*` salvo README/manifests | No versionados y no tocados. Incluyen respaldos y material privado/local. |

## 3. Movimientos

| Origen | Destino | Motivo |
|---|---|---|
| `docs/handoffs/TRADING_RESEARCH_V1_1_HANDOFF.md` | `docs/history/TRADING_RESEARCH_V1_1_HANDOFF.md` | Handoff superado con gates y conteos antiguos. |
| `docs/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md` | `docs/history/TRADING_RESEARCH_V1_2_HANDOFF.md` | Handoff superado; contenía próximos pasos ya completados. |
| `docs/architecture/DOCUMENTATION_ARCHITECTURE_PROPOSAL.md` | `docs/history/DOCUMENTATION_ARCHITECTURE_PROPOSAL.md` | Decisión documental v1.1 reemplazada por `AGENTS.md`/`README.md`. |
| `docs/research/08_PROPOSALS_AND_RECOMMENDATIONS.md` | `docs/history/08_PROPOSALS_AND_RECOMMENDATIONS.md` | Propuestas v1.1, incluida una recomendación de G1 ya ejecutada. |

## 4. Eliminaciones

Ninguna. No se identificó otro duplicado versionado cuya eliminación aportara más claridad que su archivo histórico. Todo movimiento es recuperable directamente desde Git.

## 5. Enlaces y síntesis

- `README.md` dejó de presentar la validación v1.2 y el handoff v1.2 como vigentes; ahora apunta al validador/pruebas actuales y a historia/auditorías.
- `AGENTS.md` declara `docs/history/` como no operativo y concentra estado, prohibiciones, lectura mínima y siguiente acción humana.
- El reporte G1 apunta a la nueva ruta histórica del handoff v1.2.
- Los documentos movidos no contenían enlaces Markdown relativos que se rompieran; recibieron una advertencia histórica visible.
- El validador conserva requisitos estrictos para canon, ADR, G2, seguridad, enlaces y hashes, pero trata `docs/audit/` y `docs/history/` por política de directorio en vez de enumerar cada reporte histórico.

## 6. Riesgos y controles

| Riesgo | Control |
|---|---|
| Un agente sigue próximos pasos antiguos | Banners `HISTÓRICO / SUPERADO`; `AGENTS.md` es entrada única; no queda `docs/handoffs/` activo. |
| Movimiento rompe referencias | Búsqueda de enlaces entrantes + comprobación automática de enlaces Markdown. |
| Historia se pierde | Cero eliminaciones; movimientos con `git mv`; auditorías, ADR y changelogs preservados. |
| Validador se debilita | Solo se elimina inventario rígido de reportes históricos; controles canónicos, tags G1, G2, secretos, binarios y enlaces permanecen estrictos. |
| Material privado entra al índice | Revisión de extensiones y `git status --ignored`; respaldos/materiales locales permanecen ignorados. |

## 7. Resultado esperado

Ruta inequívoca: `AGENTS.md` → `README.md` → `02_DECISIONS.md`/`04_OPEN_DECISIONS.md` → documento canónico de la tarea. Para la próxima acción: `G2_READINESS_BRIEF.md` → `docs/preregistration/`. El estado sigue `G2_READY_FOR_HUMAN_RATIFICATION`; no hay freeze, manifest ni autorización de G3.
