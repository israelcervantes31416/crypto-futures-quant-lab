# Estrategia de pruebas

**Estado:** ACTIVE_CANONICAL
**Canónico para:** taxonomía, cobertura y criterios de aceptación de ingeniería
**Autoridad:** requisitos `SA-*`, `DATA-*`, `BT-*`, `CF-*`, `RP-*`, `RM-*`, `TS-*`, `B32-*`, ecuaciones `EQ-DOM-*` y gates
**Última revisión:** 2026-07-31
**Sustituye:** pruebas futuras dispersas en blueprint, costos, riesgo, playbook y roadmap
**No contiene:** implementación de pruebas, datos reales ni criterios científicos O-xx

## Alcance, entradas y salidas

Entradas: requisito ID, fixture, config, expected oracle y gate. Salidas: resultado determinista, evidencia y artifacts. G4 usa el mapa exacto `configs/g4/g4_requirement_test_map.json`; un requisito MUST tener al menos una prueba. Skips requieren razón y no pueden ocultar gates.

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

MUST incluir: retorno cero con costos; lineal long/short/partial-close/flip; funding recibido/pagado/pending→settled; fee y liquidation fee; mark≠last; liquidación partial/total, tier boundary y equity negativa; partial fill; rounding buy/sell/limit/qty/residual; salto; hueco/duplicado/conflicto; listing/delisting/warm-up/liquidez futura inválida; out-of-order; stale; restart; misma seed; JSON/Decimal/float/NaN/Infinity/-0.0/locale/LF. No contienen mercado.

## Matriz de cobertura normativa

| Suite | IDs cubiertos | Tipo principal | Oracle |
|---|---|---|---|
| `architecture` | SA-001, SA-002, SA-003, SA-004, SA-005, SA-006, SA-007, SA-008 | import graph, unit, fault | dependency policy/state machine |
| `data_time` | DATA-001, DATA-002, DATA-003 | property/boundary/metamorphic | UTC/event envelope/schedules |
| `data_integrity` | DATA-004, DATA-005, DATA-006, DATA-007, DATA-008, DATA-009, DATA-010 | integration/security | manifests/schema/lineage |
| `backtest_causality` | BT-001, BT-002, BT-003 | metamorphic/state | prefix invariance/manual events |
| `ledger_pnl` | BT-004, BT-005, BT-006, BT-007, BT-008, CF-001, CF-002, CF-003, CF-004, CF-005 | golden/property | independent ledger/examples |
| `cost_capability` | CF-006, CF-007, CF-008, CF-009 | precondition/regression | snapshot/category contracts |
| `backtest_ops` | BT-009, BT-010, BT-011, BT-012 | fault/repro/gate | state/authorization/canonical bytes |
| `risk` | RP-001, RP-002, RP-003, RP-004, RP-005, RP-006, RP-007, RP-008, RP-009, RP-010 | property/stress/state | inequalities and flatten state machine |
| `research` | RM-001, RM-002, RM-003, RM-004, RM-005, RM-006, RM-007, RM-008 | temporal/registry/report | prereg + artifact schemas |
| `domain_equations` | EQ-DOM-01, EQ-DOM-02, EQ-DOM-03, EQ-DOM-04, EQ-DOM-05, EQ-DOM-06, EQ-DOM-07 | dimensional/golden/property | source-localized equations and accounting identities |
| `test_governance` | TS-001, TS-002, TS-003, TS-004, TS-005 | validator/meta/security | coverage manifest and runner policy |
| `g5_evaluation` | G5-001, G5-002, G5-003, G5-004, G5-005, G5-006, G5-007, G5-008, G5-009, G5-010, G5-011, G5-012, G5-013, G5-014, G5-015 | oracle/property/gate/parity sintética | frozen v2.1 + oráculos manuales (`tests/test_g5_v21_*`; mapa `configs/g5/v2.1/g5_v2_1_requirement_test_map.json`) |
| `g5_v2_frozen` | V2-C01…V2-C56 (mapa cerrado) | oracle/property/schema/hash/gate/Git | fixtures sintéticos; mapa `configs/g5/v2/g5_v2_requirement_test_map.json` |
| `b234_180d_extension` | B234-180D-001…012 | config/schema/lineage/hash/boundary/gate | ventana exacta, prefijo-only, raw overlap byte-identical, OOS sellado y ausencia de candidatos/métricas (`tests/test_b234_180d_extension.py`) |
| `b7_alpha_freeze` | B7-FRZ-001…009 | config/schema/hash/causalidad/gate/canon | closeout B5/B5.1 inmutable, tres candidatos exactos, budget 0/3, screen/costos sin relajar, funding causal, scopes sellados y siguiente paso C01 (`tests/test_b7_alpha_research_freeze.py`) |
| `b8_demo_redirect_security` | B8-DM-004 | fault/security/integración HTTP local | opener sin redirect, allowlist exacta, 301/302/303/307/308, `Location` absoluto/relativo, downgrade simulado, endpoint firmado, sink cero y HALT persistente (`tests/test_b8_realtime_shadow_demo.py`) |
| `b27_2r_prospective_integrity` | B27-2R-001…018 | causalidad/fault/durabilidad/reconciliación/proceso/gate | misión B27.2R, oráculos sintéticos y recomputación independiente (`tests/test_b27_2r_integrity.py`, `tests/test_b27_2_prospective_shadow.py`) |
| `b28_alpha` | B28-001…010 | causalidad/modelo/economía/gate | WARMUP+TRAIN real para el resultado económico; fixtures sintéticos para contratos (`tests/test_b28_alpha.py`) |
| `b29_alpha` | B29-001…010 | evento nativo/causalidad/Hawkes/estado/economía/gate | archivos públicos oficiales para economía; fixtures sintéticos para resolución, estabilidad, causalidad y bloqueo (`tests/test_b29_alpha.py`) |

