# Crypto Futures Quant Lab

> **ARCHIVED_RESEARCH_AND_TOOLBOX_CANON — SOLO LECTURA CIENTÍFICA**
>
> Este repositorio conserva la investigación cuantitativa, financiera, estadística, computacional y operativa desarrollada para estudiar la viabilidad de un sistema automatizado de trading de futuros cripto.
>
> Ya no es una superficie activa de investigación, ejecución ni operación.
>
> El desarrollo nuevo continúa en `crypto-futures-autonomous-alpha`.

## Descripción

`crypto-futures-quant-lab` fue un laboratorio integral de investigación y desarrollo para trading cuantitativo automatizado de futuros cripto.

El proyecto buscó determinar si era posible construir una política sistemática capaz de tomar decisiones `LONG`, `SHORT` o `FLAT` con expectativa neta positiva, estabilidad fuera de muestra, riesgo controlado y ejecución suficientemente realista para evolucionar hacia una operación autónoma.

La meta no era producir indicadores aislados, curvas de equity visualmente atractivas ni estrategias rentables solo antes de costos. El criterio central fue encontrar un **edge económico real** que sobreviviera fees, spread, slippage, impacto de mercado, funding, turnover, latencia, restricciones de liquidez, margin requirements, apalancamiento, liquidaciones, exposición agregada, cierres forzados y fallos operativos.

En términos económicos, una estrategia solo podía considerarse viable cuando:

```text
PnL neto = PnL bruto − fees − spread − slippage − impacto de mercado − funding
```

y cuando su expectativa permanecía positiva fuera de muestra:

```text
E[retorno neto] > 0
```

No bastaba con observar correlación, accuracy, information coefficient o rentabilidad bruta. La señal debía convertirse en PnL neto, conservar estabilidad cronológica y transversal, y demostrar que su comportamiento no dependía de unos pocos trades, días, símbolos o regímenes excepcionales.

## Alcance del laboratorio

El repositorio funcionó como una mesa cuantitativa completa: desde la construcción y auditoría del dataset hasta la simulación económica, la gestión de riesgo y la ejecución controlada.

Durante el proyecto se trabajó con precios, retornos, volatilidad, volumen, liquidez, funding, open interest, basis, order flow, intensidad de eventos, posicionamiento, relaciones cross-sectional, dependencias temporales, cambios de régimen, concentración del PnL, incertidumbre direccional y riesgo de cola.

Se exploraron enfoques de momentum, reversión, persistencia, comportamiento transversal, volatilidad, distribución de retornos, order flow, posicionamiento, filtros de régimen, reglas de abstención, políticas de entrada y salida, sizing, asignación de cartera y ejecución maker/taker.

La investigación combinó reglas sistemáticas, métodos estadísticos, modelado probabilístico, análisis de series de tiempo, procesos estocásticos, optimización, machine learning y diseños híbridos. También se utilizaron controles para detectar ruido, look-ahead, sobreajuste, selección múltiple, sensibilidad a parámetros, fragilidad por régimen y dependencia de configuraciones particulares.

La evaluación nunca dependió de una sola métrica. Se revisaron simultáneamente:

- expectativa por operación;
- PnL bruto y neto;
- profit factor;
- drawdown;
- Expected Shortfall;
- riesgo de ruina;
- estabilidad por fold, por símbolo y por régimen;
- sensibilidad a costos y a turnover;
- concentración de resultados;
- dependencia de los mejores periodos;
- degradación entre `TRAIN`, `VALIDATION` y `TEST`.

Una propiedad fundamental del replay debía ser:

```text
Si ΔS = 0, entonces:

PnL neto = −(fees + spread + slippage + impacto + funding)
```

Es decir, en un mercado sin movimiento, un round trip debe perder exactamente los costos aplicables. Este principio permitió detectar fees omitidos, costos duplicados, funding fuera de orden, latencia declarada pero no aplicada y discrepancias entre fills, ledger, posiciones, equity y métricas.

El apalancamiento no fue tratado como una fuente de alpha. Podía escalar una ventaja existente, pero no convertir una expectativa negativa en una estrategia rentable. Del mismo modo, `FLAT` se consideró una decisión económica válida cuando la señal no compensaba costos, la incertidumbre era demasiado alta, la liquidez era insuficiente o el riesgo marginal superaba el retorno esperado.

## Qué se construyó

El laboratorio cubrió prácticamente toda la cadena de un sistema cuantitativo profesional:

