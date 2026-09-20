# Estado operativo actual

> **SUPERSEDIDO PARA OPERACIÓN.** El estado vinculante es
> [`docs/CURRENT_STATE.md`](../CURRENT_STATE.md)
> (`ARCHIVED_RESEARCH_AND_TOOLBOX_CANON`, corte 2026-08-20).
> Este documento sigue siendo canónico únicamente para el **snapshot
> histórico de los gates de Track A**, congelado el 2026-07-28. Sus
> afirmaciones operativas — incluido el colector público — describen ese
> corte, no el estado actual. No usarlo como instrucción vigente.

**Estado:** ACTIVE_CANONICAL
**Canónico para:** estado global operativo actual (Track B principal; Track A pausado) y snapshot histórico de gates de Track A
**Autoridad:** realineación intradía 2026-07-17, apertura B2, mandatos B3/B4 mínimo 2026-07-18, B5-C03, extensión pública B2/B34 180d 2026-07-19, B5-C04/B5-C05 2026-07-20, B5-C06 2026-07-21/2026-07-22, corridas B5.1, cierre científico B5/B5.1, B6 paper local, auditoría/release final B6, apertura/freeze/cierre B7, mandato/cierre B8 realtime shadow + Demo ready 2026-07-22 (USER), cierres B9/B10 y freeze B11 + mandato/cierre B11-A 2026-07-23 (USER), mandato/cierre técnico B20 2026-07-24, mandato/freeze/selección/cierre técnico B21, mandatos B21.1/B21.2, mandato B21.3 de decisión live + leverage adaptativo Demo 2026-07-24/2026-07-25, mandato B21.3.4 de endurecimiento técnico y mandato B24 multiyear robust alpha 2026-07-28 (USER) para el estado actual; estados G2/G3/G4 legibles por máquina y actos humanos de gate para el snapshot histórico de Track A
**Última revisión:** 2026-07-28
**Sustituye:** estado transitorio de `01_EXECUTIVE_SUMMARY.md`, handoffs y changelogs
**No contiene:** teoría, propuestas completas, artefactos íntegros de resultados ni estado remoto de Git

## Estado actual y siguiente frontera (B26 TRAIN NO_PASS; colector público activo; VALIDATION/TEST/mainnet/dinero real bloqueados, 2026-07-28)

- **B26 Confirmación 1 `B26_CONFIRMATION_1_TECHNICAL_ABORT`; Confirmación 2
  `B26_TRAIN_NO_PASS` (2026-07-28).** Único
  worktree `archived-worktree-b26`, rama
  `research/b26-orthogonal-regime-moe-intraday-alpha`, base exacta B25
  `d642cb2…083b`. B21.3.4 y B25 fueron verificados y permanecen congelados.
  La adquisición pública oficial registró 20 118 claves: 15 092 ZIP con
  checksum SHA-256 verificado, 5 026 ausencias 404, 649.7 MB raw, 14 streams y
  1 448 215 filas normalizadas; 0 datos sintéticos. El registro contiene 69
  features, un régimen probabilístico dimensionalmente coherente de ocho
  estados, ocho expertos con dominio explícito, router OOF régimen×horizonte,
  distribución conjunta 4/8/12/23 h, hazards competitivos, SPA y un challenger
  mean-CVaR no promovido. Protocolo congelado
  `8052b262…b82bdc2`; candidato confirmatorio pre-fijado
  `B26-C4-ORTHOGONAL-REGIME-MOE`. La reclamación exact-once completó en memoria
  los dos replays de los cinco comparadores, pero falló antes de persistir
  métricas: la calibración indexó `rows+1 == 187104` fuera del panel. No existen
  gross/net/PF/PBO/DSR/RC/SPA válidos; el gate queda
  `NOT_EVALUATED_FAIL_CLOSED`. El nuevo acto USER de recuperación reclasifica
  esa ejecución como aborto técnico, preserva todos sus bytes y autoriza
  exactamente una Confirmación 2 con economía idéntica; no autoriza una
  tercera. La reparación formaliza next-open causal, máscaras independientes
  4/8/12/23 h, forced-flat terminal y persistencia durable STAGE_0–STAGE_8.
  La Confirmación 2 quedó congelada antes de observar resultados con protocolo
  `cc1ff507…14750`, código agregado `9199d353…a0ec` y paridad canónica
  verificada en 17/17 campos económicos. Su único claim completó durablemente
  STAGE_0–STAGE_8 sin aborto técnico. El candidato C4 produjo gross -220.92
  USDT (-8.73 bps), costos 283.87 USDT (11.21 bps), net -504.79 USDT, PF
  0.7905, 2/7 folds positivos, PBO 0.2571, Reality Check p=0.7225, SPA
  p=0.6015 y DSR 0.000043. Falló 29/47 criterios congelados. VALIDATION y TEST
  siguen sellados; no hay tercera confirmación, shadow trading ni Demo B26.
  El colector público BTC/ETH/SOL/BNB continúa como
  `B26_MICROSTRUCTURE_COLLECTION_RUNNING`, sin credenciales ni órdenes.
  Validación final recovery: 216/216 pruebas focales/regresiones PASS,
  compilación PASS y validator `repo` PASS. `local-full` conserva FAIL por
  material local ignorado y backups ausentes; no se degradó. La única suite
  completa consumida cerró 2 580 tests con 5 fallos B13 por fixture temporal
  heredado obsoleto y 6 errores por datasets/artifacts locales ausentes; no se
  ocultó ni reejecutó. Evidencia:
  [`../gates/b26/evidence/confirmation_2/B26_RECOVERY_FINAL_VALIDATION_2026-07-28.json`](../gates/b26/evidence/confirmation_2/B26_RECOVERY_FINAL_VALIDATION_2026-07-28.json).
  `profitable_strategy_demonstrated=false`. Supersesión:
  [`../gates/b26/decisions/B26_CONFIRMATION_1_TECHNICAL_ABORT_SUPERSESSION_2026-07-28.md`](../gates/b26/decisions/B26_CONFIRMATION_1_TECHNICAL_ABORT_SUPERSESSION_2026-07-28.md).
  Contrato:
  [`../specs/INTRADAY_B26_ORTHOGONAL_REGIME_MOE_CONTRACT.md`](../specs/INTRADAY_B26_ORTHOGONAL_REGIME_MOE_CONTRACT.md).
  Inventario:
  [`../gates/b26/B26_DATA_INVENTORY.md`](../gates/b26/B26_DATA_INVENTORY.md).
  Cierre C2:
  [`../gates/b26/decisions/B26_CONFIRMATION_2_TRAIN_CLOSEOUT_2026-07-28.md`](../gates/b26/decisions/B26_CONFIRMATION_2_TRAIN_CLOSEOUT_2026-07-28.md).
- **B25 `B25_TRAIN_NO_PASS` (2026-07-28).** Único worktree `archived-worktree-b25`, rama
  `research/b25-intraday-stochastic-alpha-engine`, base exacta B24
  `243db20…97d36e`. B21.3.4 y B24 quedan congelados y sin modificar.
  Los nueve hallazgos de la auditoría de B24 se verificaron **en el código** y se
  repararon; el de cuantización resultó peor de lo reportado (además del falso
  positivo, la `rtol` por defecto de `np.isclose` tragaba hasta 100 pasos en
  cantidades grandes). B25 encontró además tres defectos no listados: identidad
  contable tautológica, precio de entrada nunca verificado contra `open[t+1]`, y
  un límite de pérdida diaria que nunca se liberaba. Cuatro defectos propios de
  las reparaciones se hallaron por prueba antes de existir cualquier resultado, a
  costa de **dos congelamientos descartados sin resultado observado**
  ([registro](../gates/b25/decisions/B25_DISCARDED_PROTOCOL_FREEZE_2026-07-28.md)).
  El protocolo definitivo se congeló con hash
  `f8ca9b71…e1bc6348` y consumió exactamente cuatro candidatos, dos ablaciones y
  dos centinelas. Candidato seleccionado por regla congelada
  `B25-H4-HIERARCHICAL-FULL`: bruto **+12.91 bps del notional**, costo ejecutable
  **12.52 bps**, neto **+0.40 bps** (+46.31 USDT en 3.5 años), PF `1.0039`,
  3/7 folds positivos, mediana por fold `-41.43`, CSCV PBO `0.757`, DSR `0.271`,
  Reality Check `p=0.829`, costos ×1.5 `-736.54`, capital continuo `-12.56`.
  La calibración **sí** pasó (cobertura central 90 % = `0.8984`, ECE `0.042`,
  IC `0.0391`, `se_mu`≈41 bps frente a `sigma`≈437 bps) y los dos centinelas se
  comportaron como exige el protocolo (permutación `-331.13` sin superar
  criterios núcleo; desplazamiento futuro `+34 693.55`, prueba de que el arnés ve
  un edge cuando existe). `passers=[]`. VALIDATION y TEST permanecen sellados; no
  hay shadow ni Demo B25. Defecto abierto registrado: la capa de régimen nunca
  activa tendencia por un error de escala y actuó sólo como filtro de
  `TRANSITION`/`UNKNOWN`; **no se corrige ni se reejecuta** por prohibición de
  retuning posterior al resultado. Dictamen:
  [`../gates/b25/decisions/B25_TRAIN_CLOSEOUT_2026-07-28.md`](../gates/b25/decisions/B25_TRAIN_CLOSEOUT_2026-07-28.md).
  Contrato:
  [`../specs/INTRADAY_B25_STOCHASTIC_ALPHA_CONTRACT.md`](../specs/INTRADAY_B25_STOCHASTIC_ALPHA_CONTRACT.md).
  Límites declarados:
  [`../gates/b25/B25_LIMITATIONS.md`](../gates/b25/B25_LIMITATIONS.md).
- **B24 `B24_NO_PASS` (2026-07-28).** Único worktree
  `archived-worktree-b24`, rama `research/b24-multiyear-robust-alpha`, base exacta
  B21.3.4 `ba79b8b…18a88c`. La adquisición pública CORE verificó 14,046
  artefactos únicos oficiales para 40 símbolos; el panel causal externo
  `b24_multiyear_c5837d35e1ebe8836e05` cubre TRAIN 2020–2024 sin historia
  sintética. El protocolo TRAIN se congeló antes de resultados con hash
  `115b2f01…b7c45b82` y consumió exactamente A, B y C. Los tres mostraron
  bruto positivo, pero neto negativo (`-208.32`, `-186.94`, `-341.07` USDT),
  PF `<1`, sólo 1/7 folds positivo y PBO `0.8571`; además falló la auditoría
  operativa por una salida hard-cap demorada sobre un hueco y funding omitido
  en ese tramo. `passers=[]`. VALIDATION y TEST permanecen sellados; no hay
  shadow ni Demo B24. Dictamen:
  [`../gates/b24/decisions/B24_TRAIN_CLOSEOUT_2026-07-28.md`](../gates/b24/decisions/B24_TRAIN_CLOSEOUT_2026-07-28.md).
  Contrato:
  [`../specs/INTRADAY_B24_MULTIYEAR_ROBUST_ALPHA_CONTRACT.md`](../specs/INTRADAY_B24_MULTIYEAR_ROBUST_ALPHA_CONTRACT.md).
- **B21.3.4 `CONTAINED_FOR_B24` (2026-07-28).**
  Cutover no destructivo completado desde el journal B21.3.3/B21.3.2 al root
  externo `track_b/b21_3_4`: el prefijo de 7,806,435 bytes coincide en SHA-256
  (`761ca076…e9a88f6b`) y el root anterior permanece como rollback. La campaña
  sigue siendo `B21_3_3_NATURAL_CAMPAIGN_1`, con baseline y equity Demo
  **4996.30112853**, estrategia en cero, cuenta flat, cero órdenes normales o
  Algo y reconciliación dual PASS. Engine, supervisor y journal writer poseen
  locks exclusivos del kernel con identidad de proceso verificada; la entrada
  Startup anterior está preservada pero desactivada. El preflight ligado al
  commit de implementación `35449fd` pasó con cero órdenes y el runtime alcanzó
  `B21_3_4_DEMO_CAMPAIGN_RUNNING` mediante una abstención natural, sin forzar
  trades. Antes de B24 se confirmó nuevamente cuenta flat, cero órdenes
  normales/Algo/unknowns, protección y reconciliación dual PASS; engine y
  supervisor se detuvieron con gracia, los tres locks quedaron libres y la
  entrada Startup se preservó desactivada con hash idéntico. Journal,
  checkpoint, campaign id y baseline permanecen íntegros. Evidencia:
  [`../gates/b24/evidence/B24_INCUMBENT_CONTAINMENT_2026-07-28.json`](../gates/b24/evidence/B24_INCUMBENT_CONTAINMENT_2026-07-28.json).
  444/444 pruebas B21.3 focales PASS; validador `repo` PASS;
  `local-full` sigue FAIL por material local y respaldos ausentes y no se
  degrada. No cambia campeón, señal, sizing, leverage, costos ni riesgo; no
  demuestra rentabilidad y no autoriza mainnet/dinero real. Estado:
  [`../gates/b21_3_4/B21_3_4_STATUS.json`](../gates/b21_3_4/B21_3_4_STATUS.json).
