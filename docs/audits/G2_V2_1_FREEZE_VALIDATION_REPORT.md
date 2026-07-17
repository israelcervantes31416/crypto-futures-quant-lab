# Validación interna del freeze G2 v2.1

**Estado:** ACTIVE_VALIDATION_RECORD_PENDING_FIFTH_INDEPENDENT_AUDIT
**Autoridad:** suites reproducibles, hashes y validators; no sustituye auditoría independiente
**Fecha:** 2026-07-16

- Implementación v2.1: oráculos sintéticos/adversariales D-25/D-26/D-27,
  riesgo, partición, resultado semántico y control atómico PASS.
- Suite completa: 529 PASS, 4 skips de red opt-in/symlink esperados.
- Validator repo: PASS (57 BibTeX, 35 ADR).
- Validator local-full: PASS WITH WARNINGS solo por procedencia Hull histórica.
- `py_compile` y `git diff --check`: PASS.
- Frozen v1/v2.0, config/ratificación v2.0, G3, G4 y split: hashes exactos.
- Bundle físico sellado warmup/development: input id `0057d85f…`, 12
  artefactos, manifest `e8a38b7b…`, source policy `f3ce36eb…` y policy efectivo
  con eligibility `0e547578…`; runtime sin materializador G3. Cero control/TrialRegistry/resultados, cero
  acceso validation/test y N=1 intacto.

La ronda 4 independiente terminó FAIL y está preservada en
`G2_V2_1_INDEPENDENT_AUDIT_ROUND4.md`. Su BLOCKER y tres MATERIAL fueron
corregidos en source commit `9a7bd90cb0159ea0da64db7583a27ef44ee8dacb`:
inventario exacto de resultados y
reclasificación, cleanup de claim, seed D-26 literal y canon de rondas 1–4.
El refreeze está sellado; la quinta auditoría fresh/read-only sigue pendiente. Este
reporte no autoriza pretrial ni selection trial.
