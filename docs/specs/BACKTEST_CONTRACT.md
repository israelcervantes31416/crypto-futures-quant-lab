# Contrato del backtester

**Estado:** ACTIVE_CANONICAL
**Canónico para:** semántica normativa del motor de simulación
**Autoridad:** D-03…D-07/D-12/D-31/D-32/D-33 y contratos de datos/costos/riesgo
**Última revisión:** 2026-07-15
**Sustituye:** reglas del backtester dispersas en blueprint, costos, playbook y roadmap
**No contiene:** estrategia ejecutable, datos reales ni resultados de mercado

## Alcance

Este contrato rige la implementación G4. Sus entradas económicas en G4 son exclusivamente intents, specs, marks, funding y escenarios sintéticos versionados; manifests G3 solo pueden verificarse como metadata, nunca alimentar una corrida. Salidas: TrialRegistry, event ledger, fills simulados, estados, P&L mecánico y reportes con hash, todos `MECHANICAL_FIXTURE_ONLY`.

## Reloj y orden causal

El motor MUST usar un único `SimulationClock`. Para cada timestamp, el orden MUST ser estable y versionado:

1. publicar datos cuyo `available_time` ha llegado y specs efectivos;
2. aplicar funding settlement y cashflow contractual exact-once;
3. valorar estado con mark disponible;
4. evaluar margen/liquidación sobre snapshot inmutable;
5. evaluar riesgo;
6. publicar el intent sintético autorizado y convertirlo en orden;
7. producir fills tras lag positivo, fees, posición y asientos;
8. reconciliar invariantes y persistir artefactos.

Una señal calculada con close `t` MUST NOT llenar al mismo close salvo que un modelo de subeventos preinscrito pruebe disponibilidad. Empates de timestamp MUST tener prioridad explícita y prueba.

## Información, señal y posición

Cada feature declara ventana y `available_time`. DirectionModel emite exactamente `LONG`, `SHORT` o `FLAT`, más score opcional; no qty/fill. Entry/Exit produce intención idempotente. PositionSizer y RiskEngine transforman qty; RiskEngine solo recorta o veta.

## Fills

Un fill MUST registrar intent, order simulation ID, event time, available time, side, qty, price, liquidity assumption, fee class, latency y source. Sin L2, el default SHOULD ser taker conservador; maker fill MUST NOT presumirse. Partial fills/rechazos solo se modelan con regla y datos/supuesto declarados. Qty y price se redondean por side/intención según snapshot y después se revalidan todas las restricciones contractuales.

## Ledger, posiciones y P&L

Ledger usa partida verificable por moneda. Cada evento es append-only. Los tipos contables son distintos: `realized_price_pnl`, `unrealized_price_pnl`, `settled_funding`, `pending_funding`, `trading_fee`, `liquidation_fee`, `hypothetical_transfer_deposit` y `other_signed_cashflow`. No existen depósitos o transferencias reales.

| Elemento | Definición normativa | Regla de inclusión |
|---|---|---|
| `wallet_balance_t` | saldo realizado después de todos los asientos liquidados aplicados hasta `t` | contiene cashflows ya asentados; nunca pendientes |
| `unrealized_pnl_t` | P&L únicamente de posiciones abiertas valoradas con el mark vigente | excluye realized y cashflows |
| `pending_cashflows_t` | únicamente cashflows devengados aún no asentados en wallet | excluye cualquier cashflow ya liquidado |
| `equity_t` | `wallet_balance_t + unrealized_pnl_t + pending_cashflows_t` | usa un único snapshot/as-of reconciliado |
| `cashflow_exact_once` | cada cashflow aparece exactamente una vez | o liquidado en `wallet_balance_t` o pendiente en `pending_cashflows_t`; nunca en ambos |
| `pending_to_settled` | transición atómica pending→settled | elimina/revierte el pendiente y aplica un solo asiento al wallet |

Posición neta, average entry, wallet, pending y equity se reconstruyen solo desde eventos.

Para lineal MVP:

`UPnL_t = signed_qty_t · (mark_t - average_entry_t) · multiplier`

`equity_t = wallet_balance_t + unrealized_pnl_t + pending_cashflows_t`