## Pruebas de causalidad y timestamps

Truncar todos los datos después de `t` MUST dejar idéntico el prefijo de señales/fills. Desplazar `available_time` hacia adelante MUST retrasar o eliminar decisiones, nunca adelantarlas. Se prueban `funding_estimate` disponible antes/después de decisión, `funding_settlement` distinto, estimate revisada/ausente, `premium_index` separado y prohibición de settlement final como feature. UTC, DST, intervalos `[start,end)`, correcciones tardías y resolución `int64` epoch ms se prueban explícitamente.

Funding usa fixtures de schedules versionados 8h, 4h, 2h y 1h; cambio histórico; evento coincidente con bar close; frontera sin evento; y símbolos con schedules diferentes. `00/08/16 UTC` MAY aparecer solo como fixture representativo de un schedule 8h, nunca como regla universal.

## P&L, funding, margen y costos

Ledger se reconcilia después de cada evento. Se muta wallet/pending para detectar doble conteo y se cubren pending→settled, funding recibido/pagado, fee, partial close, flip, liquidación y restart. Estrategia con precio constante termina exactamente en suma firmada de fees/funding. Liquidación prueba snapshot inmutable, breach sin fee, fee posterior, partial/total, tier boundary y equity negativa; el dependency graph rechaza ciclo Ledger/Liquidation/CostModel.

## Universo y reproducibilidad

Añadir un activo listado o volumen/retorno futuro MUST NOT cambiar universos pasados. Liquidez usa ventana estrictamente rezagada, warm-up y `available_time<=universe_decision_time`. Misma entrada lógica produce mismo hash lógico Windows/Linux aunque `ingested_at` cambie; igualdad byte a byte exige JSON/Decimal/timestamps/LF canónicos y environment lock. Cambiar una seed solo afecta componentes declaradamente aleatorios y conserva la categoría de réplica.

## Seguridad y gates

Escaneos MUST rechazar secretos, endpoints live, adapters de órdenes, `LiveOrderTransport` durante G0–G9, binarios privados y archivos frozen prematuros. Estado G2 inconsistente o tag `g1-ratified` ausente es FAIL. G3/G4/G5 MUST bloquearse sin registros humanos correspondientes; G10 pertenece a proyecto separado y mandato humano explícito.

## Criterios por gate

