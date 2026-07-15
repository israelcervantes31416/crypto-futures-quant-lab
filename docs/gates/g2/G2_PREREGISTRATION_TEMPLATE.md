# Preinscripción formal G2 — fuente editable pre-freeze

**Estado:** SUPERSEDED_BY_FROZEN
**Canónico para:** linaje de la fuente editable usada para preparar v1.0
**Autoridad:** ratificación explícita del usuario registrada el 2026-07-15 UTC
**Última revisión:** 2026-07-14
**Sustituye:** `docs/preregistration/G2_PREREGISTRATION_TEMPLATE.md`
**Sustituida por:** `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`
**No contiene:** SHA-256 propio, manifest, resultados, datos, código ni autorización G3

`PREREGISTRATION_STATE: RATIFIED_PENDING_FREEZE`
`RESULTS_PRESENT: false`
`HUMAN_RATIFICATION_REQUIRED: false`
`G3_BLOCKED: true`

**ID:** G2-CRYPTO-PERP-MVP
**Versión:** 0.3-draft
**Gate:** G2
**Fecha de preparación:** 2026-07-14
**Fecha de ratificación:** 2026-07-15T04:56:30Z
**Autor de preparación:** Codex, bajo encargo del usuario
**Autoridad de ratificación:** usuario
**Estado:** `G2_RATIFIED_PENDING_FREEZE`; protocolo ratificado, documento aún no congelado y G3 bloqueado.

Las selecciones de las secciones 3–13 fueron ratificadas íntegramente por el usuario sin observar resultados, backtests ni señales. Esta fuente conserva el estado pre-freeze de la versión 0.3-draft; la autoridad vigente y su estado se consultan en el artefacto frozen, su manifest y el JSON.

## 1. Invariantes ya ratificados (fuera de G2)

- D-20: perpetuo lineal USDT-margined, isolated margin conceptual.
- D-21: Binance condicionado, fallback OKX, datos oficiales gratuitos como fuente primaria.
- D-22: 4h primaria, daily de control; frecuencias inferiores fuera del MVP.
- Ninguna ruta live, dinero real, testnet conectado, clave API, descarga de mercado, backtest o señal está autorizada.
- O-15/O-16/O-17 siguen abiertas; la exposición bruta unitaria de esta propuesta es una normalización de investigación, no autorización de leverage ni riesgo.

## 2. Registro de ratificación

| Campo | Valor registrado |
|---|---|
| Decisor humano | usuario |
| Fecha/hora UTC | `2026-07-15T04:56:30Z` |
| Declaración explícita | ratificación íntegra de O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14 sin resultados observados |
| Referencia externa de ratificación humana/ADR | `ratifications/G2_RATIFICATION_2026-07-15.md`; D-23…D-30 |

## 3. Familia de estrategia — O-06

**Selección:** `RATIFIED_BY_USER` — única familia primaria v1.0: time-series momentum/seguimiento de tendencia de precio, LONG/SHORT/FLAT.
**Definición operacional completa:** retorno logarítmico de 90 días estrictamente rezagado, banda neutral ligada a fricción adversa, frecuencia 4h y control daily; detalle en §§4/7/12.
**Mecanismo económico/conductual propuesto:** persistencia asociativa compatible con subreacción o prima de riesgo; no se reclama identificación causal.
**Alternativas descartadas y motivo ex ante:** breakout, reversión, funding/carry, indicadores combinados, ML/DL, L2, sentiment y foundation models se excluyen para limitar grados de libertad y porque la evidencia no transfiere directamente al MVP. Solo podrán ser challengers en otra versión/ADR.
**Funding:** cashflow contractual observado; no feature ni señal primaria.

## 4. Hipótesis, nula y falsación — O-07