- **B21.3.3 EN CURSO (2026-07-27) — recuperación contable y frontera de
  campaña.** B21.3.2 metía el probe técnico en el ledger de la estrategia y
  confiaba en un campo `strategy_pnl_credit=false` que nadie miraba: una pérdida
  de **−1.34702063 USDT** sin una sola orden natural contaba como pérdida
  estratégica, y **media** de ella (−0.67375497) ni siquiera estaba
  contabilizada, porque el RESIZE_DOWN registraba cantidad pero no precio,
  comisiones ni P&L realizado. Las tres cifras se reprodujeron **antes** de
  corregir nada. Ahora el aislamiento es estructural —el ledger de estrategia
  **rechaza** material técnico en lugar de marcarlo—, la reducción parcial es un
  hecho económico completo y **exactly-once** bajo los siete escenarios
  exigidos, la reconciliación es **dual y vinculante** (una PASS de cuenta ya no
  tapa una FAIL de estrategia), y la campaña natural arranca desde una frontera
  **post-probe** sellada sobre una cuenta verificada limpia. **De-risk
  desactivado y declarado**: su utilidad económica no está evaluada y cada
  reducción paga comisión taker; `de_risk_evaluated_by_replay` sigue en `false`
  porque sigue siendo cierto. Campaña Demo `B21_3_3_NATURAL_CAMPAIGN_1`
  operando desde baseline 4996.30112853 con la estrategia demostrablemente en
  cero, 3 reconciliaciones PASS consecutivas y decisión natural de abstención
  que no crea trades ni P&L. 432/432 tests; 10/10 mutaciones contables muertas.
  Ninguna afirmación de rentabilidad. Decisión de de-risk:
  [`../gates/b21_3_3/decisions/B21_3_3_DE_RISK_DISABLED_2026-07-27.md`](../gates/b21_3_3/decisions/B21_3_3_DE_RISK_DISABLED_2026-07-27.md).
- **B21.3.2 (2026-07-27).** Corrige el P0 de entrada ejecutada con
  intención bloqueada y ocho P1 de la auditoría, más once defectos que nadie
  había pedido arreglar y que se encontraron ejecutando: entre ellos un reinicio
  que habría detenido el motor tras cualquier slot, una `LifecycleError` en la
  primera reparación real de protección, un gate Demo que se invalidaba al
  commitear un documento y un precio de entrada que podía quedar en cero y
  colocar el stop protector en cero. Replay económico sobre TRAIN (30 días,
  35 símbolos): **+33.63 USDT a costo base, +13.82 a ×2 y −5.99 a ×3**; el edge
  es delgado y **no sobrevive el triple de costos**, lo que se registra como la
  reserva dominante y como razón para **no** subir el apalancamiento. 29/29
  mutaciones críticas detectadas. Ninguna afirmación de rentabilidad:
  `profitable_strategy_demonstrated=false` y estado económico
  `INSUFFICIENT_DEMO_SAMPLE`. Gate:
  [`../gates/b21_3_2/B21_3_2_PROFIT_SEEKING_GATE.md`](../gates/b21_3_2/B21_3_2_PROFIT_SEEKING_GATE.md).
  B21.3, B21.3.1, PR #63 y PR #64 quedan intactos y detenidos.
- **Track A (TSMOM 4h, G0–G6): PAUSADO y preservado** como histórico íntegro.
- **B0/B0.1/B1 (Track B): COMPLETADOS** (realineación, canon y especificación B1).
- **Track B (intradía automatizado): línea PRINCIPAL.**
- **B21.3 BUILD IMPLEMENTADO; PREFLIGHT REAL PASS.** El scheduler UTC
  15m se desacopla del WebSocket, confirma vela cerrada por REST, recupera por
  backfill causal, reserva slots antes de decidir y reconstruye decisiones
  durables tras restart. Tres slots reales consecutivos y el siguiente tras
  cambio de PID quedaron en PASS con 37 elegibles por datos, ranking completo, cero
  barras abiertas y cero delta en contadores live. La suite focal B21.3 pasa
  28/28. El preflight autenticado separa ese universo de datos del universo
  ejecutable Demo: 36 símbolos tienen filtros vigentes; `ICPUSDT` queda
  excluido formalmente de ejecución, y BTCUSDT/ETHUSDT siguen como controles.
  La evaluación
  acotada C0–C4 sobre desarrollo conocido seleccionó
  `C2_LARGER_TOP_K` (707 vs. 701 round trips C0; robust minimum 0.389932);
  C4 fue descartado por 5/8 folds y menor actividad. No se abrió OOS.
- **B21.2 ES ROLLBACK PRESERVADO Y SU ESTADO HONESTO ES
  `DEGRADED_NO_LIVE_DECISION_CYCLE`.** En el snapshot inicial tenía 0 syncs,
  0 decisiones, `last_decision_slot=0`, régimen `UNCLASSIFIED` y ranking
  vacío aunque 37 símbolos habían recibido 3,075 barras. Cuenta Demo flat,
  reconciliada, sin órdenes normales/Algo ni unknowns. PR #62 y PR #61
  permanecen intactos.
- **B21.3 ESTÁ `B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING`.** El servicio
  persistente procesó naturalmente el slot `1785034800000`, confirmó 37 barras
  cerradas y evaluó 36 símbolos ejecutables. Produjo régimen `COMPRESSED`,
  ranking 36 y una abstención natural
  `NO_POSITIVE_NET_EDGE_AT_FROZEN_THRESHOLD`: una decisión, cero señales,
  órdenes, fills y trades; P&L, fees, funding, slippage y drawdown naturales
  en cero. Supervisor, engine, stream autenticado, reloj, universo y
  reconciliación quedaron sanos; cuenta flat y mainnet/dinero real false.
  La
  sonda mínima BTCUSDT 0.0009 verificó isolated, secuencia 2×→3×, stop/TP,
  reemplazo de TP, salida reduce-only, cancelación de hermanas, cuenta final
  flat y restart posterior. Realizó -0.01125 y pagó 0.0464288 en fees, ambos
  excluidos del P&L estratégico. Un primer intento falló de forma segura antes
  de enviar órdenes por el bloqueo previo a decisión natural; el contrato
  ahora limita la excepción a la sonda dedicada. La siguiente acción es
  acumular evidencia natural Demo sin forzar entradas ni atribuir rentabilidad.
  Estado machine-readable:
  [`../gates/b21_3/B21_3_STATUS.json`](../gates/b21_3/B21_3_STATUS.json).
- **B1 FORMALIZADO Y COMPLETADO** por acto USER 2026-07-17; spec/config/schema
  y registro de ratificación versionados, sin implementación ni presupuesto consumido.
- **Elegibilidad Binance-MX CONFIRMADA** por acto USER 2026-07-18: KYC,
  Futures USDⓈ-M y acceso a Gestión de API confirmados, sin crear ni compartir
  clave API ([registro](../gates/b2/authorizations/B2_OPENING_2026-07-18.md)).
- **B2.1/B2.2/B2.3a COMPLETADOS**; **B2.3b aggTrades COMPLETE** (dataset
  `b2_aggtrades_180d_edc849c445b1de26`, contrato v3-A reforzado — ver más abajo);
  B2.4 WebSocket sigue diferido. B2 no se declara globalmente terminado.
- **B2 AUTORIZADO Y ACTUAL** para su alcance de datos públicos pendiente, con
  `next_allowed_gate="B2"` y `data_acquisition_authorized=true`; esa continuidad
  no bloquea ni amplía el mandato B3/B4 bar-based.
- **B3-bar-data y B4-minimal-backtester INTEGRADOS** por PR #30, limitados a
  barras, backtester determinista y benchmarks de ingeniería sobre TRAIN. La
  clausura real quedó **COMPLETE** y se registra en
  [`../gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md`](../gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md).
- **EXTENSIÓN PÚBLICA B2/B34 180d COMPLETE.** Una construcción lógica
  reanudable añadió solo TRAIN hacia atrás desde `2026-01-19`, reutilizó sin
  diferencias el sufijo verificado desde `2026-06-18` y publicó nuevos
  datasets history `b2_history_3906454b27a12bbacec8`, feeds
  `b2_public_feeds_ef9f6a70d5a04e3d66dc` y analítico
  `b34_analytic_d2c50179e5ff5fcf61fa`. VALIDATION/TEST conservaron exactamente
  sus filas, orden, representación y labels previos, sin métricas ni consumo.
  C01–C03 no se reejecutaron; la extensión no consumió slot y B6–B10
  permanecen bloqueados. Evidencia: [`../gates/b34/evidence/B234_180D_EXTENSION_2026-07-19.md`](../gates/b34/evidence/B234_180D_EXTENSION_2026-07-19.md).
- **B5-C01 COMPLETO: `TRAIN_SCREEN_FAIL`.** La corrida real única de
  `B5-C01-MOM15-DONCHIAN4` consumió C01 1/6 y momentum 15m 1/2. BTC discovery
  tuvo 72 entradas/18 días, neto BASE -0.0759326508290264920895715442,
  ADVERSE -0.1021912038012477454357938648 y MaxDD BASE
  0.09500505396781135209312145324. ETH se replicó `LOCKED_FROM_BTC`, sin
  retuning. Fingerprint `d34e41484e53bb50ce7e5c33e51e551091c88a511694ede26e35c84115632ba8`.
  VALIDATION/TEST, otro candidato sin acto, testnet, shadow, live, trading y
  dinero real continúan bloqueados.
- **B5-C02 COMPLETO: `TRAIN_SCREEN_FAIL`.** La corrida real única de
  `B5-C02-MR15-BASISZ32` publicó paquete `COMPLETE` y consumió C02 2/6 y
  `BASIS_MEAN_REVERSION` 15m 1/2. BTC discovery tuvo 72 entradas/18 días,
  neto BASE -0.0868177796547292427696768804, ADVERSE
  -0.1127622508692472333286950541, STRESS
  -0.1744665177447156056055419703 y MaxDD BASE
  0.0868479875742836219403832768. ETH `LOCKED_FROM_BTC` tuvo 71 entradas/18
  días, neto BASE -0.1440713457390710617479968753, ADVERSE
  -0.1798106832207822707593809499, STRESS
  -0.2575450060735095499545645873 y MaxDD BASE
  0.1477281893618630535411266436. Hubo cero infracciones técnicas y overnight
  cero. Fingerprint `774b48fe59844155256669bb25511d97ff65fd94c12aefe777769c25b882df8d`.
  C01 permanece intacto; VALIDATION/TEST y toda autorización posterior siguen
  bloqueados.
- **B5-C03 COMPLETO: `TRAIN_SCREEN_FAIL`.** La corrida real única de
  `B5-C03-BRK15-PREVUTC` publicó paquete `COMPLETE`, consumió C03 3/6 y
  `SESSION_BREAKOUT` 15m 1/2, y dejó el runner `CONSUMED`. Execution commit
  `b95ec04270f362b47a6c35428b75559b2a55b3d6`; fingerprint
  `9226ed5575cd3aca5b21786dbc55b07ecd53d1028a0fe0c86f73cee1282b1a48`.
  BTC discovery tuvo 14 entradas/14 días, turnover 28, holding medio/máximo
  4.5/16 barras, netos BASE/ADVERSE/STRESS
  -0.0174562921533223473872216158 / -0.0229530073139350120141895935 /
  -0.0365653769108286965263012393 y MaxDD BASE
  0.05684630704518149978029470114. ETH `LOCKED_FROM_BTC` tuvo 14 entradas/14
  días, turnover 28, holding 4.785714285714285714285714286/16 y netos
  -0.0524279172305966771268269355 / -0.0603757221249109731525523909 /
  -0.0786714063684648132547877802. Cero infracciones y overnight; C01/C02,
  VALIDATION/TEST y toda autorización posterior permanecen intactos.
