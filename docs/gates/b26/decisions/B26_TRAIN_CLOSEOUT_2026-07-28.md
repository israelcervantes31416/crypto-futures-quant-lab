# B26 — cierre exact-once de TRAIN: `B26_TRAIN_NO_PASS`

**Estado:** ACTIVE_CANONICAL
**Canónico para:** clasificación terminal B26 y frontera de promoción
**Autoridad:** protocolo `8052b262…b82bdc2`, claim único y traza de excepción
**Última revisión:** 2026-07-28
**Sustituye:** estado B26 `PROTOCOL_FROZEN_TRAIN_NOT_CONSUMED`
**No contiene:** autorización de corrección+rerun, VALIDATION, TEST, shadow
trading, Demo, mainnet o dinero real

## Dictamen

**`B26_TRAIN_NO_PASS` — confirmación inválida por fallo técnico causado.**

El claim exact-once se creó a las `2026-07-28T23:29:52.759509Z` para
`B26-C4-ORTHOGONAL-REGIME-MOE`. Se ajustaron los expertos/router y se
completaron en memoria `FOLD_ISOLATED` y `CONTINUOUS_CAPITAL` para los cinco
comparadores congelados. Antes de calibración, stress, multiplicidad y gate, el
último fold intentó indexar `rows + 1 = 187104` en un panel de tamaño 187104.

```text
IndexError: index 187104 is out of bounds for axis 0 with size 187104
b26engine/evaluation.py:135
```

No se había escrito un resultado económico y stdout no contiene P&L. Por ello:

- gross/net/expectancy/PF/Calmar/drawdown/CVaR: **NO EVALUABLE**;
- folds/DSR/PBO/Reality Check/SPA/concentración/stress: **NO EVALUABLE**;
- calibración y reconciliación final: **NO COMPLETADAS**;
- gate numérico: **NO EVALUADO, FAIL-CLOSED**;
- `profitable_strategy_demonstrated=false`.

No se interpreta el fallo como evidencia a favor ni en contra del alpha. Sí es
evidencia suficiente para negar promoción: cualquier fallo causado bloquea.

## Resultados técnicos que sí son válidos

- Fase 0 verificó B21.3.4 `ba79b8b…18a88c`, B25
  `d642cb2…083b`, cuenta Demo plana 4 996.30112853, 0 órdenes normales/Algo,
  0 unknowns y reconciliación dual PASS, sólo GET.
- 15 092 archivos oficiales verificados, 5 026 ausencias, 14 streams y
  1 448 215 filas normalizadas; 0 sintéticos.
- Registro de 69 features y régimen de ocho estados no degenerado.
- 8 expertos con dominio explícito, router OOF y cuatro horizontes conjuntos.
- Colector microestructural público continúa como
  `B26_MICROSTRUCTURE_COLLECTION_RUNNING`.

## Frontera

VALIDATION **no se abre**. TEST **no se abre**. Shadow trading y Demo B26 **no
se inician**. B21.3.4 y B25 permanecen congelados. No mainnet, dinero real,
órdenes forzadas, merge ni reejecución.
