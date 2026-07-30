---
title: B27.1 Order-Flow Alpha to Demo Sprint
mission_id: B27.1
status: PROPOSED
owner: Claude Code
project: crypto-futures-quant-lab
created: 2026-07-29
priority: economic
---

# B27.1 — ORDER-FLOW ALPHA TO DEMO SPRINT

## 1. Objective

Turn the B27 foundation into the fastest credible path to a working Binance Futures Demo bot driven by real public order-flow data.

This project is not an academic exercise. The priority is to discover, implement, and operate the most profitable and robust bot that can be built with the available data, capital, infrastructure, and exchange constraints.

This mission is successful only if it produces one of these outcomes:

1. a quarter-hour order-flow candidate operating automatically in Binance Futures Demo with positive observed net expectancy so far;
2. a positive shadow candidate that is technically ready but still blocked from Demo for a concrete reason;
3. a collector repaired and a mechanism evaluated honestly, even if alpha is not yet proven;
4. a clear economic NO_PASS showing that this mechanism should be abandoned.

Do not optimize for documentation volume, audit ceremony, or formal completeness. Optimize for economic value, execution quality, operational learning, and speed without sacrificing capital safety.

## 2. Current State to Verify

Verify from primary evidence before editing:

- `main = origin/main = 3ce6fc6`.
- PR #88 is merged.
- B27 foundation exists.
- `profitable_strategy_demonstrated = false`.
- `aggTrade`, `markPrice`, and `forceOrder` were absent from the durable record even though the running build reportedly subscribed to them.
- `bookTicker`, `depth20@100ms`, open interest, and premium index were present.
- B21.3.4 remains the technical runtime baseline.
- B25 and B26 remain economic NO_PASS baselines.
- VALIDATION, TEST, OOS, mainnet, and real money remain closed.

If the repository has advanced beyond this state, use the current primary evidence and document only the material difference.

## 3. Working Principle

Allocate effort approximately as follows:

- 70% signal discovery and economic value;
- 20% execution and realistic costs;
- 10% tests, safety, Git, and minimal durable documentation.

Avoid:

- large audit packages;
- broad inventories unrelated to the mission;
- recursive reviews;
- governance layers;
- duplicate documentation;
- theoretical digressions without an implementation path;
- procedural PRs that do not advance collector, alpha, shadow, or Demo.

## 4. Maximum Practical Autonomy and Reasoning

Before editing code, analyze the economic mechanism critically and choose the highest-value implementation path within this mission.

Do not execute the mission mechanically if a better technical design for the same mechanism becomes evident. You may redesign implementation details while preserving:

- order flow as the economic mechanism;
- a maximum of three candidate variants;
- realistic trading costs;
- intraday operation;
- Binance Futures Demo only;
- one scientific campaign;
- no mainnet or real money.

Work autonomously until reaching a material result. Do not stop for minor ambiguities that can be resolved through:

- repository evidence;
- source inspection;
- official exchange documentation;
- focused public-data probes;
- small deterministic experiments;
- direct implementation tests.

When one path fails:

1. identify the actual cause;
2. preserve the useful finding;
3. try the next permitted variant;
4. do not repeat a refuted approach;
5. do not add complexity merely to rescue a negative result.

Actively challenge your own assumptions, especially:

- timestamps;
- stream parsing;
- feature causality;
- target alignment;
- fill assumptions;
- cost calculations;
- concentration;
- accidental look-ahead;
- selection bias;
- PnL reconciliation.

Do not confuse:

- correlation with alpha;
- gross PnL with net profitability;
- a favorable backtest with a working strategy;
- shadow profitability with live profitability;
- Demo profitability with guaranteed real-money profitability;
- architectural complexity with intelligence.

Priority order:

1. gross edge;
2. net PnL after all costs;
3. stability;
4. executability;
5. drawdown and capital protection;
6. simplicity;
7. documentation.

Do not finish merely because code or documents exist. Finish when there is a material economic result, an operating shadow candidate, a Demo deployment that meets the promotion conditions, or a clear NO_PASS.

## 5. Scope

### 5.1 Fix the Public Collector

Find and fix why these subscribed streams were not persisted:

- `aggTrade`;
- `markPrice`;
- `forceOrder`.

Inspect only the real failure path:

- stream-name construction;
- multiplex subscription;
- parser dispatch;
- schema validation;
- timestamp handling;
- message filtering;
- writer routing;
- segment rotation;
- running-build mismatch;
- process version mismatch;
- durable manifest accounting.

Run a public-data probe long enough to prove that:

- `aggTrade` is continuously recorded;
- `markPrice` is recorded;
- `forceOrder` is recorded when events occur;
- temporary absence of liquidation events is not misclassified as a parser failure;
- exchange and receive timestamps are present;
- reconnect, gap handling, sequence validation, resync, and durable writes continue working.

Do not access credentials or authenticated endpoints.

### 5.2 Build the Smallest Useful Signal

Use the existing B27 contracts, but keep the first model simple and interpretable.

Primary mechanism:

```text
aggressive buy/sell imbalance
relative to available top-of-book/depth liquidity
around UTC quarter-hour boundaries
→ future return centered near four hours
```

Create no more than three fixed candidate variants:

1. signed aggressive-flow imbalance;
2. aggressive-flow divided by available depth;
3. pressure signal conditioned by spread and short-term volatility.

Permitted contextual inputs:

