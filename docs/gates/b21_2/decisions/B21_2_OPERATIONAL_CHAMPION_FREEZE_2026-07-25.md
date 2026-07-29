# B21.2 — freeze del champion operativo

**Estado:** FROZEN
**Clasificación de evidencia:** `KNOWN_HISTORICAL_DEVELOPMENT`
**Autoridad:** B21.2-D10…D12 y mandato USER de 2026-07-25

## Decisión

El generador permanece `R1-V02-RANKED-B13-ENSEMBLE`. El replay independiente
comparó 57,504 barras por 35 símbolos (2,012,640 celdas) y obtuvo cero
diferencias de decisión, lado, entrada, salida, abstención, P&L o timing t+1.

La comparación prerregistrada quedó limitada a A–E. Sólo
`A_HISTORICAL_B21_ADAPTED_23H_CAP` cumplió simultáneamente el gate económico:
retorno neto y escenarios adversos positivos, ocho folds, PF 1.516, drawdown
0.0856, estabilidad LONG/SHORT, exclusión de símbolo y actividad/duración.

Se congela:

- ID: `B21_2_OPERATIONAL_CHAMPION`;
- política: `A_HISTORICAL_B21_ADAPTED_23H_CAP`;
- máximo: 92 barras de 15 minutos / 23 horas desde el primer fill;
- forced-flat histórico: 23:45 UTC;
- señales naturales solamente;
- sin retuning ni promoción automática.

Esto no demuestra alpha futuro ni rentabilidad Demo. Los resultados son
históricos conocidos y sólo justifican la política inicial congelada.

## Evidencia

- `B21_2_CHAMPION_PARITY_2026-07-25.json`;
- `B21_2_OPERATIONAL_POLICY_SELECTION_2026-07-25.json`;
- config operativo SHA-256
  `7581f773ab2133e09e069a03c6f291e9af31be41c91eee0be0d4da4ba57829be`.
