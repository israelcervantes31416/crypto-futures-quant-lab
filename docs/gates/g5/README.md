# G5 — v2.1 corregida tras ronda 4, pendiente de refreeze

**Estado:** ACTIVE_CANONICAL
**Canónico para:** superficie documental del gate G5 (índice, reproducción y estado)
**Autoridad:** actos USER de G5/transición/ratificación; frozen G2 v1/v2.0 y D-23…D-35
**Sustituye:** ninguno (superficie nueva del gate)
**Última revisión:** 2026-07-16
**No contiene:** resultados de mercado, cierre de G5 ni autorización de G6

## Estado vinculante

[`G5_STATUS.json`](G5_STATUS.json):
**`G5_V2_1_CORRECTED_AFTER_ROUND4_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED`**. V1 quedó
`G5_V1_CLOSED_AS_NOT_EXECUTABLE_N1_UNCONSUMED`: 0/45 bloques evaluables, sin
reserva/ejecución, resultado o clasificación. V2 conserva la estrategia y
usa research continuous, fee 0.0005 y shortfall ratificado 3/6/12 bps. V2.0
está frozen, pero la auditoría independiente terminó FAIL por 8 BLOCKER y 4
MATERIAL. D-35/v2.1 corrigen esos hallazgos en rutas nuevas y ya tienen
  implementación/oráculos sintéticos. Las rondas v2.1 1–4 rechazaron freezes
  antes de N=1. La ronda 4 rechazó el refreeze por aceptación semántica del
  resultado, cleanup del claim, seed efectiva D-26 y router canónico. Las
  correcciones están implementadas; faltan source commit, refreeze y quinta
  auditoría fresh. No hubo
integración, reserva ni ejecución. **N=1 permanece intacto.**

## Índice de la superficie G5

| Documento | Contenido |
|---|---|
| [`G5_EVALUATION_CONTRACT.md`](G5_EVALUATION_CONTRACT.md) | requisitos normativos G5-001…G5-012 y frontera del motor |
| [`G5_PROTOCOL_IMPLEMENTATION_MAP.md`](G5_PROTOCOL_IMPLEMENTATION_MAP.md) | matriz requisito congelado → frozen → código → prueba → artefacto |
| [`G5_PARTITION_LOCK_REPORT.md`](G5_PARTITION_LOCK_REPORT.md) | split real 60/20/20 (solo timestamps) y candado FAILED_CLOSED |
| [`G5_PRETRIAL_VALIDATION_REPORT.md`](G5_PRETRIAL_VALIDATION_REPORT.md) | suites, validadores y cobertura de las 60 pruebas pretrial |
| [`G5_SELECTION_TRIAL_REPORT.md`](G5_SELECTION_TRIAL_REPORT.md) | bloqueo formal pre-trial (G5-BLK-001/002/003) y ruta de desbloqueo |
| [`G5_RESULTS_SUMMARY.md`](G5_RESULTS_SUMMARY.md) | ausencia declarada de resultados |
| [`G5_LIMITATIONS.md`](G5_LIMITATIONS.md) | limitaciones honestas y trabajo pre-freeze futuro |
| [`v1/G5_V1_EXECUTABILITY_CLOSURE.md`](v1/G5_V1_EXECUTABILITY_CLOSURE.md) | cierre pretrial de v1 como no ejecutable |
| [`v1/G5_V1_EXECUTABILITY_STATUS.json`](v1/G5_V1_EXECUTABILITY_STATUS.json) | estado v1 y prueba de N=1 |
| [`../g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT.md`](../g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT.md) | draft v2 preservado como linaje |
| [`../g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md`](../g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md) | acto USER que resuelve O-21 |
| [`../g2/frozen/G2_PREREGISTRATION_v2.0.md`](../g2/frozen/G2_PREREGISTRATION_v2.0.md) | protocolo v2.0 ratificado y frozen |
| [`../g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json`](../g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json) | estado/hash/config final machine-readable |
| [`../../audits/G2_V2_FREEZE_VALIDATION_REPORT.md`](../../audits/G2_V2_FREEZE_VALIDATION_REPORT.md) | validación interna post-freeze; no independiente |
| [`../../audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md`](../../audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md) | dictamen independiente FAIL; N=1 intacto |
| [`../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND2.md`](../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND2.md) | segundo dictamen v2.1 FAIL; corrección sin N=1 |
| [`../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND3.md`](../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND3.md) | tercer dictamen v2.1 FAIL; corrección sin N=1 |
| [`../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND4.md`](../../audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND4.md) | cuarto dictamen v2.1 FAIL; corrección sin N=1 |
| [`../g2/candidates/v2.1/G2_PREREGISTRATION_v2.1.md`](../g2/candidates/v2.1/G2_PREREGISTRATION_v2.1.md) | fuente candidata del protocolo v2.1 ratificado |
| [`../g2/ratifications/G2_V2_1_RATIFICATION.md`](../g2/ratifications/G2_V2_1_RATIFICATION.md) | autoridad USER D-35 y workflow condicionado |
| [`../g2/frozen/G2_PREREGISTRATION_v2.1.md`](../g2/frozen/G2_PREREGISTRATION_v2.1.md) | protocolo v2.1 frozen y SHA-256 externo |
| [`pretrial/G5_SPLIT_MANIFEST.json`](pretrial/G5_SPLIT_MANIFEST.json) | manifest del split (sin precios) |
| Código | `g5eval/` (v1), `g5eval/v2/` (v2.0), `g5eval/v2_1/`, configs/schemas/tests v2.1 |

