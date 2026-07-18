# Reauditoría independiente final de la semántica causal D-35 (Fase A) — PASS

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** veredicto PASS de la reauditoría focal read-only de la corrección G6P-M01
**Autoridad:** reauditoría independiente sobre commit exacto, con `git diff 799a475..e8a8283` como índice
**Última revisión:** 2026-07-17
**Sustituye:** ninguno; cierra el FAIL G6P-M01 de `G6_PHASE_A_CAUSAL_FIX_REAUDIT.md`
**No contiene:** economía, reserva, aperturas ni autorización de G7

**Head reauditado:** `e8a8283c85e37ea2d62ef451841a92c059aa1769` (PR #20)

## Dictamen

**PASS — 0 BLOCKER, 0 MATERIAL, 0 MINOR, 0 NOTE.**

La corrección elimina el parámetro no canónico (G6P-M01) y aplica
exactamente la semántica congelada D-35: carry-forward causal **ilimitado**,
sin cota de staleness, idéntico al resolver del motor v2.1.

## Verificación (12 puntos, 22/22 sondas sustantivas)

1. **Guarda eliminada:** `MARK_STALENESS_GUARD_MS`, `SETTLEMENT_PERIOD_MS`
   (como expiración), el multiplicador `1.5`, `max_age` y `stale_after` no
   existen en `g6eval/evaluability.py`. La palabra «staleness» aparece solo
   en la prosa que documenta su ausencia.
2. **D-35 literal:** `usable_at` = `record.available_time <= valuation_time`
   (último mark no nulo disponible, carry-forward ilimitado, sin look-ahead,
   sin igualdad con grid, sin proxies/backfills).
3. **Pre-primer-mark:** no cobertura antes del primer mark causal.
4. **Mark futuro:** `available_time > valuation_time` nunca cubre un slot
   anterior.
5. **Sin expiración:** un mark permanece usable tras >1.5 periodos e incluso
   100 bloques después.
6. **Equivalencia v2.1:** `_symbol_coverage` coincide, intervalo a intervalo,
   con la regla del resolver del motor (`self.marks` retiene el último valor;
   cubierto sii existe mark con `available_time<=t`) sobre una serie con
   jitter y huecos.
7. **Intersección por símbolo:** BTCUSDT y ETHUSDT evaluados por separado e
   intersectados; un primer mark tardío en un símbolo reduce los bloques
   comunes.
8. **Símbolo sin mark:** ETH ausente ⇒ 0 bloques comunes.
9. **Evidencia previa intacta:** los 5 artefactos del intento invalidado
   reproducen byte-a-byte su hash (control.json, phase_a, closure,
   access_log, auditoría post-run); sigue `scientific_result_valid=false`,
   `invalidation_reason=G6R-M01`.
10. **Reproducción offline (sin abrir validation):** exact-grid antigua → 0
    bloques comunes; D-35 corregida → 15; 1379/1380 intervalos cubiertos por
    símbolo, sobre marks congelados byte-hash pinados.
11. **Intactos:** frozen v1.1 `e27f92bb…`, config `f8bdea0b…`, G5/N=1 y
    budgets validation 1/1 y test_opening 1/1.
12. **Bloqueos:** cero acceso a test, sin parámetros nuevos, sin bypasses ni
    TODO operativos; `g6_authorized=false`, `g7_authorized=false`,
    `test_final_locked=true`.

## Pruebas

Compilación OK; batería focal 86 tests OK (causalidad, jitter, carry-forward,
intersección, runner, equivalencia, canon); reproducción offline 0→15;
**suite completa: 596 tests OK (4 skips conocidos)**; validator repo PASS;
`git diff --check` OK.

## Efecto

`G6_STATUS` pasa a
`G6_D35_FINAL_REAUDIT_PASSED_READY_FOR_VALIDATION_RUN_NOT_AUTHORIZED`. La
semántica causal D-35 se integra a main; una corrida fresca puede autorizarse
con acto humano y reserva formal; G6 sigue no ejecutado; G7 bloqueado.
