# Contrato B21.2 — corrección de ejecución, paridad y campaña Demo

**Estado:** FROZEN_BUILD_DEMO_DISABLED
**Autoridad:** mandato USER B21.2 de 2026-07-25
**Base inmutable:** `fcdf664943b629ddf583440b038081c03e8d3f65`
**Datos económicos históricos:** `KNOWN_HISTORICAL_DEVELOPMENT`
**Dinero real/mainnet:** PROHIBIDOS

## Decisiones B21.2

| ID | Decisión |
|---|---|
| B21.2-D01 | B21.2 corrige B21.1 en un worktree/rama aislados; B21.1 y PR #61 permanecen preservados. |
| B21.2-D02 | Toda autenticación se limita al host exacto `https://demo-fapi.binance.com`; el host público sólo aporta datos. |
| B21.2-D03 | Las órdenes normales y Algo son dominios separados. STOP/TP/trailing sólo usan Algo Service; `-4120` es violación contractual. |
| B21.2-D04 | El User Data Stream autenticado es la fuente primaria de cambios inmediatos; REST reconcilia y recupera. |
| B21.2-D05 | Cada transición del lifecycle es durable, idempotente y conserva IDs y acumulados del exchange. |
| B21.2-D06 | Una posición sólo puede existir con protección Algo verificada o una salida normal reduce-only activa y verificable. |
| B21.2-D07 | Una salida se envía antes de retirar protección; la protección se ajusta a la cantidad residual. |
| B21.2-D08 | Estados `UNKNOWN` se resuelven por stream, consulta por ID, posiciones y ambos libros de órdenes; no se reenvían ciegamente. |
| B21.2-D09 | Antes de la primera entrada se verifican one-way, isolated, leverage 2, brackets, max notional, precisión y filtros. |
| B21.2-D10 | La paridad se mide contra el generador B21 histórico por barra y símbolo, incluyendo timing t+1 y contabilidad. |
| B21.2-D11 | Sólo se comparan las políticas A–E congeladas. La elección exige el gate simultáneo de la freeze machine-readable. |
| B21.2-D12 | La política elegida se congela como `B21_2_OPERATIONAL_CHAMPION` y no cambia durante la campaña inicial. |
| B21.2-D13 | Sólo participan símbolos con barra cerrada del slot exacto, feeds frescos, active mask PIT, liquidez e integridad suficientes. |
| B21.2-D14 | El sizing deriva de equity, stop real, riesgo monetario, filtros, liquidez y riesgo de cartera; no hay placeholders de beta/ES/correlación. |
| B21.2-D15 | P&L realizado usa fills reales; fees y funding son reales; slippage es atribución y no un segundo débito. |
| B21.2-D16 | Journal, checkpoint, kills, drawdown y contabilidad sobreviven reinicios; incertidumbre bloquea entradas. |
| B21.2-D17 | Dedupe, observaciones, caches y logs son acotados; supervisor verifica PID y evita restart loops. |
| B21.2-D18 | El gate Demo expira y queda ligado a commit, paquete, config, champion, schema, contrato API, cuenta y fingerprint no reversible. |
| B21.2-D19 | Preflight cuenta ciclos cerrados de sincronía, decisión y reconciliación; mensajes WS por sí solos no cuentan. |
| B21.2-D20 | Un único probe `B21-2-PROBE`, de tamaño mínimo y sin crédito económico, debe verificar el lifecycle real antes de la campaña. |
| B21.2-D21 | La campaña usa señales naturales; no fuerza actividad ni relaja umbrales automáticamente. |
| B21.2-D22 | Challengers son shadow-only y nunca se promueven automáticamente. |
| B21.2-D23 | El stress intercala al menos 120,000 eventos públicos y autenticados. La suite completa corre una sola vez al final. |
| B21.2-D24 | No se afirma alpha, rentabilidad ni buenas ganancias sin evidencia forward Demo suficiente. |

## Máquina de estados

Camino normal:

`SIGNAL → DECISION → ORDER_INTENT → ORDER_SUBMITTED → ACKNOWLEDGED → PARTIALLY_FILLED → FILLED → PROTECTION_PENDING → PROTECTED → MANAGED → EXIT_PENDING → CLOSED → RECONCILED`

Estados de excepción:

`SUBMISSION_UNKNOWN`, `PARTIAL_UNKNOWN`, `PROTECTION_FAILED`,
`EXIT_UNKNOWN`, `EXCHANGE_ONLY_POSITION`, `LOCAL_ONLY_POSITION`,
`ORPHAN_NORMAL_ORDER`, `ORPHAN_ALGO_ORDER` y
`SIBLING_CANCEL_PENDING`.

## Gate previo a transmisión

La transmisión permanece deshabilitada hasta que paridad, política, pruebas
focales, preflight real, recovery, stress y probe estén en PASS simultáneo.
Un cambio material invalida el gate. Mainnet y dinero real permanecen
fail-closed sin excepción.