**Hipótesis primaria:** `RATIFIED_BY_USER` — en BTCUSDT/ETHUSDT elegibles, `r90(i,t)=ln(close(i,t)/close(i,t−90d))`, filtrado por `b(i,t)`, produce en bloques evaluables de 30 días una media base de retornos netos `>0`, `>=media(delta_k)` y con media adversa `>0`.
**Hipótesis nula:** la media base de retornos netos de 30 días es `<=0`. No alcanzar relevancia económica o robustez adversa impide POSITIVO, pero no basta para NEGATIVO.
**Variable de decisión estrictamente rezagada:** cierres 4h disponibles en `t` y `t−540 barras`; daily usa `t` y `t−90 barras`.
**Horizonte de evaluación:** 30 días calendario; 180 barras 4h o 30 daily.
**Condición de falsación:** límite superior 95 % base `<=0`, fallo de causalidad/costos o dependencia exclusiva de una variante no preinscrita.
**Banda por símbolo:** `b(i,t)=fee_taker_round_trip(i,t)+shortfall_adverse_round_trip(i,t)`, sin funding, con calibración/provenance disponible y congelada antes de `decision_time`.
**Mínimo económicamente relevante:** para cada bloque `k`, `t_k` es el primer `decision_time`, `E(t_k)` contiene los símbolos elegibles y `delta_k=max_{i in E(t_k)} b(i,t_k)`. El bloque no es evaluable si `E(t_k)` está vacío o falta provenance válida para algún `b(i,t_k)` requerido.
**Uso de `delta_k`:** es un umbral, no un costo adicional; no se vuelve a restar al P&L. La media base observada se compara con la media de los `delta_k` correspondientes, mientras el P&L neto descuenta por separado todos los costos efectivos.
**Resultado inconcluso si:** no cumple POSITIVO ni NEGATIVO; incluye base positiva pero `<media(delta_k)`, media adversa `<=0`, backfill excesivo, costos/datos/bootstrap/provenance insuficientes o menos de 12 bloques completos.

## 5. Universo point-in-time — O-08

**Contratos candidatos:** `RATIFIED_BY_USER` — BTCUSDT y ETHUSDT, perpetuos lineales USDT del venue activo según D-21; mapping equivalente y trazado si opera fallback OKX.
**Regla de inclusión ex ante:** spec activo conocido, cierres exactos de 90 días, `>=99 %` de 180 barras válidas en los 30 días previos, precio/quote-volume positivos no stale y provenance de fee/funding suficiente.
**Regla de exclusión ex ante:** spec inactivo/desconocido, warm-up insuficiente, endpoints del lookback ausentes, ventana bajo 99 %, conflicto/staleness o costo/funding sin trazabilidad.
**Tratamiento de listings:** solo desde que cumple por primera vez todas las reglas conocidas en ese instante; no se añade ningún símbolo fuera del conjunto fijo v1.0.
**Tratamiento de delistings:** cesar en el último instante operable conocido point-in-time; nunca eliminar historia retroactivamente.
**Activos sin historia suficiente:** ineligible y peso cero; no se imputa historia ni se usa un sustituto.
**Antigüedad y liquidez mínimas:** 90 días calendario utilizables; mediana de quote-volume diario estrictamente rezagada de 30 días positiva. Tras O-15, nocional hipotético `<=0.0001` de esa mediana; si no, no hay afirmación de capacidad.
**Tratamiento de faltantes:** warm-up/status ineligible puede producir FLAT; un faltante crítico posterior de mercado/costo invalida el intervalo y no se convierte en FLAT favorable.
**Prevención de survivorship/selection bias:** conjunto candidato fijo, snapshots por `decision_time`, listing/delisting y liquidez solo con `available_time<=decision_time`; prohibidos volumen/retorno/lista actuales aplicados al pasado.
**Inicio del estudio:** primer `decision_time` donde ambos candidatos cumplen 90 días y las reglas; después puede continuar uno solo si el otro se vuelve ineligible.

## 6. Contrato de datos y conocimiento temporal

