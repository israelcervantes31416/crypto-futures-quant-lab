# Cierre de ejecutabilidad de G5 v1

**Estado:** G5_V1_CLOSED_AS_NOT_EXECUTABLE_N1_UNCONSUMED
**Canónico para:** determinación pretrial de ejecutabilidad de la preinscripción v1
**Autoridad:** acto USER de transición 2026-07-16 y auditoría independiente PR #6/#7
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** resultado económico, clasificación experimental ni cierre completo G5

## Determinación

La preinscripción G2 v1 permanece byte a byte intacta con SHA-256
`4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`.
La infraestructura G5 está implementada, pero v1 no es científicamente
ejecutable con la evidencia oficial disponible:

- tarifa: el fallback conservador queda en `0.0005`; al no existir intervalos
  históricos verificados, cualquier turnover no nulo usaría backfill al 100 %
  y activaría la consecuencia INCONCLUSIVE congelada (>20 %), por construcción;
- shortfall: el frozen no preinscribe completamente dataset, muestreo,
  estimador, participación ni suficiencia, por lo que calibrar ahora introduciría
  decisiones post-freeze;
- specs: tick, step y minQty históricos no están disponibles; cobertura conjunta
  tick+step+minQty+minNotional = 0 %;
- bloques: 0 de 45 bloques completos de 30 días son evaluables por metadata
  (la cifra 43 de los PR previos fue corregida contra el split manifest).

No se reservó ni ejecutó el `selection_trial`; N=1 permanece disponible. No
hay resultado económico ni clasificación POSITIVE/NEGATIVE/INCONCLUSIVE. El
cierre tampoco es ejecución fallida ni `technical_retry`: es una determinación
pretrial de no ejecutabilidad.

## Efecto de gobierno

V1 no se reescribe, no se reemplaza y sigue siendo autoridad histórica para su
propio protocolo. `g5_closed=false`, validation/test permanecen bloqueados y
G6 no está autorizado. La vía siguiente es una v2 candidata y separada, que
requiere ratificación, freeze y auditoría independiente antes de consumir un
trial.
