# Modelo de costos y funding

**Estado:** ACTIVE_CANONICAL
**Canónico para:** componentes de fricción, signos, timestamps, calibración y escenarios
**Autoridad:** D-06/D-20…D-22/D-30/D-34/D-35
**Última revisión:** 2026-07-16
**Sustituye:** `docs/architecture/COST_MODEL_SPEC.md` y secciones de due diligence/dossier
**No contiene:** tarifas live vigentes ni reconstrucción histórica exacta

## Alcance, entradas y salidas

Entradas futuras: fills, posiciones, funding, specs/fees point-in-time, escenarios D-30 y moneda de reporte. Salidas: asientos por componente y reconciliación bruto→neto. Toda cifra mutable MUST venir de snapshot oficial; valores no verificados son parámetros `PENDING`, no defaults.

## Taxonomía

| ID | Componente | Regla normativa | Datos mínimos |
|---|---|---|---|
| COST-01 | maker fee/rebate | tasa×notional por fill; signo explícito | fee schedule/tier snapshot |
| COST-02 | taker fee | tasa×notional por fill | snapshot |
| COST-03 | spread | diferencia entre reference mid y precio cruzado | L1 o supuesto fijo conservador |
| COST-04 | slippage | diferencia adicional entre precio tras spread y fill | trades/L1/L2 o escenario |
| COST-05 | impacto | desplazamiento atribuible al tamaño propio | L2/volumen; si no, capacidad pendiente |
| COST-06 | queue/partial | probabilidad y cantidad pasiva | eventos L2; MUST NOT inferirse de OHLCV |
| COST-07 | latencia | movimiento durante decision→fill | timestamps medidos o supuesto |
| COST-08 | funding | cashflow contractual por posición/timestamp | rate history+mark/notional convention |
| COST-09 | redondeo | qty/price/min notional y residual | instrument specs snapshot |
| COST-10 | margin/liquidation fee | cashflow por evento contractual | tiers/specs snapshot |
| COST-11 | conversión/colateral | cambio de moneda/depeg/oportunidad | tasa y FX/price point-in-time |
| COST-12 | downtime/rechazo | oportunidad/fill inexistente, no fee ficticia | incidente/regla de escenario |

Basis/roll se modela solo en futuros fechados; MUST NOT añadirse al perpetuo MVP como costo separado. Funding MUST NOT llamarse basis.

## Identidad y signos

Por moneda de margen:

`net_pnl = gross_price_pnl + settled_funding - trading_fees - spread_cost - slippage_cost - impact_cost - liquidation_fees + other_signed_cashflows`

Funding recibido es positivo; pagado negativo. Rebates son `trading_fees<0` o cashflow separado, pero la convención MUST ser única. `pending_funding` no entra en `net_pnl` liquidado hasta settlement; mientras tanto aparece solo en `pending_cashflows_t`. Cada componente MUST ser disjunto y trazable a eventos; un cashflow está liquidado en `wallet_balance_t` o pendiente, nunca en ambos. `unrealized_pnl_t` permanece fuera del neto liquidado y entra en `equity_t` mediante EQ-DOM-05. Residual distinto de tolerancia es FAIL.

Los tipos `realized_price_pnl`, `unrealized_price_pnl`, `settled_funding`, `pending_funding`, `trading_fee`, `liquidation_fee`, `hypothetical_transfer_deposit` y `other_signed_cashflow` MUST conservar identidad separada. No hay depósitos/transferencias reales.

## Funding

Usa `CF_funding=-s·q·P·r` solo cuando el contrato/snapshot confirme qty, notional, mark y signo. `funding_settlement` determina el cashflow en el `funding_time` del schedule point-in-time versionado por símbolo. La tasa no se interpola ni prorratea por barra. Schedules 8h/4h/2h/1h y cambios históricos son casos válidos; una frontera de barra no crea evento.

`funding_estimate` es una publicación/revisión previa con `observed_at`/`available_time`; no es cashflow. `premium_index` es un dato separado del mecanismo. Una tasa final publicada después del evento no puede anticiparse ni reemplazar retrospectivamente una estimate ausente. D-23 excluye carry como señal v1.0; una versión futura requeriría preinscribir la feature y el error estimate→settlement.

## Fees, spread y slippage

Fee se aplica al notional y tier vigentes en el fill. Spread y slippage MUST compartir un reference price documentado para evitar doble conteo: por ejemplo `reference mid → executable quote` es spread y `executable quote → fill` es slippage. Sin quote, un costo agregado MAY sustituir ambos si se etiqueta, pero MUST NOT sumarse además a aproximaciones que cubren lo mismo.

