> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `docs/specs/RISK_POLICY.md`.

# Política conceptual de apalancamiento y riesgo — futuros cripto

**Versión:** v1.2 · 2026-07-12 · **Estado:** política conceptual; **ningún multiplicador numérico queda fijado** (los valores se ratifican en O-16).
**Principio rector:** el apalancamiento **no** es un parámetro que la estrategia optimiza; es una **salida restringida del risk engine**. Optimizar leverage para maximizar win rate o retorno bruto selecciona automáticamente las trayectorias más cercanas a la ruina; en futuros cripto además acerca el precio de liquidación (costo asimétrico que no existe en backtests ingenuos).

## 1. Cadena de decisión (orden inviolable)

```
señal (dirección) → sizing base (unidades de riesgo) → límites de cartera
  → LeveragePolicy (recorta, nunca amplifica) → verificación de margen/liquidación → orden simulada
```

La estrategia propone; el risk engine dispone. Ninguna señal puede elevar el leverage por encima de lo que esta política permite.

## 2. Componentes de la política (todos con parámetro pendiente de O-16)

| Componente | Regla conceptual | Insumo |
|---|---|---|
| Hard maximum externo | tope absoluto de leverage de cuenta, ratificado por el usuario; el sistema no puede superarlo ni por composición de posiciones | O-16 |
| Máximo por instrumento | tope por contrato ≤ hard max, decreciente con iliquidez y tier de margen del venue | specs del venue |
| Volatility scaling | la exposición se dimensiona por presupuesto de riesgo (vol objetivo pendiente), no por leverage nominal fijo; el leverage resultante es consecuencia, no objetivo | vol realizada con lag estricto |
| Margin buffer | margen usado ≤ fracción ratificada del margen disponible; colchón permanente sobre maintenance margin | specs + estado de cuenta simulada |
| Liquidation distance | distancia mínima (en múltiplos de vol de horizonte) entre precio de entrada y precio de liquidación; si no se cumple, la posición se reduce hasta cumplirla | mark price, tiers de margen |
| Funding stress | el leverage admisible cae si el funding esperado/percentil histórico encarece mantener la posición | funding history |
| Correlation adjustment | exposiciones correlacionadas (cripto suele moverse en bloque) consumen el mismo presupuesto de riesgo; prohibido tratar N posiciones cripto como diversificación N-fold | matriz de correlación con shrinkage |
| Concentración | tope por instrumento/lado del libro | O-16 |
| Drawdown de-risking | reducción escalonada de exposición al ampliarse el drawdown (parámetros pendientes); recuperación gradual, no binaria | equity curve simulada |
| Uncertainty haircut | recorte del sizing cuando la estimación de vol/correlación tiene poca muestra o el régimen cambió (p. ej. gap de fin de semana, evento macro) | diagnósticos de estimación |
| Kill switch | violación de límite duro, datos obsoletos o pérdida > umbral ⇒ FLAT simulado + pausa con reconciliación; rearme manual | RiskEngine/O-17 |
| No-trade zone | sin nuevas posiciones cuando spread/liquidez degradados, mantenimiento del venue o ventana de funding inminente si el modelo no la contempla | market data |

## 3. Comparación de esquemas de sizing/leverage

| Esquema | Ventajas | Supuestos | Riesgos / cómo falla | Pruebas necesarias |
|---|---|---|---|---|
| Apalancamiento fijo bajo | simple, auditable, difícil de sobreajustar | la vol del activo es "suficientemente" estable | infra-usa presupuesto en calma y sobre-arriesga en crisis; en cripto la vol varía órdenes de magnitud | backtest de distancia a liquidación en colas históricas |
| Volatility targeting | exposición ~constante en riesgo; evidencia mixta de mejora de Sharpe [@moreira2017volatility] con contraevidencia sobre robustez e implementabilidad real [@cederburg2020performance] | la vol rezagada predice la vol próxima; costos de rebalanceo tolerables | procíclico en cascadas (vende tras el shock); turnover y funding pueden comerse la mejora; sensible a la ventana | sensibilidad de ventana, costos incluidos, subperiodos, comparación contra sin-escalado |
| Risk parity (multi-contrato) | equilibra contribuciones de riesgo | correlaciones estimables y estables | en cripto las correlaciones convergen a 1 en crisis: la "paridad" desaparece cuando más se necesita | estrés de correlación → 1; concentración efectiva |
| Kelly fraccional | óptimo de crecimiento log bajo probabilidades conocidas [@kelly1956new] | edge y varianza CONOCIDOS; horizonte repetido | con edge estimado con error, Kelly pleno sobreapuesta sistemáticamente; drawdowns intolerables; en cripto el error de estimación es grande | simulación con error paramétrico; comparación f, f/2, f/4; probabilidad de ruina |
| Leverage dinámico restringido (recomendación conceptual) | combina vol targeting + buffers de margen + de-risking bajo drawdown, todo acotado por el hard max | los de arriba, acotados por límites duros | complejidad; más parámetros ⇒ más multiplicidad (registrar TODOS los trials) | todas las anteriores + auditoría de multiplicidad |

**Recomendación (propuesta, no decisión):** para el MVP, sizing por presupuesto de riesgo con vol targeting *acotado* por hard max bajo, margin buffer y liquidation distance; Kelly solo como estudio de sensibilidad, nunca como sizing operativo. El usuario ratifica el esquema y todo número en O-16.

## 4. Interacción específica con futuros cripto

1. **Liquidación ≠ stop loss:** el stop es una intención; la liquidación es un evento contractual al cruzar maintenance margin sobre el **mark price**. El backtester debe evaluar liquidación con mark price, no con last price.
2. **Coin-margined:** el colateral se deprecia exactamente cuando la posición long pierde (convexidad); el leverage efectivo sube solo. Si O-20 elige inverso, la política añade un haircut de colateral.
3. **Funding:** mantener posición apalancada tiene costo recurrente; el leverage admisible debe ser función decreciente del funding esperado.
4. **Gaps 24/7:** no hay cierre diario, pero sí saltos por eventos; la distancia de liquidación se calibra sobre colas empíricas (percentiles extremos), no sobre vol gaussiana.
5. **ADL:** incluso bien gestionado, el venue puede cerrar tu posición ganadora; se modela como escenario de estrés, no como evento medio.

## 5. Invariantes verificables (pruebas futuras)

- `leverage_efectivo ≤ hard_max` en todo timestamp simulado (propiedad, no promedio).
- `margen_usado ≤ buffer × margen_disponible` siempre.
- `distancia_a_liquidación ≥ mínimo` al abrir y tras cada rebalanceo.
- Kill switch dispara exactamente en las condiciones definidas (tests de estado).
- Ningún componente de señal escribe sobre parámetros de riesgo (prueba de arquitectura).
