# Modelo de costos y funding

**Estado:** ACTIVE_CANONICAL
**Canónico para:** componentes de fricción, signos, timestamps, calibración y escenarios
**Autoridad:** D-06/D-20…D-22; O-14 permanece abierta
**Última revisión:** 2026-07-14
**Sustituye:** `docs/architecture/COST_MODEL_SPEC.md` y secciones de due diligence/dossier
**No contiene:** tarifas vigentes ni multiplicadores ratificados

## Alcance, entradas y salidas

Entradas futuras: fills, posiciones, funding, specs/fees point-in-time, escenarios O-14 y moneda de reporte. Salidas: asientos por componente y reconciliación bruto→neto. Toda cifra mutable MUST venir de snapshot oficial; valores no verificados son parámetros `PENDING`, no defaults.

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

`net_pnl = gross_price_pnl + funding_cashflow - trading_fees - spread_cost - slippage_cost - impact_cost - liquidation_fees + other_signed_cashflows`

Funding recibido es positivo; pagado negativo. Rebates son `trading_fees<0` o cashflow separado, pero la convención MUST ser única. Cada componente MUST ser disjunto y trazable a eventos; residual distinto de tolerancia es FAIL.

## Funding

Usa `CF_funding=-s·q·P·r` solo cuando el contrato/snapshot confirme qty, notional, mark y signo. La posición elegible se toma en el instante contractual definido. La tasa no se interpola ni prorratea por barra. Caps, intervalos y cambios de símbolo MUST versionarse. Una tasa publicada después del evento no puede anticiparse.

## Fees, spread y slippage

Fee se aplica al notional y tier vigentes en el fill. Spread y slippage MUST compartir un reference price documentado para evitar doble conteo: por ejemplo `reference mid → executable quote` es spread y `executable quote → fill` es slippage. Sin quote, un costo agregado MAY sustituir ambos si se etiqueta, pero MUST NOT sumarse además a aproximaciones que cubren lo mismo.

## Redondeo, impacto y capacidad

Qty MUST redondearse hacia menor exposición; price según side/tick y política conservadora. Residuales y min notional se reportan. Impacto no se declara cero por tamaño pequeño sin umbral documentado. Sin L2, capacidad permanece limitación; maker/queue no se simulan.

## Liquidación y margen

Maintenance margin es requisito de riesgo, no retorno ordinario; liquidation fee sí es cashflow. Stress MAY incluir ADL/insurance-fund outcomes solo como escenarios claramente separados. Tiers desactualizados invalidan la corrida.

## Escenarios O-14

G2 MUST ratificar `base`, `adverse` y `stress`, incluyendo qué componentes varían y por qué. Todos se ejecutan/reportan para cada especificación relevante; si no se usan para elegir, son robustez obligatoria, no estrategias competidoras. Multiplicadores permanecen `PENDING`.

## Recalibración point-in-time

Cada calibración registra venue, símbolo, account tier hipotético, URL, as-of, observed-at, hash, unidad y vigencia. Cambio crea versión nueva. Revalidar antes de cada ventana evaluada, G7 y G9; nunca aplicar fee actual retrospectivamente sin evidencia histórica.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| CF-001 | identidad gross→net exacta | zero-return y ledger reconciliation |
| CF-002 | cada costo aparece una vez | component coverage/double-count mutation test |
| CF-003 | funding signo/timestamp/eligibilidad correctos | long/short/flat boundary fixtures |
| CF-004 | fee usa tier/snapshot vigente | tier boundary tests |
| CF-005 | redondeo no aumenta exposición | property tests por side/step/tick |
| CF-006 | maker/queue bloqueados sin L2 | capability precondition test |
| CF-007 | escenario no cambia selección si es robustez | TrialRegistry category test |
| CF-008 | parámetros sin provenance fallan | schema/provenance test |
| CF-009 | revisión produce nueva versión | immutability/version test |

## Supuestos, limitaciones y decisiones abiertas

O-14 ratifica parámetros y escenarios; O-15 capital afecta redondeo/capacidad; O-16 margen/riesgo. Liquidaciones/L2 históricos pueden faltar. Ninguna tarifa del expediente histórico es autoridad permanente.

## Referencias

Fuentes y nivel de lectura: [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md); signos/mecánica: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md); autoridad D-06/D-20…D-22: [`../core/DECISIONS.md`](../core/DECISIONS.md); pruebas: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