| Gate | Aceptación mínima |
|---|---|
| G3 | schemas, UTC, calidad, checksums, lineage, universo y golden data PASS; sin trading |
| G4 | todas SA/DATA/BT/CF/RP aplicables PASS; auditoría adversarial; cero evaluación económica |
| G5 | verifica que el protocolo ratificado y congelado en G2 gobierna la evaluación; no crea ni modifica la preinscripción; TrialRegistry completo, baselines/costos y reporte positivo/negativo/inconcluso; cambio exige versión/ADR y clasificación material |

### G5 v2.1 — requisitos D-35

`G5V21-OBJ/PRICE/CAUSAL/PART/FUND/REG/RUN/PORT/STATE/HASH/TRACE/TEST-001`
se verifican con fixtures exclusivamente sintéticos en
`tests/test_g5_v21_*.py`. Oráculos obligatorios: invariancia de prefijo ante
mutación futura, reference event estrictamente posterior, sentinel físico de
validation/test, funding sin intents y duplicate, contabilidad BTC+ETH
independiente, Decimal sin float persistido, benchmark bajo mismo event stream,
READY/segunda reserva/segunda ejecución, source/config/hash corruptos, writer
no-overwrite y state jumps. El mapa exacto machine-readable vive en
`configs/g5/v2.1/g5_v2_1_requirement_test_map.json`.
| G6 | métodos condicionados verifican supuestos; log de única apertura; sensibilidad/multiplicidad |
| G7 | contract/parity/fault/reconciliation testnet; diferencias documentadas |

## Revisión adversarial

El revisor intenta introducir look-ahead, double count wallet/pending, universo/liquidez futura, settlement como feature, schedule universal, fill/FLAT presumido, tier stale, fee antes del breach, trial omitido, seed no registrada, `ingested_at` en hash lógico, rounding favorable, restart duplicado y gate bypass. Un oracle derivado del mismo código no basta para golden/parity.

## B27.2R — integridad del shadow prospectivo

`B27-2R-001…018` cubren selección causal en milisegundos, época y backfill,
duplicados/conflictos/truncados, salida faltante retryable→terminal inválida,
reconciliación de identidad/P&L/costos, interrupciones operativas, conteo único,
cero/uno/dos escritores, heartbeat/build/epoch y decisión terminal exactamente
una. Los fixtures son sintéticos, no abren splits ni aportan evidencia
económica. La misión
[`B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md`](../missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md)
es la autoridad normativa.

## B28 — descubrimiento matemático

`B28-001…010` cubren tres familias exactas, carga exclusiva WARMUP+TRAIN,
objetivo next-open→4h, flat UTC, ajuste cronológico purgado, costos
reconciliados, gross obligatorio, neto adverso, concentración temporal/símbolo
y bloqueo de shadow/Demo tras `NO_PASS`. La evidencia económica real vive en
`docs/evidence/B28_HISTORICAL_RESULT.json`; los tests no prueban alpha.

## B29 — mecanismo event-level integrado

`B29-001…010` cubren muestreo de días declarado antes del ajuste, timestamps
nativos µs/ms, reloj causal de 5 s, cuatro intensidades Hawkes con radio
espectral estable, filtro Student-t causal, CUSUM, folds expanding, costos
base/adversos, concentración por símbolo/mes y bloqueo de shadow/Demo tras
`NO_PASS`. La evidencia económica real vive en
`docs/evidence/B29_HISTORICAL_RESULT.json`; los fixtures sintéticos no prueban
alpha.

## Requisitos del propio sistema de pruebas

| ID | Requisito | Verificación |
|---|---|---|
| TS-001 | todo requisito y ecuación aparece individualmente en esta matriz o excepción justificada | set-based authority/coverage/orphan/range linter |
| TS-002 | fixture y oracle tienen hash/version | artifact validation |
| TS-003 | failures no se convierten en warnings | runner exit-code test |
| TS-004 | skip requiere plataforma/razón y no gate crítico | skip audit |
| TS-005 | pruebas no acceden a red/secretos por defecto | sandbox/network denial |

## Implementación y límites

Las suites G4 viven en `tests/test_g4_*.py`, los oráculos manuales en `tests/g4_oracles.py` y los 60 contratos en `g4sim/fixtures.py`. D-33 completa los criterios de fallo. Los tests G4 no usan red, reloj real del dominio ni datos reales; testnet no está autorizado.

