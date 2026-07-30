---
title: B27.2 Prospective Order-Flow Shadow to Demo
mission_id: B27.2
status: PROPOSED
owner: Claude Code
project: crypto-futures-quant-lab
created: 2026-07-29
priority: economic
---

# B27.2 — PROSPECTIVE ORDER-FLOW SHADOW TO DEMO

## Objective

Use the repaired collector from B27.1 to accumulate real prospective order-flow observations, run the three frozen candidates in continuous shadow, and promote one candidate to Binance Futures Demo only if it becomes net positive after realistic costs.

This is an economic execution mission, not an audit or documentation campaign.

## Current State

Verify from primary evidence:

- `main = origin/main = 1473d03`.
- PR #89 is merged.
- The collector now persists aggregate trades through the public REST fallback.
- The 8-minute probe recorded 16,313 aggregate trades with zero aggregate-trade ID gaps.
- The first economic pilot used only 100 quarter-hour events from one UTC day.
- All three candidates were net negative after taker costs.
- No candidate was promoted to shadow or Demo.
- `profitable_strategy_demonstrated = false`.
- Mainnet, real money, VALIDATION, TEST, and OOS remain closed.

## Economic Interpretation

The first pilot is not evidence of profitability and is too small to close the mechanism permanently.

It did establish:

- V1 and V3 were clearly unattractive in the pilot.
- V2 had approximately flat gross economics but lost after costs.
- The dominant obstacle was insufficient gross edge relative to approximately 13 bps per trade of conservative cost.
- More real prospective observations are required before deciding whether the mechanism is useful.

Do not reverse signs, retune thresholds, add models, or invent a new candidate based on the pilot.

## Mission

### 1. Restart the Correct Collector

Restart the public collector from current `main`.

Use the existing operational scripts and update any expected commit/build reference required by the collector launcher.

Confirm:

- the running process uses current `main`;
- aggregate trades are being persisted;
- bookTicker and depth remain operational;
- open interest and premium/funding continue;
- clock samples are recorded;
- segment hashes and manifests advance;
- the previous collector process is fully stopped;
- only one writer is active.

Do not access credentials or authenticated endpoints.

### 2. Run the Three Frozen Candidates Prospectively

Run these exact candidates continuously in shadow from the moment the new collector starts:

1. V1 — signed aggressive-flow imbalance;
2. V2 — aggressive flow divided by available depth;
3. V3 — pressure conditioned by spread and short-term volatility.

Do not change their signs, formulas, thresholds, target horizon, event timing, or cost model during the collection window.

For every eligible UTC quarter-hour event, persist:

- candidate ID;
- symbol;
- decision timestamp;
- feature values;
- LONG/SHORT/FLAT;
- entry reference;
- four-hour exit reference;
- gross PnL;
- fees;
- spread/slippage;
- funding;
- net PnL;
- abstention reason;
- data-quality state.

### 3. Minimum Prospective Sample

Continue collection until both conditions are met:

- at least 72 consecutive operational hours; and
- at least 1,000 valid quarter-hour candidate events across the frozen universe.

If gaps prevent 1,000 valid events after 72 hours, continue until 1,000 valid events are available.

Do not stop early because interim results look favorable or unfavorable.

### 4. Compact Live Status

Provide one compact operator command, preferably:

```powershell
python -m b27flow status
```

It should report:

- collector process and build;
- uptime;
- latest persisted event;
- rows by stream;
- data gaps;
- valid quarter-hour events;
- completed four-hour outcomes;
- current net PnL by V1/V2/V3;
- PF by candidate;
- shadow state;
- Demo state;
- next automatic action.

Avoid dashboards or reports that do not help operate the bot.

### 5. Automatic Economic Decision

After the minimum prospective sample is complete, evaluate the frozen candidates once.

A candidate may be promoted only if:

- net PnL is positive after conservative taker costs;
- PF is greater than 1.05;
- at least 100 closed trades exist;
- profitability is not entirely produced by one symbol;
- profitability is not entirely produced by one day;
- there is no timestamp leakage or ledger mismatch;
- the candidate remains positive after removing its best symbol.

Select at most one candidate.

If no candidate passes, declare `B27_2_ECONOMIC_NO_PASS` and stop this mechanism. Do not add complexity to rescue it.

### 6. Demo Promotion

If one candidate passes:

- freeze its formula and thresholds;
- connect only that candidate to the B21.3.4 Demo runtime;
- use Binance Futures Demo only;
- use isolated margin and one-way mode;
- allow one simultaneous position initially;
- use small fixed risk;
- use the lowest practical leverage;
- do not use leverage to rescue returns;
- install a hard stop;
- require reduce-only exits;
- require restart recovery;
- require reconciliation;
- require mandatory daily flat;
- kill the strategy on stale data, collector failure, or reconciliation failure.

Start Demo automatically once all promotion conditions and technical protections pass.

Do not access mainnet or real money.

### 7. Minimal Engineering

Implement only what is needed for:

- reliable prospective collection;
- continuous frozen shadow evaluation;
- compact status;
- automatic promotion decision;
- safe Demo integration if warranted.

Do not create another research framework, governance layer, broad audit, or large documentation package.

## Effort Allocation

- 70% prospective signal economics;
- 20% collector/runtime/Demo integration;
- 10% safety tests, Git, and minimal state updates.

## Minimal Tests

Run only focal tests that protect money or result validity:

- current build is actually running;
- one collector writer only;
- aggregate trades persist;
- shadow formulas are frozen and deterministic;
- no future data;
- outcomes are attributed after the four-hour horizon;
- cost and PnL reconciliation;
- no authenticated calls before Demo promotion;
- Demo host cannot resolve to mainnet;
- exchange sizing filters;
- reduce-only exits;
- restart recovery;
- daily flat;
- kill switch.

Run the canonical suite once before merge.

## Git Workflow

Use one focal branch and one PR unless a real safety blocker requires isolation.

Own:

- branch;
- implementation;
- focal tests;
- final canonical test;
- commit;
- push;
- PR;
- remote diff review;
- merge;
- branch cleanup;
- synchronized `main`;
- clean working tree.

Keep Obsidian and canonical documentation updates minimal:

- collector running;
- prospective sample progress;
- economic result;
- selected candidate or NO_PASS;
- shadow/Demo state;
- next action.

## Final Status

Return exactly one:

- `B27_2_PROSPECTIVE_SHADOW_RUNNING`
- `B27_2_DEMO_OPERATING_POSITIVE_SO_FAR`
- `B27_2_SHADOW_POSITIVE_DEMO_BLOCKED`
- `B27_2_ECONOMIC_NO_PASS`
- `B27_2_BLOCKED`

## Non-Negotiables

- No mainnet.
- No real money.
- No VALIDATION, TEST, or OOS.
- No sign reversal or retuning based on the first pilot.
- No additional candidate.
- No fabricated maker fills.
- No leverage rescue.
- No second mechanism.
- No profitability guarantee.
