# B24 — cierre TRAIN multianual

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado terminal de B24 y bloqueo de promoción
**Autoridad:** contrato B24, protocolo congelado y corrida TRAIN exact-once
**Última revisión:** 2026-07-28
**Sustituye:** estado `PROTOCOL_FROZEN_TRAIN_NOT_CONSUMED`
**No contiene:** autorización para VALIDATION, TEST, shadow, Demo, mainnet o
dinero real

## Dictamen

La clasificación final es **`B24_NO_PASS`**. Los tres candidatos permitidos
fueron consumidos; ninguno supera el gate TRAIN. `passers=[]`. VALIDATION y
TEST permanecen sellados, y no se inicia shadow ni Demo.

El artefacto completo permanece fuera del repositorio en
`C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b24\train\B24_TRAIN_RESULT.json`
(515,263 bytes; SHA-256
`c899aefeff52428eb9062e4a5f558e22c8874a3b48ba469c54d00decec969c8c`).
Está ligado al protocolo
`115b2f01a897a2a58ea2481088ce88e50941c1f61a55df0837f748fdb7c45b82`
y al dataset `b24_multiyear_c5837d35e1ebe8836e05`.

## Economía observada en TRAIN 2020–2024

| Candidato | Bruto USDT | Neto USDT | Expectancy | PF | Max DD | Trades | Días | Folds + | PBO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A — estadístico regularizado | 603.80 | -208.32 | -0.1031 | 0.9765 | 20.19% | 2,021 | 311 | 1/7 | 0.8571 |
| B — factor/residual dinámico | 984.23 | -186.94 | -0.0659 | 0.9848 | 20.10% | 2,835 | 435 | 1/7 | 0.8571 |
| C — selector causal de régimen | 841.27 | -341.07 | -0.1172 | 0.9719 | 20.01% | 2,910 | 479 | 1/7 | 0.8571 |

B fue el menos malo en neto y el mejor en bruto, pero no cubrió fees,
slippage y funding. Su ablation sin la capa factor/residual fue peor:
bruto `410.62`, neto `-563.55`, PF `0.9466`, expectancy `-0.2207`.
La capa compleja aporta señal incremental, pero no rentabilidad ejecutable.

El kill de drawdown detuvo nueva exposición después de 2022; por ello los
folds 3–6 quedaron en cero y la mediana de fold fue cero. Esto protege capital,
pero también confirma que ningún candidato demuestra robustez temporal
multianual.

## Costos, lados, regímenes y estabilidad

- A: fees `610.22`, slippage `200.88`, funding `1.02`; LONG `-319.30`,
  SHORT `+110.98`; bull `+881.01`, bear `-788.06`, lateral `-301.26`.
- B: fees `902.73`, slippage `299.97`, funding `-31.53`; LONG `-434.55`,
  SHORT `+247.61`; bull `+380.83`, bear `-579.55`, lateral `+11.78`.
- C: fees `897.64`, slippage `297.51`, funding `-12.81`; LONG `-634.28`,
  SHORT `+293.21`; bull `+495.50`, bear `-484.01`, lateral `-352.56`.
- A/B/C fallan costos ×1.5 y ×2, ambos vecinos del safety margin, exclusión
  del mejor símbolo/mes/año y concentración anual.
- El diagnóstico maker no promocional fue positivo, pero no puede justificar
  PASS. Su implementación omite un tercio de los intents y reduce 50% la
  capacidad; el texto congelado dice por error “dos tercios” omitidos. Incluso
  `OPTIMISTIC_EXECUTABLE` fue negativo en los tres candidatos.
- Label permutation y placebo de 30 días fueron negativos. El future-shift
  sentinel cambió la información y el IC permutado colapsó como se esperaba.
  Los replay hashes deterministas coincidieron.

## Auditoría independiente y defectos abiertos

La identidad `gross-fees-slippage-funding=net` fue exacta y fees/slippage se
recalcularon hasta error de redondeo. Sin embargo, el gate de
contabilidad/gobernanza también falla:

1. una salida hard-cap quedó pendiente durante un hueco de datos y cerró tras
   292–332 barras, por encima del límite de 92;
2. durante ese hueco el replay omitió funding porque comprobó OHLC antes de
   acumular el settlement;
3. el auditor de quantization produjo falsos positivos por comparación
   `floor` de floats; el residuo real fue menor que `1e-9` steps.

No se corrige ni reejecuta el TRAIN consumido. Estos defectos se registran en
[`../evidence/B24_POST_RESULT_AUDIT_2026-07-28.json`](../evidence/B24_POST_RESULT_AUDIT_2026-07-28.json)
y refuerzan, no revierten, `B24_NO_PASS`.

## Validación de entrega

B24 pasó 28/28 pruebas y B21.3 pasó 444/444 pruebas focales. Compileall,
validador `repo`, diff, secretos, binarios privados y scan de endpoints de
órdenes pasaron. La suite completa única terminó con 2,494 tests: 5 failures
heredados de B13 reproducidos en el HEAD base, 6 errors por artefactos
local-only B6/G5/G6 ausentes y 10 skips. `local-full` también falla por
bibliografía privada y backups históricos ausentes. Ningún failure se degrada
a warning. Evidencia:
[`../evidence/B24_FINAL_VALIDATION_2026-07-28.json`](../evidence/B24_FINAL_VALIDATION_2026-07-28.json).

## Frontera

- VALIDATION: no abierta.
- TEST: no abierto.
- Shadow B24: no iniciado.
- Demo B24: no iniciado.
- B21.3.4: contenido, preservado como rollback técnico.
- Mainnet y dinero real: no utilizados.
- `profitable_strategy_demonstrated=false`.
