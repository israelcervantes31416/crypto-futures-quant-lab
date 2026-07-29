# Frontera de reproducibilidad restaurada (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** ejecución de la decisión autorizada sobre las semánticas
terminales de B26 y verificación de la frontera de reproducibilidad
**Autoridad:** autorización USER 2026-07-29 sobre
[`B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md`](B25_B26_TERMINAL_SEMANTICS_ATTRIBUTION_2026-07-29.md)
**Última revisión:** 2026-07-29
**Sustituye:** nada; es evidencia nueva de linaje
**No contiene:** reclasificación de B25 o B26, reejecución económica de B26,
apertura de gates, ni autorización de VALIDATION, TEST, shadow, Demo o dinero real

Resultado: **`REPRODUCIBILITY_BOUNDARY_RESTORED`**.

## 1. Qué se ejecutó

| Punto autorizado | Ejecución | PR |
|---|---|---|
| Restaurar `b25engine/replay.py` congelado | byte a byte a `7cd67e29…d4dca3af` desde el baseline `d642cb2` | #79 |
| Aislar las semánticas terminales de B26 | `b26engine/replay.py` con el `run_replay` de `a41c584` verbatim | #79 |
| Identidad reproducible del protocolo | `scripts/protocol_identity.py`: digest de contenido separado de `created_utc` | #80 |
| Guards mínimos contra nueva mutación | check en el gate canónico + `tests/test_frozen_sources.py` | #80 |
| Verificación | esta página | #81 |

## 2. Aislamiento sin cambio de comportamiento

`b26engine/replay.py` contiene el cuerpo exacto de la función del commit
`a41c584`: SHA-256 del `inspect.getsource` = `9b9c3e39…6f3f0756`, fijado por
`tests/test_frozen_sources.py`. Los tipos, constantes y helpers compartidos
siguen importándose del módulo congelado de B25, de modo que
`b26engine.replay.ReplayConfig is b25engine.replay.ReplayConfig`.

`b26engine/campaign.py` era el único call site de `run_replay` en todo
`b26engine`; ahora toma la función de `b26engine.replay`. Los demás módulos de
B26 sólo importaban tipos, que `a41c584` no modificó.

**Consecuencia declarada:** `aggregate_code_hash()` de B26 cambia porque el
código cambió de paquete, y `b26engine/replay.py` no figura en
`B26_ECONOMIC_SOURCES`. No se editó `b26engine/protocol.py` para no alterar el
contrato de una campaña terminal. Si alguna vez se re-congelara B26 —hoy no está
autorizado— debería incluir ese archivo en su inventario.

## 3. Verificación

### 3.1 B25 reproduce sus cifras canónicas

Corrida de control con el mismo driver, dataset, folds, features, configuración y
política de costos. Ahora el inventario congelado no necesita restauración:
`drifted_sources: []`, 21 fuentes verificadas.

| Criterio | Canon | Reproducido |
|---|---|---|
| Gross | 1 510.7221343808956 | igual |
| Net | 46.3131888795955 | igual |
| Profit factor | 1.0038755046509222 | igual |
| Mediana de folds | −41.431365956486026 | igual |
| Folds positivos | 0.42857142857142855 | igual |
| CSCV PBO | 0.7571428571428571 | igual |
| Deflated Sharpe | 0.2709377555836505 | igual |
| Reality check p | 0.829 | igual |
| Max drawdown | 0.2433403962975848 | igual |
| Round trips | 4 696 | igual |
| Turnover | 467.93963795246395 | igual |
| Capital continuo (net) | −12.559080028458595 | igual |
| Auditoría de ledger | válida | válida |
| Clasificación | `B25_TRAIN_NO_PASS` | igual |

Diferencias en el payload completo: **una**, `protocol_sha256`. Evidencia:
[`B25_REPRODUCTION_VERIFY_2026-07-29.json`](B25_REPRODUCTION_VERIFY_2026-07-29.json).

### 3.2 Identidad del protocolo separada de `created_utc`

| Identidad | Freeze almacenado | Protocolo recomputado | Coincide |
|---|---|---|---|
| `protocol_sha256` | `f8ca9b71…e1bc6348` | `3c2bdb27…d6eddb24` | no, por diseño |
| Digest de contenido | `bebeb1b8…85955f20` | `bebeb1b8…85955f20` | **sí** |

La comparación por contenido del payload sigue dando dos diferencias y sólo dos:
`created_utc` y el digest que lo cubre. Evidencia:
[`B25_PROTOCOL_IDENTITY_2026-07-29.json`](B25_PROTOCOL_IDENTITY_2026-07-29.json).
Ningún freeze histórico fue reescrito y ningún payload de protocolo cambió.

### 3.3 B26 conserva sus cifras terminales

No se reejecutó ninguna campaña económica de B26: no está autorizado. La
preservación se verificó por tres vías:

1. evidencia terminal intacta —
   `B26_CONFIRMATION_2_TRAIN_RESULT.json` SHA-256 `211f98cf81f906f0a5c8d54d…`,
   `confirmation_2/B26_PROTOCOL_FREEZE.json` `31b06f4bf30f43f429f2df89…`,
   `B26_FINAL_VALIDATION_2026-07-28.json` `cd76511d5c753085416d4aaf…`;
2. `run_replay` byte-idéntico al de `a41c584`, con las mismas clases compartidas
   y el mismo único call site;
3. los seis módulos de test de B26 en verde (62 casos), incluido
   `tests/test_b26_terminal_recovery.py`, escrito precisamente para estas
   semánticas.

### 3.4 VALIDATION y TEST siguen sellados

`sealed_splits_opened` vacío en las dos corridas; `SEALED_SPLITS` sigue siendo
`{VALIDATION, TEST}`; no existe registro de unseal en el root local. Verificado
además por `tests/test_frozen_sources.py`.

## 4. Guards instalados

- Gate canónico: `bibliografia/validate_research.py` compara las 21 fuentes
  económicas de `b25engine` contra `code_hashes` del freeze en cada corrida.
  Control negativo ejecutado: mutar `replay.py` produce
  `frozen B25 economic source mutated: b25engine/replay.py`.
- `tests/test_frozen_sources.py`, 12 casos: inventario congelado, ausencia de
  dependencia `b25engine → b26engine`, SHA-256 del `run_replay` aislado, tipos
  compartidos, identidad de contenido de los freezes de B25 y B26
  confirmation_2, y sellado de splits.

## 5. Estado

`B25_TRAIN_NO_PASS` y `B26_TRAIN_NO_PASS` siguen terminales;
`profitable_strategy_demonstrated` sigue `false`. No hay promoción, ni cambio de
umbrales, ni apertura de splits. La atribución completa B25→B26 sigue pendiente y
no forma parte de esta unidad.