**Datos permitidos:** tras autorización separada de G3, barras oficiales 4h/daily, specs/listing/delisting, fee schedules, funding settlements y muestra pública read-only L1/trades únicamente para calibrar ejecución; todos con lineage/snapshot.
**Datos prohibidos:** resultados previos para elegir reglas, lista o liquidez futura, settlement como feature anticipada, ffill crítico, datos sin licencia/provenance, L2 como requisito/señal primaria, endpoints autenticados/live y secretos.
**Timestamps y zona horaria:** `int64` epoch ms UTC; barras `[interval_start,interval_end)` y decisión después de `available_time`.
**Regla de conocimiento point-in-time:** toda entrada, universo y parámetro mutable debe tener `available_time<=decision_time`; revisiones conservan versión y disponibilidad.
**Latencia de disponibilidad:** cierre no utilizable antes de `interval_end` más latencia publicada/medida; target se ejecuta como pronto al primer instante ejecutable de la barra siguiente.
**Features permitidas:** `r90` de trade close y `sigma30` de log-retornos para peso; status/spec y fricción `b` para elegibilidad/banda. Funding no es feature.
**Transformaciones permitidas:** log-retorno, desviación estándar de 30 días, comparación con `±b`, inversa de volatilidad y normalización bruta a 1; ninguna normalización usa muestra futura.
**Warm-up separado de evaluación:** 90 días; nunca entra en métricas ni labels.

## 7. Señal y posiciones

**Entradas permitidas:** solo las features de §6 para contratos elegibles.
**Transformación de señal:** `r90` frente a `b`; no ensemble, fit, grid ni threshold alternativo.
**Regla LONG/SHORT/FLAT:** LONG si `r90>b`; SHORT si `r90<−b`; FLAT en otro caso o si `sigma30` no es positiva/válida.
**Reglas de entrada:** cambiar al target en el primer instante ejecutable de la barra posterior a la decisión; toda entrada paga costos O-14.
**Reglas de salida:** target FLAT cierra; flip cierra y abre el lado opuesto como eventos separados con sus costos.
**Reglas de permanencia/holding:** mantener mientras el target no cambie; no existe stop/take-profit ni holding alternativo en v1.0.
**Retardos y disponibilidad temporal:** queda prohibido llenar al close que generó la señal o usar información publicada después.
**Regla de rebalanceo 4h y control daily:** recalcular después de cada cierre 4h; daily repite fórmula con 90/30 barras daily como control no seleccionable.
**Ponderación:** entre estados no FLAT, `w(i,t)=[state(i,t)/sigma30(i,t)]/sum_j[1/sigma30(j,t)]`; exposición bruta normalizada 1. Si solo uno está activo, `abs(w)=1`; si ninguno, 0.
**Parámetros y variantes autorizados:** una sola especificación 90/30/banda `b`; cero variantes en v1.0.

## 8. Benchmarks y controles — O-10

**FLAT/cash:** retorno cero, sin funding ni tasa de colateral inventada.
**Exposición permanente por activo:** LONG permanente BTCUSDT y ETHUSDT elegibles, individualmente, neto de fee/funding.
**Portafolio long-only:** LONG BTC+ETH con los mismos pesos inversos a `sigma30`.
**Señal sin filtros:** `sign(r90)` sin banda y sin ninguna otra diferencia: mismo universo, reloj, `sigma30`, ponderación inversa a volatilidad, normalización bruta, costos y elegibilidad. LONG si `r90>0`, SHORT si `r90<0`; FLAT solo si `r90=0`, el activo es ineligible o `sigma30` es inválida. No se añade equal-weight.
**Control negativo aleatorizado:** permutación circular de bloques de 30 días de cada trayectoria target; seed = primeros 64 bits de `SHA-256("G2-CRYPTO-PERP-MVP|O-10|<symbol>|v0.2")`; no se exploran seeds.
**Factores cripto, si se usan:** no se usan en v1.0; requieren otra versión y provenance point-in-time.
**Reglas de comparabilidad neta de costos/funding:** mismo universo, cronología, disponibilidad y escenarios; cada benchmark paga solo sus transacciones/funding efectivos y reporta exposición/turnover.

## 9. Métricas, objetivo y criterios — O-11