- book imbalance;
- spread;
- short-term realized volatility;
- open-interest change;
- funding or premium state;
- liquidation intensity when available;
- symbol liquidity state.

Do not use:

- mixture-of-experts;
- learned routers;
- competing hazards;
- reinforcement learning;
- transformers;
- deep neural networks;
- massive hyperparameter searches;
- leverage as an economic rescue;
- fabricated maker fills;
- retrospective promotion of E1, H48, structural averaging, or any B25/B26 arm.

### 5.3 Fast Economic Evaluation

Use only data authorized for this mission.

Evaluate separately:

- directional predictive value;
- gross PnL;
- fees;
- spread and slippage;
- funding;
- net PnL;
- profit factor;
- expectancy;
- trade count;
- turnover;
- maximum drawdown;
- long and short legs;
- symbol concentration;
- day concentration;
- stability through time;
- sensitivity to conservative cost assumptions.

Use conservative taker execution initially.

Do not require academic publication-level significance before shadow or Demo. Demo uses no real money and is part of operational learning.

Minimum conditions to promote one candidate into shadow:

- positive net PnL in the available development sample;
- profit factor above 1.05;
- positive results are not entirely explained by one symbol or one day;
- no obvious timestamp leakage;
- a nontrivial number of valid events and trades;
- no major reconciliation error.

These are promotion floors, not tuning targets. Do not optimize parameters specifically to land just above them.

If all three candidates are negative after realistic costs, stop and declare economic NO_PASS.

### 5.4 Shadow Immediately

Once one candidate clears the minimal promotion conditions:

- freeze its formula and thresholds;
- connect it to the live public collector;
- journal LONG/SHORT/FLAT decisions;
- record abstention reasons;
- calculate expected and realized PnL;
- apply realistic costs;
- keep all positions intraday;
- expose a compact operator status command or dashboard;
- run continuously without orders.

Do not wait for a long academic confirmation period before starting shadow.

Use shadow to discover:

- operational drift;
- stale data;
- false positives;
- spread sensitivity;
- long/short asymmetry;
- holding-time mismatch;
- symbol-specific failure;
- PnL reconciliation problems.

### 5.5 Demo Promotion

Promote the frozen shadow candidate to Binance Futures Demo only when:

- the collector is stable;
- signal generation is deterministic;
- no future data is used;
- shadow PnL remains positive after costs over a meaningful operational sample;
- entries, exits, stops, reconciliation, restart recovery, and daily flatness work;
- order sizing respects current exchange filters and the actual Demo balance;
- no unresolved capital-safety bug remains.

Demo constraints:

- Demo only;
- isolated margin;
- one-way mode;
- one simultaneous position initially;
- lowest practical leverage;
- no leverage rescue;
- small fixed risk per trade;
- hard stop;
- mandatory daily flat;
- reduce-only exits;
- kill switch on reconciliation, stale-data, or collector failure.

Do not claim that Demo profit proves live profitability.

### 5.6 Economic Iteration

After shadow or Demo begins, prioritize:

- false-positive reduction;
- better abstention;
- spread-aware entry;
- symbol selection;
- long/short asymmetry;
- holding-time optimization;
- cost reduction;
- drawdown reduction;
- more stable net expectancy.

Do not expand into multiple sleeves during this mission.

## 6. Minimal Non-Negotiable Tests

Only tests that protect money or preserve validity are required:

- subscribed streams are actually persisted;
- exchange and receive timestamps are causal;
- gap or stale data fails closed;
- signal output is deterministic;
- collector and shadow make zero authenticated calls;
- Demo host cannot become mainnet;
- sizing respects exchange filters;
- exits are reduce-only;
- restart recovery works;
- daily flatness works;
- ledger reconciliation works;
- no access to VALIDATION, TEST, or OOS.

Run focal tests first. Run the canonical suite once before merge.

## 7. Compact Deliverables

Keep deliverables compact and operational:

1. collector fix;
2. public-probe evidence;
3. one reproducible signal implementation;
4. comparison of no more than three candidates;
5. concise economic table;
6. selected candidate or NO_PASS;
7. shadow runner and operator command;
8. Demo integration if promotion conditions are met;
9. minimal state update in canonical docs and Obsidian;
10. full Git workflow;
11. exact final status.

Do not create reports that duplicate code, tests, or existing canonical state.

## 8. Git Workflow

Claude Code owns:

- clean synchronized `main`;
- one focal branch;
- incorporation of this mission;
- implementation;
- focal tests;
- one final canonical test run;
- staged diff review;
- commit;
- push;
- PR;
- remote diff review;
- merge;
- branch cleanup;
- synchronized `main`;
- clean working tree.

Avoid multiple procedural PRs unless a real blocker requires isolation.

## 9. Completion Status

Return exactly one:

- `B27_1_DEMO_OPERATING_POSITIVE_SO_FAR`
- `B27_1_SHADOW_POSITIVE_DEMO_BLOCKED`
- `B27_1_COLLECTOR_FIXED_ALPHA_NOT_YET_PROVEN`
- `B27_1_ECONOMIC_NO_PASS`
- `B27_1_BLOCKED`

## 10. Non-Negotiables

- No mainnet.
- No real money.
- No access to sealed VALIDATION, TEST, or OOS.
- No fabricated maker fills.
- No retrospective promotion of B25/B26 winners.
- No profitability guarantees.
- No second campaign.