La v2 frozen usa `tests/test_g5_v2_candidate.py`: 56 requisitos
individuales y 60 tests efectivos para integridad v1, invariantes de estrategia,
costos, quantity continua, profiles, guards, CLI, schemas, Git y ausencia de
señales/P&L/registry. Se ejecutan solo con fixtures/oráculos sintéticos; el
conteo no consume multiplicidad ni N=1.

## Referencias

La matriz cubre los IDs normativos de [`SYSTEM_ARCHITECTURE.md`](SYSTEM_ARCHITECTURE.md), [`DATA_CONTRACT.md`](DATA_CONTRACT.md), [`BACKTEST_CONTRACT.md`](BACKTEST_CONTRACT.md), [`COST_AND_FUNDING_MODEL.md`](COST_AND_FUNDING_MODEL.md), [`RISK_POLICY.md`](RISK_POLICY.md) y [`../theory/RESEARCH_METHODS.md`](../theory/RESEARCH_METHODS.md).

## Pruebas sintéticas G6 (motor congelado v1.1)

47 pruebas en `tests/test_g6_*.py` verifican con fixtures sintéticos y sin
datos ni economía reales: umbral de evaluabilidad (11→NON_EVALUABLE,
12→satisfecho), gaps sin puente, marks tardíos no retroactivos, rechazo de
proxies/backfills de mark, mapa cerrado de clasificación (FAIL/INCONCLUSIVE/
NON_EVALUABLE bloquean test y G7; PASS nunca abre G7 automáticamente),
presupuestos independientes atómicos con doble reserva rechazada y raíz real
fail-closed, test inaccesible sin attestation D-39 completa, máquina de
estados con edges únicos/appends transaccionales, bundles content-addressed
con inventario exacto y hashes deterministas, y pines de costos idénticos a
v2.1. La trazabilidad vive en `../gates/g6/G6_REQUIREMENT_TEST_MAP.json`; el
conteo no consume presupuestos G6 ni reutiliza el N=1 de G5.

## Freeze B7 alpha research

`tests/test_b7_alpha_research_freeze.py` cubre `B7-FRZ-001…009` sin leer datos
de mercado ni ejecutar el backtester. Los oráculos son el closeout canónico de
nueve candidatos, los schemas exactos, hashes de configs, el screen/costos
B5-C06 y los locks del acto USER B7. La prueba muta parámetros para comprobar
que el schema exacto falla cerrado; exige `NOT_EXECUTED`, 0/3, BTC decisor, ETH
réplica no decisora, settlement observable sin retroacción, ausencia de runners
y resultados, y bloquea C02/C03/C04, VALIDATION/TEST/OOS, testnet, live, órdenes
y dinero real. Esta suite valida el freeze; no aporta evidencia económica.
## Track B20 — Autonomous Market Intelligence

La autoridad exacta es
`../gates/b20/B20_REQUIREMENT_TEST_MAP.json`. Cada requisito B20-001…B20-026
debe aparecer al menos una vez y cada archivo listado debe existir antes del
freeze final. La secuencia de validación es:

1. `py_compile` y unit tests focales por módulo;
2. replay pequeño y quick stress durante integración;
3. paridad, restart/recovery, exact-once y fallos operativos;
4. medium stress y validaciones temporales sólo sobre datos permitidos;
5. una única suite completa y full stress determinista al final;
6. ambos modos del validator y `git diff --check`.

Stress técnico se etiqueta `NOT_ALPHA`; ningún test de mocks o replay demuestra
rentabilidad. Un fallo ambiental permanece fallo o bloqueo documentado.

La validación B20 sobre el panel histórico consumido usa ocho folds expanding,
purga de 96 barras 15m, embargo de 96 y horizonte máximo de 32. Siempre lleva
la etiqueta `KNOWN_HISTORICAL_DEVELOPMENT`, `clean_oos_claim=false` y no
autoriza Demo. El stress final determinista cubre 120,000 eventos y exige al
menos 10,000 fuera de orden, además de exact-once, recovery, partial,
cancel/replace, 429/418, clock skew, stale, unknown orders, forced-flat, hard
stops y colisión de cuenta.

## Track B24 — multiyear robust alpha