- **Datos:** ingestión histórica y prospectiva; validación, reconciliación y trazabilidad; detección de gaps, duplicados e inconsistencias; manifests y checksums; preparación de universos.
- **Investigación:** generación de features; formulación y registro de hipótesis; búsqueda y selección de candidatos; validación walk-forward; separación de `TRAIN`, `VALIDATION` y `TEST`; controles nulos y pruebas adversas.
- **Simulación económica:** backtesting causal; simulación de órdenes y fills; modelado de fees, spread, slippage, impacto y funding; accounting de PnL, equity, margen y exposición.
- **Riesgo y ejecución:** sizing, leverage y límites de riesgo; stop loss, take profit, partial fills y `reduceOnly`; forced close y liquidaciones; shadow trading; integración controlada con Binance Demo.
- **Durabilidad:** reconciliación de posiciones y ledgers; journaling con semántica exactly-once; recuperación después de reinicios; reinstalación de stops; protección de órdenes; cierre exacto de posiciones.
- **Memoria de investigación:** bóveda Obsidian con índices, decisiones y campañas.

El detalle por superficie está en [`docs/DOCS_INDEX.md`](docs/DOCS_INDEX.md) y la superficie de código vigente en [`docs/consolidation/ACTIVE_CODE_SURFACE.json`](docs/consolidation/ACTIVE_CODE_SURFACE.json).

## Resultado científico final

```text
profitable_strategy_demonstrated = false
```

El laboratorio no demostró una estrategia con rentabilidad neta suficientemente estable, reproducible y defendible para operar con capital real.

No se consideró éxito:

- una estrategia positiva solo antes de costos;
- una configuración menos negativa que las demás;
- una mejora explicada únicamente por leverage;
- un resultado concentrado en pocos trades o días;
- una curva dependiente de un solo símbolo;
- una política frágil ante cambios de régimen;
- una señal que funcionara únicamente en `TRAIN`;
- una estrategia con turnover excesivo;
- una ventaja estadística sin traducción económica;
- un backtest contaminado por información futura;
- fills imposibles o no causales;
- una métrica favorable no reconciliable con el ledger;
- un candidato promovido después de consultar información sellada;
- una estrategia seleccionada por ser la “menos mala”.

El resultado negativo forma parte del valor del repositorio. Permitió cerrar familias improductivas, identificar falsos positivos, detectar defectos de replay, documentar fallos económicos y definir requisitos más estrictos para el proyecto sucesor.

## Campañas finales

| Campaña | Estado | Resultado esencial |
|---|---|---|
| **B27** | `NO_PASS` | Order flow prospectivo detenido en 608 de 1,000 eventos, con reconciliación fallida y sin procesos activos. |
| **B31** | `NO_PASS` | 61 operaciones; gross aproximado de `+3.383 USDT`, neto de `-7.197 USDT`, escenario adverso de `-28.477 USDT` y profit factor de `0.899`. |
| **B32** | `NO_PASS` | 1,600 trials, 636 supervivientes, 10 finalistas, cero candidatos elegibles y `CONFIRMATION` sin abrir. |
| **B33** | `INCONCLUSIVE_REPLAY_DEFECTS` | 2,664 trials, 40 supervivientes y 12 finalistas congelados; el replay presentó defectos que impiden una conclusión económica definitiva. |

B33 quedó preservado sin retuning. Sus defectos conocidos incluyen latencia no aplicada correctamente, posible doble contabilización de spread, slippage e impacto, ambigüedades de causalidad, dudas sobre funding, problemas de forced close, controles nulos insuficientes e inconsistencias potenciales de accounting.

Los 12 finalistas se conservan únicamente para una futura reproducción en un motor económico independiente. El catálogo de fallos económicos conocidos está en [`artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md`](artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md).

## Capacidades preservadas

Aunque no se demostró un alpha rentable, el repositorio produjo componentes operativos valiosos: `IntentResolver`, `PositionBook`, autoridad explícita de intents, señal ausente interpretada como `HOLD`, `entry_targets`, lifecycle de órdenes y posiciones, ejecución `reduceOnly`, stops y protección de órdenes, reconciliación de posiciones y de ledgers, realizaciones parciales, accounting de fees, recuperación tras reinicios, reinstalación de stops, journal con semántica exactly-once, aislamiento de posiciones, cierre exacto de exposición y separación entre ledger técnico y estratégico.

