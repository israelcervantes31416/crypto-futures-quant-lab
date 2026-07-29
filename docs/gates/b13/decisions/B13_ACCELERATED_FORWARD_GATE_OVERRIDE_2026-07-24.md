# B13 — Override acelerado del gate forward (acto USER 2026-07-24)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** sustitución vinculante del plazo del gate forward de 28 días
por la evaluación acelerada de 72 horas, sus plazos y sus clasificaciones.
**Autoridad:** mandato USER 2026-07-24 (gate acelerado 72h con campaña Demo).
**Última revisión:** 2026-07-24
**Sustituye:** ninguno (el gate de 28 días NO se elimina; ver abajo).
**No contiene:** resultados de la evaluación acelerada.

## Decisión (DECISIÓN — acto USER)

- El gate histórico de 28 días definido en
  [`B13_FORWARD_CANDIDATE_FREEZE.md`](B13_FORWARD_CANDIDATE_FREEZE.md) y en el
  `shadow_gate` del config congelado **no se elimina ni se reescribe**; queda
  registrado formalmente como **`SUPERSEDED_BY_USER_ACCELERATED_GATE`** para
  esta decisión, por acto explícito del USER.
- La evaluación vigente es la **acelerada de 72 horas**, con campaña
  predictiva controlada en Binance Futures **Demo** (órdenes pequeñas,
  1×, ISOLATED) más el shadow público realtime preservado.
- **LIMITACIÓN declarada expresamente:** reducir el plazo de 28 días a 72
  horas disminuye la fuerza estadística del resultado. Un PASS acelerado es
  menos concluyente que el gate original y **no** se usará para afirmar
  rentabilidad. Esta limitación no exime de emitir la decisión final.

## Plazos vinculantes

- **Checkpoint overnight:** 2026-07-24 08:00 America/Mexico_City
  (= 2026-07-24T14:00:00Z). Dictámenes separados shadow/Demo; preliminar, no
  finaliza la campaña.
- **Cierre acelerado final:** exactamente al alcanzar
  **2026-07-26T22:43:38Z** (72 h desde el inicio oficial;
  ≈ 2026-07-26 16:43:38 America/Mexico_City). Sin extensión automática.
- Si por interrupciones no existen ≥36 horas operativas reales al cierre:
  clasificar actividad insuficiente o fallo técnico; **no prolongar** sin
  autorización USER.

## Consecuencias de un PASS acelerado

Un `B13_ACCELERATED_PASS` habilita únicamente una **recomendación controlada**
para una siguiente etapa supervisada por acto USER. No autoriza mainnet, no
autoriza dinero real y **`profitable_strategy_demonstrated=false` se
mantiene**: 72 horas no prueban sostenibilidad.

## Clasificaciones posibles del cierre

`B13_ACCELERATED_PASS` · `B13_ACCELERATED_FAIL` ·
`B13_ACCELERATED_INSUFFICIENT_ACTIVITY` · `B13_ACCELERATED_INVALID_TECHNICAL`
(criterios técnicos y económicos completos en el mandato USER 2026-07-24 y en
el config de campaña Demo congelado antes de la primera orden).
