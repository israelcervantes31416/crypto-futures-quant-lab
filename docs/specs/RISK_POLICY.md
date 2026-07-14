# Política de riesgo

**Estado:** ACTIVE_CANONICAL
**Canónico para:** autoridad, sizing, exposición, margen, estrés y condiciones de pausa
**Autoridad:** D-02/D-03/D-07/D-20 y futura ratificación O-15/O-16/O-17
**Última revisión:** 2026-07-14
**Sustituye:** `docs/architecture/LEVERAGE_AND_RISK_POLICY.md`
**No contiene:** capital, leverage, drawdown ni límites numéricos ratificados

## Alcance y principio

El risk engine es autoridad final sobre exposición simulada. La estrategia propone dirección; sizing calcula exposición base; RiskEngine MAY recortar o vetar y MUST NOT amplificar. Todos los números permanecen `PENDING` hasta O-15/O-16/O-17.

## Entradas y salidas

Entradas: intención, capital hipotético, mark, vol/correlación causal, specs/tiers, funding, exposición, drawdown, calidad de datos y estado. Salida: qty permitida, razón de veto/recorte, estado y evidencia. Toda decisión MUST ser determinista y auditable.

## Cadena inviolable

`DirectionIntent → base risk units → portfolio allocation → RiskEngine cap → margin/liquidation check → simulated intent`.

Ninguna feature/señal puede escribir parámetros de riesgo. Cambiar un límite crea config/trial/ADR según gate.

## Componentes

| ID | Componente | Regla conceptual | Autoridad pendiente |
|---|---|---|---|
| RISK-01 | capital hipotético | moneda/unidades separadas de dinero real | O-15 |
| RISK-02 | hard leverage max | tope absoluto por cuenta y composición | O-16 |
| RISK-03 | max instrumento/lado | nunca supera hard max; reconoce concentración | O-16 |
| RISK-04 | sizing base | unidades de riesgo; no optimiza leverage | O-15/O-16 |
| RISK-05 | volatility scaling | lag estricto, acotado; salida es exposición | O-16 |
| RISK-06 | margin buffer | colchón sobre maintenance point-in-time | O-16 |
| RISK-07 | liquidation distance | mínimo contra mark/tier bajo stress | O-16 |
| RISK-08 | correlation stress | correlación→1 consume presupuesto común | O-16 |
| RISK-09 | funding stress | exposición cae ante costo adverso | O-14/O-16 |
| RISK-10 | drawdown de-risking | recorte monotónico y rearme controlado | O-16/O-17 |
| RISK-11 | no-trade zone | stale/liquidez/mantenimiento/spec ausente | O-17 |
| RISK-12 | kill switch | bloquear exposición y emitir intención de reducción/flatten; nunca declarar FLAT sin evento reconciliado | O-17 |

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

Condiciones mínimas candidatas: checksum inválido, datos stale, specs vencidas, breach contable, límite duro, distancia insuficiente, discrepancia de reconciliación. Una intención de cierre no equivale a ejecución. Con stale/outage MUST NOT presumirse fill; en G4 solo se simula bajo reglas explícitas y en G7/G9 tampoco se asume fill. Bloquear nueva exposición es distinto de liquidar y el kill switch nunca borra posición, wallet, pending ni equity.

Hasta O-17, la respuesta conservadora es `PAUSED`/`FAILED_CLOSED` y, si procede, una intención registrada. Rearme MUST requerir causa resuelta, nueva validación y autoridad registrada; nunca temporizador silencioso.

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
| RP-010 | sin valores O-15/O-16 no hay ejecución | configuration/gate test |

## Supuestos, limitaciones y decisiones abiertas

O-15 capital; O-16 límites/sizing/leverage; O-17 taxonomía/recovery. Las medidas de riesgo no son límites hasta ratificación. Este documento no autoriza testnet ni producción.

## Referencias

Autoridad y abiertas: [`../core/DECISIONS.md`](../core/DECISIONS.md) y [`../core/OPEN_DECISIONS.md`](../core/OPEN_DECISIONS.md). Mecánica/evidencia: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md) y [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md). Pruebas: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