Estas capacidades se conservan como referencia y no deben copiarse automáticamente al núcleo científico del proyecto nuevo. La lista canónica y sus contratos están en [`docs/engineering/PRESERVED_CAPABILITIES.md`](docs/engineering/PRESERVED_CAPABILITIES.md).

## Datos y evidencia

Los datasets grandes permanecen fuera de Git.

El repositorio conserva catálogos, rutas, esquemas, identificadores, manifests, checksums, configuraciones, resultados, contratos de splits, artefactos de reproducción, trazabilidad de campañas y defectos económicos conocidos.

La exportación final se encuentra en [`artifacts/legacy_final_export/`](artifacts/legacy_final_export/) e incluye `LEGACY_MANIFEST.json`, `DATA_POINTERS.json`, `KNOWN_ECONOMIC_FAILURES.md`, `RUNTIME_CONTRACTS.json` y `B33_FROZEN_BUNDLE/`.

## Estado operativo

No existe actualmente:

- campaña activa;
- búsqueda de estrategias;
- collector activo;
- shadow activo;
- Binance Demo activo;
- conexión mainnet;
- autorización para órdenes, margen o leverage;
- uso de capital real;
- misión económica nueva dentro de este repositorio.

El baseline operativo B21.3.4 se conserva únicamente como referencia técnica inactiva. El estado vinculante completo está en [`docs/CURRENT_STATE.md`](docs/CURRENT_STATE.md).

## Uso del repositorio

Este repositorio puede utilizarse para consultar evidencia histórica, localizar datasets, revisar resultados `NO_PASS`, estudiar defectos económicos, recuperar contratos operativos, verificar procedencia y reproducir investigaciones históricas cuando sea necesario.

No debe utilizarse para iniciar nuevas campañas, crear B34, B35 o sucesoras, retunear candidatos históricos, continuar B27, B31, B32 o B33, reparar el replay legado como línea activa, promover estrategias históricas, operar con capital real ni copiar toda su arquitectura al proyecto nuevo.

Los límites vigentes y el único alcance permitido se declaran en [`docs/NEXT_MISSION.md`](docs/NEXT_MISSION.md).

## Proyecto sucesor

La investigación activa continúa en:

```text
crypto-futures-autonomous-alpha
```

El nuevo proyecto parte de un repositorio limpio. Este laboratorio queda como archivo científico, fuente histórica de evidencia, referencia de datos, catálogo de fallos y reserva de contratos operativos.

El nuevo núcleo no copiará el replay económico anterior. Su primera responsabilidad será construir y reconciliar implementaciones económicas independientes antes de abrir una nueva búsqueda de alpha.

## Navegación

- Inicio canónico: [`docs/START_HERE.md`](docs/START_HERE.md)
- Estado final: [`docs/CURRENT_STATE.md`](docs/CURRENT_STATE.md)
- Cierre y alcance: [`docs/NEXT_MISSION.md`](docs/NEXT_MISSION.md)
- Índice por tema: [`docs/DOCS_INDEX.md`](docs/DOCS_INDEX.md)
- Linaje y recuperación: [`docs/ARCHIVE_INDEX.md`](docs/ARCHIVE_INDEX.md)
- Bóveda de conocimiento: [`01_KNOWLEDGE/INDEX.md`](01_KNOWLEDGE/INDEX.md)
- Nota de Obsidian: [`01_KNOWLEDGE/PROJECTS/crypto-futures-quant-lab/LEGACY_FINAL_STATE.md`](01_KNOWLEDGE/PROJECTS/crypto-futures-quant-lab/LEGACY_FINAL_STATE.md)
- Exportación final: [`artifacts/legacy_final_export/`](artifacts/legacy_final_export/)

## Freeze final

- PR de cierre: `#102`
- Commit de cierre: `1a687d537c4918d778fff52f0a5f574d428ab6fb`
- Merge commit: `776d1054aa30bec9580a6d27c4e0774ee8d77a2c`
- Tag: `legacy-final-freeze-2026-07-31`
- PR de alineación pública: `#103`
- Commit de alineación: `2c5f020375ca238654bad0e4d81fa9aaa29ba9cf`
- Merge de alineación: `e83672afdf3d83b5abd34ed8aaf70b2d227b9270`

## Riesgo

Los futuros cripto pueden producir pérdidas parciales o totales.

Este repositorio contiene investigación experimental y no constituye asesoría financiera, recomendación de inversión ni evidencia de rentabilidad futura.