- **B5-C04 COMPLETO: `TRAIN_SCREEN_FAIL`.** La corrida real única de
  `B5-C04-MR15-CUMVWAP20` (reversión al VWAP acumulado UTC, H=0.0020, primer
  candidato sobre el TRAIN extendido 180d de 168 días/16,128 barras por
  símbolo) publicó paquete `COMPLETE`, consumió C04 4/6 y `VWAP_MEAN_REVERSION`
  1/2, y dejó el runner `CONSUMED`. Execution commit
  `ed890fb8a4b4791e96a62fac6ab2ddd3250388b2`; fingerprint
  `e751afd07a76a4369b879d9d410d2f00098cadb79d27c8be540579345bea6ab3`; manifest
  SHA-256 `d424e1b6c5b64dc66740bf5842f48060343a86fe71b9fc8b1ba21322639862df`.
  BTC discovery tuvo 167 entradas/167 días, turnover 334 (>60 entradas y
  turnover >120 clasifican FAIL por sí solos), holding medio/máximo
  8.017964071856287425149700599/16 y netos BASE/ADVERSE/STRESS
  -0.1600038255123226795143009872 / -0.2143144114215600029581403202 /
  -0.3352596231780958174940782025 con MaxDD BASE
  0.1830379021103134930480376398. ETH `LOCKED_FROM_BTC` tuvo 168 entradas/168
  días, turnover 336, holding 7.035714285714285714285714286/16 y netos
  -0.0892864397140480975944054413 / -0.1766518537779469436120113681 /
  -0.3493666101611216385769559979. Cero infracciones y overnight; C01/C02/C03,
  VALIDATION/TEST y toda autorización posterior permanecen intactos.
- **B5-C05 COMPLETO: `TRAIN_INSUFFICIENT_ACTIVITY`.** La corrida real única de
  `B5-C05-LOG15-WF4H-COST20` (logístico ridge IRLS determinista walk-forward,
  refit diario expanding tras 42 días, 11 features causales, target dirección
  4h, filtro cost-aware H=0.0020, sobre el TRAIN 180d de 168 días) publicó
  paquete `COMPLETE`, consumió C05 5/6 y `FIXED_LOGISTIC` 1/1, y dejó el runner
  `CONSUMED`. Execution commit `568ab5f8c268d3fcbec08bc9d2506ce8d1777940`;
  fingerprint `8cfedf930493b33fcb51f1a684e4cc0f2caf1a2d181e8218efb3efbfa81a4434`;
  manifest SHA-256 `6361be3d6a5fd4ba6e0e668fba38c5c4eefa15c7a179bf6a88f4af6c2e0f29fa`.
  126 refits FITTED por símbolo, cero MODEL_WARMUP_BLOCKED tras el warmup, cero
  model_failures. BTC discovery tuvo 12 entradas/12 días (<20 → actividad
  insuficiente por precedencia, sin infracciones), turnover 24, holding 16/16 y
  netos BASE/ADVERSE/STRESS -0.0148024431832075441503977494 /
  -0.0195292778392714818664140988 / -0.0312514697151798300093285803 con MaxDD
  BASE 0.05538428763579018815182836168. ETH `LOCKED_PIPELINE_FROM_BTC` tuvo 36
  entradas/36 días, turnover 72 y netos 0.138062176024414209780800645 /
  0.113734001947509674361630101 / 0.058944812754231269648980056; ETH no decide.
  Cero overnight y consumo OOS; C01–C04, VALIDATION/TEST y toda autorización
  posterior permanecen intactos.
- **B5-C06 COMPLETO: `TRAIN_SCREEN_FAIL`; B5 CERRADO 6/6.** La corrida real
  única de `B5-C06-FLOW15-MICRO` (continuación de flujo de microestructura 15m,
  fuentes duales B34 + aggTrades 180d v3-A, features causales flow_z/volume_z de
  96 barras previas que excluyen la actual y ret4, política causal de cobertura
  30m con recuperación de 2 barras) publicó paquete `COMPLETE` y consumió C06
  6/6 y `MICROSTRUCTURE_FLOW` 1/1. Execution commit
  `f130ab47266400e73c3afca5dc44b12662e387dc`; fingerprint
  `98cbfec6b8d255b3aa9f0980808ad668e671d2c8f39d460f00e272ace5d957fa`; manifest
  SHA-256 `46325d171cbe611d5300a781bd36438048fdec08e43cb25d53b23457764ec5fd`. BTC
  discovery tuvo 438 entradas/159 días (>80 y turnover 876 → `TRAIN_SCREEN_FAIL`,
  sin infracciones) con netos BASE/ADVERSE/STRESS
  -0.5699329796549540583029742341 / -0.6391000880443883074491572397 /
  -0.7672194685932944225299367139 y MaxDD BASE 0.5768563880031378211618527377.
  ETH `LOCKED_PARAMETERS_FROM_BTC` tuvo 458 entradas/160 días, turnover 916 y
  netos -0.5685839783342979922588068064 / -0.6723245127353835728654469557 /
  -0.8275821139894112690375055941; ETH no decide. Cobertura BTC 16,040 limpias/
  88 bloqueadas (1 entrada bloqueada, 9 `DATA_QUALITY_EXIT`, peor base_gap
  0.0984614464049306), ETH 16,059/69 (3 exits). Cero overnight, infracciones
  técnicas y consumo OOS. Con C06 se **agota la campaña B5 (6/6)**: no hay C07 ni
  otra corrida de estrategia; C01–C05, VALIDATION/TEST y toda autorización
  posterior permanecen intactos y sellados.
- **B5.1-C01 COMPLETO: `TRAIN_SCREEN_FAIL`; campaña `B5.1-RAPID-2026-01`
  1/3 (2026-07-22).** Campaña rápida separada de B5, presupuesto 3 candidatos,
  formulada **después de observar B5** (`independent_train_evidence=false`). La
  corrida real única de `B51-C01-FLOW-EXHAUSTION`
  (`MICROSTRUCTURE_FLOW_EXHAUSTION_REVERSION_15M`) publicó paquete `COMPLETE` y
  consumió el slot 1/3 y la familia `MICROSTRUCTURE_FLOW_EXHAUSTION` 1/1. Reversión
  **contraria** al flujo taker extremo (LONG si `flow_z<=-2.0`, `volume_z>=1.0`,
  `ret4<0`; SHORT simétrico), reutilizando **sin cambios** las features causales y
  la política de cobertura 30m de C06, con holding máximo 2 barras, cooldown de 16
  barras y máximo una entrada por símbolo y día UTC. Fuentes duales B34
  `b34_analytic_d2c50179e5ff5fcf61fa` + aggTrades `b2_aggtrades_180d_edc849c445b1de26`,
  solo TRAIN. Execution commit `f88596e218238a14c71e2df8e808a1d39d45fc1e`;
  fingerprint `732e5cd00fa057e11ea9d6dffc51d8195dcba24fea1e409755a19d910e26772d`;
  manifest SHA-256 `2dcfb1981dad08da98b57c4351f83dea5521f99f7cdd291a12f4fa420a56d216`.
  BTC discovery tuvo 66 entradas (de 91 señales)/66 días UTC, turnover 132, holding
  medio/máximo 2/2, con **bruto BASE positivo** 0.029228480277123147291035222 pero
  netos BASE/ADVERSE/STRESS -0.0491284366521496366969957825 /
  -0.0739185563881040711133134829 / -0.1331230821913735212257676335 y MaxDD BASE
  0.0654933792473412943574480671 (neto BASE ≤ 0 y MaxDD ≥ 0.06 → FAIL). ETH
  `LOCKED_PARAMETERS_FROM_BTC` tuvo 74 entradas/74 días, turnover 148 y netos
  -0.145197637512110049751566896 / -0.1823607208395217374422353285 /
  -0.2629505989858239167644019325; ETH no decide. Bloqueos de entrada BTC: cobertura
  0, límite diario 23, cooldown 0. Cobertura BTC 16,040 limpias/88 bloqueadas
  (0 `DATA_QUALITY_EXIT`, peor base_gap 0.0984614464049306), ETH 16,059/69. Cero
  overnight, infracciones técnicas y consumo OOS. El bruto positivo (a diferencia
  del bruto fuertemente negativo de C06) **no demuestra rentabilidad**: los costos
  lo vuelven neto negativo y, por formularse tras observar B5, un PASS futuro
  requeriría VALIDATION OOS estricta y no sería evidencia independiente. FAIL deja
  B5.1 en 1/3 **sin ejecutar automáticamente el candidato 2** y **sin abrir
  VALIDATION**. Contrato [`../specs/INTRADAY_B5_1_C01_CONTRACT.md`](../specs/INTRADAY_B5_1_C01_CONTRACT.md);
  evidencia [`../gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md`](../gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md).
  VALIDATION/TEST/OOS, testnet, shadow, live, trading y dinero real siguen
  bloqueados.
- **B5.1-C02 COMPLETO: `TRAIN_INSUFFICIENT_ACTIVITY`; B5.1 2/3.** El freeze
  conjunto previo C02/C03 conserva SHA-256 canónico
  `3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`. La
  corrida real única de `B51-C02-FLOW-ABSORPTION` publicó manifest `COMPLETE`,
  consumió el slot 2/3 y la familia `MICROSTRUCTURE_FLOW_ABSORPTION` 1/1, con
  execution commit `5e726cf95841b58d76b2d542509822bb8ef6eb61`, fingerprint
  `59b075f04dfc1b37e9ea574a66c8ef08c58b57ff8f3dec25f35d2bedad0c23ea` y
  manifest SHA-256 `f2546e13bc85d8cba8d5d3b02139fdd8ec0ad652dbd019a9b5f6c40c0f305b2c`.
  BTC discovery produjo 3 señales (0 LONG/3 SHORT), 2 entradas/2 días activos,
  turnover 4 y holding 4/4; aunque los netos BASE/ADVERSE/STRESS fueron positivos
  `0.003459775873869628321786135 / 0.002657266489398358682139119 /
  0.000653098936710398204806237`, la precedencia de pantalla clasifica actividad
  insuficiente (<20 entradas y <20 días). ETH locked produjo 3 señales/3 entradas
  (todas SHORT), 3 días, turnover 6 y netos
  `-0.0146218884109012339821804213 / -0.0163959962511757465926425971 /
  -0.0205252321779048926903261914`; ETH no decide. Bloqueos BTC
  coverage/daily/cooldown 1/0/0; ETH 0/0/0; cero `DATA_QUALITY_EXIT`, overnight,
  infracciones y consumo OOS.
- **B5.1-C03 COMPLETO: `TRAIN_SCREEN_FAIL`; B5.1 CERRADA 3/3.** La corrida real
  única de `B51-C03-OPENING-RANGE-FLOW` publicó manifest `COMPLETE`, consumió el
  slot 3/3 y la familia `OPENING_RANGE_FLOW_BREAKOUT` 1/1, y dejó el runner
  `CONSUMED`. Execution commit `468b9e549584d898bf83c87faae1968d80f12419`;
  fingerprint `8b81f77a9d321859c5a5e4da167d05dbcbeb593cd6f98aff41ae47ab99a559eb`;
  manifest SHA-256 `9ffdf2f4850911058ddb11beebfaf8d13ab09f0d6fd344a46018b19d6d2bbbf3`.
  BTC discovery produjo 182 señales (96 LONG/86 SHORT), 110 entradas (58/52) en
  110 días, turnover 220 y holding medio/máximo
  `7.936363636363636363636363636/8`. Sus netos BASE/ADVERSE/STRESS fueron
  `-0.1466723348171280421792525415 / -0.1834239880418001077437674922 /
  -0.2685547017934078298680192859`, con MaxDD BASE
  `0.1766962592146029979468761891`; excedió entradas/turnover y falló netos/MaxDD.
  ETH locked produjo 175 señales, 102 entradas/102 días, turnover 204 y netos
  `0.100595080236763991472843186 / 0.035223579626215883743583946 /
  -0.1026707989184485635663948588`; ETH no decide. Ambos tuvieron 168/0 días de
  rango válido/inválido; bloqueos horario/rango/coverage/daily BTC 39/0/0/50 y
  ETH 41/0/0/49; dos `DATA_QUALITY_EXIT` por símbolo. Cero overnight,
  infracciones y consumo OOS. El freeze conjunto conserva exactamente su hash y
  sus campos históricos C03 en `false`. B5.1 queda cerrada 3/3; no se crea C04 y
  VALIDATION/TEST/OOS siguen sellados.
