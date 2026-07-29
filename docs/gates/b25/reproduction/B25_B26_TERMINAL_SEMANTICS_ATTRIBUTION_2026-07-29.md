# Atribución económica: semánticas terminales B25 congelado vs B26 (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** efecto económico del commit `a41c584` sobre la campaña TRAIN
de B25
**Autoridad:** dos corridas del mismo protocolo con el mismo driver, dataset,
folds, configuración y política de costos
**Última revisión:** 2026-07-29
**Sustituye:** nada; es evidencia nueva de linaje
**No contiene:** refactor, reparación de arquitectura, cambio de hashes,
atribución completa B25→B26, reclasificación de B25 ni autorización de gates

## 1. Diseño del experimento

Único factor manipulado: `b25engine/replay.py`.

| Brazo | `replay.py` | `protocol_sha256` recomputado |
|---|---|---|
| Control | congelado `7cd67e29…d4dca3af`, restaurado del baseline `d642cb2` | `ed58d55a…4e474dc9` |
| Tratamiento | HEAD `15627fbd…7c3d6fdb` (commit `a41c584`) | `dd0954fc…2f1c8452` |

Idénticos en ambos brazos: `dataset_id b24_multiyear_c5837d35e1ebe8836e05`,
`WARMUP+TRAIN`, 187 104 barras, 40 símbolos, 7 folds,
`feature_registry_sha256 e9a534e0…1edd000`, `ReplayConfig`, `PolicyConfig`,
escenario `BASE_TAKER_EXECUTABLE`, las otras 20 fuentes económicas del freeze y
el driver [`scripts/b25_reproduce.py`](../../../../scripts/b25_reproduce.py).
El control reproduce exactamente la evidencia terminal, así que sirve de control
verificado.

Las señales ajustadas son idénticas: los seis candidatos conservan su net en
`FOLD_ISOLATED` con Δ = 0, incluido el baseline simple (−362.6716214572714) y las
dos ablations. El cambio sólo puede actuar en ejecución y contabilidad.

## 2. Delta en `FOLD_ISOLATED` — el modo que decide el gate

| Magnitud | Control | Tratamiento | Δ |
|---|---|---|---|
| Trades (round trips) | 4 696 | 4 696 | **0** |
| Decisiones | 30 525 | 30 525 | 0 |
| Abstenciones | 15 739 | 15 744 | +5 |
| Gross | 1 510.7221343808956 | igual | **0** |
| Fees | 1 170.0473379236896 | igual | **0** |
| Slippage (coste de ejecución) | 382.7377150843249 | igual | **0** |
| Funding | −88.3761075067142 | igual | **0** |
| Costos totales | 1 464.4089455013004 | igual | **0** |
| Net | 46.3131888795955 | igual | **0** |
| Profit factor | 1.0038755046509222 | igual | **0** |
| Turnover | 467.93963795246395 | igual | **0** |
| Max drawdown / duración | 0.2433403962975848 / 110 696 barras | igual | **0** |
| Folds positivos | 3 de 7 | igual | **0** |
| Mediana de folds | −41.431365956486026 | igual | **0** |
| Net y trades por fold | 7 folds | idénticos | **0** |

En el modo promocional el cambio es económicamente inerte. Lo único que se
mueve es la contabilidad de intents no ejecutables y la etiqueta del flat final:

| Contador | Control | Tratamiento |
|---|---|---|
| `END_OF_FOLD_CANCEL` | 0 | 120 |
| `NOT_EXECUTABLE_END_OF_PANEL` | 0 | 20 |
| `NEXT_OPEN_NOT_EXECUTABLE` | 0 | 8 |
| `MISSING_EXECUTION_PRICE` | 1 | 0 |
| `NO_ADMISSIBLE_SIDE` | 437 946 | 437 840 |
| `REGIME_NOT_TRADABLE` | 66 074 | 66 062 |
| `FOLD_FORCED_FLAT` | 10 | 9 |
| `TERMINAL_FORCED_FLAT` | 0 | 1 |

El tratamiento reclasifica 148 intents que antes desaparecían sin tipo (o se
contaban como falta de lado admisible) y separa el flat del final del panel del
flat de frontera de fold. Ledger: auditoría sin diferencias, aislamiento de
folds válido en ambos brazos.

## 3. Delta en capital continuo

