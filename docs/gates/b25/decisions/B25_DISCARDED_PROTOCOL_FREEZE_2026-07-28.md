# B25 — descarte del primer congelamiento de protocolo (2026-07-28)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** integridad del pre-registro B25 y los dos congelamientos
descartados sin resultado observado
**Autoridad:** fallo de prueba unitaria y trazas de las corridas abortadas
**Última revisión:** 2026-07-28
**Sustituye:** ninguno
**No contiene:** justificación para cambiar umbrales ni resultados económicos

## Hecho

El primer intento de campaña TRAIN congeló el protocolo con
`protocol_sha256 = 5f8900c7f6d3746e584e9bdfe1583ae735116b8053ad2aaad3f6d8c36ceed262`
y fue **interrumpido antes de producir cualquier resultado económico de
evaluación**. El registro de esa corrida contiene únicamente diagnósticos de la
ventana interna de calibración (horizonte seleccionado, `se_mu`, `sigma`,
oportunidades admitidas). No se observó P&L bruto ni neto de ninguna ventana de
evaluación, ni de ningún candidato, ni agregado.

## Motivo

La suite de pruebas de las Fases 2–4 (`tests/test_b25_phase234_models.py`)
detectó un defecto real en `b25engine/distribution.py::fit_scale_model`: la
regresión de `log(residual²)` estima `log(sigma²) + E[log z²]`, y para `z`
normal ese desplazamiento es `-1.2704`. Sin corrección, `exp(0.5 * ajuste)`
subestimaba `sigma` en torno al 47 %.

El efecto era parcialmente autocompensado —la ley conformal se construye sobre
`residual / sigma`, de modo que los cuantiles predictivos seguían siendo
correctos— pero `sigma` dejaba de ser una volatilidad interpretable, y cualquier
consumidor futuro de `sigma` fuera de la ley conformal (sizing, CVaR, paridad
con el runtime) habría heredado el sesgo. La corrección fija el término para que
los residuos estandarizados tengan varianza unitaria por construcción.

## Acción

1. Se detuvo la corrida.
2. Se eliminaron los dos ficheros de congelamiento (versionado y externo).
3. Se corrigió `fit_scale_model` y se añadió la prueba de calibración
   condicional por estado de volatilidad con pérdida QLIKE.
4. Se volvió a congelar el protocolo **antes** de ejecutar el primer candidato.

## Por qué esto no es p-hacking

El descarte no responde a un resultado económico observado: no existía ninguno.
Responde a un fallo de prueba unitaria sobre una propiedad estadística
verificable de forma independiente del resultado (calibración de escala).
Ningún umbral del gate cambió. Este documento existe para que el descarte quede
en el expediente y no como una reescritura silenciosa del historial.

## Segundo descarte: `f91d5083080f7dbe569434efd13e2435a8541d50df452d3ca5379c81ae5c1de8`

La segunda corrida abortó en el paso de calibración con `IndexError`: las
últimas barras de decisión de TRAIN no tienen resultado observable porque su
barra de ejecución más el horizonte cae fuera del panel. La excepción se produjo
**antes** de imprimir cualquier cifra económica (las impresiones de P&L están
después de la calibración en el flujo), de modo que tampoco se observó ningún
resultado bajo este congelamiento.

La corrección excluye esas barras del score de calibración en lugar de
rellenarlas, y añade un contador de intents pendientes no ejecutados al final
del recorrido, porque una caída silenciosa de intents es como un backtest
empieza a discrepar de su propio ledger. La segunda corrección toca
`replay.py`, que está en el conjunto congelado, y por tanto obliga a un nuevo
hash aunque sea económicamente neutra (sólo cuenta; no altera ninguna
operación, precio, costo ni decisión).

## Medida para no repetirlo

Se añadió el modo `python -m b25engine train --smoke`: ejecuta el pipeline
completo —ajuste, replay en ambos modos, auditoría, calibración, centinelas,
stress y multiplicidad— **sin escribir el congelamiento y sin emitir una sola
cifra económica**. Sólo informa conteos estructurales y `SMOKE OK`. El
congelamiento oficial se escribe después de que el smoke pasa, de modo que un
fallo en una etapa tardía no puede volver a forzar la reescritura del
congelamiento, que a la larga se convertiría en deriva de umbrales.

## Estado

- Umbrales del gate: **sin cambios** en ninguno de los dos descartes.
- Resultados económicos observados bajo los congelamientos descartados:
  **ninguno**.
- VALIDATION y TEST: siguen sellados; `sealed_splits_opened = []`.
- `profitable_strategy_demonstrated`: false.