Símbolos/unidades y fuentes se rigen por `../theory/DOMAIN_MODEL.md` EQ-DOM-01/05. Partial close y flip MUST dividir realized/unrealized sin pérdida de cantidad; un flip se descompone en cierre y apertura explícitos para no cruzar silenciosamente exposición. Reconciliar después de cada fee, funding recibido/pagado, partial close, flip, liquidación y restart.

## Costos y funding

El motor MUST delegar en `COST_AND_FUNDING_MODEL.md`. `funding_settlement` ocurre una sola vez por timestamp contractual del schedule versionado si la posición era elegible; no se interpola ni prorratea. `funding_estimate` y `premium_index` son datos informativos separados: solo estimate disponible antes de la decisión MAY alimentar una feature, mientras settlement final contabiliza cashflow desde su disponibilidad. Fee/spread/slippage no se fusionan ni duplican. Reporta bruto, cada componente y neto.

## Margen y liquidación

El flujo MUST ser:

`LedgerStateSnapshot → MarginEvaluator/LiquidationModel → LiquidationIntent → ExecutionSimulator → Fill/LiquidationEvent → Ledger.apply(event) → nuevo LedgerStateSnapshot`.

El snapshot es inmutable e incluye `position_qty`, `average_entry`, `wallet_balance`, `unrealized_pnl`, `pending_cashflows`, `equity`, `eligible_collateral`, `mark`, `tier`, `maintenance_requirement` y `specs_version`. LiquidationModel no modifica Ledger ni depende de CostModel para decidir breach: maintenance requirement y equity lo determinan. ExecutionSimulator materializa partial/total según snapshot/regla. Solo después del evento se calcula `liquidation_fee`; Ledger aplica fill, realized P&L y fee una vez y reconcilia. Stop loss no evita necesariamente liquidación; equity negativa tampoco permite saltarse el flujo.

## Reglas exactas de redondeo

| Intención | Regla normativa |
|---|---|
| cantidad | redondear hacia cero/menor exposición; nunca aumentar `abs(qty)`; cierre no cruza a exposición contraria salvo `FLIP_INTENT` explícita; todo residual se registra |
| precio ejecutable buy | redondeo adverso hacia arriba al tick |
| precio ejecutable sell | redondeo adverso hacia abajo al tick |
| orden límite simulada | side y tipo gobiernan la dirección; el redondeo MUST NOT convertir una orden no ejecutable en ejecutable |

Después del redondeo MUST revalidarse `tickSize`, `stepSize`, `minQty`, `maxQty`, `minNotional`, `multiplier` y vigencia del snapshot. El resultado solo puede rechazarse, reducirse o clasificarse como residual; MUST NOT ajustarse silenciosamente aumentando riesgo.

## Rebalanceo y missing data

Rebalanceo usa calendario preinscrito e idempotencia por timestamp. Dato requerido ausente/stale MUST impedir nueva exposición y activar estado degradado/pausa según O-17; no se rellena silenciosamente. Liquidación/riesgo puede seguir procesándose con última observación solo si una política explícita y conservadora lo permite.

## TrialRegistry y reproducibilidad

Antes de computar, la corrida MUST reservar `trial_id` y registrar config hash, data hashes, universe snapshot, commit, environment, seed, parent, propósito y categoría O-13. Error técnico conserva entrada y artefactos. Aplican tres niveles: reproducibilidad lógica (mismos eventos/estado/hash lógico), numérica (valores dentro de tolerancias declaradas) y byte a byte (serialización canónica + environment lock idénticos).

## Contrato numérico y de serialización