| Magnitud | Control | Tratamiento | Δ |
|---|---|---|---|
| Trades | 4 698 | 4 695 | **−3** |
| Gross | 1 496.7142733458954 | 1 478.9471262995953 | **−17.767147046300124** |
| Fees | 1 204.6298034050596 | 1 202.7417836651816 | −1.8880197398780183 |
| Slippage | 394.43776277778545 | 393.78782017462913 | −0.6499426031563189 |
| Funding | −89.79421280849071 | −89.8785326872269 | −0.08431987873618141 |
| Costos totales | 1 509.2733533743542 | 1 506.6510711525839 | −2.6222822217703197 |
| Net (capital continuo) | −12.559080028458595 | −27.703944852988343 | **−15.144864824529748** |
| Profit factor | 0.9989859791324601 | 0.9977582548458971 | −0.0012277242865630367 |
| Turnover | 481.77093192224 | 481.024945819728 | −0.7459861025120063 |
| Max drawdown | 0.17158315768094248 | 0.17350297986102658 | +0.001919822180084102 |
| Duración del drawdown | 110 696 barras | igual | 0 |
| Folds positivos | 3 de 7 | 3 de 7 | **0** |
| Mediana de folds | −47.22093892574001 | −41.586072362111906 | **+5.634866563628101** |
| Share de salidas por hard cap | 0.1756066411238825 | 0.17529286474973377 | −0.0003137763741487276 |
| Error de estimación de costo (media, bps) | 0.0004329057433845119 | 0.00008022000475020381 | **−81 %** |

Salidas: `HARD_CAP_23H` −2, `STOP` −1, `FOLD_FORCED_FLAT` −1,
`TERMINAL_FORCED_FLAT` +1. Ledger sin diferencias y aislamiento de folds válido.

Lectura: los tres round trips que desaparecen son entradas cuyo open de
ejecución no era ejecutable (no finito o ≤ 0) o quedaban fuera del fold/panel.
El control las contabilizaba —de ahí su `MISSING_EXECUTION_PRICE` y su error de
estimación de costo cinco veces mayor—; el tratamiento las rechaza antes de
programarlas. El net continuo empeora 15.14 USDT porque se retira P&L que no era
ejecutable, no porque la política pierda borde.

## 4. Efecto sobre el gate y el veredicto

De los 33 criterios, **uno solo** cambia de valor observado:
`continuous_capital_net_strictly_positive` (−12.559080028458595 →
−27.703944852988343). Ya fallaba en el control y sigue fallando.

**Cero cambios de PASS/FAIL.** Candidato seleccionado
`B25-H4-HIERARCHICAL-FULL` en ambos brazos, baseline idéntico, clasificación
`B25_TRAIN_NO_PASS` en ambos. `profitable_strategy_demonstrated` sigue `false`.

## 5. Recomendación

**Aislarlo en B26.**

Fundamento medido:

1. El cambio no aporta nada económico a B25: Δ = 0 en el modo que decide el gate
   y, en capital continuo, sólo mueve un criterio que ya fallaba.
2. Sí corrige contabilidad: elimina fills no ejecutables, `MISSING_EXECUTION_PRICE`
   cae a 0 y el error de estimación de costo baja 81 %. Por eso **no** debe
   descartarse.
3. Mantenerlo dentro de `b25engine/replay.py` cuesta exactamente el contrato de
   reproducibilidad de una baseline terminal: cualquier byte distinto rompe el
   `code_hashes` del freeze y obliga a restaurar el blob para reproducir B25.

Criterios de aceptación del aislamiento, para la unidad que lo ejecute:

- `b25engine/replay.py` vuelve byte a byte a `7cd67e29…d4dca3af`;
- las semánticas terminales viven en `b26engine`, sin editar fuentes congeladas
  de B25;
- `tests/test_b26_terminal_recovery.py` y los tests B25 siguen en verde;
- las cifras terminales de B26 no cambian;
- la reproducción de B25 deja de necesitar restauración de blobs.

Ese aislamiento toca una baseline preservada y **requiere autorización humana
explícita**: no forma parte de esta unidad.

## 6. Artefactos

- Reporte machine-readable:
  [`B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.json`](B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.json).
- Payload del tratamiento (local-only, 1 060 509 bytes, SHA-256
  `e9dc229ef9a2c73251376e4870cf5f336d4caaecd4d2f193eacafb8a1dc8a074`) y del
  control en `…\track_b\b25\reproduction_20260729\`.
- Reproducción del control:
  [`B25_REPRODUCTION_2026-07-29.md`](B25_REPRODUCTION_2026-07-29.md).

## 7. Integridad

`B25_PROTOCOL_FREEZE.json`, `B25_TRAIN_RESULT.json` y el freeze externo local
quedaron con SHA-256 sin cambios en ambas corridas. `sealed_splits_opened`
vacío: VALIDATION y TEST no se abrieron. Sin red, credenciales, órdenes ni
dinero real. Ningún hash económico fue modificado para medir.
