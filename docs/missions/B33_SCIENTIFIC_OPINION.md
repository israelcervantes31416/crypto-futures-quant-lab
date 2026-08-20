---
title: B33 scientific and economic opinion
mission_id: B33
status: PREREGISTERED_BEFORE_DEVELOPMENT
authority: derived from B33 mandate
created: 2026-07-31
---

# B33 — independent opinion before any search

## Which actor transfers PnL, and why it cannot stop

The only mechanically inelastic participant in a perpetual futures market is a
levered position being reduced under margin pressure. That participant does not
optimise price: the margin engine closes at whatever is quoted. Whoever absorbs
that flow is paid for supplying immediacy. Every other candidate counterparty in
B1–B32 was discretionary and could simply wait, which is why price-only
mechanisms kept failing on cost.

## The variable that is genuinely orthogonal to OHLCV

Price says where trades happened; volume says how much. Neither says whether a
trade **created** or **destroyed** risk. Only open interest does. Two bars with
identical return and identical volume have opposite economic meaning:

| price | open interest | economic reading | prior |
|---|---|---|---|
| up | up | new longs initiating | informational, continuation-prone |
| up | down | short covering, forced buying | mechanical, exhaustion-prone |
| down | up | new shorts initiating | informational, continuation-prone |
| down | down | long liquidation, forced selling | mechanical, exhaustion-prone |

This decomposition is unavailable to every B1–B32 price engine. B26 and B28 read
`sum_open_interest` as one auxiliary feature inside a regime router and a Hawkes
model; neither made the initiation-versus-unwind distinction the economic object,
and neither used the crowding observables at all. The four positioning ratios in
the official metrics archive — global long/short account ratio, top-trader
account ratio, top-trader position ratio and 5-minute taker buy/sell volume ratio
— have never been read by any module in this repository.

Funding is the second orthogonal quantity: it is a dated, exactly-known cash
flow, the only carry obtainable without a spot leg, and it is the observable
price of holding the crowded side.

## Natural horizon

The mechanism lives as long as the unwind does: tens of minutes to a few hours,
with funding-driven crowding unwinds extending to a few days. This is deliberately
between the 1-minute microstructure of B22/B27/B28 and the 4-hour multi-day trend
of B32. Both neighbours failed for opposite reasons — one had no gross edge above
cost, the other had no chronological stability.

## What probably destroys it

Cost. Taker round trip on USD-M is about 11–13 bps once adverse fees, half-spread
and slippage are counted, against a median hourly BTC range near 25–40 bps. The
conditional mean move must therefore be a large fraction of the horizon's own
volatility. This forces extreme selectivity: a few events per symbol-month, never
continuous exposure. B31 already established that cost against excursion, not
signal quality, is the binding wall.

Second, classification error. Open interest is sampled every five minutes and is
a net quantity; it cannot separate one large liquidation from many small
voluntary closes. The states are proxies and are treated as proxies.

## Indispensable data

Official Binance Vision futures archives only, checksum-verified: USD-M 5-minute
klines with taker-buy split, the 5-minute metrics archive (open interest and the
four positioning ratios), exact settled funding events, premium index and mark
price. No spot, no credentials, no reconstruction of anything unobserved.

Verified before search and recorded in the data gate: USD-M liquidation history
does not exist on the public archive, and USD-M best bid/ask exists only for
2023-05-16 to 2024-03-30. Therefore liquidations are never fabricated, queue
position is never inferred, and **execution is taker-only**.

## Falsification

Preregistered, and binding:

1. If ablating open interest, positioning and funding from the identical engine
   does not degrade its economics versus the OHLCV-only control, the new
   information is worthless and B33 is `NO_PASS`.
2. If the positioning-state event studies show no gross edge clearly above the
   execution-model error, the family dies before any model is trained.
3. If no frozen finalist clears every immutable selection floor under adverse
   costs, CONFIRMATION is never opened.

## Family budget

- **Family B — positioning, open interest and forced flow.** Primary. The
  initiation-versus-unwind decomposition is the economic object.
- **Family C — funding, premium and crowding unwind.** Secondary. Carry as a
  dated cash flow, executed only with futures. B7-C03 tested a post-funding
  unwind on eighteen days and failed its train screen; that is not evidence over
  fifty-five months, but it is a warning that the naive version is weak.
- **Family A — aggressor flow and liquidity.** Diagnostic budget only, folded
  into B and C as conditioning and ablation variables. B22, B27 and B28 already
  established that this venue's aggressor microstructure has no gross edge above
  cost, and the book data cannot justify maker fills.

The machine-readable preregistration is
[`configs/track_b/b33_flow_positioning_v1.json`](../../configs/track_b/b33_flow_positioning_v1.json).
