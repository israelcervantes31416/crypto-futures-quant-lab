# B26 — supersesión interpretativa de la Confirmación 1

**Estado:** ACTIVE_CANONICAL
**Clasificación correcta:** `B26_CONFIRMATION_1_TECHNICAL_ABORT`
**Autoridad:** mandato USER de recuperación B26 de 2026-07-28
**Preserva:** freeze, claim, registro, logs, resultado y cierre originales

Este evento no modifica ni reemplaza bytes históricos. Supersede únicamente la
interpretación `B26_TRAIN_NO_PASS` del cierre original. La Confirmación 1 no
alcanzó una evaluación económica: los cinco pares de replay terminaron en
memoria, pero la construcción del primer outcome de calibración lanzó
`IndexError` antes de calibración, stress, multiplicidad, persistencia económica
y gate numérico.

La causa exacta fue una decisión terminal incluida por
`decision_indices(...)`. Para esa fila, calibración pidió `rows + 1 = 187104`
en un panel de longitud `187104`. El objeto era el retorno observado desde la
siguiente apertura ejecutable hasta la apertura del horizonte; no existía la
apertura de entrada.

Por tanto, la ejecución no es evidencia económica favorable ni desfavorable:
gross, net, expectancy, PF, folds, drawdown, CVaR, DSR, PBO, Reality Check, SPA
y stress son `NO_EVALUABLE`. VALIDATION y TEST siguieron sellados.
`profitable_strategy_demonstrated=false`.

La evidencia forense completa y sus hashes están en
`../evidence/confirmation_1_technical_abort/FORENSIC_MANIFEST.json`. La
Confirmación 1 no es reanudable porque no persistió OOF ni ledgers. El mandato
USER autoriza una Confirmación 2 separada sólo después de la reparación técnica,
un manifest de cambio, pruebas focales y un freeze nuevo con economía idéntica.
