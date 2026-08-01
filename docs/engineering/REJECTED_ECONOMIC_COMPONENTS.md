# Componentes económicos rechazados

## B29

Clasificación terminal: `B29_ECONOMIC_NO_PASS`.

Queda rechazado para activación o retuning el mecanismo B29 integrado de
intensidad marcada spot/perpetuo, estado latente robusto, CUSUM y stopping
2–8h. El resultado adaptativo final fue positivo agregado (gross +12.08,
net +7.89, adverso +6.85 USDT), pero dependió de ETH: removerlo dejó
−3.90 USDT. El fixed 8h fue positivo en BTC y ETH, pero sólo produjo 27
trades frente al piso predeclarado 30. No se inicia shadow ni Demo.
Autoridad:
[`../evidence/B29_HISTORICAL_RESULT.json`](../evidence/B29_HISTORICAL_RESULT.json).

## B28

Clasificación terminal: `B28_ECONOMIC_NO_PASS`.

Quedan rechazadas las implementaciones B28 principal e internal baseline de:

- order-flow marked Hawkes H;
- presión robusta state-space/change-point S;
- lead-lag distribucional cross-asset L.

H terminó sin gross edge y concentrado; el neto positivo principal provino de
funding favorable, no de retorno ejecutable. S tuvo gross +20.16 USDT en 361
trades, insuficiente frente a fees y ejecución. L perdió gross, neto adverso y
excedió el drawdown compatible. No se inicia shadow ni Demo y no se retunea.
Autoridad: [`../evidence/B28_HISTORICAL_RESULT.json`](../evidence/B28_HISTORICAL_RESULT.json).

## B26

Clasificación terminal: `B26_TRAIN_NO_PASS`.

Quedan rechazados como propuesta económica y no deben activarse, retunearse ni
presentarse como mejora:

- reemplazo de régimen B26;
- mixture-of-experts y expertos ortogonales;
- router aprendido y su routing por régimen;
- selección robust mean-CVaR;
- portfolio B26 y sus variantes de confirmación;
- supervivencia/competing hazards como fuente de decisión;
- cualquier combinación económica de Confirmation 1 o Confirmation 2.

Motivo: gross negativo, neto −504.79 USDT, PF 0.7905, 2/7 folds, 29/47
criterios fallidos; el router fue peor que el promedio simple y B26 fue peor
que B25 en neto y gross edge.

No están rechazados el colector público, los locks, la persistencia durable,
los manifests, hashes, recovery y pruebas de durabilidad.

## B25

B25 sigue `NO_PASS`, pero su motor estadístico se preserva como baseline
metodológica. Esto no rehabilita su candidato económico ni autoriza nuevas
corridas.

## B22/B24

Sus resultados `NO_PASS` son terminales. Sólo se preservan herramientas,
contratos, pruebas y procedencia histórica.
