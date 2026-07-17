# Auditoría independiente v2.1 — ronda 1

**Estado:** ACTIVE_AUDIT_RECORD

**Canónico para:** evidencia FAIL de la primera ronda independiente v2.1 antes de N=1

**Autoridad:** cuatro contextos fresh/read-only sobre commit exacto

**Última revisión:** 2026-07-16

**Sustituye:** ninguno; el audit final PASS se versionará por separado

**No contiene:** resultados económicos, reserva, autorización de trial ni apertura de G6

**Veredicto:** FAIL

**Commit auditado:** `3b9b092492787bd6fd521ffd6c9fff1255ec0b65`

**Contextos:** cuatro agentes fresh/read-only

**Conteos reportados:** 12 BLOCKER, 12 MATERIAL, 3 MINOR y 7 NOTE antes de consolidar duplicados
**N=1:** intacto; no registry, resultados, pretrial ni acceso económico a validation/test

## Hallazgos consolidados

Los hallazgos BLOCKER/MATERIAL cubrieron: lectura de la primera fila validation
y hash del artefacto completo durante materialización; binding insuficiente al
run G3 y fronteras; symlink/junction; causalidad de liquidación por
`available_time`; hard gross post-fill y fill inmediatamente liquidable;
revalidación de caps/margen; elegibilidad D-25; controles D-26; pin de source y
audit eludible; input económico leído antes de reservar; registry con path
alternativo y state machine desconectada; retry sin categoría técnica;
precisión Decimal ambiental; no-overwrite/durabilidad; schema bundle e
invariantes incompletos; contrato funding v1 contradictorio; y IDs de evidencia
inexistentes.

## Disposición

La ronda 1 invalida el freeze preliminar para cualquier pretrial/trial. Se
corrige sin consumir N=1, se regenera el freeze/hash v2.1 y se exige otra ronda
de cuatro auditorías fresh/read-only con cero BLOCKER/MATERIAL. Este documento
no es el audit final PASS.
