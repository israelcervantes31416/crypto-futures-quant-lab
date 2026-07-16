# Métodos de investigación cuantitativa

**Estado:** ACTIVE_CANONICAL
**Canónico para:** inferencia, validación temporal, multiplicidad y reporte científico
**Autoridad:** D-01…D-07/D-14/D-23…D-35 y fuentes trazadas
**Última revisión:** 2026-07-16
**Sustituye:** playbook metodológico y metodología dispersa del expediente/G2
**No contiene:** protocolo G2 íntegro, implementación ni resultados

## Alcance, estados de método y regla de evidencia

Cada técnica se marca `AVAILABLE`, `CONDITIONAL`, `SOURCE_PENDING` o `IMPLEMENTATION_BLOCKED`. “Disponible” significa comprendida y trazable, no obligatoria. G2 decide el protocolo; G4+ implementa. Ninguna técnica demuestra alpha por sí sola.

## Hipótesis y relevancia económica

Una hipótesis MUST declarar mecanismo, población, horizonte, variable observable, dirección, nula, falsador y tamaño mínimo económicamente relevante neto de costos. Métricas y umbrales MUST fijarse antes de resultados. Se reportan efectos e intervalos, dependencia de supuestos, capacidad y colas; significancia estadística sin relevancia económica no basta.

## Point-in-time y amenazas de leakage

Datos, universo y features MUST usar lo disponible en `available_time`, no solo `event_time`. Listings/delistings y elegibilidad MUST reconstruirse por fecha. Toda métrica de liquidez usa una ventana estrictamente rezagada y únicamente observaciones con `available_time <= universe_decision_time`; D-25 ratifica ventana, agregación y umbral. Listing, delisting y falta de warm-up se aplican antes de evaluar elegibilidad; retornos futuros, volumen futuro y una lista actual MUST NOT influir en universos pasados.

`funding_settlement`, `funding_estimate` y `premium_index` son variables distintas. Settlement final MAY contabilizarse retrospectivamente, pero MUST NOT ser feature antes de su `available_time`. Una señal de carry futura solo podrá usar la observación de estimate preinscrita que cumpla `available_time <= decision_time`, conservar revisiones y medir estimate→settlement; ausencia de estimate no se rellena con settlement ni premium.

MUST prohibirse: ffill a través de información no publicada, revisiones retroactivas, normalización con muestra futura, universe selection retrospectiva, labels solapados sin control, benchmark o cortes elegidos ex post.

## Validación temporal, warm-up, purging y embargo

Splits MUST ser cronológicos. Warm-up produce estado del estimador pero no observaciones evaluables y MUST reiniciarse/documentarse por fold. Purging elimina ejemplos cuyas ventanas de información/label solapan el conjunto evaluado; embargo añade separación según dependencia operativa real. La longitud MUST derivarse del contrato temporal ratificado, no copiarse del lookback. Formulación fina de López de Prado permanece `SOURCE_PENDING`; hasta lectura legal, implementación definitiva está bloqueada.

## Test bloqueado

El holdout se abre una sola vez por acto humano según D-28, con hash, timestamp y log de acceso. Consultarlo para cambiar la estrategia lo convierte en exploratorio y consume cambio material. La historia es conocida: el test es reservado, no genuinamente ciego. Shadow G8 aporta evidencia prospectiva distinta.

## TrialRegistry y taxonomía

Todo experimento conserva registro hash-chained de config/código/datos/semilla,
motivo, resultado/error y parent. Para G5 v2.1, la state chain y TrialRegistry
comparten un único `control.json`: reserva+consumo N=1 y transición de estado
son una sola operación atómica, no dos logs coordinados.

- **Trial de selección:** variante cuyo desempeño puede influir en elegir/descartar; consume presupuesto.
- **Robustez obligatoria:** escenario ejecutado y reportado para todas las especificaciones sin elegir ganadora; se registra, pero no crea estrategia competidora automáticamente.
- **Réplica/semilla:** replica el mismo control; no es nueva estrategia salvo inspección/selección retrospectiva.
- **Reintento técnico:** no consume trial solo si el fallo quedó registrado, no reveló desempeño utilizable y la corrección no altera hipótesis.
- **Cambio material:** cambio motivado por desempeño o que altera hipótesis/universo/feature/lookback/threshold/entrada/salida/holding/sizing/filtro; consume presupuesto y MAY requerir nueva preinscripción/ADR.

D-29 ratifica la taxonomía completa y exactamente un trial de selección; no es preliminar.

## Métodos de multiplicidad

