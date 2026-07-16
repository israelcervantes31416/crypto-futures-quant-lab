# G5 — Evaluación preinscrita (único selection_trial)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** superficie documental del gate G5 (índice, reproducción y estado)
**Autoridad:** acto humano `authorizations/G5_AUTHORIZATION_2026-07-15.md`; frozen G2 y D-23…D-33
**Sustituye:** ninguno (superficie nueva del gate)
**Última revisión:** 2026-07-15
**No contiene:** resultados de mercado, cierre de G5 ni autorización de G6

## Estado vinculante

[`G5_STATUS.json`](G5_STATUS.json): **`G5_BLOCKED_BEFORE_SELECTION_TRIAL`**.
La implementación está completa y probada; el único selection_trial **no fue
reservado ni ejecutado** porque el preflight fail-closed detectó tres fuentes
point-in-time ausentes exigidas por el frozen (tarifas verificables, shortfall
calibrado en development y specs point-in-time). **N=1 permanece intacto.**
Determinación completa: [`G5_SELECTION_TRIAL_REPORT.md`](G5_SELECTION_TRIAL_REPORT.md).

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
| [`pretrial/G5_SPLIT_MANIFEST.json`](pretrial/G5_SPLIT_MANIFEST.json) | manifest del split (sin precios) |
| Código | `g5eval/` (paquete), `configs/g5/` (config e identidades fijadas), `tests/test_g5_*.py` |

## Reproducción

```powershell
# Suite completa (sin red; incluye G3+G4+G5)
python -m unittest discover -s tests

# Preflight formal (produce el veredicto BLOCKED con los tres blockers)
python -m g5eval.cli preflight

# Split manifest real (solo timestamps; idempotente)
python -m g5eval.cli build-split-manifest
python -m g5eval.cli show-locked-partitions

# Verificaciones read-only
python -m g5eval.cli verify-protocol
python -m g5eval.cli verify-data
python -m g5eval.cli verify-g4
python -m g5eval.cli show-status
```

`execute-selection-trial`, `reserve-selection-trial` y `freeze-pretrial`
exigen confirmación explícita y un preflight READY; hoy fallan cerrado con los
tres blockers y conservan N=1.

## Criterios para la auditoría independiente

1. Verificar que la determinación de bloqueo se sigue solo de texto canónico,
   hashes y metadata (sin observar desempeño).
2. Verificar frozen intacto, split manifest recomputable, candado de
   particiones y presupuesto N=1 intacto.
3. Verificar que `g4sim/` no fue modificado y que la suite completa pasa.
4. El cierre administrativo de G5 y cualquier desbloqueo requieren actos
   humanos nuevos; **este gate no los autoriza**.
