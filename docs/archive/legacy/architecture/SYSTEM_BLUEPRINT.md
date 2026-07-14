> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/specs/SYSTEM_ARCHITECTURE.md`.

# Blueprint del sistema — diseño conceptual (sin implementación)

**Versión:** v1.2 · 2026-07-12 · **Estado:** diseño; ninguna clase implementada; ninguna interfaz congelada hasta G3–G4.
**Estilo:** núcleo puro (decisiones deterministas sobre datos inmutables) + puertos/adaptadores para I/O. Ningún componente de señal puede tocar ejecución ni riesgo directamente. Dinero real y rutas live: inexistentes por diseño (D-02/D-19).

## 0. Flujo

```
MarketData → FeaturePipeline → DirectionModel ┐
              RegimeFilter ──────────────────┤
              TimeOfDayFilter ───────────────┼→ EntryPolicy/ExitPolicy → PositionSizer
UniverseSelector (ex ante) ──────────────────┘                              ↓
                                             LeveragePolicy ← RiskEngine ← PortfolioAllocator
                                                     ↓
                       CostModel + LiquidationModel + ExecutionSimulator (backtest/testnet)
                                                     ↓
                          TrialRegistry · Reconciliation · Observability · Reporting
```

## 1. Componentes

| # | Componente | Responsabilidad única | Entradas → Salidas | Invariantes clave | Fallos a diseñar | Pruebas futuras | Decisión abierta | Respaldo bibliográfico |
|---|---|---|---|---|---|---|---|---|
| 1 | UniverseSelector | universo de contratos elegible **ex ante** (reglas, no lista retrospectiva) | reglas + historial de listados → universo point-in-time | sin información futura; delistings incluidos | historial de listados incompleto | reconstrucción point-in-time contra snapshots | O-08 | [@bailey2014pseudo] (selección) |
| 2 | MarketData | ingesta/almacén inmutable de klines, trades, funding, OI, mark/index | fuentes oficiales → datasets versionados con hash | append-only; timestamps UTC; checksum por archivo | huecos, revisiones, rate limits | completeness/duplicados/orden/DST | O-18 | manifest propio |
| 3 | FeaturePipeline | transformaciones deterministas con lag explícito | datasets → features fechadas | ninguna feature usa t+ε; reloj de información único | ffill silencioso | prueba de no-anticipación por feature | — | [@tsay2010analysis] (pendiente texto) |
| 4 | DirectionModel | señal LONG/SHORT/FLAT por contrato | features → dirección + score | salida discreta; sin acceso a riesgo/ejecución | régimen no visto | backtest con controles negativos | O-06/O-07 | según familia (p. ej. [@moskowitz2012timeseries]) |
| 5 | RegimeFilter | vetar señales en regímenes definidos ex ante | features de régimen → permiso | criterios preinscritos, no ajustados al resultado | sobreajuste del filtro | ablación con/sin filtro registrada como trials | O-06 | [@gregory1996residual] (rupturas) |
| 6 | TimeOfDayFilter | ventanas horarias permitidas (mercado 24/7 con estacionalidad) | reloj → permiso | UTC; sin DST implícito | estacionalidad espuria | prueba de multiplicidad (cada ventana = trial) | O-09 | bibliografía cripto (pendiente) |
| 7 | EntryPolicy | convertir señal en intención de entrada (umbral, confirmación) | dirección + permisos → intención | idempotente; sin estado oculto | señales contradictorias | property tests de transición | O-06 | — |
| 8 | ExitPolicy | salidas: objetivo, stop, tiempo, invalidación | posición + features → intención de salida | stop ≠ liquidación (conceptos separados) | gaps sobre stops | simulación de gaps 24/7 | O-06 | — |
| 9 | PositionSizer | unidades de riesgo → cantidad de contrato | intención + presupuesto de riesgo → qty | respeta step/min notional del venue | redondeo que invierte el signo del edge | pruebas con specs reales | O-15 | [@kelly1956new] solo como cota teórica |
| 10 | LeveragePolicy | recortar exposición según política de leverage | qty propuesta + estado → qty final | **solo recorta, nunca amplifica**; ≤ hard max | ver política | invariantes de `LEVERAGE_AND_RISK_POLICY.md` §5 | O-16 | [@moreira2017volatility; @cederburg2020performance] |
| 11 | PortfolioAllocator | presupuesto de riesgo entre contratos | señales × riesgo → pesos | correlación consume presupuesto | correlaciones → 1 en crisis | estrés de correlación | O-08/O-16 | [@ledoit2004honey] (P2) |
| 12 | RiskEngine | límites duros, kill switch, no-trade zones | estado completo → permisos/vetos | autoridad final; nadie lo puentea | estado inconsistente | tests de estado y de autoridad | O-16/O-17 | [@artzner1999coherent] (medidas) |
| 13 | CostModel | fees, spread, slippage, funding, conversión | fills/posiciones → costos | interfaz versionada; identidad P&L | doble conteo | golden datasets de costos | O-14 | `COST_MODEL_SPEC.md` |
| 14 | LiquidationModel | margen, mantenimiento, liquidación parcial/total, fee, ADL como estrés | posición + mark price + tiers → eventos | evalúa con **mark price**, no last | tiers desactualizados | replicar ejemplos oficiales del venue | O-20 | due diligence §contratos |
| 15 | BacktestEngine | orquestar reloj, datos, señales, costos, liquidación | config congelada → resultados + artefactos | determinista por semilla; config inmutable con hash | lookahead del propio motor | golden datasets (PR-07); parity test | D-12 | [@bailey2017probability] (insumos PBO) |
| 16 | TrialRegistry | registro append-only de TODOS los ensayos | cada corrida → entrada con hash encadenado | nada se borra; N de DSR sale de aquí | ensayos "informales" fuera del registro | conteo vs bitácora; hash chain íntegra | O-13 | [@bailey2014deflated; @bailey2014pseudo] |
| 17 | ExecutionSimulator | fills simulados con reglas de orden del venue | intenciones → fills simulados | conservador por defecto; reduce-only respetado | fills optimistas | comparación testnet vs simulador (G7) | O-18/O-20 | due diligence §exchanges |
| 18 | ExchangeAdapter (futuro) | única frontera con el venue (testnet primero) | órdenes ←→ API | deny-by-default; sin credenciales en repo; solo testnet hasta G9 | desconexión, duplicados | contract tests contra docs oficiales | O-18; gate G7 | docs oficiales del venue |
| 19 | Reconciliation | estado interno == estado del venue/simulador | eventos → discrepancias | toda discrepancia detiene (pausa segura) | eventos fuera de orden | inyección de duplicados/desorden | O-17 | — |
| 20 | Observability | logs estructurados, métricas, alertas | todo → telemetría | sin secretos en logs | alert fatigue | prueba de que cada fallo de §O-17 alerta | O-17 | — |
| 21 | Reporting | reportes reproducibles brutos y netos, con trials y limitaciones | artefactos → informes | cada cifra trazable a un artefacto con hash | cherry-picking | reporte falla si falta el conteo de trials | O-11 | [@bailey2014pseudo] |

## 2. Reglas transversales

1. **Un solo reloj:** todos los componentes leen el tiempo de la simulación, nunca del sistema.
2. **Config inmutable:** cada corrida usa una configuración congelada con hash; el TrialRegistry la referencia.
3. **Separación dura:** DirectionModel no conoce fees ni margen; RiskEngine no conoce la hipótesis; ejecución no re-decide.
4. **Todo componente falla cerrado:** ante duda (datos stale, estado inconsistente) → FLAT simulado + pausa.
5. **Nada de ML en el MVP** salvo decisión explícita posterior con contrato de validación previo (O-06).

## 3. Qué NO existe en esta fase

Adapters live, WebSocket de trading, órdenes reales, credenciales, secretos, retiros, transferencias, optimización de parámetros, modelos entrenados con datos reales. El primer código que se escriba será: descarga/verificación de datos (read-only), golden datasets sintéticos y contratos temporales (G3–G4 del roadmap).
