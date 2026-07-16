# Validación interna del freeze G2 v2.1

**Estado:** ACTIVE_VALIDATION_RECORD
**Autoridad:** suites reproducibles, hashes y validators; no sustituye auditoría independiente
**Fecha:** 2026-07-16

- Implementación v2.1: 41 oráculos sintéticos/adversariales PASS (1 skip de
  symlink por privilegio Windows).
- Suite completa: 501 PASS, 4 skips de red/symlink esperados.
- Validator repo: PASS (57 BibTeX, 35 ADR).
- Validator local-full: PASS WITH WARNINGS solo por procedencia Hull histórica.
- `py_compile` y `git diff --check`: PASS.
- Frozen v1/v2.0, config/ratificación v2.0, G3, G4 y split: hashes exactos.
- Bundle físico G3 derivado solo de warmup/development: input id `0057d85f…`,
  12 artefactos y policy `71c40c31…`; cero TrialRegistry/resultados, cero
  acceso validation/test y N=1 intacto.

El dictamen independiente sigue pendiente y debe operar en contextos fresh,
read-only sobre el commit del freeze. Nada de este reporte autoriza pretrial o
selection trial.
