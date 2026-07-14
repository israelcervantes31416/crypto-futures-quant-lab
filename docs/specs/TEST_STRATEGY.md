# Estrategia de pruebas

**Estado:** ACTIVE_CANONICAL
**Canónico para:** taxonomía, cobertura y criterios de aceptación de ingeniería
**Autoridad:** requisitos `SA-*`, `DATA-*`, `BT-*`, `CF-*`, `RP-*` y gates
**Última revisión:** 2026-07-14
**Sustituye:** pruebas futuras dispersas en blueprint, costos, riesgo, playbook y roadmap
**No contiene:** implementación de pruebas, datos reales ni criterios científicos O-xx

## Alcance, entradas y salidas

Entradas futuras: requisito ID, fixture, config, expected oracle y gate. Salidas: resultado determinista, evidencia y artifacts. Un requisito MUST tener al menos una prueba; una prueba MUST enlazar requisitos. Skips requieren razón y no pueden ocultar gates.

## Taxonomía

- **Unitarias:** fórmulas, parsers, redondeo, estados.
- **Propiedades:** invariantes sobre dominios generados.
- **Integración:** schemas→catálogo→motor→ledger.
- **Golden:** casos pequeños con oracle independiente y ejemplos oficiales versionados.
- **Metamórficas:** transformaciones que preservan/cambian resultados de forma conocida.
- **Regresión:** defectos y outputs canónicos versionados.
- **Parity:** implementación simple/externa o testnet, nunca como única verdad.
- **Fault/security/gate:** errores, secretos, endpoints, permisos y transiciones.

## Golden datasets sintéticos

MUST incluir: retorno cero con costos; lineal long/short/flip; funding long/short/flat en fronteras; mark≠last y liquidación; tier boundary; partial fill; tick/step/min notional; salto; hueco/duplicado/conflicto; listing/delisting; universo retrospectivo inválido; out-of-order; stale; restart; misma seed. No contienen mercado.

## Matriz de cobertura normativa

| Suite | IDs cubiertos | Tipo principal | Oracle |
|---|---|---|---|
| `architecture` | SA-001…SA-008 | import graph, unit, fault | dependency policy/state machine |
| `data_time` | DATA-001…003 | property/boundary/metamorphic | UTC/event envelope |
| `data_integrity` | DATA-004…010 | integration/security | manifests/schema/lineage |
| `backtest_causality` | BT-001…003 | metamorphic/state | prefix invariance/manual events |
| `ledger_pnl` | BT-004…008, CF-001…005 | golden/property | independent ledger/examples |
| `cost_capability` | CF-006…009 | precondition/regression | snapshot/category contracts |
| `backtest_ops` | BT-009…012 | fault/repro/gate | state/authorization |
| `risk` | RP-001…RP-010 | property/stress/state | inequalities and policies |
| `research` | RM-001…RM-008 | temporal/registry/report | prereg + artifact schemas |

## Pruebas de causalidad y timestamps

Truncar todos los datos después de `t` MUST dejar idéntico el prefijo de señales/fills. Desplazar `available_time` hacia adelante MUST retrasar o eliminar decisiones, nunca adelantarlas. Funding/bar close/listing en el mismo timestamp se prueba según prioridad congelada. UTC y DST se prueban explícitamente.

## P&L, funding, margen y costos

Ledger se reconcilia después de cada evento. Estrategia con precio constante termina exactamente en suma firmada de fees/funding. Funding se aplica una vez y el restart no duplica. Liquidación cambia al variar mark, no last. Cada componente de costo se activa/neutraliza para detectar doble conteo.

## Universo y reproducibilidad

Añadir un activo listado en el futuro MUST NOT cambiar universos pasados. Mismos bytes/config/commit/seed producen los mismos eventos/hashes. Cambiar una seed solo afecta componentes declaradamente aleatorios y conserva la categoría de réplica.

## Seguridad y gates

Escaneos MUST rechazar secretos, endpoints live, adapters de órdenes antes de gate, binarios privados y archivos frozen prematuros. Estado G2 inconsistente o tag `g1-ratified` ausente es FAIL. G3/G4/G5 MUST bloquearse sin registros humanos correspondientes.

## Criterios por gate

| Gate | Aceptación mínima |
|---|---|
| G3 | schemas, UTC, calidad, checksums, lineage, universo y golden data PASS; sin trading |
| G4 | todas SA/DATA/BT/CF/RP aplicables PASS; auditoría adversarial; cero evaluación económica |
| G5 | protocolo frozen, TrialRegistry completo, baselines/costos y reporte positivo/negativo/inconcluso |
| G6 | métodos condicionados verifican supuestos; log de única apertura; sensibilidad/multiplicidad |
| G7 | contract/parity/fault/reconciliation testnet; diferencias documentadas |

## Revisión adversarial

El revisor intenta introducir look-ahead, double count, universo futuro, fill optimista, tier stale, trial omitido, seed no registrada, restart duplicado y gate bypass. Un oracle derivado del mismo código no basta para golden/parity.

## Requisitos del propio sistema de pruebas

| ID | Requisito | Verificación |
|---|---|---|
| TS-001 | todo requisito spec aparece en esta matriz o excepción justificada | manifest/coverage linter |
| TS-002 | fixture y oracle tienen hash/version | artifact validation |
| TS-003 | failures no se convierten en warnings | runner exit-code test |
| TS-004 | skip requiere plataforma/razón y no gate crítico | skip audit |
| TS-005 | pruebas no acceden a red/secretos por defecto | sandbox/network denial |

## Supuestos, limitaciones y decisiones abiertas

Los nombres de suites son contratos, no código existente. O-12/O-13/O-14 y O-17 completarán criterios. Testnet no demuestra fills live; parity solo identifica divergencias.

## Referencias

La matriz cubre los IDs normativos de [`SYSTEM_ARCHITECTURE.md`](SYSTEM_ARCHITECTURE.md), [`DATA_CONTRACT.md`](DATA_CONTRACT.md), [`BACKTEST_CONTRACT.md`](BACKTEST_CONTRACT.md), [`COST_AND_FUNDING_MODEL.md`](COST_AND_FUNDING_MODEL.md), [`RISK_POLICY.md`](RISK_POLICY.md) y [`../theory/RESEARCH_METHODS.md`](../theory/RESEARCH_METHODS.md).
