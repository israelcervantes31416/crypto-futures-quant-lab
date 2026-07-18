# Mapa del repositorio

**Estado:** ACTIVE_CANONICAL
**Canónico para:** clasificación de rutas y su reutilización en Track B
**Autoridad:** realineación intradía 2026-07-17
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** instrucciones operativas ni estado de gate

Categorías: ACTIVE_SHARED (común a ambos tracks) · TRACK_A · TRACK_B_FUTURE ·
LOCAL_DATA · CANONICAL_EVIDENCE · ARCHIVE · TO_REVIEW.

| Ruta | Categoría | Reutilizable en Track B |
|---|---|---|
| `AGENTS.md` | ACTIVE_SHARED | sí (índice operativo) |
| `CLAUDE.md` | ACTIVE_SHARED | sí |
| `README.md` | ACTIVE_SHARED | sí |
| `references.bib` | ACTIVE_SHARED | sí (base bibliográfica) |
| `bibliografia/` | ACTIVE_SHARED | sí (validador, notas, manifests) |
| `docs/core/` | ACTIVE_SHARED | sí (charter, estado, políticas, mapas) |
| `docs/theory/` | ACTIVE_SHARED | sí (métodos; ver mapa de reutilización) |
| `docs/references/` | ACTIVE_SHARED | sí |
| `docs/specs/` | ACTIVE_SHARED | adaptar a event-driven/intradía |
| `docs/tracks/` | ACTIVE_SHARED | sí (define ambos tracks) |
| `docs/roadmap/` | TRACK_B_FUTURE | sí (B0–B10) |
| `configs/` | ACTIVE_SHARED | parcial (TSMOM en `configs/g5`,`g6`) |
| `schemas/` | ACTIVE_SHARED | patrón reutilizable |
| `tests/` | ACTIVE_SHARED | patrón; nuevos tests intradía |
| `g3data/` | TRACK_A + ADAPT | adquisición → adaptar a 1m (B2) |
| `g4sim/` | TRACK_A + ADAPT | motor causal → event-driven (B3) |
| `g5eval/` | TRACK_A | bootstrap/clasificación/particiones reutilizables |
| `g5evidence/` | TRACK_A / LOCAL_DATA | evidencia point-in-time |
| `g6eval/` | TRACK_A | evaluabilidad/registry/state-machine reutilizables |
| `docs/gates/g2..g6/` | TRACK_A | contratos/estados TSMOM (referencia) |
| `data/` | LOCAL_DATA | datos de mercado (no versionados) |
| `artifacts/` | CANONICAL_EVIDENCE / LOCAL_DATA | g6 validation invalidada (versionada); g4/g5 local |
| `evidence_local/` | LOCAL_DATA | local |
| `docs/archive/` | ARCHIVE | linaje, no autoridad |
| `.agents/`, `.claude/` | ACTIVE_SHARED | skills y reglas de agente |

## Reglas de esta tarea

No se movieron los paquetes `g3data`–`g6eval`, no se reorganizaron imports, no
se renombraron paquetes ni hubo refactor masivo. Los módulos marcados
TRACK_A + ADAPT son los principales candidatos a reutilización en Track B
(ver `docs/theory/INTRADAY_THEORY_REUSE_MAP.md`).
