# B7-C02 — resultado TRAIN exact-once

**Estado final:** `TRAIN_SCREEN_FAIL`

Campaña `B7-ALPHA-RESEARCH-2026-01`; slot **2/3 consumido**; execution commit `5d14b212ecae02d109a561baab9258b374b1cab7`. BTCUSDT decide y ETHUSDT es réplica locked no decisora.

## Métricas

| Símbolo | Gross | BASE net | ADVERSE net | STRESS net | Entradas | Días | Turnover | MaxDD BASE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 0.0243218240829437538982604551 | -0.026210836467007957036438037 | -0.0424418041810971317894960825 | -0.0818589907302932746594361171 | 42 | 42 | 84 | 0.05110690668413672636118982168 |
| ETHUSDT | 0.0238140021888486748395001416 | -0.0363456732632300458932391766 | -0.0609105041571222930949884484 | -0.1158474630761841375545867228 | 43 | 43 | 86 | 0.0480574927339001174052519423 |

## Pantalla congelada

- `gross_return_gt_0`: `true`
- `base_net_return_gt_0`: `false`
- `adverse_net_return_gt_0`: `false`
- `entries_gte_20`: `true`
- `entries_lte_80`: `true`
- `active_utc_days_gte_20`: `true`
- `turnover_lte_160`: `true`
- `base_max_drawdown_lt_0_06`: `true`
- `overnight_positions_eq_0`: `true`
- `rule_violations_eq_0`: `true`

Reason codes: `BASE_NET_RETURN_GT_0, ADVERSE_NET_RETURN_GT_0`.

VALIDATION/TEST/OOS no se abrieron ni consumieron. STRESS es diagnóstico. No hubo testnet, live, órdenes reales ni dinero real. El slot no admite rerun.

Siguiente alcance documental: `B7_C03_ONLY`. Este resultado no abre VALIDATION automáticamente.
