---
id: quant-lab-final-overview
type: research
status: ARCHIVED
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "docs/missions/LEGACY_FINAL_FREEZE_AND_EXPORT.md", "docs/engineering/PRESERVED_CAPABILITIES.md"]
related: ["01_KNOWLEDGE/50_final_canon/MECHANISM_AND_FAILURE_MAP.md", "01_KNOWLEDGE/50_final_canon/NEAR_MISSES.md", "01_KNOWLEDGE/50_final_canon/CAPABILITY_CATALOG.md", "01_KNOWLEDGE/50_final_canon/DATA_ASSETS.md", "01_KNOWLEDGE/50_final_canon/PROVENANCE_AND_CONTRADICTIONS.md"]
tags: ["archive", "overview", "quant-lab"]
aliases: ["Quant Lab Final Overview"]
---

# Quant Lab — visión final

## Veredicto

`ARCHIVED_RESEARCH_AND_TOOLBOX_CANON`.

El laboratorio no demostró una estrategia netamente rentable, estable y
promocionable: `profitable_strategy_demonstrated=false`. Su valor final es una
base de evidencia negativa, datasets con linaje y herramientas de investigación
reutilizables. No tiene campaña, colector, shadow, Demo ni orden activos. No
autoriza retuning, apertura de holdouts, mainnet, dinero real o apalancamiento.

## Conclusiones económicas durables

1. La predictibilidad estadística no basta. B10/B11 encontraron IC y reversión,
   pero el borde por turnover fue aproximadamente dos órdenes de magnitud menor
   que el costo ejecutable.
2. El costo no fue el único muro. B12-E14 sobrevivió costos incluso en TEST,
   pero falló estabilidad temporal, amplitud transversal y concentración.
3. La construcción de cartera puede destruir una señal. B11 mostró que la
   reversión cruda era positiva y que la pierna SHORT ayudaba, mientras LONG y
   el rebalanceo anulaban el resultado.
4. Una mejor previsión de volatilidad no crea dirección. B30 predijo escala;
   B31 refutó el momentum de alta volatilidad y mostró que el stop necesario
   para controlar cola borraba la reversión bruta.
5. Los resultados puntuales grandes de B32 no formaron un producto estable:
   fallaron trimestres, drawdown, Expected Shortfall, ruina y multiplicidad.
6. B33 emitió un NO_PASS, pero su replay no soporta autoridad económica exacta.
   Latencia inoperante, costo duplicado y nulls contaminados obligan a mantener
   `INCONCLUSIVE_REPLAY_DEFECTS` como clasificación canónica.

## Uso correcto

- Para saber **qué falló**, leer [mapa de mecanismos y fallos](MECHANISM_AND_FAILURE_MAP.md).
- Para recuperar señales cercanas sin promoverlas, leer [near-misses](NEAR_MISSES.md).
- Para reutilizar ingeniería, leer [catálogo de capacidades](CAPABILITY_CATALOG.md).
- Para resolver datos sin copiarlos a Git, leer [activos de datos](DATA_ASSETS.md).
- Para entender contradicciones y ramas recuperadas, leer
  [procedencia](PROVENANCE_AND_CONTRADICTIONS.md).

Toda investigación económica nueva pertenece al flagship
`btc-futures-autonomous-alpha`; este repositorio queda sólo como memoria y
toolbox histórica.
