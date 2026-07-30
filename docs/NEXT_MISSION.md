# Siguiente misión

**Estado:** B27_2_PROSPECTIVE_SHADOW_RUNNING
**Mandato:** USER 2026-07-29
**Misión vigente:**
[`missions/B27_2_PROSPECTIVE_ORDER_FLOW_SHADOW_TO_DEMO.md`](missions/B27_2_PROSPECTIVE_ORDER_FLOW_SHADOW_TO_DEMO.md)
**Misión previa:**
[`missions/B27_1_ORDER_FLOW_ALPHA_TO_DEMO_SPRINT.md`](missions/B27_1_ORDER_FLOW_ALPHA_TO_DEMO_SPRINT.md)

## B27.2 — estado operativo

- Colector: reiniciado desde `main` con el poller público de trades agregados;
  una sola instancia escritora.
- Shadow prospectivo: los tres candidatos congelados
  (`gates/b27/B27_2_FROZEN_CANDIDATES.json`, SHA-256 `12655b2b…a01a00b`) corren
  de forma continua, durable y restart-safe, con cero órdenes.
- Muestra mínima congelada: 72 horas operativas **y** 1 000 eventos válidos.
  Hasta alcanzarla no se evalúa nada y no se promueve nada.
- Estrategia activa: **ninguna**. Demo **bloqueado**.
- Consulta y siguiente acción automática: `python -m b27flow status`.
- Decisión económica una sola vez, al completarse la muestra:
  `python -m b27flow decide`.
**Fundación previa:**
[`missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md`](missions/B27_PROSPECTIVE_QUARTER_HOUR_ORDER_FLOW_ALPHA_FOUNDATION.md)

## B27.1 — resultado

Colector reparado y probado en vivo: los trades agregados se persisten por
`/fapi/v1/aggTrades` (16 313 en 8 minutos, 0 huecos de id) porque la superficie
WebSocket de este entorno no entrega `aggTrade`, `markPriceUpdate` ni
`forceOrder`. `markPrice` se cubre con `premiumIndex`; las liquidaciones quedan
bloqueadas sin endpoint público. Deriva de reloj ahora medida y durable.

Economía: los tres candidatos de order flow pierden después de costos realistas
sobre 100 eventos de un solo día (mejor gross +0.73 bps/trade frente a 13 bps de
costo). Ningún candidato pasa los pisos de promoción; **shadow no activado, Demo
no alcanzable**. La muestra es insuficiente para declarar `NO_PASS` económico.
Detalle: [`gates/b27/B27_1_ORDER_FLOW_SPRINT_2026-07-30.md`](gates/b27/B27_1_ORDER_FLOW_SPRINT_2026-07-30.md).

Estrategia activa: **ninguna**. Siguiente acción: reiniciar el colector desde
`main` para acumular trades prospectivos y reevaluar el mecanismo sobre varios
días.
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
