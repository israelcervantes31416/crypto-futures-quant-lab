# Validación interna del freeze G2 v2.1

**Estado:** INVALIDATED_BY_ROUND3_PENDING_NEW_REFREEZE
**Autoridad:** suites reproducibles, hashes y validators; no sustituye auditoría independiente
**Fecha:** 2026-07-16

- Implementación v2.1: oráculos sintéticos/adversariales D-25/D-26/D-27,
  riesgo, partición y control atómico PASS (1 skip de
  symlink por privilegio Windows).
- Suite completa: 512 PASS, 4 skips de red/symlink esperados.
- Validator repo: PASS (57 BibTeX, 35 ADR).
- Validator local-full: PASS WITH WARNINGS solo por procedencia Hull histórica.
- `py_compile` y `git diff --check`: PASS.
- Frozen v1/v2.0, config/ratificación v2.0, G3, G4 y split: hashes exactos.
- Bundle físico sellado warmup/development: input id `0057d85f…`, 12
  artefactos, manifest `e8a38b7b…`, source policy `f3ce36eb…` y policy efectivo
  con eligibility `0e547578…`; runtime sin materializador G3. Cero control/TrialRegistry/resultados, cero
  acceso validation/test y N=1 intacto.

La ronda 3 independiente terminó FAIL y está registrada en
`G2_V2_1_INDEPENDENT_AUDIT_ROUND3.md`. Este reporte queda como evidencia
histórica del refreeze rechazado; no autoriza pretrial ni selection trial.