**Función objetivo:** media aritmética de retornos simples netos de portafolio en bloques no solapados de 30 días, exceso frente a FLAT, escenario base.
**Métricas primarias:** media observada de retornos simples netos 30d, intervalo percentil 95 %, `media(delta_k)` y media adversa como requisito conjunto.
**Criterio primario de continuar/rechazar:** POSITIVO solo si límite inferior 95 % base `>0`, media base observada `>=media(delta_k)` y media adversa `>0`; NEGATIVO solo si límite superior 95 % base `<=0`; cualquier otro caso es INCONCLUSO. El escenario adverso puede impedir POSITIVO, pero por sí solo no convierte base positiva en NEGATIVO. Stress es diagnóstico y nunca mejora clasificación.
**Métricas secundarias:** bruto/neto, atribución de fees/shortfall/funding, retorno acumulado, volatilidad, Sharpe, Sortino, Calmar, máximo drawdown, tiempo bajo agua, ES, turnover, exposición, estados/duración, activo, subperiodo y daily.
**Restricciones de drawdown/riesgo:** no se fija umbral numérico antes de O-15/O-16; drawdown/ES se reportan y una limitación pendiente queda explícita.
**Intervalo de incertidumbre y estimador:** moving-block bootstrap sobre la serie cronológica de retornos simples netos 4h; el contrato estructural siguiente es obligatorio y debe superar oracle/sensibilidad antes de G5.

`BOOTSTRAP_INPUT: CHRONOLOGICAL_NET_SIMPLE_RETURNS_4H`
`BOOTSTRAP_RESAMPLE_BLOCK_LENGTH: 180`
`BOOTSTRAP_RESAMPLE: CONTIGUOUS_BLOCKS_WITH_REPLACEMENT`
`BOOTSTRAP_OUTPUT_LENGTH: ORIGINAL_EVALUATED_LENGTH`
`BOOTSTRAP_TRUNCATE_TO_ORIGINAL_LENGTH: true`
`BOOTSTRAP_30D_RETURN: GEOMETRIC_COMPOSITION_OF_180_CONSECUTIVE_4H_RETURNS`
`BOOTSTRAP_30D_FORMULA: RSTAR_K=PRODUCT_J_1_180(1+RSTAR_4H_J)-1`
`BOOTSTRAP_ESTIMAND: ARITHMETIC_MEAN_OF_NONOVERLAPPING_30D_SIMPLE_RETURNS`
`BOOTSTRAP_FORBID_DIRECT_4H_MEAN: true`
`BOOTSTRAP_REPLICATIONS: 10000`
`BOOTSTRAP_PERCENTILES: 2.5,97.5`
`BOOTSTRAP_SEED: SHA-256("G2-CRYPTO-PERP-MVP|O-11|v0.2")_FIRST_64_BITS`
`BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS: 12`
`ECONOMIC_RELEVANCE_COMPARISON: OBSERVED_MEAN_30D_GTE_MEAN_DELTA_K`

En cada réplica se muestrean bloques contiguos de 180 con reemplazo hasta alcanzar al menos `N`, se concatena, se trunca exactamente a `N`, se agrupa desde el inicio en conjuntos consecutivos no solapados de 180, se compone geométricamente cada grupo y se calcula la media aritmética de esos retornos 30d; solo se descarta una cola final incompleta. Los percentiles 2.5/97.5 de 10 000 medias forman el intervalo. Está prohibido aplicar la media directamente a retornos 4h.
**Umbral de aceptación:** las tres condiciones POSITIVO simultáneas y al menos 12 bloques completos evaluables.
**Umbral de rechazo:** únicamente límite superior 95 % base `<=0`.
**Regla de inconclusión:** cualquier otro caso, incluido base positiva pero media base `<media(delta_k)`, media adversa `<=0`, menos de 12 bloques o insuficiencia de datos/costos/bootstrap/provenance.
**Tratamiento de multiplicidad (DSR/PBO u otro):** `NOT_APPLICABLE_N=1` para DSR/PBO/SPA como gate; se conserva `N=1` auditado. Si N aumenta, nueva versión recalcula aplicabilidad antes de resultados.

## 10. Particiones temporales y test bloqueado — O-12