## Reproducción

```powershell
# Suite completa (sin red; incluye G3+G4+G5)
python -m unittest discover -s tests

# Preflight v1 histórico (mantiene el diagnóstico de no ejecutabilidad)
python -m g5eval.cli preflight

# V2 frozen: validación de hashes y barrera post-freeze, sin datos reales
python -m g5eval.v2.cli verify-v2-config
python -m g5eval.v2.cli verify-v2-frozen
python -m g5eval.v2.cli verify-frozen-hash
python -m g5eval.v2.cli verify-ratification-guard
python -m g5eval.v2.cli self-check

# V2.1 pre-freeze: solo config y oráculos sintéticos; no input económico
python -m unittest tests.test_g5_v21_causality_partitions tests.test_g5_v21_portfolio_costs tests.test_g5_v21_exact_once_artifacts tests.test_g5_v21_protocol_guards

# Split manifest real (solo timestamps; idempotente)
python -m g5eval.cli build-split-manifest
python -m g5eval.cli show-locked-partitions

# Verificaciones read-only
python -m g5eval.cli verify-protocol
python -m g5eval.cli verify-data
python -m g5eval.cli verify-g4
python -m g5eval.cli show-status
```

La CLI v2.1 expone una superficie fija de readiness/reserva/ejecución
sin parámetros económicos. `reserve` deriva readiness de artefactos y en el
estado actual falla cerrado porque aún no existen refreeze válido, auditoría
PASS y pretrial.
No hay comandos para cambiar shortfall, abrir validation/test/G6 o conectar
testnet/live.

## Criterios para la auditoría independiente

1. Verificar que la determinación de bloqueo se sigue solo de texto canónico,
   hashes y metadata (sin observar desempeño).
2. Verificar frozen intacto, split manifest recomputable, candado de
   particiones y presupuesto N=1 intacto.
3. Verificar que el motor v2.1 propio aplica shortfall/fee/funding disjuntos,
   riesgo pre/post fill y control D-25/D-26/D-27 sin reutilizar la frontera G4.
4. Verificar bundle fijo sin materializador G3, control atómico y retry tipado.
5. Verificar ratificación/refreeze presentes, trial no autorizado y G6 bloqueado.
