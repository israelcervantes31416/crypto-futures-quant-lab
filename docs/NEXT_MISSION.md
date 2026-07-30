# Siguiente misión

**Estado:** B27_PROSPECTIVE_FOUNDATION_READY_WITH_RESERVATIONS
**Mandato:** USER 2026-07-29
**Misión vigente:**
[`missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md`](missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md)
**Misión previa, fases 0-3 completas:**
[`missions/INTRADAY_ALPHA_DISCOVERY.md`](missions/INTRADAY_ALPHA_DISCOVERY.md)

## B27 — fundación prospectiva de order flow en cuartos de hora

Alcance: construir la fundación prospectiva de datos, preregistración, features,
decisión shadow, pruebas y evidencia para **un solo** mecanismo económico. No
autoriza Demo, órdenes, promoción, VALIDATION/TEST/OOS ni afirmar rentabilidad.

Artefactos, todos en [`gates/b27/`](gates/b27/B27_IMPLEMENTATION_REPORT_2026-07-29.md):
matriz de capacidades del colector, preregistración congelada
(`89f72e2a…f47545c`), contratos de datos/eventos/features, protocolo shadow de
cero órdenes, evidencia de pruebas, evidencia de seguridad y particiones,
informe de implementación y handoff a Codex. Implementación en `b27flow/`, con
33 pruebas focales en `tests/test_b27_prospective_foundation.py`.

Estado real: la fundación está lista; la **colección prospectiva no ha
comenzado** porque la puerta de cobertura falla. `aggTrade` está suscrito por el
colector público pero ausente de su registro durable, y sin trades agregados el
mecanismo no es medible (`B27-BLOCK-1`). `markPriceUpdate` y `forceOrder` también
faltan (`B27-BLOCK-2`). No se modificó el colector.

Partición prospectiva de confirmación 2026-08-28T04:00Z → 2026-09-25T04:00Z:
**sellada e intacta**, sin registro de apertura.

Siguiente paso: verificación independiente por Codex según
[`gates/b27/B27_CODEX_VERIFICATION_HANDOFF.md`](gates/b27/B27_CODEX_VERIFICATION_HANDOFF.md).
Sólo los hechos que Codex confirme pueden promoverse a canon.

Cada archivo de misión es el texto único de su misión; aquí sólo se declara el
alcance autorizado y el estado de ejecución. No se copian sus reglas.

## Estado de ejecución de la misión previa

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

- Abrir o reutilizar VALIDATION, TEST u OOS, y abrir la partición prospectiva de
  confirmación de B27.
- Binance Demo, mainnet autenticado, órdenes, margen y dinero real. B27 autoriza
  únicamente decisiones shadow de datos públicos con cero órdenes, cero endpoints
  autenticados y cero credenciales.
- Cambiar D-20…D-40, freezes, manifests o resultados terminales.
- Presentar B26 como mejora de B25 o sustituir B25 por un challenger peor.
- Declarar rentabilidad: `profitable_strategy_demonstrated=false` sigue vigente.
- Elevar el máximo operativo inicial de 2x de Binance Futures Demo.

## Límites de la integración

- B27 existe por mandato USER explícito de 2026-07-29; ninguna identidad de
  baseline se abre automáticamente y B27 no es todavía una baseline.
- Avanzar a VALIDATION, TEST, shadow, Demo o dinero real requiere una decisión
  humana posterior y explícita, según el propio mandato.
- El estado vinculante del proyecto sigue en
  [`CURRENT_STATE.md`](CURRENT_STATE.md).
