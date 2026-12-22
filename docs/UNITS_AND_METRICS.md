# Units and metrics

Short definitions for the [offline examples](PUBLIC_QUICKSTART.md#try-the-examples), followed by the edge cases of three metrics kept in the archive. All numbers are invented.

## Prices and costs

| Term | Meaning | Unit |
| --- | --- | --- |
| Reference price, `P` | Price used to judge the fill | quote currency per unit |
| Quantity, `q` | Size of the fill, always positive | units |
| Basis point (bp) | 0.01%, or 0.0001 as a rate | none |
| Shortfall rate, `s` | Assumed one-way price disadvantage | none |
| Fill price, `F` | Simulated price after the shortfall | quote currency per unit |
| Per-unit shortfall | `P × s`, never negative | quote currency per unit |
| Total shortfall | `q × P × s` | quote currency |
| Fee rate, `f` | Commission rate on the filled value | none |
| Multiplier, `m` | Underlying units per contract, 1 in the example | none |
| Fee | `q × F × m × f`, charged on the fill price | quote currency |

The side decides which way the price moves, and it is always against the trader:

- BUY: `F = P × (1 + s)`
- SELL: `F = P × (1 − s)`

**Worked example.** Take `P = 1000`, `q = 2`, `s = 8 bp` and `f = 4 bp`, as in the `adverse` scenario.

- BUY fills at `1000 × 1.0008 = 1000.80`. The shortfall is `0.80` per unit and `1.60` in total. The fee is `2 × 1000.80 × 0.0004 = 0.80064`, printed as `0.80`.
- SELL would fill at `1000 × 0.9992 = 999.20`. The shortfall is the same, and the fee is `2 × 999.20 × 0.0004 = 0.79936`.

The fill price already contains the shortfall. If you compute profit from fill prices, subtract only the fee. Subtracting the shortfall again counts it twice, which is one of the defects found in the [B33 audit](../01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md).

`trading_fee` applies the multiplier. `embed_shortfall` works per unit of price, so a total for contracts with `m ≠ 1` must also be multiplied by `m`.

Source: [`g4sim/costs.py`](../g4sim/costs.py), [`examples/execution_costs.py`](../examples/execution_costs.py)

## Decision time and availability

| Term | Meaning |
| --- | --- |
| Decision time, `t` | When the simulated decision is made |
| Effective time, `valid_from` | When the contract terms start to apply |
| Available time, `available_time` | When the research process could first know them |
| Expiry, `valid_to` | First instant at which they no longer apply. It can be absent. |

A contract is usable when `valid_from ≤ t`, `available_time ≤ t` and `t < valid_to`. The start is included and the expiry is excluded, so two consecutive contracts never overlap at the boundary.

Effective and available times differ because terms can apply before anyone has recorded them. Using them early would give a backtest information that it could not have had. `InstrumentSpec` rejects an available time earlier than the effective time.

In the example, `valid_from = 100`, `available_time = 120` and `valid_to = 180`, in milliseconds. The first usable time is 120 and the last is 179.

Source: [`g4sim/types.py`](../g4sim/types.py), [`examples/temporal_validation.py`](../examples/temporal_validation.py)

## Metric edge cases

These functions are in [`b25engine/metrics.py`](../b25engine/metrics.py), which needs NumPy and is not part of the offline checks. The conventions below describe that code. Other libraries may choose differently.

### Maximum drawdown

`maximum_drawdown(equity)` returns two values: the largest fall from a running peak, as a fraction of that peak, and the longest run of consecutive observations below a peak. The second is a count of observations, not a duration in time.

| Equity | Result | Why |
| --- | --- | --- |
| empty | `(0.0, 0)` | convention for no data |
| 100, 100, 100 | `(0.0, 0)` | never below its peak |
| 100, 120, 90, 110, 120 | `(0.25, 2)` | (120 − 90) / 120, with 90 and 110 below the peak |

The fraction is meaningful only while the peak is positive.

### Profit factor

`profit_factor(values)` divides the sum of gains by the absolute sum of losses. It has no unit.

| Profit and loss | Result | Why |
| --- | --- | --- |
| 3, −2, 1 | `2.0` | 4 / 2 |
| 2, 3 | `inf` | gains and no losses |
| −2, −3 | `0.0` | losses and no gains |
| 0, 0 or empty | `0.0` | convention for no activity |

`inf` says that the sample has no losses, which is common in very small samples. `0.0` can mean either all losses or no activity, so read it together with the number of trades.

### Concentration

`concentration(table)` takes the absolute value of each entry and divides it by the total of those absolute values. It returns the largest share, its key and the Herfindahl–Hirschman index (HHI), which is the sum of the squared shares.

| Entries | Largest share | HHI | Why |
| --- | --- | --- | --- |
| A = 1, B = 1, C = 1, D = 1 | 0.25 | 0.25 | four equal shares: 4 × 0.25² |
| A = 5, B = −5 | 0.50 | 0.50 | the signed total is zero, but the shares are equal |
| A = 9, B = −1 | 0.90 | 0.82 | 0.9² + 0.1² |
| empty or all zero | 0.0 | 0.0 | convention for no activity |

With `n` active entries, HHI ranges from `1/n` (evenly spread) to 1 (one entry). Because it ignores the sign, it shows where the profit and loss came from, not whether the result was good.
