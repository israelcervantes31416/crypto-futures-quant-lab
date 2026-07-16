# Transición gobernada de G5 v1 a candidata v2

**Estado:** ACTIVE_TRANSITION_RECORD
**Canónico para:** frontera entre la v1 inmutable y la candidata v2
**Autoridad:** acto USER de transición 2026-07-16
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** ratificación, freeze ni autorización de ejecución v2

V1 se conserva como protocolo frozen no ejecutable y auditado. V2 vive en
`docs/gates/g2/candidates/v2/`, `configs/g5/v2/` y `g5eval/v2/`; no modifica
ni hereda implícitamente valores no declarados.

V2 conserva estrategia, universo, frecuencias, split, objetivo, bootstrap,
clasificación, benchmark, riesgo, causalidad, funding G3 y presupuesto N=1.
Solo propone: fee taker fijo 0.0005 por lado; shortfall fijo base/adverse/stress
pendiente de ratificación; y cantidades/nocionales continuos sin reconstrucción
histórica de specs. Las specs venue-exact se difieren a G7 testnet.

La transición no migra ni consume el N=1 de v1. Antes de cualquier trial v2
deben coexistir ratificación humana versionada, bytes v2 congelados con hash,
auditoría independiente aprobatoria, config coincidente y validación completa.
Hasta entonces toda ruta de freeze/reserva/ejecución falla cerrada.
