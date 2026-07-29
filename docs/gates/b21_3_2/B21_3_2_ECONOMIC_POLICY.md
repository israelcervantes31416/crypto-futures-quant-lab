# B21.3.2 — Política económica y qué se puede afirmar con ella

**Estado:** ACTIVE para B21.3.2.
**Autoridad:** mandato USER 2026-07-27.
**No contiene:** ninguna afirmación de rentabilidad, ninguna promesa de
ganancia, ningún consejo de inversión.

## Qué busca el bot

Maximizar la **expectativa neta después de costos** por unidad de riesgo, no el
número de operaciones ni el porcentaje de acierto. Un acierto alto con
expectativa negativa es una pérdida disfrazada; por eso la métrica que gobierna
es `net_edge_lower_bound`, que resta del edge bruto el costo modelado y un
término de error de estimación de la señal antes de permitir una entrada.

## Cómo decide, en orden

1. **Oportunidad.** El campeón congelado evalúa candidatos solo en cierres
   horarios y rankea por un `quality_score`. Ese score es un **índice
   heurístico**, no una probabilidad calibrada, y no debe leerse como tal.
2. **Margen de seguridad del edge.** `net_edge_lower_bound = edge_bruto −
   costo_estimado − término_de_incertidumbre`. Si no es positivo, no se abre.
   Costos taker siempre; nunca se asume maker.
3. **Intención explícita.** El resolver asigna exactamente una acción por
   posición y por slot. La **única** autoridad para abrir es
   `intent.new_entries`.
4. **Gates duros de seguridad.** Diez condiciones medidas, cualquiera bloquea:
   kill switch, motivo de bloqueo activo, reconciliación FAIL o sin verificar,
   posición desconocida, orden desconocida, orden ambigua pendiente, cobertura
   protectora fallida, reloj insano, user stream insano, feed de mercado viejo.
   Un gate no es una penalización de score: una penalización nunca es un gate.
5. **Gates duros de riesgo.** Exposición por símbolo, riesgo abierto agregado,
   **beta agregada de cartera** (no la del candidato), expected shortfall y
   **fracción correlacionada** con límite duro en 0.45.
6. **Tamaño y apalancamiento.** Nivel adaptativo de la tabla congelada, acotado
   por la disciplina de pérdidas: **una pérdida solo puede bajar el techo de
   apalancamiento, nunca subirlo.**
7. **Protección.** La entrada no está completa hasta que existe un stop
   visible en el exchange. Si la cobertura falla, se repara y la identidad
   reparada se persiste; si no se puede reparar, se bloquean nuevas entradas.

## Cómo sale

`MANDATORY_STOP_PLUS_INTENT_EXITS`. Hay stop protector obligatorio y **no** hay
take-profit estratégico, porque ningún replay de este proyecto ha evaluado un
nivel de toma de ganancias: inventar un objetivo fijo sería tuneo sin respaldo
que cambia la economía sobre la que se eligió al campeón. La ganancia se realiza
por la máquina de intenciones: invalidación explícita del edge, revisión
central, horizonte ordinario máximo, plano forzado diario y tope duro.

## Reducción de exposición en pérdida

Cuando el drawdown o la pérdida diaria alcanzan la mitad de los umbrales
letales congelados, todas las posiciones abiertas entran en de-risk y el
resolver emite `RESIZE_DOWN`, que ejecuta una reducción parcial reduceOnly real
y reinstala el stop para el remanente.

Declarado con honestidad: **ningún replay ha evaluado este disparador.** Se
justifica como reducción de riesgo, no como mejora económica. Está en
`RUNTIME_CONTRACT` como fracción de los umbrales congelados, de modo que la
config congelada sigue siendo la única fuente de cuánta pérdida es letal.

## Lo que está prohibido por diseño, no por convención

Sin martingala, sin promediar a la baja, sin añadir a una posición perdedora,
sin grid sin stop, sin perseguir pérdidas, sin subir riesgo tras perder, sin
subir apalancamiento para recuperar drawdown, sin forzar señales y sin crear
operaciones artificiales para cumplir métricas. Los cuatro primeros están
además marcados como `false` en la config congelada de riesgo.

## Qué NO se puede afirmar

- **No se afirma alpha ni rentabilidad.** `profitable_strategy_demonstrated`
  permanece `false` mientras no exista muestra Demo suficiente y evidencia
  durable.
- El replay económico corre sobre el split **TRAIN** de B10, que es de
  desarrollo, y sobre una ventana temporal acotada y declarada. VALIDATION y
  TEST siguen sellados y no se abrieron en ningún momento. Un resultado
  positivo en TRAIN **no** es evidencia fuera de muestra; un resultado negativo
  sí es informativo, porque un candidato que no paga sus costos en su propio
  split de desarrollo no tiene por qué pagarlos fuera.
- La paridad económica replay↔runtime es **estructural**: el replay usa el
  propio `EconomicLedger` y el propio sizer del runtime, de modo que la
  aritmética de comisiones, funding, slippage y P&L no puede divergir por
  construcción. No es una comparación evento por evento contra una corrida Demo
  real, que requeriría muestra suficiente.
- El modelo de libro del replay usa un spread de un punto básico por lado, que
  es optimista para los símbolos más delgados. Por eso existen los escenarios
  de costo estresado, y por eso el resultado base no debe leerse solo.
- **No se afirma ausencia de defectos desconocidos.**

## Estados económicos posibles

| Estado | Significado |
|---|---|
| `INSUFFICIENT_DEMO_SAMPLE` | muestra Demo insuficiente para cualquier lectura |
| `DEMO_ECONOMIC_EARLY` | hay operaciones, sin fuerza estadística |
| `DEMO_ECONOMIC_CANDIDATE` | expectativa neta positiva con muestra suficiente |
| `DEMO_ECONOMIC_NO_PASS` | sin ventaja económica; se declara, no se disfraza |

El estado actual es `INSUFFICIENT_DEMO_SAMPLE`.
