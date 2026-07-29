# B25 — reproducción de la campaña TRAIN (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** reproducibilidad de la corrida TRAIN terminal de B25
**Autoridad:** protocolo congelado `f8ca9b71…e1bc6348`, evidencia
`B25_TRAIN_RESULT.json` y las dos corridas de reproducción de 2026-07-29
**Última revisión:** 2026-07-29
**Sustituye:** nada; es evidencia nueva de linaje
**No contiene:** reclasificación de B25, autorización de VALIDATION/TEST,
promoción económica ni cambio de umbrales

Veredicto: **`B25_REPRODUCED_WITH_EXPLAINED_DIFFERENCES`**.

Toda cifra económica, estadística y contable reproduce exactamente el resultado
terminal. La única diferencia en el payload completo es `protocol_sha256`, y su
causa es estructural, no económica.

## 1. Cómo se ejecutó

La reproducción corre desde
[`scripts/b25_reproduce.py`](../../../../scripts/b25_reproduce.py):

1. lee el freeze versionado y compara la SHA-256 de las 21 fuentes económicas;
2. copia `b25engine/` a un workspace temporal y restaura ahí las fuentes que
   derivaron, tomándolas del commit baseline `d642cb2`;
3. verifica que el inventario del workspace coincide con el freeze;
4. importa la campaña desde el workspace, de modo que `REPO_ROOT` apunta al
   workspace y ni el freeze externo, ni el registro de trials, ni
   `B25_TRAIN_RESULT.json` se reescriben;
5. ejecuta la campaña TRAIN completa y compara el payload contra el canon,
   campo por campo.

Dos corridas independientes produjeron el mismo conjunto de diferencias:

| Corrida | `protocol_sha256` recomputado | SHA-256 del payload |
|---|---|---|
| 1 (16:13 UTC anterior) | `6d6abe1bc2f3a9df…f6a697cd` | `3603d77c19987ab4…1ed55b93` |
| 2 (confirmatoria) | `ed58d55a06f8fc88…4e474dc9` | `a6f08185d9596ddd…ca132327` |

