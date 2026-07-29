# B26 — Orthogonal Data + Regime-Aware Mixture of Experts

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato de datos, régimen, expertos, router, distribución,
salidas, cartera, ejecución y promoción TRAIN de B26
**Autoridad:** mandato USER B26 y mandato USER B26 RECOVERY de 2026-07-28;
Confirmación 1 preservada bajo protocolo `8052b262…b82bdc2`
**Última revisión:** 2026-07-28
**Sustituye:** B25 como candidato activo; conserva sus contratos de replay,
costos, contabilidad y splits
**No contiene:** autorización para una tercera confirmación, abrir
VALIDATION/TEST sin PASS encadenado, Demo, mainnet o dinero real

## Contrato vinculante

- **HECHO:** B26 es sólo el bot intradía. Horizontes conjuntos 4 h, 8 h, 12 h
  y 23 h; el reloj de 23 h es protección, no salida principal.
- **DECISIÓN:** el panel B24 WARMUP+TRAIN, los siete folds aislados, el modo
  continuous capital, labels `close[t] → open[t+1] → open[t+1+h]`,
  costos ejecutables, funding por timestamp, cuantización, auditoría desde
  primitivas y splits sellados se heredan sin reescritura.
- **DECISIÓN:** el escenario promocional es `BASE_TAKER_EXECUTABLE`. El híbrido
  maker/taker es sólo stress porque no existe historia de cola/fills suficiente.
- **DECISIÓN:** toda señal puede quedar `FLAT`; no hay leverage económico para
  convertir una estrategia sin edge en rentable.
- **DECISIÓN:** VALIDATION sólo puede abrirse tras PASS completo de TRAIN; TEST
  sólo tras PASS de VALIDATION. La Confirmación 1 fue un aborto técnico sin
  resultado económico; el acto USER de recuperación autoriza exactamente una
  Confirmación 2 separada y ninguna tercera.
- **DECISIÓN:** una decisión en `close[t]` sólo es ejecutable si existe una
  apertura posterior real y causal. La señal terminal es
  `NOT_EXECUTABLE_END_OF_PANEL`; un intent pendiente se cancela como
  `END_OF_PANEL_CANCEL`; una posición viva se cierra una vez como
  `TERMINAL_FORCED_FLAT` al último precio causal permitido.
- **DECISIÓN:** los outcomes 4 h, 8 h, 12 h y 23 h usan máscaras separadas
  `executable_4h`, `executable_8h`, `executable_12h` y `executable_23h`.
  Ningún evaluator recibe un label incompleto.

## Datos

Los datos ortogonales sólo proceden de archivos/endpoints públicos oficiales,
sin credenciales. Cada ZIP exige su `.CHECKSUM` oficial y SHA-256 idéntico.
Una clave inexistente es evidencia 404; no se rellena. Cada registro conserva
timestamp de publicación y sólo puede entrar a una barra cuyo cierre sea
posterior a esa publicación.

Raíces externas vinculantes:

- datos: `C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b\b26`;
- investigación: `...\b26_research`;
- colección microestructural: `...\b26_shadow`;
- Demo futuro, no autorizado: `...\b26_demo`.

## Régimen

El drift y la volatilidad se comparan sobre el mismo horizonte de 384 barras:

`trend_snr_h = sum(r_t,h) / (RMS(r_t,h) · sqrt(h))`.

Las demás entradas son adimensionales: eficiencia direccional, razón de
volatilidad corta/larga, salto estandarizado y stress estandarizado de funding,
basis, OI y liquidez. Un prior Markov persistente produce posteriores causales
para `TREND_UP`, `TREND_DOWN`, `RANGE`, `BREAKOUT`,
`VOLATILITY_EXPANSION`, `STRESS`, `TRANSITION` y `UNKNOWN`.
`STRESS`, `TRANSITION` y `UNKNOWN` bloquean riesgo nuevo según umbrales
precongelados.

## Expertos y fusión

Cada experto ajusta su propia media y error cluster-robusto sobre inner-fit,
produce pronósticos OOF en inner-validation y queda a peso cero fuera de su
dominio. Las ocho familias son: espacio de estados, trend/breakout, mean
reversion, posicionamiento de derivados, order-flow agregado, tabular no lineal
con base fija `tanh`, factor cross-asset y volatilidad implícita.

El router usa únicamente pronósticos inner-OOF. Sus pesos dependen de régimen y
horizonte, tienen prior de compatibilidad, shrinkage 20 % hacia uniforme,
regularización de entropía y cero estructural fuera de dominio. No selecciona
un horizonte por fold: combina las cuatro distribuciones en cada oportunidad.
El candidato confirmatorio quedó fijado antes de outer results como
`B26-C4-ORTHOGONAL-REGIME-MOE`.

## Distribución, salidas y cartera

`se_mu` continúa separado de `sigma`. La escala HAR y la ley empírica de
residuos estandarizados se calibran por fold en inner-validation. Los hazards
competitivos son `STOP_FIRST`, `EDGE_DECAY_FIRST`, `REGIME_BREAK_FIRST`,
`LIQUIDITY_BREAK_FIRST` y `TIME_CAP_FIRST`; su supervivencia reduce el valor de
edge y la política B25 compara `HOLD` con `EXIT`.

Existe un enumerador robusto mean-CVaR con `FLAT` y máximo tres posiciones.
Sólo podía sustituir al greedy heredado demostrando mejora económica inner-OOF.
Esa demostración no se completó, por lo que el greedy permanece vinculante.

## Gate

Los límites numéricos están en
[`B26_PROTOCOL_FREEZE.json`](../gates/b26/evidence/B26_PROTOCOL_FREEZE.json).
Exigen, simultáneamente, edge bruto ≥20 bps, neto ≥250 USDT y ≥5 bps,
PF ≥1.10, 5/7 folds positivos, mediana y continuous capital positivos,
PBO ≤0.50, DSR ≥0.90, Reality Check y SPA ≤0.10, estabilidad anual/símbolo/
régimen, stress de costos y calibración, reconciliación exacta y mejora material
sobre B25.

## Recuperación técnica autorizada

La Confirmación 1 terminó por un defecto técnico antes de
calibración/stress/gate. Su clasificación canónica es
`B26_CONFIRMATION_1_TECHNICAL_ABORT`, sin gross/net/PF ni veredicto económico.
Sus artefactos originales permanecen inmutables.

La Confirmación 2 debe copiar byte a byte dataset, feature registry, expertos,
router, candidatos, candidato C4, costos, thresholds, folds, gates y políticas
económicas. Sólo admite semántica terminal, máscaras por horizonte,
persistencia durable, recuperación y restart-safety del colector. La ejecución
usa `STAGE_0_FREEZE_VERIFIED` a `STAGE_8_CONFIRMATION_COMPLETE`; reanudar exige
los mismos hashes y outputs previos. Refit posterior a métricas, retuning o una
tercera confirmación están prohibidos.
