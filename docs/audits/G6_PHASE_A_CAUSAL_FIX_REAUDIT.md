# Reauditoría independiente de la corrección G6R-M01 (Fase A) — FAIL

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** veredicto FAIL de la reauditoría focal read-only de la corrección G6R-M01
**Autoridad:** reauditoría independiente sobre commit exacto, con `git diff 26a0277..799a475` como índice
**Última revisión:** 2026-07-17
**Sustituye:** ninguno
**No contiene:** correcciones, integración, reserva, ejecución ni aperturas

**Head reauditado:** `799a475554d6bba9bd791d6ef14c8e492cbc1cd6` (PR #20)

## Dictamen

**FAIL — 0 BLOCKER, 1 MATERIAL, 0 MINOR, 0 NOTE.**

La corrección resuelve el síntoma de jitter de G6R-M01, pero lo hace
introduciendo un parámetro de recencia (`MARK_STALENESS_GUARD_MS`) que **no
está definido ni es derivable del contrato frozen v1.1, del config final ni
del resolver causal canónico v2.1**. El punto 8 del mandato obliga a
clasificarlo MATERIAL y detener.

| ID | Severidad | Hallazgo |
|---|---|---|
| G6P-M01 | MATERIAL | `g6eval/evaluability.py` introduce `MARK_STALENESS_GUARD_MS = SETTLEMENT_PERIOD_MS * 3 // 2` (12h = 1.5 periodos) como cota de carry-forward. La regla congelada **D-35** es carry-forward **ilimitado**: «el último `mark_price` no nulo del `funding_settlement` G3 con `event_time<=valuation_time`», sin cota de recencia. El motor canónico v2.1 (`g5eval/v2_1/engine.py`) no tiene código de staleness/expire/max_age: solo marca no evaluable cuando un símbolo **nunca** tuvo mark. El `configs/g6/g6_final.json` no contiene ningún campo `stale/settlement/period/window/1.5`. Por tanto la guarda es un parámetro nuevo, no derivable del contrato/config → MATERIAL (mandato punto 8). Riesgo: cambia la semántica congelada de evaluabilidad y podría, en otros datos, declarar NON_EVALUABLE (o EVALUABLE) por una cota inexistente en el frozen. |

## Evidencia positiva confirmada (todo lo demás pasa)

- **Preservación (puntos 1–2):** los 5 artefactos del intento previo
  reproducen byte-a-byte su hash registrado en el errata (control.json,
  phase_a, closure, access_log, auditoría post-run); la transición terminal
  histórica no se reescribió; el intento sigue marcado
  `PRE_ECONOMIC_EVALUABILITY / scientific_result_valid=false`.
- **Disponibilidad (punto 3):** `available_time <= valuation_time` gobierna
  la disponibilidad; sin look-ahead.
- **Mark futuro (punto 4):** un mark con `available_time > t` nunca cubre
  (test `test_future_mark_never_covers_earlier_slot`).
- **No exact-grid (punto 5):** no se exige `event_time == grid_time`; offsets
  de ms no anulan cobertura (puntos 9; `test_varied_ms_offsets…`).
- **Intersección (puntos 11–12):** BTC y ETH se evalúan por separado y se
  intersectan; símbolo ausente/incompleto/no declarado invalida el bloque
  común.
- **Reproducción offline (punto 13):** exact-grid → 0 bloques comunes;
  semántica corregida → 15 bloques, 1379/1380 intervalos cubiertos por
  símbolo (`test_incident_reproduction_old_zero_new_fifteen`, sobre marks
  congelados byte-hash pinados, sin economía/reserva/test).
- **Intactos (punto 14):** frozen v1.1 `e27f92bb…`, config `f8bdea0b…`,
  D-36…D-40, G5/N=1 y budgets validation 1/1 y test_opening 1/1 sin cambios.
- **Sin accesos indebidos (punto 15):** cero acceso a test, sin defaults
  silenciosos, bypasses ni TODO operativos.

## Remediación requerida (decisión humana; sin auto-corrección)

Dos rutas, ambas fuera de esta sesión:
1. Alinear la Fase A con D-35 **exactamente**: carry-forward ilimitado
   (`event_time<=valuation_time`), sin cota de staleness. Esto también
   corrige el jitter y reproduce 15 bloques; la detección de «hueco real» se
   limitaría a la ausencia total de mark por símbolo, como el resolver v2.1.
2. O ratificar humanamente una cota de staleness como parámetro nuevo del
   contrato (nueva versión + re-freeze + auditoría), si se considera
   científicamente deseable.

## Efecto

`G6_STATUS` pasa a `G6_PHASE_A_CAUSAL_FIX_REAUDIT_FAILED_NOT_AUTHORIZED`.
PR #20 **no** se fusiona. No se ejecutó la suite completa (reservada para un
PASS focal). No se reservó validation ni se ejecutó corrida. Budgets
intactos; test jamás accedido; G7 bloqueado.
