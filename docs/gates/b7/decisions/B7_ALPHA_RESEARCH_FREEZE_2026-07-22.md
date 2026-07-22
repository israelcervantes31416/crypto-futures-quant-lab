# Decisión B7 — freeze de alpha research v0.2.0

**Estado:** HUMAN_AUTHORIZED_CAMPAIGN_FREEZE
**Canónico para:** autoridad humana, alcance y secuencia de la campaña B7
**Autoridad:** acto USER del 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** la definición pendiente de B7 como shadow live; shadow, testnet y live continúan bloqueados
**No contiene:** resultados TRAIN, recomputación económica, autorización OOS, testnet, live, órdenes o capital real

## Decisión

Se abre formalmente `B7-ALPHA-RESEARCH-2026-01` con objetivo de versión
`v0.2.0-alpha-research` y estado `FROZEN_NOT_EXECUTED`. El presupuesto queda
congelado en **0/3 consumido**, exactamente en este orden:

1. `B7-C01` — `SLOW_TREND_PULLBACK_RESUMPTION_15M`.
2. `B7-C02` — `LIQUIDITY_SHOCK_REJECTION_REVERSAL_15M`.
3. `B7-C03` — `POST_FUNDING_CROWDING_UNWIND_15M`.

Este acto diseña y congela la campaña. **No ejecuta candidatos ni backtests**,
no observa resultados nuevos y no consume VALIDATION, TEST ni OOS. La release
publicada `v0.1.0-paper-local` y su merge `56459806cd2b23b4b84845134c31bc27fbbb24b2`
permanecen inmutables; `FINAL_AUDIT_PASS` conserva su alcance paper local y no
demuestra una estrategia rentable.

## Postmortem mecánico

La evidencia canónica previa registra nueve candidatos, siete
`TRAIN_SCREEN_FAIL`, dos `TRAIN_INSUFFICIENT_ACTIVITY` y cero PASS. Sin
recalcular métricas:

| Categoría | Casos registrados | Lectura de diseño |
|---|---:|---|
| Bruto negativo | 3 | exigir bruto positivo como condición explícita |
| Bruto positivo pero insuficiente tras costos | 3 | buscar desplazamiento económico antes de optimizar fricción |
| Actividad insuficiente | 2 | evitar filtros que colapsen la muestra |
| Exceso de actividad/turnover | 3 | imponer cap diario, cooldown y cero flips |
| MaxDD excesivo | 6 | conservar `MaxDD BASE < 0.06` sin relajación |
| Divergencia material BTC/ETH | 3 | BTC decide; ETH sigue siendo réplica locked no decisora |

En C01/C02 el bruto no fue registrado; se mantiene `null` y no se infiere.
El detalle candidato por candidato vive en
[`../evidence/B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json`](../evidence/B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json).

Reglas derivadas: priorizar edge bruto; reducir turnover estructuralmente;
evitar actividad casi nula y exceso de entradas; limitar grados de libertad;
no crear variantes cosméticas; una evaluación exact-once por candidato; cero
rescate o retuning después de observar resultados.

## Hipótesis congeladas

| ID | Mecanismo económico | Control de actividad/turnover | Diferencia material |
|---|---|---|---|
| `B7-C01` | tendencia lenta → pullback terminado → reanudación | una entrada/día, cooldown 32, holding máximo 8 | no es Donchian ni breakout de sesión; exige secuencia de estados |
| `B7-C02` | shock de rango que barre un extremo y es rechazado | una entrada/día, cooldown 16, holding máximo 2 | precio/vela, sin flow, VWAP, basis ni modelo |
| `B7-C03` | unwind posterior a funding extremo ya liquidado y premium del mismo signo | una entrada/día, cooldown 32, holding máximo 4 | reloj de evento funding; no es z-score de basis |

Las tres configuraciones usan solo el dataset B34 180d ya existente, producen
targets `LONG/SHORT/FLAT` compatibles con `b34.backtester`, deciden al cierre
de `t` y ejecutan al open de `t+1`. C03 solo puede usar un settlement ya
ocurrido y observable; queda prohibido retrotraer settlement, usar revisiones
futuras o convertir un estimate no disponible en feature.

