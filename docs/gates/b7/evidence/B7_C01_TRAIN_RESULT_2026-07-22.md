# B7-C01 — resultado TRAIN exact-once

**Estado final:** `TRAIN_SCREEN_FAIL`

Campaña `B7-ALPHA-RESEARCH-2026-01`; slot **1/3 consumido**; execution commit `989610b8ba69025103922702b8e060f09ab3d095`. BTCUSDT decide y ETHUSDT es réplica locked no decisora.

## Métricas

| Símbolo | Gross | BASE net | ADVERSE net | STRESS net | Entradas | Días | Turnover | MaxDD BASE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 0.0442612531180365104705735757 | 0.006393225692739943006576016 | -0.0056190658300470145499583641 | -0.0350364012547442377952227641 | 30 | 30 | 60 | 0.05053784449794507916592437262 |
| ETHUSDT | 0.032159069129103468861699696 | -0.0480643632919414536137941956 | -0.0790139824482276469751101712 | -0.147405932142269282906416812 | 55 | 55 | 110 | 0.1474820393837546300892019326 |

## Pantalla congelada

- `gross_return_gt_0`: `true`
- `base_net_return_gt_0`: `true`
- `adverse_net_return_gt_0`: `false`
- `entries_gte_20`: `true`
- `entries_lte_80`: `true`
- `active_utc_days_gte_20`: `true`
- `turnover_lte_160`: `true`
- `base_max_drawdown_lt_0_06`: `true`
- `overnight_positions_eq_0`: `true`
- `rule_violations_eq_0`: `true`

Reason codes: `ADVERSE_NET_RETURN_GT_0`.

VALIDATION/TEST/OOS no se abrieron ni consumieron. STRESS es diagnóstico. No hubo testnet, live, órdenes reales ni dinero real. El slot no admite rerun.

Siguiente alcance documental: `B7_C02_ONLY`. Este resultado no abre VALIDATION automáticamente.
