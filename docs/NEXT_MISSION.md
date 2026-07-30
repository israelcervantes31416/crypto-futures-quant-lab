# Siguiente misión

**Estado:** B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR
**Mandato:** USER 2026-07-29
**Misión vigente:**
[`missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md`](missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md)
**Misión previa:**
[`missions/B27_2_PROSPECTIVE_ORDER_FLOW_SHADOW_TO_DEMO.md`](missions/B27_2_PROSPECTIVE_ORDER_FLOW_SHADOW_TO_DEMO.md)

## Alcance autorizado

B27.2R repara exclusivamente causalidad, época prospectiva, backfill,
durabilidad, contabilidad, reconciliación, progreso, supervisión y decisión
terminal del shadow público B27.2. El Markdown de misión contiene el contrato
operativo completo y es la autoridad de estos invariantes.

El estado pre-reparación no puede autorizar Demo: carece de época inmutable,
resolución causal en milisegundos, reconciliación vinculante y autoridad real
de proceso. Debe detenerse, preservarse completo sin reescribir JSONL y
cuarentenarse antes de crear una época limpia.

## Invariantes

- V1, V2 y V3 conservan fórmulas, signos, thresholds, universo, cuadrícula,
  horizonte, elegibilidad y costos congelados; SHA-256
  `12655b2b…a01a00b`.
- El colector B26 continúa público, sin credenciales ni órdenes, y sus datos
  se preservan.
- Sólo una época B27.2R y un escritor shadow correcto pueden contar muestra.
- La muestra mínima sigue siendo 72 horas operativas consecutivas y 1 000
  eventos únicos `(symbol, boundary_ms)`.
- Una salida terminalmente inválida, corrupción durable o reconciliación FAIL
  bloquea promoción.
- La decisión terminal es exactamente una e inmutable.

## Sigue prohibido

Demo, mainnet autenticado, órdenes, dinero real, margen, apalancamiento,
VALIDATION, TEST y OOS. No se autoriza retuning, un candidato adicional, otro
mecanismo ni afirmar rentabilidad.

## Operación

La verdad viva se consulta con:

```powershell
python -m b27flow status
```

La reparación sólo termina si el estado muestra colector íntegro, exactamente
un shadow reparado observable, época/hash/build coincidentes, integridad PASS,
reconciliación PASS o PENDING normal y Demo BLOCKED.

La dirección matemática posterior se limita al `next_action` de la misión; no
forma parte de esta reparación.