- **CIERRE CIENTÍFICO CONSOLIDADO: B5 y B5.1 `CLOSED_NO_PASS`.** Los 9 candidatos
  están consumidos: 7 `TRAIN_SCREEN_FAIL`, 2 `TRAIN_INSUFFICIENT_ACTIVITY`, 0
  PASS y 0 técnicamente inválidos. Ninguno habilita VALIDATION. La búsqueda
  económica queda pausada: no hay candidato siguiente, nueva campaña, retuning
  ni reejecución autorizados. VALIDATION/TEST/OOS permanecen intactos. Fuente
  machine-readable: [`../gates/b5/evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json`](../gates/b5/evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json);
  dictamen: [`../gates/b5/decisions/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.md`](../gates/b5/decisions/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.md).
- **B6 PAPER LOCAL v1 COMPLETE (infraestructura, no rentabilidad).** Los tres
  incrementos están implementados y verificados sobre replay determinista local y
  fixtures sintéticos: B6.1 foundation (eventos, replay, reloj, estrategia
  FLAT/SYNTHETIC_PULSE, broker simulado, portfolio, journal con cadena de hash,
  artefactos), B6.2 riesgo/kill switch/checkpoint/reconciliación/recuperación por
  journal y B6.3 replay end-to-end con los **diez escenarios obligatorios en PASS**
  (`all_scenarios_pass=true`, `state=COMPLETE`). Config congelado SHA-256
  `2327463141349ac8f0e3538858a9e7d4d15b8f02f6621bb07486b9988e36b3c8`;
  `economic_strategy_used=false`, `economic_evaluation_performed=false`,
  `validation_consumed/test_consumed/oos_consumed=false`,
  `network/testnet/live/real_orders/real_money=false`. Evidencia:
  [`../gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json`](../gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json);
  contrato [`../specs/INTRADAY_B6_PAPER_CONTRACT.md`](../specs/INTRADAY_B6_PAPER_CONTRACT.md);
  cierre [`../gates/b6/decisions/B6_PAPER_LOCAL_V1_CLOSEOUT_2026-07-22.md`](../gates/b6/decisions/B6_PAPER_LOCAL_V1_CLOSEOUT_2026-07-22.md).
  **`B6_PAPER_LOCAL_COMPLETE` es distinto de `B6_TESTNET_BLOCKED`:** testnet no está
  autorizado ni iniciado. El resultado **no demuestra rentabilidad** ni readiness
  para dinero real, testnet o producción. Shadow conectado, testnet, live, órdenes
  reales y dinero real siguen bloqueados y no se autorizan automáticamente.
- **Auditoría final B6: `FINAL_AUDIT_PASS`; release candidate
  `RELEASE_CANDIDATE_v0.1.0-paper-local`.** La revisión independiente corrigió
  cinco hallazgos MAJOR de control y dejó cero BLOCKING/MAJOR abiertos. La
  aprobación es exclusivamente paper local: la estrategia rentable sigue no
  demostrada, `VALIDATION/TEST/OOS` permanecen intactos y testnet, live, órdenes
  reales y dinero real continúan bloqueados. No se autoriza automáticamente
  ningún siguiente paso. Dictamen:
  [`../audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.md`](../audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.md);
  release:
  [`../releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md`](../releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md).
- **Release `v0.1.0-paper-local`: `RELEASED` e inmutable.** Tag y release
  publicados apuntan al merge de `main`
  `56459806cd2b23b4b84845134c31bc27fbbb24b2`; no se modifica el contenido de
  la release ni se amplía su alcance paper local.
- **B7-C01 COMPLETO: `TRAIN_SCREEN_FAIL`; B7 1/3.** La corrida real única de
  `SLOW_TREND_PULLBACK_RESUMPTION_15M` en la campaña
  `B7-ALPHA-RESEARCH-2026-01` consumió C01 y dejó el ledger exact-once
  `CONSUMED`, sin rerun. BTCUSDT decisor tuvo bruto positivo
  `0.0442612531180365104705735757`, neto BASE
  `0.006393225692739943006576016`, neto ADVERSE
  `-0.0056190658300470145499583641`, 30 entradas/30 días, turnover 60 y MaxDD
  BASE `0.05053784449794507916592437262`: falló únicamente ADVERSE > 0. ETHUSDT
  locked no decisor tuvo 55 entradas/55 días y netos BASE/ADVERSE/STRESS
  `-0.0480643632919414536137941956 / -0.0790139824482276469751101712 /
  -0.147405932142269282906416812`. Execution commit
  `989610b8ba69025103922702b8e060f09ab3d095`; fingerprint
  `b521a7f7d4f15f248f06714020bd589c66b247d4b34d982276a3189ce8569a80`;
  manifest `32b84c35dbccbf80a098066d7ff05944b76868de8bb403238c73df7c6bcad2c4`.
  Cero infracciones y overnight; VALIDATION/TEST/OOS, testnet, live, órdenes
  reales y dinero real no se usaron. Evidencia:
  [`../gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.json`](../gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.json).
  El siguiente alcance fue `B7_C02_ONLY`; C01 no se retunea ni reejecuta.
- **B7-C02 COMPLETO: `TRAIN_SCREEN_FAIL`; B7 2/3.** La corrida real única de
  `LIQUIDITY_SHOCK_REJECTION_REVERSAL_15M` (familia `PRICE_SHOCK_REJECTION`:
  shock de rango 2.5×, sweep de extremo de 4 barras, wick de rechazo ≥60%, close
  location y volumen ≥ mediana previa de 32 barras; holding 2 barras, cooldown 16,
  una entrada por día UTC, fill en open t+1) consumió C02 y dejó el ledger
  exact-once `CONSUMED`. BTCUSDT decisor tuvo bruto positivo
  `0.0243218240829437538982604551` pero netos BASE/ADVERSE negativos
  `-0.026210836467007957036438037 / -0.0424418041810971317894960825`, 42
  entradas/42 días, turnover 84 y MaxDD BASE `0.05110690668413672636118982168`:
  el borde no sobrevive costos. ETHUSDT locked no decisor tuvo 43 entradas/43
  días. Execution commit `5d14b212ecae02d109a561baab9258b374b1cab7`; fingerprint
  `1f79cc4f4bec119a758ab5a9d6f40f0c37bc7fdf19c06196d9dfbc75e44b9405`. Cero
  infracciones y overnight; VALIDATION/TEST/OOS, testnet, live, órdenes reales y
  dinero real no se usaron. Evidencia:
  [`../gates/b7/evidence/B7_C02_TRAIN_RESULT_2026-07-22.json`](../gates/b7/evidence/B7_C02_TRAIN_RESULT_2026-07-22.json).
- **B7-C03 COMPLETO: `TRAIN_SCREEN_FAIL`; B7 3/3.** La corrida real única de
  `POST_FUNDING_CROWDING_UNWIND_15M` (familia `POST_FUNDING_CROWDING_UNWIND`:
  entrada contraria tras un evento de funding liquidado y observable cuyo valor
  absoluto excede estrictamente la cola nearest-rank 0.90 de los 32 eventos
  previos, con confirmación de signo de basis; holding 4 barras o convergencia de
  basis, cooldown 32, una entrada por día, fill en open t+1 que nunca captura el
  evento señal) consumió C03 y dejó el ledger exact-once `CONSUMED`. BTCUSDT
  decisor **no tuvo borde bruto** (`-0.0256391247050590009582854015`), con netos
  BASE/ADVERSE `-0.0532069573283337682648064002 /
  -0.0622614937158979369874461861`, 24 entradas/24 días y turnover 48. ETHUSDT
  locked no decisor tuvo 26 entradas/26 días. Execution commit
  `5a6f3133c308fd61bc50739ee0d7666827345a62`; fingerprint
  `52392393991ff3312fb33484d77641bc7acab65ccff7432e29a5af84990b6512`. Cero
  infracciones y overnight; VALIDATION/TEST/OOS y toda autorización posterior
  siguen intactos. Evidencia:
  [`../gates/b7/evidence/B7_C03_TRAIN_RESULT_2026-07-22.json`](../gates/b7/evidence/B7_C03_TRAIN_RESULT_2026-07-22.json).
- **CIERRE B7: `CLOSED_NO_PASS`; presupuesto 3/3, 0 PASS.** Los tres candidatos
  congelados C01/C02/C03 quedaron `CONSUMED_TRAIN_SCREEN_FAIL`; hubo 3
  `TRAIN_SCREEN_FAIL`, 0 `TRAIN_INSUFFICIENT_ACTIVITY`, 0 técnicamente inválidos
  y 0 PASS. No se crea B7-C04, no se amplía presupuesto, no se retunea ni reejecuta
  ninguna corrida, y ningún resultado abre VALIDATION.
  `profitable_strategy_demonstrated=false` y `next_authorized_scope=NONE_B7_CLOSED`.
  VALIDATION/TEST/OOS permanecen intactos y sellados; testnet, live, órdenes
  reales y dinero real siguen bloqueados. Un PASS TRAIN tampoco habría demostrado
  rentabilidad. Cierre machine-readable:
  [`../gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json`](../gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json);
  dictamen:
  [`../gates/b7/decisions/B7_CAMPAIGN_CLOSEOUT_2026-07-22.md`](../gates/b7/decisions/B7_CAMPAIGN_CLOSEOUT_2026-07-22.md).
- **B8 REALTIME SHADOW + DEMO v1: `SHADOW_COMPLETE_DEMO_READY`.** El shadow
  público mainnet sin credenciales pasó 930.478 s con BTCUSDT/ETHUSDT y `FLAT`:
  2 generaciones, 1 reconnect/resuscripción, 62 barras 1m, 2 barras 15m,
  deduplicación y checkpoint recovery inyectados, cero gaps finales, cero
  órdenes/fills/open orders, posiciones flat y reconciliación final PASS. Los 15
  artefactos y hashes del manifest verificaron. El adaptador Demo está
  implementado y probado con mocks, pero no
  había credenciales Demo locales: readonly/canary están `NOT_EXECUTED`. No hubo
  mainnet autenticado, dinero real, estrategia económica ni consumo
  VALIDATION/TEST/OOS. Evidencia:
  [`../gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json`](../gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json).
- **B8.4/B8.5 DEMO: readonly PASS; canary CONSUMIDO exact-once y RECUPERADO —
  `B8_DEMO_CANARY_CONSUMED_RECOVERED` (2026-07-23).** El readonly autenticado
  pasó contra `demo-fapi.binance.com` (one-way, flat, 0 órdenes,
  `real_money=false`). El primer intento manual del canary quedó bloqueado
  fail-closed en preflight (`RiskError MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP`:
  BTCUSDT exige MIN_NOTIONAL 50 USDT > hard cap 25; intento NO consumido) y por
  decisión humana el símbolo pasó a ETHUSDT (refreeze
  `2e98846d…57d357`, cap/leverage/guards sin cambios). El segundo intento
  (run `b8-shadow-20260723T070506Z`) **consumió el slot**: apertura BUY MARKET
  0.011 ETHUSDT **FILLED** (clientOrderId `b8-op-fb180bb4b0087c4c29d8`), pero el
  user stream falló sin entregar eventos y `wait_for_order` propagó
  `DemoUserStreamError` sin fallback REST: el runtime detuvo sin kill switch y
  **sin crear el cierre reduceOnly**, dejando 0.011 ETH residual (documentado
  por readonly `…070911Z`). El USER cerró manualmente; readonly de verificación
  `b8-readonly-b85-flat-verify-20260723` confirmó BTC/ETH=0, 0 open orders,
  reconciliación PASS. Registro: `attempts_started=1`, `rerun_allowed=false`,
  `entry_executed=true`, `automated_exit_completed=false`,
  `manual_recovery_completed=true`, `final_flat=true`. **No es PASS técnico
  completo.** Corrección `B8.5-STREAM-LOSS-RECOVERY`: fallback REST fail-closed
  ante pérdida de stream (no-resend, query por clientOrderId, reconciliación,
  kill switch, sólo cierre reduceOnly) + marca persistente exact-once que
  rechaza cualquier segundo canary; verificada solo con mocks. Evidencia:
  [`../gates/b8/evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json`](../gates/b8/evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json).
