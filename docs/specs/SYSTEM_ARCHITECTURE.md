# Arquitectura del sistema

**Estado:** ACTIVE_CANONICAL
**Canónico para:** límites de módulos, dependencias, puertos, artefactos y gates de implementación
**Autoridad:** D-03/D-04/D-07/D-12/D-31/D-32/D-33 y contratos de `docs/specs/`
**Última revisión:** 2026-07-15
**Sustituye:** `docs/architecture/SYSTEM_BLUEPRINT.md`
**No contiene:** endpoints de órdenes, código live, estrategia ratificada ni parámetros

## Alcance

Arquitectura normativa para G3–G8. G3 data y G4 mecánico están implementados en sus límites autorizados; G5+ permanece sin autorización. G4 consume únicamente fixtures/intents sintéticos y no ejecuta DirectionModel ni datos reales.

## Capas y flujo permitido

```text
Sources -> Ingestion -> ValidatedData -> Universe/Features -> DirectionIntent
DirectionIntent -> Risk/Allocation -> SimulatedIntent -> ExecutionSimulator
LedgerStateSnapshot -> MarginEvaluator/LiquidationModel -> LiquidationIntent
LiquidationIntent -> ExecutionSimulator -> Fill/LiquidationEvent -> Ledger -> LedgerStateSnapshot
Fill/LiquidationEvent -> CostModel -> signed fee cashflow -> Ledger
Every run -> TrialRegistry + Artifacts + Observability + Reconciliation
```

I/O vive en adapters; dominio y simulación son puros respecto al sistema. El reloj de simulación es una dependencia explícita.

## Módulos y responsabilidades

| ID | Módulo | Responsabilidad | Dependencias permitidas | Gate mínimo |
|---|---|---|---|---|
| ARC-01 | `DataSourceAdapter` | leer fuente pública/read-only y emitir bytes+metadata | transport read-only, clock | G3 |
| ARC-02 | `Ingestion` | normalizar sin alterar semántica | ARC-01, schemas | G3 |
| ARC-03 | `DataCatalog` | manifests, snapshots, checksums y linaje | storage port | G3 |
| ARC-04 | `UniverseSelector` | elegibilidad point-in-time por regla | ARC-03 | G3 |
| ARC-05 | `FeaturePipeline` | transformaciones causales deterministas | ARC-03/04, clock | G4 |
| ARC-06 | `DirectionModel` | LONG/SHORT/FLAT + score | ARC-05 | G5 |
| ARC-07 | `EntryExitPolicy` | intención, nunca fill | ARC-06, clock | G5 |
| ARC-08 | `PositionSizer` | qty propuesta desde unidades de riesgo | ARC-07 | G4/G5 |
| ARC-09 | `PortfolioAllocator` | presupuesto entre contratos | ARC-08, risk inputs | G4 |
| ARC-10 | `RiskEngine` | veto/recorte/pausa; autoridad final | ARC-09, risk state | G4 |
| ARC-11 | `CostModel` | cashflows disjuntos de costos/funding | data/spec snapshots | G4 |
| ARC-12 | `MarginEvaluator/LiquidationModel` | consumir `LedgerStateSnapshot` inmutable y producir `LiquidationIntent`; nunca mutar Ledger | `LedgerStateSnapshot`, mark, tier y specs versionados | G4 |
| ARC-13 | `ExecutionSimulator` | intenciones→fills simulados | ARC-10/11/12, clock | G4 |
| ARC-14 | `BacktestEngine` | orquestar eventos sin decidir estrategia | ARC-03…13 | G4 |
| ARC-15 | `Ledger` | asientos, posiciones, cashflows y equity | ARC-13 | G4 |
| ARC-16 | `TrialRegistry` | registro append-only de corridas | artifact store | G4 |
| ARC-17 | `Reporting` | informe reproducible bruto/neto/limitaciones | ARC-15/16 | G5 |
| ARC-18 | `Reconciliation` | comparar estado esperado/observado | ledgers/adapters | G7 |
| ARC-19 | `Observability` | eventos/métricas sin secretos | todos mediante port | G3+ |
| ARC-20 | `TestnetAdapter` | I/O exclusivamente testnet | transport+secret provider externo | G7 |
| ARC-21 | `Gatekeeper` | verificar evidencia/autorización antes de ejecutar | estado canónico firmado | G3+ |

## Dependencias prohibidas

- Direction/feature MUST NOT leer ejecución, resultados, riesgo futuro ni credenciales.
- RiskEngine MUST NOT aumentar exposición ni modificar hipótesis.
- Adapters MUST NOT contener reglas de estrategia.
- Dominio MUST NOT importar SDKs de venue, sistema de archivos, red o reloj del sistema.
- Reporting MUST NOT recalcular resultados con reglas distintas del Ledger.
- LiquidationModel MUST NOT mutar Ledger, consumir fees para decidir un breach ni depender de CostModel; maintenance requirement y equity del snapshot determinan el breach.
- Ningún módulo MUST depender de `docs/archive/` como autoridad.

