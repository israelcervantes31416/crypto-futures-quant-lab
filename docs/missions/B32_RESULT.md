---
title: B32 result — futures-only continuous opportunity discovery
mission_id: B32
status: CLOSED
final_state: B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH
authority: USER 2026-07-30
created: 2026-07-31
evidence:
  - "docs/evidence/B32_FINAL_RESULT.json"
  - "docs/evidence/B32_ARTIFACT_MANIFEST.json"
related:
  - "[[B32_FUTURES_ONLY_CONTINUOUS_OPPORTUNITY_DISCOVERY]]"
tags: [mission, result, futures, trend, cross-sectional, no-pass]
---

# B32 — result

**Final state:** `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`.
`profitable_strategy_demonstrated=false`. CONFIRMATION was not acquired or
opened. No leverage profile, shadow, Demo, credentials, orders, mainnet or real
money was used.

## Independent thesis and experiment

The preregistered primary thesis was low-turnover multi-day trend in liquid
USD-M perpetuals, with cross-sectional momentum as the bounded alternative.
Relative value received a small diagnostic budget. Volatility was used only
for risk/scale because B30–B31 showed that volatility is predictable while
short-horizon direction does not survive honest execution.

The engine reevaluates every four hours and can emit `OPEN_LONG`,
`OPEN_SHORT`, `HOLD`, `ADD`, `REDUCE`, `CLOSE`, `REVERSE` or `FLAT`. Holding
time emerges from signal persistence. Base gross exposure is capped at 1x;
there is no fixed holding period and no leverage.

DEVELOPMENT used only the hash-verified B24 `WARMUP+TRAIN` panel:

- dataset `b24_multiyear_c5837d35e1ebe8836e05`;
- manifest SHA-256 `4d93e958…50aa2`;
- 2020-01-01 through 2022-12-31;
- 1,600 fully logged trials, including failures;
- 548 trend, 86 cross-sectional and 2 relative-value survivors;
- ten preregistered finalists advanced to exact SELECTION replay.

The point-in-time mask was intersected with ten commercially relevant,
preregistered liquid perpetuals. This avoids dead contracts but introduces
survivorship conditioning; the selection stability floors were intentionally
not relaxed to compensate for it.

## Execution and costs

Signals use closed 15-minute bars. BASE fills at the next bar open in event
order; ADVERSE waits another 15 minutes and SEVERE waits 45 minutes. If the
nominal bar is missing, the loader searches forward for the first executable
posterior open rather than filling a missing price.

The replay charges fees on executed notional, half-spread/slippage once,
square-root impact from actual participation, and exact signed funding using
the settled event rate and contemporaneous mark. Partial fills are capacity
limited and retried; deterministic cancellations change the actual position.
Stops execute independently of the model at 12% adverse movement and impose a
24-hour cooldown.

Only taker execution can justify promotion. Maker fee assumptions are recorded
but maker fills are non-promotional because there is no historical
queue-position evidence. Binance's public fee page is account/VIP-dependent
and returned no account-specific schedule without login, so B32 used a
conservative preregistered 5.0 bps per side, stressed to 5.5 and 6.0 bps. The
official public-data repository confirms that USD-M klines originate from
`/fapi/v1/klines` and that archives carry companion SHA-256 checksums:
[fee page](https://www.binance.com/en/fee/futureFee),
[public-data specification](https://github.com/binance/binance-public-data),
[funding endpoint](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#get-funding-rate-history).

## SELECTION result

SELECTION was the consecutive 2023–2024 block. All ten finalists were replayed
under BASE, ADVERSE and SEVERE execution before a decision. None passed every
floor.

| Finalist | Family | Adverse net | PF | DD | Daily ES | Positive quarters | Ruin | Decisive failures |
|---|---|---:|---:|---:|---:|---:|---:|---|
| A-0272 | trend | +16,057.34 | 1.473 | 8,194.13 | 801.56 | 4/8 | 19.1% | DD, ES, chronology, ruin |
| B-1139 | cross-sectional | +13,704.77 | 1.345 | 5,335.55 | 626.13 | 4/8 | 14.7% | DD, ES, chronology, ruin |
| C-1537 | relative value | −243.79 | 0.984 | 4,954.92 | 362.19 | 2/8 | 24.1% | negative economics and stability |

A-0272 is informative but not promotable. Its daily Sharpe was 1.084, yet the
Deflated Sharpe probability after 1,600 trials was only 0.029 and the
seven-day block reality-check p-value was 0.087. A 24-hour shifted control
still earned +10,757.40 USDT, and a random-entry control earned +2,889.92,
showing that much of the result is broad regime exposure rather than precise
timing.

Scaling notional down could reduce DD and ES, but it cannot change 4/8 positive
quarters or eliminate selection dependence. It therefore cannot convert any
finalist into a full floor pass. No least-bad candidate was selected.

## Gate and preserved evidence

- `eligible_count=0`;
- `confirmation_opened=false`;
- no candidate freeze exists;
- the declared 2025-01 through 2026-06 CONFIRMATION block was never acquired or
  inspected;
- B24 VALIDATION/TEST remained structurally unreachable;
- 1,600 registry rows and 20 finalist event/trade ledgers remain external and
  hash-bound by
  [`B32_ARTIFACT_MANIFEST.json`](../evidence/B32_ARTIFACT_MANIFEST.json);
- the compact machine-readable result is
  [`B32_FINAL_RESULT.json`](../evidence/B32_FINAL_RESULT.json).

The economic conclusion is narrow: the tested low-turnover trend and
cross-sectional families produced positive point estimates in 2023–2024, but
not a survivable, chronologically stable product under the preregistered floor.
Relative value was economically negative. No claim is made that all possible
crypto-futures alpha is impossible.
