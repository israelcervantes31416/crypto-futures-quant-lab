# Siguiente misión

**Estado:** ECONOMIC_MISSION_IN_PROGRESS_PHASE_3_COMPLETE
**Mandato:** USER 2026-07-29
**Misión vigente:**
[`missions/INTRADAY_ALPHA_DISCOVERY.md`](missions/INTRADAY_ALPHA_DISCOVERY.md)

La misión vigente es el descubrimiento de alpha intradía definido en el mandato
enlazado. Ese archivo es el texto único de la misión; aquí sólo se declara el
alcance autorizado y el estado de ejecución. No se copian sus reglas.

## Estado de ejecución

- Integración documental: hecha.
- FASE 0: repositorio verde.
- FASE 1: revisión focal consumida para enrutar la reproducción y la
  atribución; no abrió una campaña nueva.
- FASE 2: B25 reproducido con diferencias explicadas y frontera de
  reproducibilidad restaurada.
- FASE 3: atribución económica B25→B26 completada en `WARMUP+TRAIN`;
  [`gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`](gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md).
- FASE 4 y posteriores: no iniciadas.
- Prerrequisito de FASE 0 (repositorio verde): resuelto. PR #75 registró
  `scripts/validate_knowledge.py` en la allowlist canónica de Python y
  `bibliografia/validate_research.py --mode repo` pasa.

## Alcance autorizado

- Retrospectiva focal de lo construido, reproducción de B25 y atribución
  económica B25→B26.
- Investigación teórica y descubrimiento por sleeves dentro de TRAIN.
- Inner validation dentro de TRAIN, ledger machine-readable de trials y
  ablations OOF.
- Análisis de apalancamiento en simulación y simulación ilustrativa desde
  250 USDT.
- Tooling e infraestructura necesarios, en ramas focales con PR.
- Mantenimiento del colector público B26 como única instancia desde `main`,
  verificando lock, PID, segmentos, hashes, gaps, resyncs y ausencia de
  credenciales o endpoints de orden.

## Sigue prohibido

- Abrir o reutilizar VALIDATION, TEST u OOS.
- Estrategia shadow, Binance Demo, mainnet autenticado, órdenes, margen y
  dinero real.
- Cambiar D-20…D-40, freezes, manifests o resultados terminales.
- Presentar B26 como mejora de B25 o sustituir B25 por un challenger peor.
- Declarar rentabilidad: `profitable_strategy_demonstrated=false` sigue vigente.
- Elevar el máximo operativo inicial de 2x de Binance Futures Demo.

## Límites de la integración

- Esta integración no abre una identidad de baseline nueva; nada se numera como
  B27 automáticamente.
- Avanzar a VALIDATION, TEST, shadow, Demo o dinero real requiere una decisión
  humana posterior y explícita, según el propio mandato.
- El estado vinculante del proyecto sigue en
  [`CURRENT_STATE.md`](CURRENT_STATE.md).