- **B9 SYSTEMATIC PREDICTIVE `CLOSED_NO_PASS` (shadow-only).** Motor predictivo
  causal, cost-aware y ajustado por riesgo (LONG/SHORT/FLAT con abstención) sobre
  fuentes verificadas B34 analytic `b34_analytic_d2c50179e5ff5fcf61fa` + aggTrades
  `b2_aggtrades_180d_edc849c445b1de26`, **solo TRAIN** (16 128 barras/símbolo). 65
  features causales en 6 grupos; target cost-aware a 15/30/60 min con entrada
  t+1; tres familias (M1 logístico, M2 gradient-boosted trees numpy, M3 CRG-CAE);
  walk-forward purgado, PBO y Deflated Sharpe. Campaña TRAIN de **17/48 trials
  (M1 4, M2 8, CRG-CAE 5), 0 passers**: todos neto negativo tras barrera de costos
  (~15/17 bps), mejor neto BASE `-0.0416`, ADVERSE `-0.0817`, PBO 0.25. No se
  forzó PASS, no se abrió VALIDATION, `profitable_strategy_demonstrated=false`.
  Sólo forecasts diagnósticos conectados al shadow realtime (paper orders del
  modelo bloqueadas; cero órdenes de exchange/mainnet/dinero real). El smoke
  realtime diagnóstico corrió 3 600.4 s (10 barras 15m, 10 forecasts, 10
  abstenciones, 0 paper orders del modelo, reconciliación final PASS). Contrato
  [`../specs/INTRADAY_B9_PREDICTIVE_CONTRACT.md`](../specs/INTRADAY_B9_PREDICTIVE_CONTRACT.md);
  evidencia [`../gates/b9/evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json`](../gates/b9/evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json);
  dictamen [`../gates/b9/decisions/B9_PREDICTIVE_CLOSEOUT_2026-07-22.md`](../gates/b9/decisions/B9_PREDICTIVE_CLOSEOUT_2026-07-22.md).
- **B10 SYSTEMATIC MULTI-ASSET `CLOSED_NO_PASS` (shadow-only, 2026-07-23).**
  Motor cross-sectional beta-neutral cost-aware sobre perpetuos USDⓈ-M con
  datos exclusivamente públicos y simulación local (PR #49 fusionado antes por
  verificación objetiva). Freeze pre-resultados (ventana económica
  `[2025-01-01, 2026-07-23)` = 568 días; splits 60/20/20 con VALIDATION/TEST
  **físicamente sellados** y jamás abiertos; universo mensual point-in-time
  top-12 por mediana trailing 30 d de quote volume diario,
  `survivorship_bias_fully_eliminated=false` declarado; costos
  TAKER_BASE/TAKER_ADVERSE; presupuesto 36 trials con registro previo; gate de
  23 criterios). Dataset `b10_multiasset_6d0133d5494d6aa2a3a0`: 35 símbolos ×
  57 504 barras 15m, 8 782 páginas públicas verificadas por SHA-256. Campaña
  TRAIN **14/36 trials (M1 4, M2 4, M3 4, M4 2), 0 passers**: todos neto
  negativo BASE/ADVERSE (mejor BASE `-0.4154`), PBO 0.0, Sharpe negativo 14/14;
  M2 reversal mostró **rank IC positivo** (+0.007..+0.030) que no sobrevive los
  costos taker al turnover requerido; benchmarks netos también negativos
  (market factor `-0.611`, random ranks `-0.517`). Sin VALIDATION, sin shadow
  económico (exige PASS), `profitable_strategy_demonstrated=false`. Contrato
  [`../specs/INTRADAY_B10_SYSTEMATIC_MULTI_ASSET_CONTRACT.md`](../specs/INTRADAY_B10_SYSTEMATIC_MULTI_ASSET_CONTRACT.md);
  freeze [`../gates/b10/decisions/B10_RESEARCH_FREEZE.md`](../gates/b10/decisions/B10_RESEARCH_FREEZE.md);
  evidencia [`../gates/b10/evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json`](../gates/b10/evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json);
  dictamen [`../gates/b10/decisions/B10_SYSTEMATIC_MULTIASSET_CLOSEOUT_2026-07-23.md`](../gates/b10/decisions/B10_SYSTEMATIC_MULTIASSET_CLOSEOUT_2026-07-23.md).
