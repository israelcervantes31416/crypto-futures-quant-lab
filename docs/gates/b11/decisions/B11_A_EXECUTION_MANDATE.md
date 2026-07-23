# B11-A — Mandato USER de ejecución (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** acto USER que autoriza la ejecución de la campaña B11-A.
**Autoridad:** instrucción USER de sesión 2026-07-23 (posterior al merge del PR #51, freeze B11 v1.0).
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados ni relajación de criterios; el freeze B11 v1.0 permanece intacto.

## DECISIÓN — Autorización explícita y acotada

El USER autoriza ejecutar **B11-A exclusivamente sobre TRAIN** del dataset B10
`b10_multiasset_6d0133d5494d6aa2a3a0` (manifest SHA-256
`e43076bc35b9af4b540602fde0548dcd2a06b929218700e1a6efe2d352c658ca`), bajo el
freeze [`B11_RESEARCH_FREEZE.md`](B11_RESEARCH_FREEZE.md) y el
[contrato B11](../../../specs/INTRADAY_B11_COST_AWARE_REVERSAL_CONTRACT.md),
sin modificación alguna de criterios, presupuestos ni parámetros congelados:

- máximo **18 trials** (≤6 por horizonte 2h/4h/8h), registro previo inmutable;
- stop condition congelada (9 trials sin bruto>0 e IC>0 → cierre anticipado);
- TAKER_BASE y TAKER_ADVERSE obligatorios; **cero maker**, cero fills pasivos;
- cero descargas nuevas; cero acceso a VALIDATION/TEST/OOS; sellados intactos;
- cero shadow, cero Demo, cero canary, cero órdenes, cero mainnet, cero dinero real;
- **B11-B no se implementa ni autoriza** en esta campaña; si ≥1 candidato
  cumple el gate congelado, el resultado es `B11_A_EXECUTION_RESEARCH_CASE_FOUND`
  y la decisión siguiente exige un acto USER posterior.

## Alcance del código

La campaña vive en el paquete `b11alpha/`, que **reutiliza sin modificar** el
motor B10 (`b10alpha`: loader sellado, features causales, simulador de costos,
cartera beta-neutral, folds purgados). Ningún artefacto B10 (dataset, registry,
evidencia) se altera; la campaña lo verifica con hashes antes y después.

## Grid de trials congelado (registrado antes de ejecutar)

`horizonte {2h,4h,8h} × rebalanceo {2h,4h,8h} × lookback M2 {1h,4h}` = 18
trials, exactamente 6 por horizonte. La señal es **la misma familia M2 de B10**
(reversal cross-sectional, lookbacks congelados 1h/4h) con los filtros B11; el
**horizonte** es el periodo de tenencia objetivo (retención de posiciones con
edad < H mientras la histéresis siga activa) y el horizonte forward del rank
IC; el **rebalanceo** es la cadencia de reconstrucción del libro. Orden de
ejecución congelado: round-robin por horizonte (los primeros 9 trials cubren
los tres horizontes). Sin cap de turnover por rebalanceo: no forma parte del
freeze B11.