La selección cualitativa ponderó diferenciación, posibilidad de edge bruto,
sensibilidad a costos, turnover, actividad, sobreajuste, implementabilidad y
compatibilidad. Se descartaron: otro canal de compresión/ruptura, estacionalidad
pura, lead-lag o pairs BTC/ETH, otro ML/logístico, cualquier variante de flow y
sizing variable que exigiría ampliar el backtester.

## Costos y pantalla TRAIN

Se preservan fee taker `0.0005` por lado y slippage por lado:
BASE BTC/ETH `1/2` bps, ADVERSE `3/5`, STRESS `8/12`; funding separado. La
autoridad de origen es
[`INTRADAY_B5_C06_CONTRACT.md`, B5-C06-REQ-006](../../../specs/INTRADAY_B5_C06_CONTRACT.md#b5-c06-req-006--costos-y-escenarios).

La pantalla conserva precedencia
`TECHNICALLY_INVALID → TRAIN_INSUFFICIENT_ACTIVITY → TRAIN_SCREEN_PASS → TRAIN_SCREEN_FAIL`,
20–80 entradas, al menos 20 días activos, turnover ≤160, netos BASE y ADVERSE
>0, MaxDD BASE <0.06, overnight 0 e infracciones 0. B7 añade bruto >0 como
requisito más estricto; **ningún umbral se relaja**. STRESS es diagnóstico y
ETH no decide. Fuente:
[`B5-C06-REQ-007`](../../../specs/INTRADAY_B5_C06_CONTRACT.md#b5-c06-req-007--pantalla-train).

## Secuencia exact-once y límites

- Cada candidato podrá ejecutarse una sola vez y un candidato consumido no se reemplaza.
- No existe C04, ampliación de presupuesto, retuning, sweep ni cambio de threshold.
- Un PASS detiene inmediatamente la campaña; VALIDATION exige otro acto humano.
- Si ninguno pasa, B7 cierra sin ampliar 3/3.
- C02 no puede implementarse ni ejecutarse antes de consumir C01 sin PASS; C03 tampoco antes de C02.
- En este incremento todos permanecen `NOT_EXECUTED` y no se crean señales, runners, ledgers ni resultados.

El único incremento siguiente permitido es **implementar y ejecutar exactamente
una vez `B7-C01` sobre TRAIN**. VALIDATION/TEST/OOS, testnet, shadow conectado,
live, órdenes reales y dinero real continúan bloqueados.

## Trazabilidad

| Requisito | Autoridad/evidencia | Config | Prueba de freeze |
|---|---|---|---|
| B7-FRZ-001 — cierre previo inmutable | closeout B5/B5.1 | campaign + postmortem | `test_previous_closeout_is_not_reinterpreted` |
| B7-FRZ-002 — presupuesto/orden exactos | acto USER | campaign | `test_exact_budget_order_and_execution_state` |
| B7-FRZ-003 — C01 | Moskowitz/Liu con limitaciones | `b7_c01_v1.0.json` | `test_candidate_configs_are_exact_and_distinct` |
| B7-FRZ-004 — C02 | Scaillet/Dyhrberg con limitaciones | `b7_c02_v1.0.json` | `test_candidate_configs_are_exact_and_distinct` |
| B7-FRZ-005 — C03 causal | He/Schmeling + RM-001 | `b7_c03_v1.0.json` | `test_information_timing_and_backtester_compatibility` |
| B7-FRZ-006 — costos/screen | B5-C06-REQ-006/007 | los cuatro configs | `test_thresholds_and_costs_are_not_relaxed` |
| B7-FRZ-007 — BTC/ETH | acto USER | los cuatro configs | `test_btc_decides_and_eth_never_decides` |
| B7-FRZ-008 — scopes cerrados | acto USER + auditoría B6 | campaign + postmortem | `test_forbidden_scopes_and_execution_remain_false` |
| B7-FRZ-009 — siguiente paso C01 | acto USER | campaign | `test_next_increment_is_c01_only` |

No se declara `v0.2.0` completada ni se afirma alpha o rentabilidad.