**Regla de periodos development/validation:** después del warm-up común, 60 % development, 20 % validation, 20 % test; frontera al primer 00:00 UTC no anterior al percentil.
**Calendario point-in-time:** se materializa desde cobertura completa sin mirar retornos/eventos; el rango y sus hashes quedan en artifacts futuros.
**Validación temporal (sin random split):** validation en bloques consecutivos completos de 30 días y orígenes expanding; residuo menor a 30 días queda gap no puntuado.
**Warm-up fuera de los periodos evaluados:** 90 días previos; aporta estado, no score.
**Purga/embargo según solapamiento real:** purgar toda observación cuyo label 30d alcance el inicio del bloque; embargar cada bloque evaluado 30 días antes de incorporarlo a calibración expanding posterior.
**Regla de walk-forward o expanding window:** solo pasado disponible; costos/parámetros se congelan para cada bloque y no se elige variante.
**Test final bloqueado:** último 20 %, inaccesible hasta G6; una sola apertura explícita del usuario con timestamp/log.
**Política tras apertura:** cambio material convierte el resultado v1 en exploratorio y exige preinscripción v2 más holdout nuevo/prospectivo; el test v1 no se reutiliza.

## 11. Presupuesto de ensayos — O-13

**Trial de selección:** `RATIFIED_BY_USER` — exactamente 1, la especificación completa de §§3–10/12; cero grid o variantes.
**Dimensiones candidatas que pueden contar como selección:** cualquier cambio de familia, universo, feature, 90/30 días, banda, entrada/salida, ponderación, objetivo, split o costo motivado por desempeño.
**Evaluación obligatoria de robustez:** base/adverso/stress, subperiodos, BTC/ETH, daily y métricas secundarias para la única especificación; categoría `mandatory_robustness`.
**Réplica o semilla de control:** control O-10, categoría `control_replica`; una seed determinista, sin selección.
**Reintento técnico:** no consume solo si queda registrado antes de exponer desempeño utilizable y no altera entradas lógicas, hipótesis o config.
**Cambio material:** excede el presupuesto, exige nueva preinscripción/ADR y nunca sustituye el registro v1.
**Presupuesto máximo total y subpresupuestos:** 1 `selection_trial`; sin subpresupuestos.
**Regla para modificaciones y exceso de presupuesto:** detener selección; registrar lo ocurrido; solicitar nueva ratificación antes de ejecutar otra especificación.
**TrialRegistry y campos obligatorios:** append-only con `trial_id`, categoría, parent, protocolo/versión, hashes de config/datos/universo/código/environment, seed/generador, tiempos, estado, autorización, motivo, resultado, error y artifacts.
**Registro obligatorio de resultados negativos:** sí; negativos, inconclusos, fallos y reintentos permanecen trazables.

## 12. Costos y escenarios — O-14

**Comisiones maker/taker point-in-time:** prioridad absoluta a taker oficial vigente al fill. Si no puede verificarse una tarifa histórica, usar solo la mayor taker no-VIP oficialmente documentada entre todos los snapshots verificables del mismo venue y producto; nunca mezclar Binance/OKX, usar maker/rebates ni inferir una tasa inferior.
**Fallback conservador de tarifa:** cada fill se etiqueta `CONSERVATIVE_FEE_BACKFILL` y conserva URL, fecha de consulta, hash y justificación. Se reportan por separado proporción de fills y turnover afectados. Si el fallback supera 20 % del turnover total del tramo evaluado, el resultado del tramo es INCONCLUSO. El fallback no puede mejorar resultados ni ser feature. Ausencia total de documentación oficial verificable invalida el resultado neto.
**Funding por timestamp y signo:** settlement real por símbolo/notional/signo en su schedule versionado; no interpolación; estimate/premium separados y nunca señal.
**Spread/slippage compatibles con datos 4h/daily:** implementation shortfall one-way agregado contra mid del primer instante ejecutable, calibrado en development con muestra pública L1/trades por símbolo, bucket UTC 4h y participación; no se suma además spread/slippage duplicado.
**Impacto de mercado y umbral de materialidad:** no se presume cero; cubierto solo dentro del bucket calibrado y con participación `<=1` punto base de mediana diaria quote-volume. Fuera de bucket/sin muestra: capacidad y P&L neto inválidos. No se exige L2.
**Redondeo de precio/cantidad/nocional:** tick/step/min-notional point-in-time; cantidad hacia cero y precio adverso por side, nunca mayor exposición ni fill favorable.
**Filtros de contrato (tick, step, mínimo nocional):** snapshot oficial vigente; ausencia/conflicto invalida fill.
**Escenario base:** fee taker + funding observado + percentil 50 development de shortfall one-way.
**Escenario adverso:** fee taker + receipts funding=0, pagos=max(observado, percentil 90 pagador development) + percentil 90 shortfall.
**Escenario de estrés:** fee taker + receipts funding=0, pagos=max(observado, percentil 99 pagador development) + peor shortfall development.
**Fecha y fuentes oficiales:** snapshot URL/as-of/observed-at/hash/venue/símbolo/tier por versión; valores se materializan sin observar resultados y se congelan por bloque de 30 días usando solo información previa ya liberada por el embargo.
**Banda y relevancia:** `b(i,t)=fee_taker_round_trip(i,t)+shortfall_adverse_round_trip(i,t)` por símbolo/decisión, sin funding. `delta_k=max_{i in E(t_k)} b(i,t_k)` al inicio del bloque y con calibración previa congelada. `delta_k` no se resta: solo compara relevancia; funding y todos los costos efectivos permanecen descontados por separado en P&L.

