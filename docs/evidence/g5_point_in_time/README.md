# Evidencia point-in-time G5 — índice

**Estado:** ACTIVE_CANONICAL
**Canónico para:** superficie de la subfase de investigación de evidencia G5
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## Estado de la subfase

**`G5_EVIDENCE_PARTIALLY_RESOLVED_HUMAN_DECISION_REQUIRED`** — veredictos: G5-BLK-001 `RESOLVED_WITHIN_FROZEN_V1`,
G5-BLK-002 `REQUIRES_HUMAN_PROTOCOL_DECISION`, G5-BLK-003 `PARTIALLY_RESOLVED`. N=1 intacto;
En el PR #7, `G5_STATUS.json` no cambió y quedó
`G5_BLOCKED_BEFORE_SELECTION_TRIAL`. El acto USER posterior de transición,
fuera de ese PR, cerró v1 no ejecutable y movió el estado general a
`G5_V2_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT_G6_BLOCKED`; este paquete
conserva la evidencia que fundamentó el cierre v1 y el linaje de D-34.

| Documento | Contenido |
|---|---|
| `G5_EVIDENCE_RESEARCH_STATUS.json` | estado machine-readable con verdictos y hashes |
| `G5_OFFICIAL_SOURCE_REGISTRY.json` | afirmaciones ligadas a snapshots verificables |
| `G5_SEARCH_LOG.json` | búsquedas (positivas y negativas) con hash encadenado |
| `G5_FROZEN_REQUIREMENT_MATRIX.md` | requisito literal del frozen por blocker |
| `G5_FEE_EVIDENCE_REPORT.md` | evidencia de tarifas y fallback congelado |
| `G5_SHORTFALL_EVIDENCE_REPORT.md` | inventario de microestructura y determinación |
| `G5_SPECS_EVIDENCE_REPORT.md` | cronología oficial de specs y huecos |
| `G5_TEMPORAL_COVERAGE_REPORT.md` | cobertura de development y bloques evaluables |
| `G5_BLOCKER_VERDICTS.md` | veredicto razonado por blocker |
| `G5_REMEDIATION_IMPLEMENTATION_REPORT.md` | qué se implementó y qué no (y por qué) |
| `G5_REMAINING_LIMITATIONS.md` | limitaciones honestas restantes |
| `G5_HUMAN_DECISION_PACKET.md` | decisiones humanas pendientes con opciones |
| `G5_EVIDENCE_RESEARCH_CLOSURE.md` | cierre de la subfase |

Código: `g5evidence/` (adquisición allowlisted, snapshots inmutables, verdictos
reproducibles; CLI `python -m g5evidence.cli`). Evidencia local (ignorada por
Git): `evidence_local/g5_point_in_time/` (24 snapshots sellados).
