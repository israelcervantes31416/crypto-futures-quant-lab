# Contrato B21 — Ambitious Autonomous Economic Champion

**Estado:** ACTIVE_CANONICAL
**Canónico para:** investigación causal, selección económica e integración shadow B21
**Autoridad:** B21-D01…B21-D10
**Config:** `../../configs/track_b/b21_ambitious_autonomous_economic_champion_v1.0.json`
**Base:** `76f9b41433be9c26dad21bd2b52cd84baf8f833d`
**Claim permitido:** diagnóstico histórico de desarrollo y operación shadow observada
**Claim prohibido:** OOS limpio, alpha demostrado en futuro, readiness Demo/mainnet o ganancia prometida

## Objetivo, alcance y fuera de alcance

El objetivo es encontrar, mediante un harness causal común y una selección
preregistrada, un champion intradía neto y robusto que mejore materialmente el
perfil económico B20. El alcance incluye reproducción, comparación, forensics
de P&L, señales/modelos causales, costos, riesgo, exits, universo, ablations,
dos rondas acotadas y una integración shadow sin órdenes.

Quedan fuera B13/B13A/B20 activos, Track A, TEST como selector, OOS limpio,
testnet, Demo transmisor, mainnet, dinero real, secretos, transferencias,
martingala, grid, adds perdedores, auto-promoción y cambios D-20…D-40.

## Requisitos

| ID | Requisito verificable |
|---|---|
| B21-001 | El commit base y el baseline B20 quedan fijados antes de optimizar. |
| B21-002 | B20 reproduce su neto, MaxDD y 3/8 folds dentro de tolerancia `1e-12`. |
| B21-003 | B13A y B20 se comparan con una misma segmentación causal de ocho folds. |
| B21-004 | El waterfall separa gross, fees, spread/slippage, funding y neto. |
| B21-005 | Un stress de costos conserva decisiones; no mueve el umbral de entrada. |
| B21-006 | Los controles adversariales cubren signo, long/short, costos, sizing y futuro. |
| B21-007 | El preregistro fija ocho variantes R1, seis mecanismos R2 y desempates antes de resultados. |
| B21-008 | Toda historia se rotula `KNOWN_HISTORICAL_DEVELOPMENT`, sin crédito OOS. |
| B21-009 | Features y señales usan únicamente información disponible al cierre de decisión. |
| B21-010 | Los folds son cronológicos, no solapados y no se usan para microtuning post resultado. |
| B21-011 | Dirección, magnitud, adverse excursion, duración y ejecución se diagnostican separadamente. |
| B21-012 | La selección exige todos los gates B21-D05; ningún promedio compensa un fallo. |
| B21-013 | Costos BASE, ADVERSE y ×1.5 proceden del motor causal existente. |
| B21-014 | Concentración se mide por contribución absoluta por símbolo y se repite excluyendo el mejor. |
| B21-015 | Entrada retrasada y vecindad de parámetros forman parte del gate, no un apéndice. |
| B21-016 | Actividad mínima es 600 round trips y 250 días activos. |
| B21-017 | Ablations eliminan una familia a la vez y reportan delta económico. |
| B21-018 | La arquitectura final separa champion congelado de challengers shadow. |
| B21-019 | Riesgo máximo abierto 2.5 %, tres posiciones, símbolo 20 %, día 3 %, DD 8 %. |
| B21-020 | B21 no implementa ni invoca transmisión de órdenes. |
| B21-021 | El host autenticado mainnet y cualquier credencial quedan bloqueados. |
| B21-022 | B13, Demo72, B13A y B20 continúan intactos y observables. |
| B21-023 | Un resultado sin elegible se clasifica `B21_NO_ROBUST_ALPHA_FOUND`. |
| B21-024 | Un elegible sólo permite `B21_AMBITIOUS_ROBUST_CHAMPION_SHADOW_RUNNING`. |
| B21-025 | `profitable_strategy_demonstrated` permanece `false`. |
| B21-026 | El servicio shadow tiene lock, heartbeat, checkpoint, status, stop y recuperación. |
| B21-027 | La suite completa y el full stress se ejecutan una sola vez al final. |
| B21-028 | Evidencia y status registran hashes, comandos, dataset, métricas y limitaciones. |

## Harness económico común

Las señales se expresan como targets por símbolo en barras de 15 minutos. El
simulador B10 vigente aplica el contrato `t+1`, liquidez, forced-flat diario,
fees, spread, slippage y funding. Los ocho folds sólo parten la serie para
medir estabilidad; no cambian la señal congelada. Cuando un modelo necesita
fit, cada fold usa únicamente historia anterior con purge y embargo.

El stress ×1.5 multiplica fee, spread y slippage sobre la misma matriz de
decisiones. Cambiar simultáneamente el umbral constituye una variante distinta
y no satisface B21-005.

## Selección fail-closed

Cada check produce booleano y evidencia. `eligible` es la conjunción de todos.
La regla de desempate es:

1. mayor mínimo entre ADVERSE, costos ×1.5, exclusión del mejor, retraso y las
   dos vecindades;
2. mayor Calmar;
3. mayor profit factor;
4. menor MaxDD;
5. `variant_id` lexicográfico.

No se detiene la ronda al encontrar el primer resultado positivo.

## Integración shadow

El artefacto final contiene únicamente config congelado, evaluador,
observabilidad y un runner shadow que consume mercado público. No contiene
adapter de órdenes. La coexistencia con B13/B20 se verifica por proceso,
rutas de runtime, locks y prefijos separados.