## Redondeo, impacto y capacidad

Qty MUST redondearse hacia cero/menor exposición y nunca aumentar `abs(qty)`; un cierre no cruza a exposición contraria sin flip explícito. Buy ejecutable redondea adversamente hacia arriba; sell, hacia abajo. Una limit simulada MUST NOT volverse ejecutable por redondeo. Después se revalidan tick, step, min/max qty, min notional, multiplier y snapshot. Rechazo, reducción o residual son explícitos; nunca se incrementa riesgo silenciosamente. Impacto no se declara cero por tamaño pequeño sin umbral documentado. Sin L2, capacidad permanece limitación; maker/queue no se simulan.

## Liquidación y margen

Maintenance margin y equity del `LedgerStateSnapshot` determinan el breach; CostModel MUST NOT decidirlo ni ser dependencia de LiquidationModel. `liquidation_fee` se calcula solo después del `LiquidationEvent` y se aplica una vez al Ledger. Stress MAY incluir ADL/insurance-fund outcomes solo como escenarios claramente separados. Tiers desactualizados invalidan la corrida.

## Escenarios D-30 (resuelve O-14)

D-30 define los tres escenarios. Para v2.1, D-34/D-35 sustituyen únicamente su
materialización de fricción: fee fija 0.0005 y shortfall fill-only
0.0003/0.0006/0.0012. Estrategia, datos, sizing y la serie funding G3 son
idénticos; no existen funding stress, floors p90/p99 ni receipts=0. Los tres
se reportan como robustez del mismo trial, nunca como selección.

## Recalibración point-in-time

Cada calibración registra venue, símbolo, account tier hipotético, URL, as-of, observed-at, hash, unidad y vigencia. Cambio crea versión nueva. Revalidar antes de cada ventana evaluada, G7 y G9; nunca aplicar fee actual retrospectivamente sin evidencia histórica.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| CF-001 | identidad gross→net y equity exactas sin cashflow simultáneo en wallet/pending | zero-return, pending→settled y ledger reconciliation tras cada evento |
| CF-002 | cada costo aparece una vez | component coverage/double-count mutation test |
| CF-003 | settlement/estimate/premium separados; signo, schedule, timestamp y elegibilidad correctos | long/short/flat, estimate revisions/no-leakage y schedules 8h/4h/2h/1h |
| CF-004 | fee usa tier/snapshot vigente | tier boundary tests |
| CF-005 | redondeo de qty/precio por side/intención no aumenta exposición ni ejecutabilidad | buy/sell/limit/flip/step/tick/min-notional/residual property tests |
| CF-006 | maker/queue bloqueados sin L2 | capability precondition test |
| CF-007 | escenario no cambia selección si es robustez | TrialRegistry category test |
| CF-008 | parámetros sin provenance fallan | schema/provenance test |
| CF-009 | revisión produce nueva versión | immutability/version test |

## Supuestos, limitaciones y decisiones abiertas

D-30 fija reglas; D-34/D-35 fijan los valores v2.1 de investigación. O-15/O-16
están resueltas por D-31/D-32. En el perfil continuo no se usa rounding ni
spec histórica; capacidad se limita a `0.0001×` mediana daily quote-volume
rezagada. L2, tiers y liquidación histórica exacta faltan. Ninguna cifra se
presenta como tarifa vigente o autoridad permanente fuera de v2.1.

## V2 frozen — costos fijos de investigación

Sin modificar la autoridad v1, D-34 ratifica para `research_continuous_v2` fee taker fija
`0.0005` por lado y shortfall one-way base/adverse/stress
`0.0003/0.0006/0.0012`, idénticos BTC/ETH. Compra usa
`reference_price×(1+s)` y venta `reference_price×(1-s)`. Fee =
`abs(fill_notional)×0.0005`, exact-once. Shortfall engloba half-spread,
slippage, impacto pequeño y latencia; fee, funding y liquidation fee quedan
fuera para impedir doble conteo. Funding point-in-time G3 permanece separado
y exact-once. Los valores están ratificados/frozen como supuestos de
investigación; no son una reconstrucción histórica exacta.

## Referencias

Fuentes y nivel de lectura: [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md); signos/mecánica: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md); autoridad D-06/D-20…D-22/D-30: [`../core/DECISIONS.md`](../core/DECISIONS.md); pruebas: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
