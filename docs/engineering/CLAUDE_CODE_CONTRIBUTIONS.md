# Contribuciones preservadas de Claude Code

La atribución de esta página sigue el linaje operativo indicado por la misión
de consolidación y las ramas B21.3.1–B21.3.4/B22/B25. Git conserva como autor
formal la identidad del propietario; por ello esta clasificación no se infiere
del campo `Author`.

## Contribuciones técnicas

- B21.3.1: modelo explícito de intención, holding/lifecycle durable, replay de
  paridad, wiring de riesgo y proyección honesta de estado.
- B21.3.2: intent como única autoridad de entrada, gates agregados de beta y
  correlación, recuperación crash-window, protección durable, resize parcial,
  replay económico, probe de lifecycle y correcciones adversariales.
- B21.3.3: atribución de cuenta, ledger estratégico aislado, frontera de
  campaña, conciliación dual, latch económico y migración no destructiva.
- B21.3.4: single-writer, identidad de proceso, locks, recuperación de journal
  y checkpoint, scheduler durable, servicio y cutover.
- B22: laboratorio histórico con gobierno TRAIN, costos, features, forecast,
  backtest, métricas, sentinels y evaluación honesta `NO_PASS`.
- B25: motor estadístico causal completo, pruebas de propiedades y sentinels;
  baseline metodológica `NO_PASS`.

## Defectos que deben seguir protegidos

- salida prematura y HOLD no durable;
- intent bloqueado que aun así podía ejecutar;
- gates individuales sin beta/correlación agregada;
- crash-window sin journal autoritativo;
- reparación de protección ilegal en lifecycle;
- resize parcial no durable o contabilizado dos veces;
- ack `executedQty="0"` interpretado como “no hubo fill”;
- contaminación del P&L de estrategia por probes;
- conciliación de cuenta confundida con conciliación estratégica;
- múltiples writers, PID reciclado y recuperación inconsistente.

## Recuperación

Los tags `archive/claude-*` son puntos anotados y publicados. El bundle externo
preserva todo el grafo, incluidos B22/B23 laterales. Ninguna de estas
contribuciones autoriza Demo, live o una campaña económica.