## Liquidación sin ciclo

El flujo normativo es unidireccional:

`LedgerStateSnapshot → MarginEvaluator/LiquidationModel → LiquidationIntent → ExecutionSimulator → Fill/LiquidationEvent → Ledger.apply(event) → nuevo LedgerStateSnapshot`.

`LedgerStateSnapshot` es inmutable e incluye como mínimo: `position_qty`, `average_entry`, `wallet_balance`, `unrealized_pnl`, `pending_cashflows`, `equity`, `eligible_collateral`, `mark`, `tier`, `maintenance_requirement` y `specs_version`. Maintenance requirement y equity determinan el breach incluso si `liquidation_fee` todavía es desconocida. La fee se calcula después como consecuencia del `LiquidationEvent`; el Ledger aplica fill, realized P&L, fee y transición de estado una sola vez y reconcilia antes de emitir el snapshot siguiente.

Una liquidación parcial o total MUST producir una intención antes de producir un evento. `ExecutionSimulator` materializa cantidad/precio solo según la regla y snapshot versionados; equity negativa no autoriza saltarse el ledger ni fabricar un fill.

## Puertos conceptuales

`Clock`, `ReadOnlyMarketSource`, `ArtifactStore`, `ManifestStore`, `EventSink`, `SecretProvider` y, desde G7, `TestnetTransport`. Sus contratos MUST aceptar objetos inmutables y devolver resultados tipados con fuente/as-of/error. G0–G9 MUST NOT contener `LiveOrderTransport` ni endpoints de órdenes reales. G9 únicamente prepara y revisa producción. G10 exige un proyecto separado y mandato humano explícito; esta rama y este roadmap no lo autorizan. No se añade ningún puerto live.

## Estados y degradación

Estados mínimos: `READY`, `RUNNING`, `DEGRADED`, `PAUSED`, `FAILED_CLOSED`, `COMPLETED`. Datos stale, checksum inválido, evento fuera de orden, divergencia contable o autorización ausente MUST llevar a `FAILED_CLOSED`/`PAUSED`, nunca a continuar silenciosamente. Rearme requiere el registro humano definido por D-33.

## Artefactos y trazabilidad

Cada ejecución MUST producir config, commit, environment lock, data manifest, universe snapshot, seed, trial ID, event ledger, test results y report, todos con hashes y referencias. Los artefactos son append-only; una corrección crea versión nueva.

## Requisitos y pruebas

| ID | Requisito | Prueba G4 |
|---|---|---|
| SA-001 | núcleo no realiza I/O implícito | test de imports/dependency graph |
| SA-002 | una señal no puentea RiskEngine | architecture test con dependencias prohibidas |
| SA-003 | reloj único inyectado | ejecución con reloj falso reproducible |
| SA-004 | config, inputs y `LedgerStateSnapshot` inmutables | property test de mutación rechazada y snapshot de liquidación |
| SA-005 | fallos críticos cierran | fault injection por checksum/stale/desorden |
| SA-006 | cada resultado traza artefactos | schema/link integrity del run manifest |
| SA-007 | G0–G9 carecen de `LiveOrderTransport` y endpoints reales; G10 requiere proyecto separado y mandato humano explícito | escaneo de puertos/endpoints y gate boundary G9/G10 |
| SA-008 | reconciliación detiene ante diferencia | parity/fault test G7 |

## Implementación y límites

`g4sim/` materializa ARC-08…ARC-16/21 bajo D-31…D-33; `configs/g4/g4_requirement_test_map.json` enlaza cada SA con pruebas ejecutables. ARC-05…07 y ARC-17 permanecen G5; ARC-20 permanece G7. No existe ruta de órdenes live.

### Frontera v2 research/testnet

`g5eval/v2/continuous_execution.py` es un adaptador puro sobre semántica de
fills/costos G4; no importa specs G7, datos, estrategia, registry ni transporte.
`V2CandidateGuard` bloquea freeze-pretrial, reserva/ejecución, validation/test,
G6, testnet y live. Ratificación, hash frozen y config final ya existen; siguen
faltando auditoría independiente, validación verde registrada y autorización
USER separada del trial. El perfil
`venue_realistic_testnet_g7` solo describe una frontera futura sin endpoints,
credenciales u órdenes.

## Referencias

Autoridad y trazabilidad: [`../core/DECISIONS.md`](../core/DECISIONS.md), [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md) y [`TEST_STRATEGY.md`](TEST_STRATEGY.md). Los contratos temáticos, no este mapa, gobiernan datos, backtest, costos y riesgo.
