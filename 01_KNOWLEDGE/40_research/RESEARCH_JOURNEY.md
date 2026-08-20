---
id: research-journey
type: research
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/ARCHIVE_INDEX.md", "docs/consolidation/ACTIVE_CODE_SURFACE.json"]
related: ["01_KNOWLEDGE/40_research/RESEARCH_INDEX.md", "01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md"]
tags: ["research", "history", "entrypoint"]
aliases: ["Research Journey", "Travesía de investigación"]
---

# La travesía de investigación

El recorrido del laboratorio en orden, con el veredicto de cada etapa y lo que
dejó. Es una vista derivada y narrativa; los números y estados vinculantes están
en [`docs/CURRENT_STATE.md`](../../docs/CURRENT_STATE.md).

Para el linaje exacto de commits, tags y documentos históricos usar
[`docs/ARCHIVE_INDEX.md`](../../docs/ARCHIVE_INDEX.md).

## 1. Fundación de datos y candidatos iniciales

Directorios `b2data`, `b5`, `b6paper`, `b8realtime`. Se construyó la ingestión
histórica y prospectiva, la validación y reconciliación del dataset, los
primeros candidatos sistemáticos, el paper trading y el primer runtime en
tiempo real. Estas superficies se preservan como dependencias transitivas: su
valor es el andamiaje de datos y ejecución, no una estrategia.

## 2. Búsqueda de alpha y runtime autónomo

Directorios `b9alpha` a `b12alpha`, `b13bot`, `b20bot`, `b21_1bot`, `b21_2bot`,
`b21_3bot`, `b34`. Aquí nació casi toda la capacidad operativa que sobrevive:
lifecycle de órdenes y posiciones, `IntentResolver`, `PositionBook`, stops,
`reduceOnly`, reconciliación, journal exactly-once y recuperación tras reinicios.

Resultado duradero: **B21.3.4** quedó como
`CANONICAL_TECHNICAL_RUNTIME_BASELINE`, preservada e **inactiva**. Es la mejor
pieza de ingeniería del proyecto y no demuestra rentabilidad.

## 3. Track A — el camino por gates

Directorios `g3data`, `g4sim`, `g5eval`, `g5evidence`, `g6eval`. Un proceso
formal de gates con preregistro, freezes y ratificación humana: G1 cerrado y
ratificado, G2 `G2_CLOSED_G3_AUTHORIZED`, G3 cerrado, G4 cerrado, G5 cerrado
`INCONCLUSIVE` y G6 sin resultado válido ni autorización. Track A permanece
pausado y sus decisiones D-20…D-40 no cambian.

Lo que dejó: la disciplina de decidir antes de mirar.

## 4. Herramientas e investigación multianual

`b22lab` terminó `NO_PASS` como motor y se preservó como tooling. `b24alpha`
terminó `B24_TRAIN_NO_PASS` y aportó los splits multianuales que usarían las
campañas siguientes.

## 5. B25 — la baseline estadística

Terminó `B25_TRAIN_NO_PASS`. Es la
`CANONICAL_STATISTICAL_RESEARCH_BASELINE`: se conserva por su **método**, no por
su resultado. Ninguna campaña posterior superó su economía.

## 6. B26 — datos duraderos, economía rechazada

Dos veredictos separados y no confundibles:

- **Preservado:** colector público, almacenamiento durable, locks, hashes,
  manifests y recuperación. Es la `DATA_COLLECTOR_AND_DURABILITY_BASELINE`.
- **Rechazado:** la propuesta económica MoE/régimen/router/selección mean-CVaR
  terminó `B26_TRAIN_NO_PASS`, con net −504.79 USDT, profit factor 0.7905,
  2/7 folds positivos y 29/47 criterios fallidos.

La atribución controlada B25→B26 mostró por qué: B26 ahorró costo pero perdió
más gross del que ahorró, y el router aprendido fue el mayor bloque perjudicial
aislado. **B26 no mejora B25** y no debe presentarse como tal.

## 7. B27 — order flow prospectivo

Terminó `NO_PASS`: la colección prospectiva se detuvo en 608 de 1,000 eventos y
la reconciliación falló. El shadow público B27.2R quedó en cuarentena, detenido,
y no autoriza continuidad. Su registro se preserva íntegro, sin correcciones
selectivas.

## 8. B28–B32 — cinco campañas económicas cerradas

| Campaña | Estado terminal | Hecho económico decisivo |
|---|---|---|
| B28 | `B28_ECONOMIC_NO_PASS` | H sin gross edge; S gross +20.16 insuficiente; L neto −1,533.52 |
| B29 | `B29_ECONOMIC_NO_PASS` | stopping neto +7.89 pero dependiente de ETH; fixed 8h con 27/30 trades |
| B30 | `B30_ECONOMIC_NO_PASS` | 45 trades, net +0.694, adverso −0.705 USDT |
| B31 | `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS` | 61 trades, net −7.197, adverso −28.477, PF 0.899 |
| B32 | `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH` | 10 finalistas, 0 elegibles; mejor adverso +16,057.34 pero DD 8,194.13, ES 801.56, 4/8 trimestres y ruina 19.1% |

Ninguna abrió VALIDATION/TEST, promovió freeze, inició shadow ni habilitó Demo.

## 9. B33 — el cierre sin conclusión

2,664 trials, 40 supervivientes y 12 finalistas congelados. La campaña **no** se
clasifica como NO_PASS: quedó `INCONCLUSIVE_REPLAY_DEFECTS` porque el propio
motor de replay presentó defectos que impiden una conclusión económica
definitiva. Los finalistas se conservan sin retuning, sólo para reproducirlos en
un motor económico independiente.

Es el final honesto del laboratorio: no un fracaso medido, sino una medición en
la que no se puede confiar.

## Los dos hallazgos que no deben re-litigarse

- **La volatilidad se predice; la dirección no.** `R²` fuera de muestra 0.62–0.66
  en varianza realizada futura. Pero por paro opcional, una política de barreras
  sobre un martingala tiene esperanza bruta exactamente cero: el pronóstico de
  volatilidad sólo condiciona asequibilidad, tamaño y barreras.
- **El momentum condicionado por volatilidad de B30 era un artefacto de
  muestreo.** Con 1,706 días independientes es −13.70 bps (t = −4.03) a 4h en el
  decil superior de volatilidad. Su recíproco, la reversión, es real en bruto y
  aun así insuficiente: +20.81 bps contra 18.26 bps de costo, exigiendo −274 bps
  de excursión adversa media.

El cuello de botella final no fue la señal ni la potencia estadística: fue el
costo contra la excursión adversa.

## Veredicto

```text
profitable_strategy_demonstrated = false
```

El laboratorio está archivado. Lo que se conserva es el método, la evidencia
negativa, los contratos operativos y el catálogo de fallos. Continuación:
`crypto-futures-autonomous-alpha`.

Ver también: [pipeline de investigación](../20_wiki/RESEARCH_PIPELINE.md),
[índice de campañas](../20_wiki/campaigns/CAMPAIGN_INDEX.md),
[registro `NO_PASS`](../20_wiki/campaigns/NO_PASS_REGISTRY.md) y
[capacidades preservadas](../20_wiki/capabilities/PRESERVED_CAPABILITIES_INDEX.md).