| Método | Estado | Uso permitido | Supuestos/límites | Verificación futura |
|---|---|---|---|---|
| PSR/DSR [@bailey2014deflated] | AVAILABLE/CONDITIONAL | probabilidad/deflación de Sharpe con N, T, skew y kurtosis | N efectivo y dependencia de trials defendibles; diagnóstico, no gate único | fixtures de casos límite y reproducción de tablas |
| PBO/CSCV [@bailey2017probability] | AVAILABLE/CONDITIONAL | frecuencia de selección IS degradada OOS | matriz T×N sincronizada, S par, N suficiente; nunca objetivo | combinaciones simétricas/logits contra referencia |
| MinBTL [@bailey2014pseudo] | AVAILABLE/CONDITIONAL | longitud mínima necesaria dada multiplicidad | necesaria, no suficiente | monotonicidad con N y Sharpe esperado |
| Reality Check [@white2000realitycheck] | SOURCE_PENDING | máximo de desempeño relativo bajo data snooping | universo y pérdida preinscritos; texto primario pendiente | réplica publicada antes de uso |
| SPA [@hansen2005spa] | AVAILABLE/CONDITIONAL | test studentizado que reduce influencia de reglas malas | bootstrap y pérdida predefinidos | comparación SPA/RC en golden matrix |
| Umbral Harvey et al. [@harvey2016cross] | CONDITIONAL | contexto de búsqueda colectiva | no es número mágico transferible a cripto | sensibilidad, no hard-code |

## Dependencia e incertidumbre

- **Stationary bootstrap** [@politis1994stationary]: `SOURCE_PENDING`; bloques geométricos bajo estacionariedad débil. Longitud esperada es sensible y no repara rupturas. Implementación bloqueada hasta el primario.
- **Diebold–Mariano** [@diebold1995comparing]: `SOURCE_PENDING`; se conserva como método candidato de comparación de pronósticos, pero la extracción disponible es ilegible. MUST NOT implementarse ni atribuirle condiciones finas hasta obtener una versión textual legal y registrar su lectura.
- Intervalos MUST respetar autocorrelación/heterocedasticidad y reportar sensibilidad. Normalidad gaussiana ingenua MUST NOT gobernar colas cripto.

## Costos, funding y causalidad

Toda métrica económica usa P&L neto. Funding se aplica en timestamp oficial y con tasa observable; maker fills no se suponen sin L2. La señal generada al cierre `t` MUST ejecutarse como pronto según el lag ratificado, nunca al precio usado para conocerla.

## Métricas y resultados

D-27 fija el objetivo neto, el bootstrap y la jerarquía de criterios. Win rate MUST acompañarse de payoff y esperanza. Sharpe/Sortino, drawdown/Calmar, log-growth, ES, probabilidad de liquidación y DSR/PBO son métricas secundarias o condicionadas con fallos distintos. El informe MUST clasificar el resultado:

- **Positivo:** límite inferior 95 % base `>0`, media base observada `>=media(delta_k)` y media adversa `>0`; no implica persistencia ni autorización operativa.
- **Negativo:** únicamente límite superior 95 % base `<=0`.
- **Inconcluso:** cualquier otro caso, incluida potencia, datos, costos o provenance insuficientes; MUST NOT reinterpretarse como positivo ni negativo.

## Baselines y controles

D-26 ratifica FLAT, LONG permanente por activo, portafolio LONG, señal sin banda
con sizing idéntico y control permutado determinista. En v2.1 el control
negativo permuta pesos target primarios en bloques completos de 30 días; no
recalcula pesos con sigma contemporánea y el tail incompleto no puntúa. Cada
benchmark MUST corresponder a exposición y costos comparables.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| RM-001 | features y universo usan solo `available_time≤decision_time`; liquidez estrictamente rezagada y settlement final nunca retrotraído como feature | `T-CAUSAL-PREFIX`, funding estimate/settlement leakage y universo por volumen futuro |
| RM-002 | splits cronológicos y solapamientos purgados | `T-SPLIT-NO-OVERLAP` sobre intervalos de label |
| RM-003 | warm-up no entra en métricas | `T-WARMUP-EXCLUSION` |
| RM-004 | todo ensayo genera registro inmutable | `T-TRIAL-APPEND-ONLY` y detección de huecos |
| RM-005 | categorías de trial siguen O-13 ratificada | `T-TRIAL-TAXONOMY` |
| RM-006 | test bloqueado solo se abre con autorización | `T-GATE-HOLDOUT` |
| RM-007 | reporte incluye bruto/neto, intervalos y resultado trivalente | `T-REPORT-COMPLETENESS` |
| RM-008 | métodos condicionados fallan si faltan supuestos | `T-METHOD-PRECONDITIONS` |

## Supuestos, limitaciones y decisiones abiertas

D-23…D-35 ratifican hipótesis, universo, métricas, split, N=1, costos y la vía
causal v2.1. V2.1 permanece bloqueada para pretrial/trial mientras no existan
refreeze y auditoría independiente PASS; el estado exacto vive en
`../core/CURRENT_STATE.md`. O-15…O-17 permanecen resueltas por D-31…D-33
para el perfil de investigación; specs exactas de venue continúan diferidas a
G7. Textos primarios pendientes limitan stationary bootstrap, purging fino y
Reality Check. La fuente y cobertura se consultan en [`EVIDENCE_MAP.md`](EVIDENCE_MAP.md).
