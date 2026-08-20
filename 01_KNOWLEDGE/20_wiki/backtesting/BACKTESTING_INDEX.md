---
id: backtesting-index
type: index
status: ACTIVE
authority: derived
created: 2026-08-20
updated: 2026-08-20
sources: ["docs/CURRENT_STATE.md", "artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md", "docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md"]
related: ["01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md", "01_KNOWLEDGE/20_wiki/accounting/ACCOUNTING_INDEX.md"]
tags: ["backtesting", "entrypoint"]
aliases: ["Backtesting Index", "Índice de backtesting"]
---

# Índice de backtesting

Cómo se simulaba la economía de una política y por qué ese motor terminó siendo
la superficie más frágil del laboratorio.

## Qué modelaba el replay

- órdenes y fills causales, nunca al cierre de la barra de señal;
- fees maker/taker;
- spread;
- slippage;
- impacto de mercado;
- funding;
- latencia declarada;
- stop loss, take profit, partial fills y `reduceOnly`;
- forced close y liquidaciones;
- margen, exposición agregada y apalancamiento;
- accounting de PnL, equity y ledger.

## La prueba de honestidad

```text
Si ΔS = 0, entonces PnL neto = −(fees + spread + slippage + impacto + funding)
```

En un mercado sin movimiento, un round trip debe perder exactamente sus costos.
Esta identidad detectó fees omitidos, costos duplicados, funding fuera de orden,
latencia declarada pero no aplicada y discrepancias entre fills, ledger,
posiciones, equity y métricas.

## Defecto transversal más costoso

Los fills instantáneos al precio de cierre de la barra de señal fueron la mayor
fuente de borde ilusorio encontrada en el proyecto. Varios resultados
aparentemente positivos desaparecieron al exigir un fill posterior y causal.

## Defectos de replay conocidos

B33 quedó como `INCONCLUSIVE_REPLAY_DEFECTS` precisamente aquí. Sus defectos
declarados incluyen latencia no aplicada correctamente, posible doble
contabilización de spread, slippage e impacto, ambigüedades de causalidad, dudas
sobre funding, problemas de forced close, controles nulos insuficientes e
inconsistencias potenciales de accounting.

Catálogo completo:
[`KNOWN_ECONOMIC_FAILURES.md`](../../../artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md).
Componentes rechazados:
[`REJECTED_ECONOMIC_COMPONENTS.md`](../../../docs/engineering/REJECTED_ECONOMIC_COMPONENTS.md).

## Consecuencia para el proyecto sucesor

El replay económico legado no debe copiarse. La primera responsabilidad del
núcleo nuevo es construir y reconciliar implementaciones económicas
independientes antes de abrir una búsqueda de alpha. Los 12 finalistas B33 se
conservan sin retuning únicamente para reproducirlos en ese motor independiente.

Ver también: [pipeline de investigación](../RESEARCH_PIPELINE.md),
[contabilidad](../accounting/ACCOUNTING_INDEX.md),
[validación estadística](../validation/STATISTICAL_VALIDATION_INDEX.md) y
[fallos verificables](../failures/FAILURE_REGISTRY.md).