Los payloads completos y los dos reportes quedan como artefactos local-only en
`…\track_b\b25\reproduction_20260729\` (1 057 085 y 1 057 086 bytes). El único
campo que cambia entre corridas es el digest del protocolo.

## 2. Preflight

| Elemento | Canon | Reproducción |
|---|---|---|
| `dataset_id` | `b24_multiyear_c5837d35e1ebe8836e05` | idéntico |
| Split | `WARMUP+TRAIN` | idéntico |
| Barras 15 min | 187 104 | idéntico |
| Símbolos | 40 | idéntico |
| Folds | 7 | idéntico |
| `feature_registry_sha256` | `e9a534e0…1edd000` | idéntico |
| Escenario promocional | `BASE_TAKER_EXECUTABLE` | idéntico |
| Splits sellados abiertos | ninguno | ninguno |

Pruebas focales previas: 58 casos de `tests.test_b25_properties`,
`tests.test_b25_sentinels`, `tests.test_b25_phase1_repair` y
`tests.test_b25_phase234_models` en verde.

## 3. Reconciliación económica del champion

Candidato seleccionado `B25-H4-HIERARCHICAL-FULL`, modo `FOLD_ISOLATED`,
escenario `BASE_TAKER_EXECUTABLE`. Δ = reproducción − canon.

| Magnitud | Canon | Δ |
|---|---|---|
| Decisiones (oportunidades) | 30 525 | 0 |
| Abstenciones | 15 739 (51.56 %) | 0 |
| Round trips | 4 696 | 0 |
| Días activos | 1 190 | 0 |
| Gross P&L | 1 510.7221343808956 USDT | 0 |
| Fees | 1 170.0473379236896 USDT | 0 |
| Coste de ejecución (slippage) | 382.7377150843249 USDT | 0 |
| Funding | −88.3761075067142 USDT | 0 |
| Coste total | 1 464.4089455013004 USDT | 0 |
| Net P&L | 46.3131888795955 USDT | 0 |
| Expectancy | 0.009862263390033113 USDT | 0 |
| Profit factor | 1.0038755046509222 | 0 |
| Mediana de folds | −41.431365956486026 USDT | 0 |
| Folds positivos | 0.42857142857142855 (3/7) | 0 |
| Max drawdown | 0.2433403962975848 | 0 |
| Duración del drawdown | 110 696 barras | 0 |
| Turnover | 467.93963795246395 unidades de equity | 0 |
| Sharpe diario anualizado | 0.04402209195639793 | 0 |
| Duración media | 9.368984241908006 h | 0 |
| Salidas por hard cap | 0.17525553662691654 | 0 |
| Capital continuo (net) | −12.559080028458595 USDT | 0 |
| Auditoría de ledger | válida | igual |
| CSCV PBO | 0.7571428571428571 | 0 |
| Deflated Sharpe | 0.2709377555836505 | 0 |
| Reality check p | 0.829 | 0 |
| Baseline simple (net) | −362.6716214572714 USDT | 0 |
| Clasificación | `B25_TRAIN_NO_PASS` (15/33 criterios fallidos) | igual |

Los nueve escenarios de estrés (`ADVERSE_EXECUTABLE`, `COSTS_X1_5`, `COSTS_X2`,
`DELAYED_ENTRY_ONE_EXTRA_BAR`, `EXCLUDE_BEST_MONTH`, `EXCLUDE_BEST_SYMBOL`,
`EXCLUDE_BEST_YEAR`, `HYBRID_MAKER_TAKER_EXECUTABLE`, `REDUCED_UNIVERSE_TOP10`),
los diez sentinels, el bloque de multiplicidad y los seis trials (cuatro
hipótesis y dos ablations) reproducen sin desviación.

## 4. Diferencias encontradas

### 4.1 `protocol_sha256` (única diferencia del payload)

`protocol_payload` incluye `created_utc` y `protocol_sha256` se calcula sobre el
payload completo, así que volver a congelar el mismo protocolo en otro instante
produce otro digest. Comparado por contenido, el protocolo recomputado difiere
del freeze en exactamente dos campos: `created_utc` y el digest derivado.

Consecuencia operativa: `write_protocol_freeze` compara digests y aborta cuando
existe un freeze previo, de modo que la campaña no puede reejecutarse en su
ubicación canónica. El freeze de B25 no es verificable por digest entre
corridas; sólo por contenido. **LIMITACIÓN**, no defecto económico.

### 4.2 Drift de una fuente económica congelada

`b25engine/replay.py` en `main` no es el archivo congelado:

| | SHA-256 |
|---|---|
| Freeze B25 | `7cd67e2978bf8dac8301216093675c68a6d3560dac1abbf24a18d719d4dca3af` |
| HEAD | `15627fbd9e30c35d70fb1427aeb228e3885af57a42e51776d93cacd27c3d6fdb` |

Origen: commit `a41c584` *fix(b26): recover terminal confirmation semantics*.
B26 modificó en sitio una fuente económica congelada de B25 para introducir
cancelaciones `END_OF_FOLD_CANCEL` / `END_OF_PANEL_CANCEL`, pre-chequeos de
ejecutabilidad de la entrada (`NOT_EXECUTABLE_END_OF_PANEL`,
`NEXT_OPEN_NOT_EXECUTABLE`) y el renombrado `TERMINAL_FORCED_FLAT`.

Las otras 20 fuentes económicas del freeze coinciden byte a byte con `main`, así
que la reproducción usa el evaluador durable actual salvo ese archivo, que se
materializa desde el commit baseline.

**Efecto económico del drift: no medido en esta unidad.** Cuantificarlo es una
corrida adicional que pertenece a la atribución B25→B26, no a la reproducción.

## 5. Integridad

- Freeze externo local: SHA-256
  `6bed9149a34cb2c18353cb845cae494bd3a6ea6f17e1add2e8c00f2534b3f6c8`,
  `protocol_sha256` `f8ca9b71…e1bc6348`, sin cambios antes y después.
- `docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json` y
  `docs/gates/b25/evidence/B25_TRAIN_RESULT.json`: SHA-256 sin cambios.
- `train_result.json` local del 2026-07-28: mtime y tamaño intactos.
- VALIDATION y TEST no se abrieron; `sealed_splits_opened` vacío en ambas
  corridas.
- Sin red, sin credenciales, sin órdenes, sin dinero real.

## 6. Estado y siguiente acción

`B25_TRAIN_NO_PASS` sigue siendo el veredicto terminal y
`profitable_strategy_demonstrated` sigue `false`. La reproducción no promueve
nada: confirma que la baseline estadística es re-ejecutable y que su contabilidad
es determinista.

Siguiente acción recomendada, con decisión humana previa por tocar una baseline
preservada: decidir cómo se separan las semánticas terminales de B26 de la
fuente congelada de B25 —extraerlas a `b26engine` o declarar `replay.py` como
código compartido con contrato versionado— y sólo después medir el efecto
económico del drift dentro de la atribución B25→B26.

Reporte machine-readable:
[`B25_REPRODUCTION_REPORT_2026-07-29.json`](B25_REPRODUCTION_REPORT_2026-07-29.json).
Su campo `reproduced.payload_path` apunta al workspace efímero de la corrida
confirmatoria; las copias durables son las de `reproduction_20260729\`.