## 13. Robustez y controles adversariales

**Subperiodos/regímenes definidos ex ante:** cada bloque validation/test, dos mitades cronológicas y por activo; descriptivos, no selección.
**Sensibilidades permitidas:** únicamente escenarios O-14 y controles O-10; no se alteran 90/30/banda/pesos.
**Pruebas de leakage/look-ahead:** prefix invariance, retraso de `available_time`, close→next-bar, settlement como no-feature y no future-volume.
**Controles de universo point-in-time:** listing/delisting, warm-up, 99 %, mapping de fallback, faltantes y mutación de retornos/volumen futuros.
**Control negativo y semillas:** permutación O-10 y seed determinista única; no seed shopping.
**Protocolo de cambios materiales:** registrar, detener y preparar v2/ADR antes de otro resultado; nunca editar artifacts frozen.
**Criterios de invalidez del experimento:** gate no autorizado, provenance/hash/schema fallido, ausencia total de documentación oficial de tarifas, costo/funding crítico ausente, fill fuera de capacidad, test abierto antes de G6 o cambio material no ratificado. Menos de 12 bloques o backfill sobre 20 % del turnover obliga a INCONCLUSO, no a NEGATIVO.

## 14. Congelación, versionado y SHA-256

1. Registrar primero el acto humano y completar solo los campos de §2.
2. Crear después una copia versionada nueva, por ejemplo `frozen/G2_PREREGISTRATION_v1.0.md`; esta plantilla editable no es el artefacto congelado.
3. No editar ni sobrescribir una versión frozen. Un cambio posterior requiere otro nombre, manifest y ADR.
4. Calcular SHA-256 sobre los bytes exactos de la copia versionada; encoding, saltos de línea y espacios importan.
5. Guardar el digest exclusivamente en el manifest versionado y el estado JSON.
6. El SHA-256 se registra externamente y **nunca se incrusta en los bytes del documento congelado**. Tampoco se inserta un commit autorreferencial.
7. Ratificar no equivale a congelar. Congelar tampoco autoriza G3: esa transición exige otro registro humano explícito.
8. El test final no puede abrirse antes de G6 y requiere autorización humana única.

**Procedimiento confirmado por el usuario:** ratificación registrada; preparar copia versionada candidata sin congelarla ni generar hash.
**Referencia externa de ratificación:** `ratifications/G2_RATIFICATION_2026-07-15.md`

## 15. Resultados y conclusiones

**Resultados observados:** `PROHIBITED_BEFORE_FREEZE`
**Selección posterior a resultados:** `PROHIBITED`
**Conclusión empírica:** `NOT_AVAILABLE_NO_EXPERIMENT_RUN`

Esta plantilla no contiene mercado, métricas observadas, P&L, Sharpe, backtests ni afirmaciones de alpha. Estado obligatorio: `ratified=true`, `frozen=false`, `g3_transition_authorized=false`, `g3_blocked=true`, `next_allowed_gate=null`.