- Moneda, precio, cantidad, fee, funding y P&L SHOULD usar `Decimal` o entero escalado según contrato posterior; escala y precisión interna MUST ser explícitas. Redondear solo en fronteras contractuales.
- `float` MAY usarse para estadística; algoritmo, dtype, tolerancias absolutas/relativas y serialización MUST declararse. `NaN` e infinito MUST NOT entrar en artefactos económicos válidos; `-0.0` MUST normalizarse a cero.
- Registros y colecciones MUST tener orden estable. JSON canónico usa UTF-8, claves ordenadas, timestamps `int64` epoch ms UTC, Decimal como string decimal canónico sin exponente/ceros redundantes, separador `.` independiente de locale y line endings LF.
- Serialización MUST prohibir valores no finitos y depender de schema/version. Encoding, versión de Python y lock de dependencias forman parte del environment lock.
- `ingested_at`, wall-clock de ejecución, hostname, paths locales y otros campos de auditoría no deterministas MUST quedar fuera del hash lógico; si se incluyen en bytes, deben normalizarse y el artefacto distingue `artifact_byte_hash` de `normalized_logical_hash`.
- Misma entrada lógica MUST producir el mismo hash lógico en Windows/Linux. Igualdad byte a byte exige canonicalización y environment lock; sin ese lock solo se exige igualdad lógica/numérica declarada.

## Errores

Errores se clasifican `DATA_INVALID`, `CONFIG_INVALID`, `GATE_BLOCKED`, `NUMERICAL`, `INVARIANT_BREACH`, `MODEL_UNSUPPORTED` o futuro O-17. Invariant breach MUST detener; no devuelve resultado parcial como válido.

## Resultados prohibidos antes de G5

G4 MAY producir métricas de fixtures y paridad mecánica. MUST NOT evaluar hipótesis, comparar variantes económicas, reportar alpha, Sharpe de mercado o elegir parámetros.

## Invariantes y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| BT-001 | futuro truncado no cambia eventos del prefijo | metamorphic prefix test |
| BT-002 | señal al close respeta lag | boundary timing fixture |
| BT-003 | LONG/SHORT/FLAT y flips conservan qty | property/state transition tests |
| BT-004 | wallet liquidado + unrealized + pending reconcilian equity y cada cashflow aparece una vez | event-ledger tests de pending→settled, funding ±, fee, partial close, flip, liquidación y restart |
| BT-005 | settlement se aplica una vez por schedule; estimate/premium no se contabilizan ni filtran futuro | schedule, estimate-before/after, revision, absence, premium y restart tests |
| BT-006 | gross→net reconcilia por componente | zero-return = `-Σcostos` golden |
| BT-007 | liquidación usa snapshot inmutable, breach independiente de fee y flujo sin ciclo | partial/total, tier boundary, equity negativa, fee-after-event y dependency tests |
| BT-008 | redondeo por qty/side/intención nunca aumenta riesgo ni crea ejecutabilidad | buy/sell/limit/flip/boundary/residual fuzz/property tests |
| BT-009 | missing/stale falla cerrado | fault injection |
| BT-010 | misma entrada lógica reproduce hash lógico cross-platform; tolerancias y bytes siguen contrato/lock | Windows/Linux canonical JSON, Decimal/float, NaN/Infinity/-0.0, locale/LF y `ingested_at` invariance |
| BT-011 | todo intento, incluido error, queda registrado | TrialRegistry completeness |
| BT-012 | gate impide resultados antes de G5 | authorization/state tests |

## Implementación y limitaciones

`g4sim/` implementa este contrato bajo D-31/D-32/D-33 y los 60 casos de `docs/gates/g4/G4_FIXTURES_CATALOG.md`. Fills sin microestructura son aproximaciones conservadoras. G4 no valida realismo económico; G5 continúa bloqueado y paridad testnet no puede comenzar antes de G7.

### Perfil frozen `research_continuous_v2`

La v2 ratificada conserva reloj, orden de eventos, lag positivo, fills, fee,
funding, posiciones, ledger, equity, riesgo, margen y liquidación de G4. Su
adaptador versionado cambia solo quantity/notional a Decimal continuo y omite
tick/step/minQty/minNotional/rounding histórico. El fill mantiene
`reference×(1±shortfall)` y fee sobre el notional real del fill. No es
venue-exact, no habilita datos reales y no puede ejecutarse antes de una
auditoría independiente post-freeze y autorización USER separada del trial.

## Referencias

Semántica económica: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md); método causal: [`../theory/RESEARCH_METHODS.md`](../theory/RESEARCH_METHODS.md); contratos consumidores: [`COST_AND_FUNDING_MODEL.md`](COST_AND_FUNDING_MODEL.md), [`RISK_POLICY.md`](RISK_POLICY.md) y [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
