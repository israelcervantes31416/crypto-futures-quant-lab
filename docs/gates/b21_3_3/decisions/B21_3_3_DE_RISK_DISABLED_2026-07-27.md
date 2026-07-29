# B21.3.3 — Decisión: de-risk desactivado en la campaña natural

**Fecha:** 2026-07-27
**Alcance:** Track B, runtime B21.3 Demo. No afecta a Track A ni a B13.
**Estado:** aplicada en código y probada.

## La pregunta que había que resolver

El contrato declaraba `de_risk_evaluated_by_replay: false` mientras la política
de de-risk estaba activa. El mandato de B21.3.3 exige resolver esa contradicción
de una de dos maneras, y prohíbe expresamente una tercera:

1. demostrar paridad completa entre replay y runtime —disparo, cantidad
   reducida, precio, comisiones, P&L realizado, riesgo remanente, stop remanente
   y salida posterior— y entonces retirar el claim; **o**
2. desactivar el de-risk de la campaña natural y declararlo;
3. **prohibido:** poner el claim en `true` para pasar un gate.

## Lo que encontré al examinarlo

El claim mezcla dos preguntas distintas.

**Mecanismo.** El replay sí realiza la reducción económicamente
(`ReplayEngine.settle_resizes`): calcula bruto, reparte la comisión de entrada,
aplica comisión y slippage de la reducción, acredita el neto al equity y escala
cantidad, riesgo y comisiones del remanente. La aritmética coincide con la del
runtime. La igualdad más nítida es la del reparto de comisiones: el runtime
resta `fees × (1 − scale)` y el replay multiplica por `scale`; es la misma
operación escrita de dos maneras, y así queda fijada en
`tests/test_b21_3_3_de_risk_decision.py`.

**Utilidad económica.** Nadie la ha medido. Eso es lo que el claim dice, y sigue
siendo verdad. Medirla exige evaluaciones nuevas sobre datos históricos, es
decir presupuesto de evaluación, y esta misión no tiene mandato para consumirlo:
su alcance es contabilidad, atribución, reconciliación y frontera de campaña.

## Decisión

**De-risk desactivado en la campaña natural**, con su motivo declarado en el
contrato (`de_risk_enabled: false`, `de_risk_disabled_reason`).

El razonamiento económico es directo. Cada reducción paga una comisión taker
sobre el notional reducido. B21.3.2 estableció que el borde muere entre ×2 y ×3
de costos. Una política que añade costo cierto a cambio de un beneficio que
nadie ha cuantificado no se sostiene en una campaña cuyo objetivo es
rentabilidad neta. Entre afirmar una utilidad no demostrada y retirar la acción,
retiro la acción.

`de_risk_evaluated_by_replay` **permanece en `false`**, porque sigue siendo
cierto.

## Esto no reduce la protección

Lo que se retira es una acción intermedia no evaluada, no una defensa:

- el stop protector sigue instalado y su reparación sigue siendo durable
  (`protection_repair_is_durable: true`);
- los kill switches de pérdida diaria y de drawdown siguen intactos y siguen
  siendo los umbrales que deciden qué pérdida es letal;
- el de-risk sólo recortaba **antes**, a la mitad del umbral letal.

## Alcance exacto del cambio

- Desactivado en **los dos motores por la misma condición**, en un solo punto
  cada uno (`Runtime._refresh_safety_state` y `ReplayEngine.de_risk_now`). Si
  sólo se hubiera desactivado en uno, la paridad se habría roto en silencio y el
  replay informaría la economía de un bot que no es el que corre.
- **La contabilidad de la reducción parcial se conserva entera y probada.** No
  se borra nada: el exchange puede reducir una posición por reparación de
  cobertura, y el día que el de-risk se evalúe y se reactive, la contabilidad ya
  estará correcta.
- Las siete pruebas de B21.3.2 que ejercitaban el de-risk **no se han borrado**:
  se ejecutan con el interruptor puesto explícitamente, de modo que el mecanismo
  sigue cubierto y la decisión de tenerlo apagado por defecto se prueba aparte.

## Qué haría falta para reactivarlo

Una evaluación económica sobre datos de desarrollo histórico que compare el
resultado neto y el ajustado por riesgo con y sin de-risk, con mandato USER para
el presupuesto que consuma. Lo que faltaría entonces es esa evaluación, no la
aritmética: la paridad de mecanismo ya está documentada y probada.

## Verificación

- `tests/test_b21_3_3_de_risk_decision.py` — 9 pruebas: interruptor apagado,
  claim intacto, motivo declarado, protecciones que permanecen, ambos motores
  apagados por la misma llave, y paridad de mecanismo campo por campo.
- Suite completa B21.3: 392/392.
