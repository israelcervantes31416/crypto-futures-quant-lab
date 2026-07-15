# Política de riesgo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** autoridad, sizing, exposición, margen, estrés y condiciones de pausa
**Autoridad:** D-02/D-03/D-07/D-20/D-31/D-32/D-33
**Última revisión:** 2026-07-15
**Sustituye:** `docs/architecture/LEVERAGE_AND_RISK_POLICY.md`
**No contiene:** límites testnet/live ni parámetros de estrategia

## Alcance y principio

El risk engine es autoridad final sobre exposición simulada. Un intent propone dirección/cantidad; RiskEngine MAY recortar o vetar y MUST NOT amplificar. D-31/D-32/D-33 fijan el perfil G4 v1.0; no son límites aprobados para testnet o producción.

## Entradas y salidas

Entradas: intención, capital hipotético, mark, vol/correlación causal, specs/tiers, funding, exposición, drawdown, calidad de datos y estado. Salida: qty permitida, razón de veto/recorte, estado y evidencia. Toda decisión MUST ser determinista y auditable.

## Cadena inviolable

`DirectionIntent → base risk units → portfolio allocation → RiskEngine cap → margin/liquidation check → simulated intent`.

Ninguna feature/señal puede escribir parámetros de riesgo. Cambiar un límite crea config/trial/ADR según gate.

## Componentes

| ID | Componente | Regla ratificada | Autoridad |
|---|---|---|---|
| RISK-01 | capital hipotético | 10,000 USDT; unidad bruta=equity reconciliada previa | D-31 |
| RISK-02 | hard leverage max | gross/net/per-symbol/suma absoluta ≤1.00× equity | D-32 |
| RISK-03 | margin setting | isolated conceptual 2.00× sin permitir exposición >1.00× | D-32 |
| RISK-04 | sizing base | qty hacia cero; mínimos nunca aumentan riesgo | D-31/D-32 |
| RISK-05 | no pyramiding | sin pyramiding, martingale, averaging discrecional o Kelly operativo | D-32 |
| RISK-06 | margin buffer | free collateral ≥25 % equity | D-32 |
| RISK-07 | liquidation distance | distance desde mark ≥25 % | D-32 |
| RISK-08 | maintenance | coverage ≥4.0 y tier vigente | D-32 |
| RISK-09 | funding stress | funding adverso conocido; receipt favorable no habilita riesgo | D-30/D-32 |
| RISK-10 | drawdown | caps 1.00/0.75/0.50/0 en 10/15/20 % | D-32 |
| RISK-11 | no-new-risk | stale/missing/ambigüedad activa PAUSED | D-33 |
| RISK-12 | kill/rearm | intent sin fill presumido; rearme USER y trial nuevo | D-33 |

## Sizing y leverage

Leverage efectivo es consecuencia, no objetivo. Vol targeting es `CONDITIONAL`: evidencia favorable [@moreira2017volatility] y contraevidencia OOS [@cederburg2020performance] exigen ablación, lag, turnover y límites duros. Kelly [@kelly1956new] MAY usarse como cota/sensibilidad bajo error paramétrico, MUST NOT ser sizing operativo. Risk parity MUST estresarse con correlación uno.

## Margen y liquidación

Margin buffer y liquidation distance usan mark, tiers y collateral haircuts del snapshot. Stop no equivale a protección contractual. Si specs faltan o están stale, nueva exposición MUST ser cero. La simulación MUST stressar saltos/colas y no depender solo de normalidad/EWMA.

## Drawdown, volatilidad y stress

Drawdown se calcula desde equity reconciliada, no retorno aislado. De-risking MUST ser monotónico al empeorar el estado; recuperación MAY ser gradual solo con regla ratificada. Escenarios incluyen vol extrema, gap/salto, funding adverso, spread/slippage, correlación uno, depeg y outage. No se inventan probabilidades.

## Pausa, degradación y rearme

Estados/intenciones separados:

- `BLOCK_NEW_EXPOSURE`: veta aumento; no cierra por sí mismo.
- `REDUCE_ONLY_INTENT`: solicita solo menor exposición.
- `EMERGENCY_FLATTEN_INTENT`: solicita cierre total, pero todavía no es fill.
- `FLATTEN_PENDING`: existe intención/evento pendiente y la posición puede seguir abierta.
- `CONFIRMED_FLAT`: solo después de fills/eventos reconciliados que prueban posición cero.
- `PAUSED`: detiene nuevas acciones autorizadas; puede coexistir con posición abierta.
- `FAILED_CLOSED`: falla cerrado respecto a nueva exposición/operación, sin borrar estado económico.

Checksum inválido, datos stale, specs vencidas, breach contable, límite duro, distancia insuficiente o discrepancia de reconciliación activan la respuesta D-33. Una intención de cierre no equivale a ejecución. Con stale/outage MUST NOT presumirse fill. Bloquear nueva exposición es distinto de liquidar y el kill switch nunca borra posición, wallet, pending ni equity. Rearme MUST requerir causa resuelta, validación, autoridad USER y trial/technical retry nuevo; nunca temporizador silencioso.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| RP-001 | riesgo y redondeo solo reducen exposición; qty hacia cero y residual explícito | property test `abs(out)≤abs(in)`, signo, flip explícito y residual |
| RP-002 | leverage efectivo nunca supera hard max | fuzz por posiciones/timestamps |
| RP-003 | margen respeta buffer/tier | boundary tests de tier/mark |
| RP-004 | distancia a liquidación se mantiene o veta | stress/gap fixtures |
| RP-005 | correlación uno no crea diversificación | covariance stress test |
| RP-006 | de-risking es monotónico | state/property test |
| RP-007 | stale/breach bloquea nueva exposición y puede pausar/fallar cerrado sin presumir fill ni FLAT | state-machine fault injection con posición abierta |
| RP-008 | señal no modifica límites | architecture/config immutability test |
| RP-009 | `CONFIRMED_FLAT` exige fills/eventos reconciliados y rearme exige registro | intent→pending→confirmed, failed fill y authorization tests |
| RP-010 | sin perfil D-31/D-32/D-33 hasheado y autorización USER no hay ejecución | configuration/gate test |

## Limitaciones

El perfil ratificado gobierna solo simulación G4 sintética. No autoriza G5, testnet ni producción; G7/G9 requieren ratificación nueva.

## Referencias

Autoridad y abiertas: [`../core/DECISIONS.md`](../core/DECISIONS.md) y [`../core/OPEN_DECISIONS.md`](../core/OPEN_DECISIONS.md). Mecánica/evidencia: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md) y [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md). Pruebas: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
