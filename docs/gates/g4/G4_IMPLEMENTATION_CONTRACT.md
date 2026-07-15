# Contrato de implementación G4

**Estado:** ACTIVE_CANONICAL
**Canónico para:** módulos, causalidad, persistencia y frontera G4/G5
**Autoridad:** D-31/D-32/D-33 + autorización USER G4
**Última revisión:** 2026-07-15
**Sustituye:** ningún contrato G4 previo
**No contiene:** DirectionModel, calibración de mercado ni resultados económicos

## Arquitectura implementada

| Componente | Módulo | Invariante principal |
|---|---|---|
| dominio/serialización | `g4sim/types.py` | `Decimal`, dataclasses inmutables, JSON canónico LF y SHA-256 |
| reloj/eventos | `clock.py`, `events.py` | tiempo inyectado, `available_time`, orden estable y hash chain |
| gates | `gatekeeper.py` | frozen G2, G3 cerrado, USER G4 y G5 bloqueado |
| sizing/asignación/riesgo | `sizing.py`, `allocation.py`, `risk.py` | solo reducir/vetar; caps simultáneos; sin diversificación ni pyramiding |
| costos/funding | `costs.py`, `funding.py` | taker, shortfall disjunto, settlement exact-once y provenance |
| margen/liquidación | `margin.py`, `liquidation.py` | mark, tier point-in-time, snapshot pre-breach y fee posterior |
| ejecución/posiciones | `execution.py`, `positions.py` | lag positivo, fill adverso, partial/flip y P&L lineal |
| contabilidad | `ledger.py` | única autoridad, doble entrada, cashflows exact-once y conciliación |
| registro/artefactos | `registry.py`, `artifacts.py` | reserva previa, append-only, fsync, atomicidad, paths confinados |
| orquestación/CLI | `engine.py`, `cli.py` | solo intent sintético explícito; no modelo direccional ni red |

El dominio no importa red, wall clock ni filesystem. Las únicas fronteras con filesystem/reloj de auditoría son CLI, gatekeeper, registry y artifacts. No existe transport de órdenes.

## Prioridad causal `g4.event.v1`

Para un mismo timestamp: `DATA_AVAILABLE` (10), `SPEC_EFFECTIVE` (20), `FUNDING_SETTLEMENT` (30), `FUNDING_CASHFLOW` (31), `MARK_UPDATE` (40), `MARGIN_CHECK`/breach (50/51), `RISK_CHECK` (60), intent sintético (70), orden (80), fill (90), liquidación (91/92), fee (100), posición (110), pausa/fallo (112/113), conciliación (120) y cierre (130).

Un intent en `t` requiere `latency_ms>0`; nunca llena al mismo close. El hash chain y el `sort_key` impiden duplicados, mutación del prefijo y time travel.

## Flujo mecánico

`SyntheticIntent → target_qty hacia cero → exposición final → RiskEngine → orden taker → fill con lag/shortfall adverso → fee → posición/realized P&L → snapshot/equity → conciliación`.

Funding contractual ocurre antes de mark/riesgo. Liquidación parte de snapshot inmutable; si hay breach no se evalúa nueva exposición. La intención de liquidación/kill switch no cambia posición: solo un fill válido puede hacerlo.

## Persistencia y reproducción

`TrialRegistry` reserva antes del cálculo, registra revisiones en JSONL canónico, enlaza hashes, usa lock exclusivo, archivo temporal, `fsync` y `os.replace`. Cada bundle local contiene run/config/environment/fixture, event ledger, fills, positions, riesgo, conciliación, resultado, test evidence y manifest. Los audit timestamps pueden cambiar bytes registrales; eventos, hashes lógicos y outputs económicos mecánicos no dependen de wall clock.

## Frontera G5

`BacktestEngine` solo acepta `SyntheticIntent` con `fixture_id`, fuente `synthetic_fixture` y clasificación `MECHANICAL_FIXTURE_ONLY`. Gatekeeper rechaza rutas reales G3 como input económico, TSMOM/`r90`, selection/market evaluation, validation/test final, endpoints, testnet/live y secretos.
