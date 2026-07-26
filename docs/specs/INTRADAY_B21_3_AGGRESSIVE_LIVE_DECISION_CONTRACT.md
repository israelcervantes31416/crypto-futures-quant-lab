# Contrato B21.3 — decisión viva agresiva y leverage adaptativo Demo

**Estado:** FROZEN_BUILD_DEMO_DISABLED
**Canónico para:** scheduler, política, riesgo adaptativo, ejecución y gate B21.3
**Autoridad:** mandato USER B21.3 de 2026-07-25
**Última revisión:** 2026-07-25
**Sustituye:** ninguno
**No contiene:** secretos, autorización mainnet, evidencia OOS ni promesa de rentabilidad
**Base inmutable:** `695f76ff95bf60e7004dca26c2f43652a4de15a0`
**Datos de selección:** `KNOWN_HISTORICAL_DEVELOPMENT`
**Mainnet/dinero real:** PROHIBIDOS

## Decisiones normativas

| ID | Decisión |
|---|---|
| B21.3-D01 | B21.3 vive en worktree/rama propios; B21.2 y PR #62 son rollback y PR #61 no se modifica. |
| B21.3-D02 | B21.2 se clasifica `DEGRADED_NO_LIVE_DECISION_CYCLE` mientras permanezca sin ciclos reales, aunque transporte y cuenta estén sanos. |
| B21.3-D03 | Cada cierre UTC de 15 minutos produce exactamente un slot; la autoridad es server time + REST, no la llegada de un mensaje WebSocket. |
| B21.3-D04 | El slot usa únicamente barras cerradas confirmadas por REST, backfill incremental causal e idempotente; una barra abierta nunca entra al decisor. |
| B21.3-D05 | La reserva del slot se checkpointa antes de procesar; journal e IDs deterministas impiden duplicación tras restart. |
| B21.3-D06 | Preflight observa tres slots reales consecutivos, reinicia el observador y confirma el siguiente slot; esas observaciones no incrementan contadores live. |
| B21.3-D07 | `RUNNING` exige al menos un sync, una decisión natural, `last_decision_slot>0`, régimen clasificado y señal o abstención. |
| B21.3-D08 | Los estados degradados son `DEGRADED_NO_LIVE_DECISION_CYCLE`, `DEGRADED_UNIVERSE_INCOMPLETE` y `DEGRADED_CLOCK_SYNC`; bloquean entradas estratégicas y permiten reducciones seguras. La única excepción es el probe técnico mínimo y aislado definido en D19. |
| B21.3-D09 | El universo distingue 40 configurados, 37 elegibles por historia pública y el subconjunto ejecutable en Demo. MKRUSDT, PEPEUSDT y SHIBUSDT quedan excluidos formalmente por historia insuficiente; cualquier símbolo sin filtros Demo queda formalmente excluido de ejecución. En el preflight actual ICPUSDT carece de esos filtros: 36 ejecutables. BTCUSDT/ETHUSDT son controles permanentes. |
| B21.3-D10 | C0–C4 son el único conjunto candidato. La evaluación usa sólo desarrollo histórico conocido, netos, costos, folds, drawdown, ambas piernas y robustez; no usa mínimo de trades ni frecuencia como objetivo. |
| B21.3-D11 | Se congela `B21_3_OPERATIONAL_CHAMPION=C2_LARGER_TOP_K`: 707 vs. 701 round trips C0 en desarrollo conocido, robust minimum 0.389932, con C4 descartado por 5/8 folds y menor actividad. El overlay adaptativo sólo reduce exposición; no hay retuning ni promoción automática. |
| B21.3-D12 | El ranking existe también en FLAT y combina score del champion, edge neto, payoff, estabilidad, régimen, liquidez, incertidumbre, correlación y cola. El score no es probabilidad calibrada. |
| B21.3-D13 | Niveles: L0 flat; L1 2×/0.35 %/12.5 %; L2 3×/0.65 %/17.5 %; L3 4×/1 %/22.5 %; L4 5×/1.25 %/27.5 %; L5 6×/1.5 %/30 %. |
| B21.3-D14 | Máximo tres posiciones, 4 % de riesgo abierto y un solo L5; isolated, bracket/max-notional, filtros, cuantización y buffer de liquidación son obligatorios. |
| B21.3-D15 | Volatilidad, spread, profundidad, correlación, beta y ES sólo pueden reducir el nivel. Una pérdida no aumenta riesgo y añadir a perdedores está prohibido. |
| B21.3-D16 | `/fapi/v1/time` se sincroniza periódicamente. `-1021` permite exactamente un resync+retry; una mutación ambigua nunca se reenvía a ciegas. |
| B21.3-D17 | Telemetría por slot conserva reloj, confirmación de barra, universo, régimen, ranking, señales/abstención, calidad, leverage, riesgo, bloqueos y salud. |
| B21.3-D18 | El gate Demo expira y queda ligado a commit, paquete, config, schema, adaptador, política, cuenta y fingerprint no reversible. |
| B21.3-D19 | El probe real es técnico, variable 2×→3×, isolated, protegido y cerrado; no recibe crédito estratégico. Su única entrada puede eludir exclusivamente `DEGRADED_NO_LIVE_DECISION_CYCLE`, sólo para un intent `B21-3-PROBE-*`, BTCUSDT, TAKER_MARKET y el comando dedicado; ningún otro bloqueo ni entrada estratégica se relaja. |
| B21.3-D20 | La campaña usa señales naturales; no fuerza entradas ni relaja reglas tras observar resultados. |
| B21.3-D21 | Mainnet autenticado, dinero real, secretos en repo, cancelación ajena, martingale, grid y averaging-down permanecen prohibidos. |
| B21.3-D22 | B21.3 no reabre Track A, VALIDATION/TEST ni presupuestos históricos. |
| B21.3-D23 | La suite B21.2 permanece como regresión; stress intercala 120,000 eventos y la suite completa corre una vez al final. |
| B21.3-D24 | Ningún PASS técnico ni decisión natural demuestra alpha o rentabilidad. |

## Gate de transmisión y estado final

La transmisión sólo puede habilitarse cuando pruebas focales, regresiones
B21.2, stress, evaluación C0–C4, preflight real multi-slot, gate code-bound y
probe técnico estén simultáneamente en PASS. El servicio sólo publica
`B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING` después de una decisión natural
posterior al arranque persistente.
