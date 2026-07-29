# B26 — limitaciones y defectos abiertos

**Estado:** ACTIVE_CANONICAL
**Canónico para:** límites reales de implementación y evaluabilidad B26
**Autoridad:** cobertura observada, Confirmación 1 y mandato USER B26 RECOVERY
**Última revisión:** 2026-07-28
**Sustituye:** ninguno
**No contiene:** permiso de tercera confirmación o promoción sin gates

1. **Aborto técnico histórico preservado.** La calibración de Confirmación 1 no
   excluyó la última decisión cuyo `next-open` cae fuera del panel. Terminó con
   `IndexError` después de los replays y antes de persistir métricas. No existe
   gross, net, PF, Calmar, CVaR, folds, DSR, PBO, Reality Check, SPA,
   concentración o stress válido de esa ejecución. Su clasificación es
   `B26_CONFIRMATION_1_TECHNICAL_ABORT`.
2. **Cobertura ortogonal desigual.** Sólo BTC metrics llega a 2020-09; la
   mayoría de los otros once activos empieza en 2021-12. BVOL empieza en
   2023-06. El router aplica peso cero fuera de dominio; no se rellena historia.
3. **Microestructura profunda no evaluable.** Depth, liquidaciones y libro
   comienzan a acumularse en tiempo real. No hay muestra multianual ni modelo de
   cola/fill defendible.
4. **Maker no promocional.** El escenario híbrido existe, pero no se puede
   demostrar fill probability, partial fills o adverse selection históricamente.
5. **Cartera robusta no promovida.** El enumerador mean-CVaR está probado como
   primitiva, pero no completó una comparación económica inner-OOF integrada
   con el replay. Permanece greedy B25.
6. **Modelos deliberadamente no construidos.** Deep sequential y neural graph
   fueron rechazados antes de fit por falta de evidencia incremental y
   presupuesto nested defendible. On-chain se rechazó por frecuencia/semántica
   causal insuficiente. Esto no demuestra que sean inútiles.
7. **Fusiones no inéditas.** MoE, HAR, Kalman, conformal y hazards son métodos
   conocidos combinados bajo este contrato; no se reclama novedad científica.
8. **Colección no es trading.** `B26_MICROSTRUCTURE_COLLECTION_RUNNING` sólo
   significa adquisición pública. No existe ledger contrafactual de shadow,
   órdenes, posiciones o Demo B26.

9. **Confirmación final consumida sin PASS.** La única Confirmación 2 autorizada
   completó técnicamente pero terminó `B26_TRAIN_NO_PASS`: 29/47 criterios
   fallaron, net -504.79 USDT, PF 0.7905, Reality Check p=0.7225, SPA p=0.6015
   y DSR 0.000043. VALIDATION/TEST no se abrieron y no existe tercera
   oportunidad, retuning o refit autorizado.
10. **Pérdida parcial del colector declarada.** Dos prefijos gzip de reinicios
    forzados conservan 2 901 908 y 207 605 registros JSONL completos, pero no
    tienen footer ni manifest y no son segmentos válidos. Se preservan como
    `.partial`; las discontinuidades terminales no se presentan como
    recuperadas.