La autoridad exacta es
`../gates/b24/B24_REQUIREMENT_TEST_MAP.json`. Los requisitos `B24-001…030`
cubren contención del incumbent, procedencia B23, checksums y universo
point-in-time, causalidad, forecasts de retorno, LCB, costos/funding/fills,
riesgo, folds, presupuesto de candidatos y gates exact-once.

Las suites focales `tests/test_b24_*.py` MUST matar al menos estas mutaciones:
futuro visible, universo futuro, fee/funding omitido, ejecución al mismo cierre,
LCB no positivo permitido, shadow con órdenes, host mainnet, VALIDATION sin
TRAIN PASS y reutilización de VALIDATION/TEST. La campaña añade replay
determinista, label permutation, future shift, placebo, ablations y stress
económico. Sólo el resultado TRAIN real decide promoción; mocks y tests nunca
demuestran rentabilidad.

## Track B26 — orthogonal regime MoE

La autoridad exacta es
`../gates/b26/B26_REQUIREMENT_TEST_MAP.json`. Los requisitos `B26-001…020`
cubren procedencia y contención, datos públicos con checksum, ausencias no
sintetizadas, colector GET-only durable, régimen causal dimensionalmente
coherente, features registradas, ocho expertos distintos, router OOF, cuatro
horizontes conjuntos, supervivencia por riesgos competitivos, cartera robusta
con FLAT, SPA, registro append-only, claim exact-once y bloqueo fail-closed.

Las suites `tests/test_b26_*.py` usan fixtures sintéticos y no transmiten
órdenes ni acceden a credenciales. Deben matar, como mínimo, las mutaciones de
look-ahead, escala de retorno incompatible, compatibilidad fuera de dominio,
sobrescritura de segmentos, segunda confirmación y promoción tras fallo
causado. Los replays económicos B25 y el single-writer B21.3.4 permanecen como
regresiones focales. El TRAIN exacto B26 es la única evidencia que podría
decidir promoción; un fallo técnico causado deja métricas no evaluables y
mantiene VALIDATION y TEST sellados.

## B32 — futures-only continuous opportunity discovery

La autoridad de alcance y de los requisitos es
[`../missions/B32_FUTURES_ONLY_CONTINUOUS_OPPORTUNITY_DISCOVERY.md`](../missions/B32_FUTURES_ONLY_CONTINUOUS_OPPORTUNITY_DISCOVERY.md);
este documento sólo enruta cobertura. El mapa exacto `B32-001…016` está en
[`../evidence/B32_REQUIREMENT_TEST_MAP.json`](../evidence/B32_REQUIREMENT_TEST_MAP.json)
y la suite focal es `tests/test_b32_engine.py`.

Los fixtures cubren causalidad, fill posterior, fee/funding/notional, spread
sin doble conteo, LONG/SHORT/FLAT, partial, reverse, stop, floor de selección,
CONFIRMATION single-use, alpha inmutable bajo perfiles de leverage, health
fail-closed, no mainnet y reconciliación. Los tests no aportan evidencia
económica; el resultado real de SELECTION está únicamente en
`../missions/B32_RESULT.md`.

## Track B26 — orthogonal regime MoE

La autoridad exacta es
`../gates/b26/B26_REQUIREMENT_TEST_MAP.json`. Los requisitos `B26-001…020`
cubren procedencia y contención, datos públicos con checksum, ausencias no
sintetizadas, colector GET-only durable, régimen causal dimensionalmente
coherente, features registradas, ocho expertos distintos, router OOF, cuatro
horizontes conjuntos, supervivencia por riesgos competitivos, cartera robusta
con FLAT, SPA, registro append-only, claim exact-once y bloqueo fail-closed.

Las suites `tests/test_b26_*.py` usan fixtures sintéticos y no transmiten
órdenes ni acceden a credenciales. Deben matar, como mínimo, las mutaciones de
look-ahead, escala de retorno incompatible, compatibilidad fuera de dominio,
sobrescritura de segmentos, segunda confirmación y promoción tras fallo
causado. Los replays económicos B25 y el single-writer B21.3.4 permanecen como
regresiones focales. El TRAIN exacto B26 es la única evidencia que podría
decidir promoción; un fallo técnico causado deja métricas no evaluables y
mantiene VALIDATION y TEST sellados.
