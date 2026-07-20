# Resultado TRAIN B5-C05

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C05
**Autoridad:** acto USER 2026-07-20, config congelado y manifest local C05
**Última revisión:** 2026-07-20
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B5-C05-LOG15-WF4H-COST20`; fingerprint `8cfedf930493b33fcb51f1a684e4cc0f2caf1a2d181e8218efb3efbfa81a4434`;
- execution commit: `568ab5f8c268d3fcbec08bc9d2506ce8d1777940`;
- fuente: `b34_analytic_d2c50179e5ff5fcf61fa` (180d); split económico exclusivo `TRAIN` de 168 días;
- modelo logístico ridge IRLS determinista float64, walk-forward refit diario expanding tras 42 días;
- 11 features causales congeladas; target dirección 4h (16 barras); filtro cost-aware H=0.0020;
- BTCUSDT discovery decidió la pantalla; ETHUSDT `LOCKED_PIPELINE_FROM_BTC` (coeficientes estimados solo con pasado de ETH);
- C05 consumido `5/6`; FIXED_LOGISTIC consumido `1/1`; cero retuning; C01–C04 intactos; VALIDATION/TEST sellados.

## Refits por símbolo

- BTCUSDT: 126 refits FITTED, 0 MODEL_WARMUP_BLOCKED;
- ETHUSDT: 126 refits FITTED, 0 MODEL_WARMUP_BLOCKED;
- rango de muestras BTC: 3286–13161; positivos/negativos siempre ≥500 en FITTED.

## Resultados por escenario

| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 12 | 12 | 0.0010675812854682641309684541 | 0.012 | 0.0024 | 0.00006242 | -0.0148024431832075441503977494 | 0.9851975568167924558496022506 | 0.05538428763579018815182836168 | 24 |
| BTCUSDT/ADVERSE | 12 | 12 | 0.0010675812854682641309684541 | 0.012 | 0.0072 | 0.00006242 | -0.0195292778392714818664140988 | 0.9804707221607285181335859012 | 0.0591640132847315150960700493 | 24 |
| BTCUSDT/STRESS | 12 | 12 | 0.0010675812854682641309684541 | 0.012 | 0.0192 | 0.00006242 | -0.0312514697151798300093285803 | 0.9687485302848201699906714197 | 0.06855056925468018157734030413 | 24 |
| ETHUSDT/BASE | 36 | 36 | 0.1842287609375322913602116135 | 0.036 | 0.0144 | 0.00010051 | 0.138062176024414209780800645 | 1.138062176024414209780800645 | 0.07590016853656100450831864615 | 72 |
| ETHUSDT/ADVERSE | 36 | 36 | 0.1842287609375322913602116135 | 0.036 | 0.036 | 0.00010051 | 0.113734001947509674361630101 | 1.113734001947509674361630101 | 0.08253715657481000129316667162 | 72 |
| ETHUSDT/STRESS | 36 | 36 | 0.1842287609375322913602116135 | 0.036 | 0.0864 | 0.00010051 | 0.058944812754231269648980056 | 1.058944812754231269648980056 | 0.09784867328861027591474885465 | 72 |

## Pantalla y controles

- pantalla predefinida BTC: **TRAIN_INSUFFICIENT_ACTIVITY**; STRESS fue solo diagnóstico;
- actividad BTC: 12 entradas en 12 días UTC; turnover 24;
- holding BTC medio/máximo: 16/16 barras;
- holding ETH medio/máximo: 16/16 barras;
- entradas bloqueadas por warmup de modelo BTC/ETH: 0/0;
- overnight, infracciones técnicas, model_failures y consumo OOS: 0;
- candidate manifest SHA-256: `6361be3d6a5fd4ba6e0e668fba38c5c4eefa15c7a179bf6a88f4af6c2e0f29fa`.

Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C05.
FAIL o actividad insuficiente mantienen C05 consumido; C06 exige un acto separado.
B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
