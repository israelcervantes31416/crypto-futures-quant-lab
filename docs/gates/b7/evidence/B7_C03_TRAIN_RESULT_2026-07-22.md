# B7-C03 — resultado TRAIN exact-once

**Estado final:** `TRAIN_SCREEN_FAIL`

Campaña `B7-ALPHA-RESEARCH-2026-01`; slot **3/3 consumido**; execution commit `5a6f3133c308fd61bc50739ee0d7666827345a62`. BTCUSDT decide y ETHUSDT es réplica locked no decisora.

## Métricas

| Símbolo | Gross | BASE net | ADVERSE net | STRESS net | Entradas | Días | Turnover | MaxDD BASE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | -0.0256391247050590009582854015 | -0.0532069573283337682648064002 | -0.0622614937158979369874461861 | -0.0845285125043530093867865489 | 24 | 24 | 48 | 0.05354964848915681868854118017 |
| ETHUSDT | 0.0079330212540487085626518507 | -0.0303171050067715774261478538 | -0.0453323634654198946020709133 | -0.0794867633203251741071690199 | 26 | 26 | 52 | 0.06060334940921909964994625611 |

## Pantalla congelada

- `gross_return_gt_0`: `false`
- `base_net_return_gt_0`: `false`
- `adverse_net_return_gt_0`: `false`
- `entries_gte_20`: `true`
- `entries_lte_80`: `true`
- `active_utc_days_gte_20`: `true`
- `turnover_lte_160`: `true`
- `base_max_drawdown_lt_0_06`: `true`
- `overnight_positions_eq_0`: `true`
- `rule_violations_eq_0`: `true`

Reason codes: `GROSS_RETURN_GT_0, BASE_NET_RETURN_GT_0, ADVERSE_NET_RETURN_GT_0`.

VALIDATION/TEST/OOS no se abrieron ni consumieron. STRESS es diagnóstico. No hubo testnet, live, órdenes reales ni dinero real. El slot no admite rerun.

Siguiente alcance documental: `NONE_B7_CLOSED`. Este resultado no abre VALIDATION automáticamente.
