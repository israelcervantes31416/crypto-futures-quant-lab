# Contrato del backtester

**Estado:** ACTIVE_CANONICAL
**Canónico para:** semántica normativa del futuro motor de simulación
**Autoridad:** D-03…D-07/D-12 y contratos de datos/costos/riesgo
**Última revisión:** 2026-07-14
**Sustituye:** reglas del backtester dispersas en blueprint, costos, playbook y roadmap
**No contiene:** implementación, parámetros O-xx, estrategia ejecutable ni resultados

## Alcance

Este contrato rige G4; hoy `IMPLEMENTATION_BLOCKED`. Entradas: configuración G2 frozen, datasets/manifests G3, snapshots de specs, semilla y autorización de gate. Salidas: TrialRegistry entry, event ledger, fills simulados, estados, P&L y reportes con hash.

## Reloj y orden causal

El motor MUST usar un único `SimulationClock`. Para cada timestamp, el orden MUST ser estable y versionado:

1. publicar datos cuyo `available_time` ha llegado;
2. aplicar eventos contractuales ya efectivos (funding/spec changes) según convención congelada;
3. valorar estado con mark disponible;
4. evaluar margen/riesgo y liquidaciones prioritarias;
5. cerrar barra y generar features/señal solo con información publicada;
6. convertir intención en orden simulada tras el lag ratificado;
7. producir fills, costos y asientos;
8. reconciliar invariantes y persistir eventos.

Una señal calculada con close `t` MUST NOT llenar al mismo close salvo que un modelo de subeventos preinscrito pruebe disponibilidad. Empates de timestamp MUST tener prioridad explícita y prueba.

## Información, señal y posición

Cada feature declara ventana y `available_time`. DirectionModel emite exactamente `LONG`, `SHORT` o `FLAT`, más score opcional; no qty/fill. Entry/Exit produce intención idempotente. PositionSizer y RiskEngine transforman qty; RiskEngine solo recorta o veta.

## Fills

Un fill MUST registrar intent, order simulation ID, event time, available time, side, qty, price, liquidity assumption, fee class, latency y source. Sin L2, el default SHOULD ser taker conservador; maker fill MUST NOT presumirse. Partial fills/rechazos solo se modelan con regla y datos/supuesto declarados. Qty y price se redondean según snapshot antes de validar min notional.

## Ledger, posiciones y P&L

Ledger usa partida verificable por moneda. Cada evento es append-only. Realized P&L nace al reducir/cerrar; unrealized se valora con mark; cashflows de funding/fees son asientos separados. Posición neta, average entry, wallet y equity se reconstruyen solo desde eventos.

Para lineal MVP:

`UPnL_t = signed_qty_t · (mark_t - average_entry_t) · multiplier`

`equity_t = wallet_t + UPnL_t + unsettled_cashflows_t`

Símbolos/unidades y fuentes se rigen por `../theory/DOMAIN_MODEL.md` EQ-DOM-01/05; casos de flips y partial close MUST dividir realized/unrealized sin pérdida de cantidad.

## Costos y funding

El motor MUST delegar en `COST_AND_FUNDING_MODEL.md`. Funding ocurre una sola vez por timestamp si la posición era elegible; fee/spread/slippage no se fusionan ni duplican. Reporta bruto, cada componente y neto.

## Margen y liquidación

LiquidationModel usa mark, tier y specs con vigencia. Stop loss no evita necesariamente liquidación. Eventos contractuales tienen prioridad definida sobre órdenes voluntarias. Partial/total liquidation, fee y ADL solo se simulan con snapshot; de lo contrario, el escenario debe fallar o declararse stress, nunca inventarse.

## Rebalanceo y missing data

Rebalanceo usa calendario preinscrito e idempotencia por timestamp. Dato requerido ausente/stale MUST impedir nueva exposición y activar estado degradado/pausa según O-17; no se rellena silenciosamente. Liquidación/riesgo puede seguir procesándose con última observación solo si una política explícita y conservadora lo permite.

## TrialRegistry y reproducibilidad

Antes de computar, la corrida MUST reservar `trial_id` y registrar config hash, data hashes, universe snapshot, commit, environment, seed, parent, propósito y categoría O-13. Error técnico conserva entrada y artefactos. Misma entrada+semilla MUST producir mismos eventos byte a byte salvo campos de auditoría excluidos y documentados.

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
| BT-004 | realized+unrealized+cashflows reconcilian equity | event-ledger golden tests |
| BT-005 | funding se aplica exactamente una vez | funding boundary/restart tests |
| BT-006 | gross→net reconcilia por componente | zero-return = `-Σcostos` golden |
| BT-007 | liquidación usa mark y tier correcto | official-example golden + last/mark divergence |
| BT-008 | redondeo nunca aumenta riesgo ni viola specs | fuzz/property tests |
| BT-009 | missing/stale falla cerrado | fault injection |
| BT-010 | misma entrada/seed reproduce eventos | byte-level deterministic test |
| BT-011 | todo intento, incluido error, queda registrado | TrialRegistry completeness |
| BT-012 | gate impide resultados antes de G5 | authorization/state tests |

## Supuestos, limitaciones y decisiones abiertas

O-06…O-14 definen comportamiento científico; O-15/O-16 riesgo; O-17 errores. Fills sin microestructura son aproximaciones conservadoras. Este contrato no valida realismo económico hasta paridad G7/shadow G8.

## Referencias

Semántica económica: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md); método causal: [`../theory/RESEARCH_METHODS.md`](../theory/RESEARCH_METHODS.md); contratos consumidores: [`COST_AND_FUNDING_MODEL.md`](COST_AND_FUNDING_MODEL.md), [`RISK_POLICY.md`](RISK_POLICY.md) y [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