- **B11-A COST-AWARE REVERSAL 2h–8h `B11_A_CLOSED_NO_EXECUTION_CASE`
  (2026-07-23).** El freeze en dos etapas B11 (PR #51) congeló pre-resultados
  la señal M2 reversal de B10 con rotación estructuralmente menor (horizontes/
  rebalanceos 2h/4h/8h, band 0.05, histéresis 1.0/0.25, filtros de liquidez y
  régimen, forced-flat diario, TAKER obligatorio, máximo 18 trials con registro
  previo inmutable) y el gate cuantitativo de autorización de B11-B. El mandato
  USER posterior autorizó ejecutar B11-A **solo TRAIN** sobre el dataset B10
  existente (sin descargas; sellados intactos). Se ejecutaron **9/18 trials**
  (brazo lookback 1h; 3 por horizonte) y la **stop condition congelada** cerró
  anticipadamente: **los 9 brutos fueron negativos** (mejor −0.0309), neto
  TAKER_BASE mejor −0.2544, IC +0.0294/+0.0220/+0.0050 a 2h/4h/8h (decaimiento
  del alpha), turnover mínimo 310 (−70 % vs M2 B10, bajo el cap 420) y
  **diagnóstico sin costos −0.094**: no hay edge bruto que una ejecución pasiva
  pueda rescatar. Cero candidatos elegibles → **B11-B no se investiga y sigue
  `NOT_AUTHORIZED`**. Trials 10–18 quedan PLANNED sin ejecutar (sin trial 19).
  Cero overnight, cero maker, cero acceso a sellados,
  `profitable_strategy_demonstrated=false`. Mandato
  [`../gates/b11/decisions/B11_A_EXECUTION_MANDATE.md`](../gates/b11/decisions/B11_A_EXECUTION_MANDATE.md);
  evidencia [`../gates/b11/evidence/B11_A_ECONOMIC_VIABILITY_RESULT_2026-07-23.json`](../gates/b11/evidence/B11_A_ECONOMIC_VIABILITY_RESULT_2026-07-23.json);
  dictamen [`../gates/b11/decisions/B11_A_ECONOMIC_VIABILITY_CLOSEOUT_2026-07-23.md`](../gates/b11/decisions/B11_A_ECONOMIC_VIABILITY_CLOSEOUT_2026-07-23.md).
  **Diagnóstico de atribución posterior (mandato USER 2026-07-23):**
  `PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE` — la señal tiene spread de cola
  positivo y estable a 2h (+0.00021/fila, 7/8 folds) y la captura cruda de la
  misma señal congelada rinde +0.0433 bruto, que forced-flat (−0.025),
  rebalanceo discreto, histéresis/régimen, invvol/beta/caps y banda convierten
  en −0.03..−0.10 según cadencia; la pierna LONG destruye sistemáticamente
  (−0.23..−0.27) y sólo la SHORT paga. **Limitación central:** el edge crudo es
  0.054 bps por unidad de turnover, ~100× menor que la barrera taker — el
  diagnóstico NO reabre B11, no autoriza B11-B ni B12 y no demuestra
  estrategia. Cero trials nuevos; replay verificado por hash. Evidencia
  [`../gates/b11/evidence/B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json`](../gates/b11/evidence/B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json);
  dictamen [`../gates/b11/decisions/B11_REVERSAL_ATTRIBUTION_CLOSEOUT_2026-07-23.md`](../gates/b11/decisions/B11_REVERSAL_ATTRIBUTION_CLOSEOUT_2026-07-23.md).
- **B12 AUTONOMOUS ALPHA DISCOVERY `B12_CLOSED_NO_ROBUST_ALPHA` (2026-07-23).**
  Campaña TRAIN-only autorizada por mandato USER sobre el dataset B10, con
  freeze pre-resultados (6 familias nuevas, presupuesto 30 experimentos con
  registro previo, gate finalista de 17 criterios congelado). Se ejecutaron
  **22/30 experimentos** (12 falsificación + 10 profundización). **Hallazgo
  principal: primera superación de la barrera de costos taker del proyecto** —
  la continuación intradía tardía (`DAY_TSMOM` 16:00 UTC, tenencia al cierre)
  y la ruptura tras compresión de vol produjeron netos positivos BASE y
  ADVERSE; el mejor, `B12-E14` (z≥1.25): bruto +0.556, neto BASE +0.526,
  ADVERSE +0.481, Sharpe 2.00, DD 0.119, 34 bps/u, DSR 0.928, ambas piernas y
  24 símbolos — **falla únicamente PBO (0.429 > 0.25)** de la búsqueda global
  → cero finalistas y cierre sin alpha robusto, sin debilitar el gate. E14
  queda documentado como near-miss (sobrevive stress spread×3/slip×4 y
  exclusión del símbolo dominante); la vía canónica sería VALIDATION sellada
  bajo acto USER nuevo, no autorizada aquí. Bug de unidades DSR del cierre
  corregido y testeado. `profitable_strategy_demonstrated=false`; sellados
  intactos; sin maker/shadow/Demo/órdenes/dinero real. Contrato
  [`../specs/INTRADAY_B12_AUTONOMOUS_ALPHA_CONTRACT.md`](../specs/INTRADAY_B12_AUTONOMOUS_ALPHA_CONTRACT.md);
  evidencia [`../gates/b12/evidence/B12_DISCOVERY_RESULT_2026-07-23.json`](../gates/b12/evidence/B12_DISCOVERY_RESULT_2026-07-23.json);
  dictamen [`../gates/b12/decisions/B12_DISCOVERY_CLOSEOUT_2026-07-23.md`](../gates/b12/decisions/B12_DISCOVERY_CLOSEOUT_2026-07-23.md).
- **B12-E14 VALIDATION `B12_E14_VALIDATION_PASS` (2026-07-23) — VALIDATION
  consumida exact-once; TEST/OOS siguen sellados.** Mandato USER autorizó
  abrir VALIDATION exclusivamente para el near-miss E14 con protocolo y gate
  de 16 criterios congelados antes de la apertura (marker append-only con
  OPENED previo al primer byte sellado, `attempts_started=1`,
  `rerun_allowed=false`). La corrida única sobre [2025-12-08, 2026-03-28)
  (114 d, warmup TRAIN causal, cero tuning, cero variantes, 1×, TAKER only)
  **pasó 16/16**: bruto +0.3952, neto BASE +0.4022, ADVERSE +0.3851, Sharpe
  4.15, MaxDD 0.059, turnover 58, 68 bps/u, 116 trades (hit 0.560), L +0.257 /
  S +0.138, 7/8 bloques y 3/4 meses positivos, 13 símbolos positivos,
  concentración 0.231, conciliación exacta, cero overnight. **Limitaciones:**
  un solo régimen de 114 d (enero concentra 57 % del |P&L| mensual), costos
  modelados, PBO 0.429 de la búsqueda origen solo mitigado.
  **`profitable_strategy_demonstrated=false` se mantiene; el PASS no autoriza
  TEST/OOS/shadow/Demo/mainnet/dinero real** — cualquier paso posterior exige
  acto USER nuevo. Contrato
  [`../specs/INTRADAY_B12_E14_VALIDATION_CONTRACT.md`](../specs/INTRADAY_B12_E14_VALIDATION_CONTRACT.md);
  evidencia [`../gates/b12/evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json`](../gates/b12/evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json);
  dictamen [`../gates/b12/decisions/B12_E14_VALIDATION_CLOSEOUT_2026-07-23.md`](../gates/b12/decisions/B12_E14_VALIDATION_CLOSEOUT_2026-07-23.md).
- **B12-E14 TEST FINAL `E14_REJECTED_AFTER_FINAL_TEST` (2026-07-23) — TEST
  consumido exact-once; ya no existe ningún split sellado.** Tras conciliación
  contable exacta de VALIDATION (identidades aritmética y de compounding
  verificadas desde artefactos, 2.2e-7 / 8.9e-16), el mandato USER de control
  integral autorizó el TEST final del E14 original inmutable con gate de 17
  criterios congelado antes de abrir. Resultado sobre [2026-03-28,
  2026-07-19), 113 d: bruto +0.1367, **netos aún positivos** (BASE +0.0636,
  ADVERSE +0.0495, 22.2 bps/u ≈ 4× barrera), pero **FAIL en 4 criterios de
  estabilidad**: Sharpe 0.702<0.75, bloques 3/8, símbolos positivos 6<12,
  concentración SIRENUSDT 0.358>0.35; la pierna SHORT casi nula (+0.026) y
  BTC/ETH negativos. Degradación monótona del edge (68→22 bps/u):
  efecto régimen-dependiente que VALIDATION sobreestimó y el gate corrigió.
  **E14 cerrado sin tuning; cero variantes; TEST jamás se reutiliza como
  espacio de búsqueda; la única evidencia fuera de muestra futura es forward
  (post 2026-07-19 / tiempo real) bajo un freeze nuevo y acto USER nuevo.**
  `profitable_strategy_demonstrated=false`; sin bot, shadow, Demo, mainnet ni
  dinero real. Contrato
  [`../specs/INTRADAY_B12_E14_FINAL_TEST_CONTRACT.md`](../specs/INTRADAY_B12_E14_FINAL_TEST_CONTRACT.md);
  evidencia [`../gates/b12/evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json`](../gates/b12/evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json);
  dictamen [`../gates/b12/decisions/B12_E14_FINAL_TEST_CLOSEOUT_2026-07-23.md`](../gates/b12/decisions/B12_E14_FINAL_TEST_CLOSEOUT_2026-07-23.md).
- **B13 BOT FORWARD SHADOW: `FORWARD_SHADOW_RUNNING`; bot construido,
  verificado y en ejecución (2026-07-23/24).** Run oficial
  `b13-shadow-20260723T224318Z-00e96f`; el `HALTED` visible en un resumen
  anterior es un incidente histórico por timeout SSL, no el estado operativo
  actual: la misma identidad se reanudó, el journal sigue creciendo y
  reconcile permanece PASS. Con todos los splits consumidos, el mandato USER
  de autoridad técnica integral autorizó el diseño final: 12 evaluaciones de
  desarrollo pre-registradas (`KNOWN_HISTORICAL_DEVELOPMENT`, 10 usadas, sin
  slot 13, erratum de ventanas −4d documentado y sellado) sobre el panel B10
  completo con el motor B10/B12 sin cambios (paridad byte-exacta verificada
  contra la serie sellada de E14). Candidato congelado
  **`B13-ENS-DAYMOM-VCB-V1`**: ensemble 50/50 de continuación intradía tardía
  (DAY_TSMOM H16, z≥1.25, w0.125) + ruptura post-compresión de vol (VCB 0.6×,
  w0.125), peso efectivo 0.0625, gross≤1, 1×, TAKER only, cero overnight.
  Desarrollo (no OOS): neto BASE +0.3244 / ADVERSE +0.3014 en 568 d, Sharpe
  2.07, DD 0.045, 26 símbolos positivos, concentración 0.128, tramos T/V/Te
  +0.157/+0.142/+0.003; robusto a exclusión del dominante, z→1.10,
  compresión→0.65 y costos ×1.5. Kelly sin restricción descartado;
  recomendación conservadora ≤2×, shadow a 1×. Bot `b13bot/` completo
  (WS 15m público 12 símbolos, REST warmup/catch-up causal, journal con
  cadena de hash, checkpoint atómico, exact-once, recovery, kill switch,
  forced-flat, universo mensual point-in-time congelado, reporte diario,
  gate forward precongelado de 17 criterios, réplica de paridad). Demo:
  `DEMO_TECHNICALLY_PREPARED_NO_ORDERS` (12/12 símbolos viables por filtros,
  mainnet bloqueado, segundo canary prohibido, 0 órdenes).
  **`profitable_strategy_demonstrated=false`; el shadow forward es la única
  evidencia OOS futura; Demo exige `FORWARD_SHADOW_PASS` + acto USER.**
  Freeze: [`../gates/b13/decisions/B13_FORWARD_CANDIDATE_FREEZE.md`](../gates/b13/decisions/B13_FORWARD_CANDIDATE_FREEZE.md);
  selección: [`../gates/b13/decisions/B13_CANDIDATE_SELECTION_2026-07-23.md`](../gates/b13/decisions/B13_CANDIDATE_SELECTION_2026-07-23.md);
  config: [`../../configs/track_b/b13_forward_candidate_v1.0.json`](../../configs/track_b/b13_forward_candidate_v1.0.json).
- **B13 GATE ACELERADO 72H (acto USER 2026-07-24): en curso.** El gate de 28
  días queda `SUPERSEDED_BY_USER_ACCELERATED_GATE` (no se elimina; override
  canónico en
  [`../gates/b13/decisions/B13_ACCELERATED_FORWARD_GATE_OVERRIDE_2026-07-24.md`](../gates/b13/decisions/B13_ACCELERATED_FORWARD_GATE_OVERRIDE_2026-07-24.md)).
  El halt por timeout SSL y la reanudación de la misma corrida quedaron
  formalizados en la migración de protocolo
  (`../gates/b13/evidence/B13_FORWARD_PROTOCOL_MIGRATION_2026-07-24.jsonl`,
  403ce2c→a9be6cd, cero cambios económicos). Endurecimiento operativo:
  REST con Retry-After/418-fatal/circuit breaker, cobertura por symbol-bar,
  gate sin checks triviales, persistencia completa de riesgo, refresh mensual
  mid-run probado con reloj inyectado, acumulación diaria idempotente.
  El primer full-scale heredado **falló** y los fallos intermedios se
  preservaron fuera del repositorio. Tras corregir el harness, quick y medium
  pasaron y el full final repeat-2 cerró `STRESS_PASS` determinista: 538373
  eventos, 5015 desconexiones, 1009 recoveries, 52837 duplicados, exactamente
  10000 eventos fuera de orden, 1000 gaps no recuperables fail-closed,
  1000×429, 100×418, 1000 partial fills y 500 cancel/replace; `failed=[]`
  (`../gates/b13/evidence/B13_STRESS_RESULT_2026-07-24.json`). Esta evidencia
  es técnica y no acredita alpha ni rentabilidad. **Campaña
  `B13_DEMO_ACCELERATED_72H` viva pero técnicamente degradada** (marker
  exact-once separado de B8,
  config congelado `../../configs/track_b/b13_demo_accelerated_72h_v1.0.json`):
  órdenes pequeñas SOLO en Binance Futures Demo (1×, ISOLATED, ≤3 posiciones,
  ≤40 transmisiones, sizing mínimo, kill por pérdida diaria/DD), señales
  exclusivamente del shadow oficial con guardia anti-staleness (un round trip
  rancio inicial quedó journalado y el defecto corregido). La primera Demo
  sólo configuró DOGEUSDT/XRPUSDT; quedó flat tras una apertura y un cierre.
  El checkpoint de 2026-07-24T14:00Z **no fue emitido** por `DemoRestError`;
  el `overnight_emitted=true` heredado es incorrecto y la clasificación real
  es `B13_OVERNIGHT_INVALID_TECHNICAL`
  (`../gates/b13/evidence/B13_OVERNIGHT_CHECKPOINT_FAILURE_2026-07-24.json`).
  Cierre vinculante 2026-07-26T22:43:38Z sin extensión automática. PR #57
  conserva exclusivamente B13 y no se fusiona; B13A vive en rama/PR separado.
  **72 h reducen la fuerza estadística: un PASS acelerado no
  demuestra sostenibilidad; `profitable_strategy_demonstrated=false`;
  mainnet y dinero real siguen bloqueados.**
- **B13A AGRESIVO: `B13A_VARIANT_FROZEN_BEFORE_DEMO`.** En worktree/rama
  separados se pre-registraron exactamente A/B/C/D y se eligió una sola:
  `B_LOWER_THRESHOLD` (`B13A-INTRADAY-AGGRESSIVE-V1`), derivada de B13 con
  DAY_TSMOM z=1.10 y VCB intacto. Toda la ventana es
  `KNOWN_HISTORICAL_DEVELOPMENT`, nunca OOS. BASE +0.326291, ADVERSE
  +0.298202, 1.8081 round trips/día, edge 27.7909 bps/unidad y DD 0.068200:
  sigue lejos del objetivo 10–30/día y no se fabrica actividad. Freeze:
  [`../gates/b13a/decisions/B13A_AGGRESSIVE_VARIANT_FREEZE_2026-07-24.md`](../gates/b13a/decisions/B13A_AGGRESSIVE_VARIANT_FREEZE_2026-07-24.md).
  Quick y medium stress locales pasan antes del preflight Demo. El preflight
  B13A sobre los diez símbolos no usados por la Demo B13 pasa flat, sin
  órdenes, con host Demo y límites oficiales verificados. La operación
  económica y el stress de ejecución son campañas distintas; su P&L nunca se
  mezcla. El stress Demo separado cerró `B13A_DEMO_STRESS_PASS`: 20 RT (10
  LONG/10 SHORT), leverage 2x/3x/5x, 45 transmisiones, 0 UNKNOWN, 0
  violaciones, posiciones/órdenes finales cero y `pnl_credit=false`. La
  campaña económica de tres horas cerró
  `B13A_3H_INSUFFICIENT_ACTIVITY`: un RT SHORT SOLUSDT, bruto +0.20250000
  USDT, fee estimada 1.498601250000, funding observado 0 y neto
  -1.296101250000 USDT; 2 transmisiones, journal íntegro, 0 UNKNOWN, 0
  violaciones, posiciones/órdenes finales cero. El costo convirtió el pequeño
  bruto positivo en pérdida neta y no se alcanzaron 10 RT/4 símbolos/LONG.
  `profitable_strategy_demonstrated=false`.
- **B20 AUTONOMOUS MARKET INTELLIGENCE, HISTÓRICO PRESERVADO:
  `B20_TECHNICALLY_COMPLETE_STOPPED_BY_B21_1_CUTOVER` (2026-07-25).**
  Desde `bot/b13a-aggressive-demo@76f651c` quedó construido el sistema modular
  con datos públicos, feature store, ocho familias de alpha, régimen, modelos
  probabilísticos, ranking global, portafolio, exits/piramidación,
  maker/taker, reconciliación, champion–challenger, dashboard, supervisor y
  persistencia Windows de usuario. El ciclo público real observó 3,024 eventos
  bootstrap, rankeó 40/40 símbolos, conservó BTC/ETH en el core de 12 y se
  abstuvo 40/40 bajo régimen incierto, sin fabricar actividad. Full stress
  `STRESS_PASS`: 120,000 eventos, 57,600 fuera de orden, 4,799 duplicados,
  exact-once/recovery/429/418/partial/cancel-replace/skew/stale/unknown/
  forced-flat/hard-stops/account-collision en PASS; P&L `NOT_ALPHA`.
  La suite completa final pasó 1,907 tests con 6 skips esperados de plataforma.
  La validación purged walk-forward sobre historia ya consumida quedó
  `KNOWN_HISTORICAL_DEVELOPMENT` y **falló económicamente**: neto -0.598696,
  MaxDD 0.723229 y 3/8 folds positivos; no es OOS limpio ni autoriza Demo.
  Toda request autenticada queda restringida a Binance Futures Demo; mainnet y
  dinero real permanecen bloqueados. El snapshot de apertura verificó B13
  shadow y la campaña Demo B13 aún activos; el preflight B20 confirmó cuenta
  Demo flat, cero órdenes abiertas/desconocidas, one-way, reloj dentro de
  límite y equity ficticio `4998.64976283` USDT. B20 no puede
  detener ni colisionar con esos procesos: debe iniciar en shadow y sólo puede
  transmitir después de que su account arbiter pruebe exclusividad y
  conciliación. Task Scheduler respondió `Acceso denegado`; el servicio quedó
  instalado y vivo mediante el fallback integrado de Inicio de Windows, con
  supervisor/watchdog, heartbeat durante bootstrap, parada persistente,
  recuperación durable y dashboard en `127.0.0.1:8765`. Estado:
  [`../gates/b20/B20_STATUS.json`](../gates/b20/B20_STATUS.json); evidencia:
  [`../gates/b20/evidence/B20_TECHNICAL_COMPLETION_2026-07-24.json`](../gates/b20/evidence/B20_TECHNICAL_COMPLETION_2026-07-24.json);
  runbook: [`../runbooks/B20_OPERATIONS.md`](../runbooks/B20_OPERATIONS.md).
  Contrato:
  [`../specs/INTRADAY_B20_AUTONOMOUS_MARKET_INTELLIGENCE_CONTRACT.md`](../specs/INTRADAY_B20_AUTONOMOUS_MARKET_INTELLIGENCE_CONTRACT.md);
  autoridad
  [`../gates/b20/decisions/B20_MISSION_MANDATE_AND_FREEZE_2026-07-24.md`](../gates/b20/decisions/B20_MISSION_MANDATE_AND_FREEZE_2026-07-24.md).
  Histórico reutilizado=`KNOWN_HISTORICAL_DEVELOPMENT`;
  `profitable_strategy_demonstrated=false`.
- **B21 AMBITIOUS AUTONOMOUS ECONOMIC CHAMPION, HISTÓRICO PRESERVADO:
  `B21_AMBITIOUS_ROBUST_CHAMPION_STOPPED_BY_B21_1_CUTOVER` (2026-07-25).**
  B20 fue reproducido exactamente y B21 corrigió el stress de costos para que
  no cambiara decisiones. La R1 prerregistrada evaluó sus ocho variantes sin
  early stop; cinco cumplieron el gate y la regla congelada seleccionó
  `R1-V02-RANKED-B13-ENSEMBLE`. R2 quedó bloqueada por el propio preregistro.
  Sobre historia ya consumida, el champion obtuvo BASE `+0.502723`, ADVERSE
  `+0.456190`, costos x1.5 `+0.419996`, 8/8 folds positivos, PF `1.516141`,
  MaxDD `0.085627`, Calmar `3.493764`, 701 round trips y pasó 17/17 checks
  simultáneos. Es sólo `KNOWN_HISTORICAL_DEVELOPMENT`: no es OOS limpio ni
  prueba rentabilidad futura. El full stress pasó 120,000 eventos y 14/14
  checks, sin crédito económico. La única suite completa ejecutó 1,923 tests
  y encontró seis errores ambientales por inputs locales ignorados ausentes
  del worktree nuevo; tras restaurarlos físicamente desde B20 sin modificarlo,
  los 56 tests afectados pasaron. No se repitió la suite completa.
  El servicio B21 quedó instalado mediante Inicio de Windows y corre sólo en
  shadow, leyendo el journal público 15m de B13 en modo read-only, con top-3,
  máximo 12.5% por símbolo y 2.5% de riesgo abierto. B13 oficial, Demo72 y B20
  permanecen vivos; el preflight Demo final dio cuenta flat, cero posiciones
  y cero órdenes. B21 carece de transmisión de órdenes y requests
  autenticadas. Estado:
  [`../gates/b21/B21_STATUS.json`](../gates/b21/B21_STATUS.json); evidencia
  técnica:
  [`../gates/b21/evidence/B21_TECHNICAL_COMPLETION_2026-07-25.json`](../gates/b21/evidence/B21_TECHNICAL_COMPLETION_2026-07-25.json);
  resultado económico:
  [`../gates/b21/evidence/B21_ROUND1_ECONOMIC_RESULT_2026-07-25.json`](../gates/b21/evidence/B21_ROUND1_ECONOMIC_RESULT_2026-07-25.json);
  runbook: [`../runbooks/B21_SHADOW_OPERATIONS.md`](../runbooks/B21_SHADOW_OPERATIONS.md).
  Esta frontera shadow fue sustituida por el mandato B21.1. Sus artefactos y
  launcher se preservan para rollback, pero el proceso permanece detenido.
- **B21.1 SELF-CONTAINED INTRADAY DEMO RUNTIME:
  `B21_1_DEMO_INTRADAY_RUNNING` (2026-07-25).**
  B21.1 conserva el champion congelado `R1-V02-RANKED-B13-ENSEMBLE` y sus
  hashes, pero ya no depende de journals, checkpoints, heartbeats, procesos o
  decisiones B13/B20/B21. Ingiere directamente REST/WebSocket públicos
  Binance, mantiene history cache, journal hash-chain y checkpoint propios, y
  autentica únicamente contra `https://demo-fapi.binance.com`. El preflight
  previo al cutover falló cerrado sólo por propiedad B20; después de detener
  B20 con gracia pasó 25/25, 10 ciclos, 37 símbolos elegibles, 3,072 barras
  mínimas, cuenta flat y cero unknowns. El servicio persistente de usuario
  mantiene un supervisor y un engine únicos con heartbeat de engine/mercado
  fresco, dashboard `127.0.0.1:8766`, reconciliación PASS y transmisión Demo
  habilitada. La observación final superó 300,000 eventos sin errores,
  posiciones, órdenes ni fills: no se fabricó actividad. Stress sintético
  120,000 pasó 16/16 sin autenticación ni crédito económico. Las 62 pruebas
  focales B21.1 pasan. La única suite completa ejecutó 1,985 tests y quedó
  ambientalmente limitada por 5 fallos B13 Demo72 con el kill switch B13
  intencionalmente activo y 6 errores por inputs locales ignorados B6/G5/G6
  ausentes; no se repitió ni se alteró B13. B13 sigue killed con su flag
  intacto; B20/B21 legacy están detenidos y sus launchers se movieron, sin
  borrar, a rollback externo. Estado:
  [`../gates/b21_1/B21_1_STATUS.json`](../gates/b21_1/B21_1_STATUS.json);
  evidencia:
  [`../gates/b21_1/evidence/B21_1_TECHNICAL_COMPLETION_2026-07-25.json`](../gates/b21_1/evidence/B21_1_TECHNICAL_COMPLETION_2026-07-25.json);
  cutover:
  [`../gates/b21_1/evidence/B21_1_CUTOVER_2026-07-25.json`](../gates/b21_1/evidence/B21_1_CUTOVER_2026-07-25.json);
  runbook:
  [`../runbooks/B21_1_DEMO_OPERATIONS.md`](../runbooks/B21_1_DEMO_OPERATIONS.md).
  Próxima frontera: acumular evidencia forward Demo con champion congelado,
  sin cuota de trades, retuning ni promoción automática. Mainnet, dinero real
  y cualquier claim de rentabilidad permanecen bloqueados;
  `profitable_strategy_demonstrated=false`.
- **No corresponde volver a G3, G5 ni G6**: son gates **históricos** de Track A
  (pausado), no el siguiente paso global.

La afirmación histórica de B0.1 «**B1 es el único siguiente paso autorizado**»
quedó consumada con la formalización B1. B2 fue abierto después por el acto USER
independiente del 2026-07-18; B1 no lo autorizó automáticamente.

Todo lo que sigue bajo «Corte» y los estados de gate G0–G5 es un **snapshot
histórico de Track A (corte 2026-07-16)**, preservado sin alterar cifras, hashes
ni resultados; **no autoriza acciones ni define el siguiente paso global**. Estado
vivo de Track A: [`../tracks/TRACK_A_TSMOM_STATUS.md`](../tracks/TRACK_A_TSMOM_STATUS.md);
línea principal (roadmap operativo): [`../roadmap/INTRADAY_AUTOMATION_ROADMAP.md`](../roadmap/INTRADAY_AUTOMATION_ROADMAP.md).

## B2.1/B2.2/B2.3a — REST público, histórico 1m y cinco feeds

- **B2 sigue ACTUAL**; **no se declara B2 completado**. B2.1 implementa el
  fundamento REST **público read-only** (server time, exchangeInfo, klines 1m)
  de Binance USDⓈ-M para BTCUSDT/ETHUSDT, con almacenamiento local atómico,
  hash SHA-256 y manifest por corrida.
- **B2.1 COMPLETADO. B2.2 IMPLEMENTADO Y DATASET LOCAL VERIFICADO.** La paginación
  secuencial/reanudable, raw pages inmutables, SHA-256, progress, reporte de
  continuidad y manifest COMPLETE están implementados con pruebas offline.
- **Corrida real única COMPLETE:** ventana fija `2026-06-18T00:00:00Z` a
  `2026-07-18T00:00:00Z` exclusiva, BTCUSDT/ETHUSDT 1m, 44 páginas y 43,200
  barras por símbolo, 86,400 total, first/last exactos, cero gaps y cero
  duplicados. Dataset y evidencia detallada permanecen locales e ignorados por Git.
- **B2.3a COMPLETADO Y DATASET LOCAL VERIFICADO.** Una corrida real única
  preservó mark-price e index-price 1m (43,200 por símbolo en cada feed),
  funding histórico válido y no vacío para BTCUSDT/ETHUSDT, dos snapshots
  bookTicker y dos premiumIndex; cero gaps/duplicados en mark/index y cierre
  `COMPLETE` con hashes/tamaños verificados. Evidencia local ignorada por Git.
- **Versión 180d COMPLETE y preservada:** history, mark e index tienen 259,200
  barras por símbolo, funding observado 540 eventos por símbolo y el B34 15m
  nuevo 17,280 barras por símbolo. El solapamiento 30d y las 1,152 filas OOS
  por símbolo son byte-idénticos a la versión previa; ambos linajes siguen
  válidos y verificables.
- **B2.3b aggTrades 180d COMPLETE (contrato v3-A reforzado).** Los 46 ZIP
  públicos de Binance Data Vision (`futures/um`, 8,646,155,255 B, 23/símbolo)
  se verificaron por SHA-256 oficial y se agregaron por `floor(transact_time/
  60000)` a `microstructure/{BTCUSDT,ETHUSDT}_1m.csv` con **259,200 minutos/
  símbolo** (0 vacíos/duplicados/gaps/regresiones; `buy+sell=total` y
  `vwap×base=quote` a 1e-8). Dataset `b2_aggtrades_180d_edc849c445b1de26`,
  manifest SHA-256 `c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc`,
  execution commit `32b804f80ffe0fcbff24da6b011d7f2156620a14`; local, no
  versionado. El cross-check contra klines es **DIAGNÓSTICO** (no sella
  COMPLETE): BTC 45/180 y ETH 42/180 días `COVERAGE_GAP` (gap de ventana
  1.886e-4 / 1.359e-4; peor 3.16e-3 / 3.05e-3), `market_coverage_is_complete=
  false` (producto aggTrades con cobertura con pérdida; klines/raw trades como
  auditoría; [ADR](../gates/b2/decisions/B2_AGGTRADES_RECONCILIATION_ADR_2026-07-20.md)).
  Verifier read-only PASS. Ese dataset **no consumió por sí mismo slot B5**; C06
  congeló después la política causal de coverage-gap (30m, gap ≤0.005,
  recuperación 2 barras) y se ejecutó una sola vez (ver B5-C06 arriba).
  B2.4 WebSocket sigue DIFERIDO y L2 DEFERRED; B2.3 global no se declara cerrado.
- **Sin credenciales, sin clave API, sin endpoints autenticados.**
- El acto B2 solo habilitó datos públicos. Actos USER posteriores autorizaron
  el dataset 15m, motor mínimo, benchmarks y, separadamente, las corridas TRAIN
  completas de C01, C02, C03, C04, C05 y C06. La campaña B5 quedó **agotada
  (6/6)**: no queda ninguna corrida de estrategia autorizada; C07, retuning,
  VALIDATION/TEST y ejecución siguen bloqueados.
- Contrato: [`../specs/INTRADAY_B2_DATA_CONTRACT.md`](../specs/INTRADAY_B2_DATA_CONTRACT.md);
  fuentes oficiales: [`../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md)
  [`../gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md)
  y [`../gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md).

## Corte — snapshot histórico de Track A (2026-07-16)

- G0: **CERRADO**.
- G1: **CERRADO Y RATIFICADO**; D-20/D-21/D-22 son invariantes.
- G2: **`G2_CLOSED_G3_AUTHORIZED`**. Cerrado, ratificado y congelado; v1.0 y su SHA-256 fueron verificados.
- G3: **`G3_CLOSED_G4_BLOCKED`**. Cerrado tras auditoría final independiente y acto humano condicionado; evidencia en [`../gates/g3/closures/G3_CLOSURE_2026-07-15.md`](../gates/g3/closures/G3_CLOSURE_2026-07-15.md).
- G4: **`G4_CLOSED_G5_BLOCKED`**. Cerrado tras implementación causal sintética, tres suites, auditoría adversarial y registro USER condicionado; sin evaluación de mercado.
- G5: **CERRADO; G6 BLOQUEADO** —
  **`G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED`**. El trial
  único autorizado `g5-v2.1-3e6d0e548c830666ddd6` se ejecutó exactamente una
  vez sobre warmup/development, fue auditado y clasificó **INCONCLUSIVE**
  (regla congelada D-27: 2 < 12 bloques 30d completos evaluables;
  `experiment_valid=true`). N=1 consumido (`budget_remaining=0`); cierre en
  [`../gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json`](../gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json)
  y auditoría post-resultado en
  [`../audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json`](../audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json).
  No se afirma alpha ni rentabilidad. V1 fue
  cerrada como no ejecutable en una determinación pretrial; frozen y config v1
  permanecen intactos, sin reserva/ejecución y con N=1 disponible. V2.0 fue
  ratificada sin resultados observados y congelada con fee 0.0005, cantidades
  continuas y shortfall 3/6/12 bps. La auditoría independiente verificó los
  hashes pero falló la consistencia científica/ejecutable. D-35 y v2.1 fueron
  ratificadas sin resultados: la implementación causal, barrera física, funding
  event-driven, cartera BTC/ETH, runner, registry y writer ya tienen oráculos
  sintéticos. Las rondas independientes 1–4 rechazaron freezes antes de N=1.
  La ronda 4 detectó que `COMPLETED` admitía un bundle mínimo, un claim podía
  quedar huérfano, el seed D-26 efectivo añadía material no congelado y el
  router canónico omitía rondas. Esos cuatro hallazgos están corregidos en
  source commit `9a7bd90…` y el refreeze fija tree lógico `fac5412b…`. La
  quinta ronda (iniciada por Codex, inconclusa) fue sustituida por una
  certificación focal fresh/read-only que verificó el cierre de los cuatro
  hallazgos con **PASS — 0 BLOCKER, 0 MATERIAL**
  ([`../audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md`](../audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md)).
  **En esa certificación pre-trial, N=1 seguía disponible; sin señales,
  resultados, trial, integración ni autorización de G6** (estado histórico
  posteriormente superado: el trial único se ejecutó y **N=1 quedó consumido**).

  El nuevo código elimina el materializador G3, fija el bundle `0057d85…`,
  unifica control atómico y agrega oráculos D-25/D-26/D-27/riesgo. La suite de
  529 tests y ambos validadores aceptables respaldan el refreeze interno.

## Estado G2 vinculante

| Campo | Valor |
|---|---|
| `ratified` | `true` |
| `frozen` | `true` |
| `g3_transition_authorized` | `true` |
| `g3_blocked` | `false` |
| `next_allowed_gate` | `"G3"` |

> **Nota B0.1 (histórico):** este `next_allowed_gate="G3"` es el valor
> **histórico** del estado G2 de Track A (pausado); **no es el siguiente paso
> global**. La frase B0.1 «el siguiente paso global es B1» describe una
> transición ya completada; hoy B1 está formalizado y B2 está autorizado y
> actual, con `next_allowed_gate="B2"` global (ver «Estado actual y siguiente frontera»).

La fuente legible por máquina es [`../gates/g2/G2_PREREGISTRATION_STATUS.json`](../gates/g2/G2_PREREGISTRATION_STATUS.json). La autoridad científica fija es [`../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md`](../gates/g2/frozen/G2_PREREGISTRATION_v1.0.md), verificada por su manifest externo.

Invariantes de seguridad: `results_present=false`, `backtests_authorized=false`, `signals_authorized=false`, `test_final_locked=true`, `testnet_authorized=false`, `live_authorized=false` y `real_money_authorized=false`.

## Decisiones ratificadas en G2

O-06, O-07, O-08, O-10, O-11, O-12, O-13 y O-14 fueron resueltas por D-23…D-30. Ninguna es preliminar ni puede trasladarse a G3. Bajo la autorización vigente, G3 MAY materializar cifras o fechas solo mediante reglas deterministas ya congeladas; MUST NOT introducir discrecionalidad ni seleccionar tras observar desempeño.

O-15, O-16 y O-17 fueron resueltas por D-31/D-32/D-33 para G4: capital hipotético 10,000 USDT, exposición efectiva máxima 1× con margin setting isolated 2×, buffers/caps de drawdown y máquina de fallos/rearme cerrada.

O-21 fue resuelta por D-34: shortfall one-way 3/6/12 bps idéntico BTC/ETH,
fee 5 bps y funding G3 separados, quantity/notional Decimal continuo y specs
exactas diferidas a G7. La decisión no autoriza trial.

D-35 gobierna v2.1 y corrige los 12 hallazgos sin editar v2.0. Formaliza D-27
como objetivo único, mark G3 de settlement sin proxy, fill estrictamente
posterior, particiones físicas, funding exact-once, cartera continua y reserva
no falsificable. El mandato USER autoriza el ciclo completo condicionado a una
auditoría independiente v2.1 con cero BLOCKER/MATERIAL antes de N=1.

## Cierre resultante de G3

- Corrida `g3run-2026-07-15-376ec39840`, cutoff `2026-07-15T16:00:00Z`.
- 344 snapshots raw y 12 artefactos normalizados conciliados.
- Hash lógico `e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`.
- Datos reales local-only, fuera de Git; frozen G2 intacto.
- Las limitaciones de tarifa vacía, cobertura preobservada y materialización OKX están registradas sin autorizar G4.

## Autorización G4 (histórica Track A)

Snapshot histórico (Track A, pausado); no es autorización operativa vigente.
G4 MAY implementar y probar con fixtures sintéticos el reloj, eventos, sizing,
allocation, riesgo, costos, funding, margen, liquidación, ejecución simulada,
Ledger, posiciones, TrialRegistry, artefactos y orquestación mecánica. El estado
legible por máquina es [`../gates/g4/G4_STATUS.json`](../gates/g4/G4_STATUS.json).

## Cierre resultante de G4

- 60 fixtures sintéticos y 12 golden; 249 pruebas en cada una de tres suites finales.
- Perfil D-31/D-32/D-33 SHA-256 `05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20`.
- Repo validator PASS; local-full PASS WITH WARNINGS solo por Hull histórico.
- Registro USER: [`../gates/g4/closures/G4_CLOSURE_2026-07-15.md`](../gates/g4/closures/G4_CLOSURE_2026-07-15.md).
- Resultado permitido: `MECHANICAL_FIXTURE_ONLY`; no se produjo evidencia de desempeño.

## Estado G5 vinculante

La fuente legible por máquina es
[`../gates/g5/G5_STATUS.json`](../gates/g5/G5_STATUS.json). El cierre v1 está
en [`../gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md`](../gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md)
y los protocolos v2.0/v2.1 en
[`../gates/g2/frozen/G2_PREREGISTRATION_v2.0.md`](../gates/g2/frozen/G2_PREREGISTRATION_v2.0.md).
V1 tuvo 0/45 bloques evaluables. V2 está `human_ratified=true`, `frozen=true`,
`independent_audit_completed=true`, `independent_audit_passed=false` y
`trial_authorized=false`.
V2.1 está `human_ratified=true`, `implemented=true`, `frozen=true`,
`refreeze_required=false`, `independent_audit_completed=true`,
`independent_audit_passed=true` con veredicto `PASS` (ronda 5 focal),
`pretrial_frozen=true` y `trial_authorized=true` por acto USER 2026-07-16
([`../gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json`](../gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json));
el pretrial freeze está en
[`../gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json`](../gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json).
Tras el cierre: `selection_trial_reserved=true`,
`selection_trial_executed=true`, `selection_trial_budget_remaining=0`,
`results_present=true`, `g5_closed=true` y `test_final_locked=true`.

## Acciones prohibidas

MUST NOT alterar frozen/manifests v1/v2.0; cargar datos reales como input económico antes de freeze+auditoría+pretrial; ejecutar TSMOM/`r90`, señales, reservar/ejecutar el `selection_trial` o producir resultados antes de readiness; abrir validation/test/G6; optimizar; usar testnet; enviar órdenes; operar dinero real; conectar endpoints live ni almacenar secretos.

## Realineación intradía (2026-07-17)

El proyecto se realineó hacia un **bot intradía automatizado** (Track B) como
línea principal; **Track A (TSMOM 4h, G0–G6) queda PAUSADO** y preservado
íntegro (ver [`../tracks/TRACK_A_TSMOM_STATUS.md`](../tracks/TRACK_A_TSMOM_STATUS.md);
registro de pausa en `docs/archive/TRACK_A_PAUSE_2026-07-17.md`).
No se implementó ningún motor intradía; esta fue solo limpieza, consolidación
y realineación. **No se consumió ningún presupuesto** y **no se perdió
evidencia**. Restauración: tag `pre-intraday-realignment-20260717`; head Track A
en tag/rama `track-a-g6-paused-20260717` / `archive/track-a-g6-paused-20260717`.

- **Track A:** PAUSADO — G0–G4 cerrados; G5 INCONCLUSIVE (N=1 consumido); G6
  con contrato v1.1 y semántica causal **D-35 (carry-forward ilimitado, sin
  cota de staleness)** auditada PASS y motor verificado sintéticamente, **sin
  resultado económico válido ni autorización**. La corrida de Fase A previa
  quedó **invalidada** (PRE_ECONOMIC_EVALUABILITY, G6R-M01) y su evidencia se
  preserva inmutable.
- **Track B:** PRINCIPAL; B1 formalizado y B2 autorizado para datos públicos;
  B2.1/B2.2 completados y B2.3a con dataset local verificado; B2.3b pendiente
  ([`../tracks/TRACK_B_INTRADAY_CHARTER.md`](../tracks/TRACK_B_INTRADAY_CHARTER.md),
  [`../roadmap/INTRADAY_AUTOMATION_ROADMAP.md`](../roadmap/INTRADAY_AUTOMATION_ROADMAP.md)).
  Cero estrategias intradía implementadas; elegibilidad Binance confirmada;
  backtests, señales y ejecución siguen bloqueados.

## Siguiente frontera

El estado operativo vivo está definido por B21.1: continuar la campaña
forward Demo con el champion congelado y observar señales, órdenes, fills,
costos y P&L sin forzar actividad. Todo el texto histórico de gates que sigue
preserva sus prohibiciones y presupuestos, pero no sustituye ese estado vivo.

**C01 no se retunea ni se reejecuta.** C01 permanece consumido 1/6 y momentum
15m 1/2. Su resultado completo está en
[`../gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md`](../gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md).
El acto USER separado congeló y consumó C02 2/6, basis mean reversion 15m 1/2,
con `TRAIN_SCREEN_FAIL`; su evidencia está en
[`../gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md`](../gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md).
C02 no se retunea ni se reejecuta. C03 cerró `TRAIN_SCREEN_FAIL`, consumido 3/6
y SESSION_BREAKOUT 15m 1/2; tampoco se retunea ni reejecuta y no abre
VALIDATION. El acto USER 2026-07-20 congeló, ejecutó exactamente una vez y
cerró C04 `TRAIN_SCREEN_FAIL`, consumido 4/6 y VWAP_MEAN_REVERSION 1/2 sobre
el TRAIN 180d; su evidencia está en
[`../gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md`](../gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md).
C04 no se retunea ni se reejecuta y no abre VALIDATION. El acto USER 2026-07-20
congeló, ejecutó exactamente una vez y cerró C05 `TRAIN_INSUFFICIENT_ACTIVITY`,
consumido 5/6 y FIXED_LOGISTIC 1/1 sobre el TRAIN 180d; su evidencia está en
[`../gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md`](../gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md).
C05 no se retunea ni se reejecuta y no abre VALIDATION. El acto USER 2026-07-21
congeló e implementó C06 y el 2026-07-22 lo ejecutó exactamente una vez,
cerrando `B5-C06-FLOW15-MICRO` en `TRAIN_SCREEN_FAIL`, consumido 6/6 y
`MICROSTRUCTURE_FLOW` 1/1 sobre el TRAIN 180d; su evidencia está en
[`../gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md`](../gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md).
Con C06 la campaña B5 quedó **cerrada (6/6)**: no se crea C07, ningún candidato
se retunea ni reejecuta y ninguno abre VALIDATION. B2.3b/B2.4 continúan
diferidos; B2 global no se declara cerrado. VALIDATION/TEST no se consumieron y
siguen sellados.
B5 y B5.1 están `CLOSED_NO_PASS`: 9 candidatos consumidos, 7 FAIL, 2 con
actividad insuficiente y 0 PASS. Ese cierre no abrió por sí solo otro candidato,
campaña ni VALIDATION; el acto USER posterior de B7 autorizó únicamente el nuevo
freeze 0/3 descrito abajo. VALIDATION/TEST/OOS siguen sellados. El incremento
`B6_PAPER_LOCAL_ONLY` quedó **implementado y COMPLETE** como infraestructura
paper local (replay determinista, órdenes/fills simulados, estrategia FLAT y
señal sintética de prueba), sin afirmación de rentabilidad y sin consumir
VALIDATION/TEST/OOS. `B6_PAPER_LOCAL_COMPLETE` no implica `B6_TESTNET`: testnet,
shadow conectado, live, órdenes reales y dinero real siguen bloqueados y exigen
un acto USER nuevo y separado.
B7 quedó **`CLOSED_NO_PASS` con presupuesto 3/3 y 0 PASS**: C01, C02 y C03 se
consumieron exactamente una vez y clasificaron `TRAIN_SCREEN_FAIL`. Ninguna
corrida exact-once se repite ni se retunea; los tres configs congelados quedan
`CONSUMED_TRAIN_SCREEN_FAIL`. El siguiente alcance documental es `NONE_B7_CLOSED`.
No existe C04 ni ampliación de presupuesto, y ningún resultado abre VALIDATION.
El acto USER posterior de B8 autorizó y cerró únicamente realtime shadow público
y la implementación Demo sin credenciales. Demo autenticado sigue `NOT_EXECUTED`;
live, trading mainnet y dinero real permanecen bloqueados. No hay gate Track A
autorizado: G5 cerró INCONCLUSIVE sin rerun y G6 no tiene resultado válido ni
autorización. Presupuestos G6 `validation` 1/1 y `test_opening` 1/1
siguen **sin reservar**; frozen y resultados históricos permanecen intactos.
