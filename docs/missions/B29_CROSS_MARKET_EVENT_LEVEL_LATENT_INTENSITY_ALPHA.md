---
title: B29 Cross-Market Event-Level Latent Intensity Alpha
mission_id: B29
status: COMPLETED
owner: Codex
project: crypto-futures-quant-lab
priority: economic
created: 2026-07-29
updated: 2026-07-29
depends_on:
  - "[[B28_ADVANCED_MATHEMATICAL_ALPHA_DISCOVERY_TO_SHADOW]]"
  - "[[B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR]]"
related:
  - "[[CURRENT_PROJECT_STATE]]"
  - "[[RESEARCH_INDEX]]"
  - "[[NO_PASS_REGISTRY]]"
evidence:
  - "docs/evidence/B28_HISTORICAL_RESULT.json"
  - "Binance official public spot and USD-M futures market-data archives"
  - "current public B27 collector, read-only"
next_action: Build one deep event-level spot-perpetual latent-intensity mechanism and promote it only if it produces robust positive net economics.
tags:
  - mission
  - codex
  - alpha
  - event-level
  - microstructure
  - hawkes
  - state-space
  - cross-market
  - optimal-stopping
  - economic
---

# B29 — CROSS-MARKET EVENT-LEVEL LATENT INTENSITY ALPHA

## 1. Purpose

Develop one mathematically deep, economically coherent intraday alpha mechanism from event-level crypto market data and carry it from historical development to an independent shadow process if, and only if, it demonstrates positive net economics after realistic costs.

B29 must not repeat B28's mistake of implementing several large mathematical families superficially. This mission has one mechanism:

> A shock in spot or external aggressive order flow, conditioned on spot-perpetual basis, liquidity, positioning, and latent market state, may precede an incomplete adjustment in the perpetual contract that can be monetized over an intraday holding interval.

The mechanism is represented by one integrated architecture:

```text
event-level spot/perpetual trades
+ optional external-venue events
→ marked cross-exciting intensity state
→ robust latent price/liquidity/basis state
→ online structural-break probability
→ posterior distribution of executable return
→ cost-aware LONG / SHORT / FLAT
→ adaptive exit between 2 and 8 hours
```

The primary economic horizon remains approximately four hours. The exit layer may choose an earlier or later close inside the fixed 2–8 hour intraday envelope only when the posterior continuation value justifies it.

The objective is not to demonstrate sophisticated mathematics. The objective is positive net PnL with a mechanism that is causal, explainable, executable, and suitable for live shadow and later Binance Futures Demo.

## 2. Assignment and autonomy

Codex is the primary scientific constructor for B29.

Codex owns:

- mathematical formulation;
- event-data engineering;
- model implementation;
- estimation;
- economic experimentation;
- ablation;
- cost-aware decision design;
- independent shadow integration;
- Git workflow.

Do not behave as an auditor. Necessary checks are embedded controls serving economic correctness.

Do not stop after creating infrastructure, fitting a model, or obtaining statistically interesting parameters. Continue until one of these outcomes is reached:

1. a historically net-positive candidate is frozen and running in independent shadow;
2. the integrated mechanism receives a clear economic NO_PASS;
3. a genuine external data blocker prevents the mechanism from being evaluated.

## 3. Protect B27.2R

B27.2R remains a live prospective campaign.

Do not modify or stop:

- its collector;
- its shadow;
- its epoch;
- its frozen V1/V2/V3 candidates;
- its journal, snapshots, ledger, locks, or process scripts;
- the original runtime checkout at `C:\Users\israe\OneDrive\Escritorio\Trading`.

The original runtime checkout may remain behind `origin/main` while B27.2R is active.

B29 must use a separate worktree:

```text
C:\Users\israe\OneDrive\Escritorio\Trading_B29
```

Create the focal branch from current `origin/main`, not from the deliberately pinned local runtime `main`:

```text
b29/cross-market-event-level-latent-intensity
```

B29 state, processes, logs, ledgers, frozen artifacts, and commands must be independent from B27.2R.

The B27 public collector may be read non-destructively only for live shadow inputs. Its prospective outcomes may not be used for B29 model selection.

## 4. Economic hypothesis

The candidate mechanism must test all parts of the following chain:

1. aggressive spot and perpetual trades do not always arrive symmetrically;
2. large or clustered events can alter future trade intensity;
3. spot may lead perpetual price discovery during some states;
4. perpetual flow may dominate during leverage-driven or liquidation states;
5. basis, premium, funding, open interest, and liquidity determine whether the shock is informative or temporary;
6. a latent-state model can distinguish continuation from exhaustion;
7. the opportunity is tradable only when expected movement exceeds fees, spread, slippage, impact, and funding by a material margin.

A result that is profitable solely from funding, static market drift, one symbol, one month, or one extreme event is not sufficient.

## 5. Data design

### 5.1 Historical development data

Use official public historical data to accelerate development.

Primary historical markets:

- Binance Spot;
- Binance USD-M perpetual futures.

Primary symbols:

- BTCUSDT;
- ETHUSDT;
- SOLUSDT;
- BNBUSDT.

Start with BTCUSDT and ETHUSDT for the deepest event-level formulation. Add SOLUSDT and BNBUSDT only after the pipeline is economically and computationally stable.

Required historical inputs where actually available:

- aggregate trades or trades with event timestamps;
- aggressor side;
- price;
- quantity/notional;
- spot and perpetual prices;
- mark/index/premium;
- funding;
- open interest or public positioning metrics;
- top-of-book or depth data if an official historical source is already available.

Do not fabricate historical order-book states from candles.

Historical event timestamps must be normalized without destroying native resolution. Preserve microsecond timestamps when provided and millisecond timestamps otherwise.

### 5.2 External venue

Select at most one external venue for prospective cross-venue confirmation:

- Bybit; or
- OKX.

Choose based on public feed quality, timestamp semantics, sequence handling, symbol comparability, and practical accessibility from the current environment.

External-venue data are optional for historical fitting if no trustworthy official event archive is available. They are required only as a prospective shadow feature if the Binance spot-perpetual core already demonstrates historical economic value.

Do not block the entire campaign on building years of cross-venue history.

### 5.3 Data period

Use only authorized development history.

Do not access sealed VALIDATION, TEST, or OOS.

Prefer multiple market regimes and several years where event archives make this computationally feasible. If full-resolution history is too large, use a deterministic regime-balanced sample of complete UTC days, declared before fitting and covering:

- high and low volatility;
- bullish, bearish, and sideways periods;
- high and low funding;
- stress events;
- ordinary periods.

Do not select days based on model profitability.

### 5.4 Synchronization

Create a causal event clock.

Requirements:

- preserve exchange timestamps and receive timestamps separately;
- normalize spot and perpetual instruments without assuming simultaneous arrival;
- never forward-fill information across its publication time;
- distinguish event time from processing time;
- quantify timestamp resolution and collision behavior;
- use deterministic tie-breaking when events share a timestamp;
- model lead-lag only beyond the known timestamp uncertainty and publication latency.

## 6. Integrated mathematical architecture

Build one integrated model with three layers. These are not three independent campaigns.

### 6.1 Layer A — Marked cross-exciting event intensities

Represent at minimum four event dimensions:

- spot aggressive buy;
- spot aggressive sell;
- perpetual aggressive buy;
- perpetual aggressive sell.

A valid principal specification is a marked multivariate Hawkes process with stable exponential or low-rank kernels:

\[
\lambda_i(t)
=
\mu_i(z_t)
+
\sum_j
\sum_{t_k^{(j)}<t}
\alpha_{ij}(m_k)
\beta_{ij}
e^{-\beta_{ij}(t-t_k^{(j)})}.
\]

Marks should be economically meaningful and compact, such as:

- log notional;
- notional quantile;
- immediate signed price impact;
- spot/perpetual market;
- volatility state.

Requirements:

- estimate self-excitation and cross-excitation;
- enforce or diagnose stability through the branching matrix spectral radius;
- distinguish baseline intensity from event-driven excitation;
- produce expected buy/sell intensity over fixed forward intervals;
- produce spot-to-perpetual and perpetual-to-spot excitation summaries;
- avoid an unrestricted full parameter explosion;
- use regularization, low rank, shared decay, or structured sparsity when necessary;
- fit causally through rolling, expanding, or regime-segmented estimation.

Permitted alternatives inside the same layer, only if justified by fit or stability:

- nonlinear Hawkes;
- mutually correcting process;
- discretized point-process likelihood with resolution correction;
- neural point process only after a transparent marked Hawkes baseline is materially inadequate and sufficient data exist.

Do not call a count regression on 15-minute bars a Hawkes model.

### 6.2 Layer B — Robust latent cross-market state

Estimate a compact latent state \(z_t\) representing:

- common efficient-price pressure;
- spot-perpetual basis dislocation;
- liquidity or adverse-selection state;
- leveraged positioning/crowding;
- volatility;
- regime stability.

Use event-intensity outputs from Layer A as measurements or exogenous state inputs.

Principal approaches may include:

- robust dynamic linear model;
- Student-t Kalman filter;
- switching state-space model;
- Rao-Blackwellized particle filter;
- nonlinear filter only if linear-Gaussian assumptions demonstrably fail.

Requirements:

- state updates must be causal;
- observation noise must tolerate heavy tails and outliers;
- state uncertainty must be explicit;
- basis and common-price components must be identifiable enough to interpret;
- filtered state must be available online;
- smoothing with future observations is forbidden for trading decisions.

### 6.3 Layer C — Online structural-break state

Add one causal structural-break mechanism to prevent the model from trusting stale dynamics.

Permitted approaches:

- Bayesian online change-point detection;
- generalized likelihood-ratio detector;
- sequential score/CUSUM on model residuals;
- hazard-based regime-duration model.

The break probability may:

- increase uncertainty;
- reset selected latent-state covariance;
- shorten effective memory;
- force FLAT;
- reduce position risk.

It must not become a learned router selecting among unrelated strategies.

## 7. Prediction target

The model must produce a full decision-relevant distribution, not only a point forecast.

For each eligible decision time, estimate at least:

- expected executable return;
- probability gross return exceeds baseline round-trip cost;
- probability net return is positive;
- lower downside quantile;
- expected adverse excursion;
- uncertainty or posterior dispersion.

Primary target:

```text
perpetual executable return centered near four hours
```

Auxiliary fixed endpoints:

- two hours;
- eight hours.

Use the auxiliary horizons to characterize decay and support the stopping decision. Do not select the best horizon retrospectively per trade.

## 8. Decision and abstention

Create a Bayesian or distributional economic decision rule.

A trade may be opened only when all are true:

- expected net value is positive by a material buffer;
- probability of covering costs exceeds a fixed development threshold;
- downside quantile is compatible with risk;
- change-point probability is below its abstention boundary;
- market data are current;
- position can close before mandatory daily flat.

LONG and SHORT must be symmetric in formulation, though the fitted model may reveal economically justified asymmetry.

FLAT is the default when evidence is insufficient.

Do not maximize trade count.

## 9. Adaptive 2–8 hour exit

Only after the entry signal demonstrates gross edge, add an adaptive exit inside the fixed intraday envelope.

The exit layer must compare:

- immediate liquidation value;
- expected continuation value;
- remaining cost/funding exposure;
- downside risk;
- time until daily flat.

A valid formulation may use:

- approximate Snell-envelope dynamic programming;
- posterior-value thresholding;
- a compact Markov decision rule derived from the latent state.

Do not use unrestricted reinforcement learning.

The exit rule must be trained or derived only from information available before each decision and must not transform a negative-entry mechanism into an apparent PASS through overfitting.

Compare against fixed 2h, 4h, and 8h exits.

## 10. Deep but bounded experimentation

B29 must go deep within the integrated mechanism.

Required economic ablations:

1. raw spot-perpetual flow baseline;
2. Layer A intensity state;
3. Layer A + Layer B latent state;
4. complete Layers A + B + C;
5. complete model with fixed 4h exit;
6. complete model with adaptive 2–8h exit, only if prior stages have gross edge.

These are ablations of one architecture, not separate model families.

For every ablation, identify:

- what information it adds;
- whether gross edge changes;
- whether trade selectivity improves;
- whether costs are covered;
- whether drawdown improves;
- whether runtime remains feasible.

Do not perform a massive hyperparameter sweep. Use mathematically justified parameterizations, profile likelihood, regularized estimation, and small bounded sensitivity analysis.

Continue working beyond the first quick implementation. A thirty-minute prototype is not a deep evaluation of this mission.

## 11. Chronological economic development

Use chronological rolling or expanding predictions.

Requirements:

- parameters at time \(t\) use only data available before \(t\);
- overlapping 2h/4h/8h labels are handled causally;
- no random train/test shuffle;
- no future normalization;
- no future regime label;
- no use of B27.2R outcomes;
- no sealed partition access.

This is an embedded economic backtest, not a separate validation campaign.

## 12. Cost and execution model

Evaluate from the beginning with:

- taker fee on entry and exit;
- observed or conservative spread;
- slippage;
- impact allowance;
- funding;
- mandatory intraday flat;
- no leverage rescue.

Report both:

- gross economics;
- baseline net economics;
- adverse-cost net economics.

Maker execution may be studied only after the taker model shows positive gross edge and a realistic path to positive net value.

## 13. Economic acceptance

A candidate may be frozen for independent shadow only if:

- baseline net PnL is positive;
- adverse-cost net PnL is positive;
- gross PnL is positive and materially larger than costs;
- profit factor exceeds 1;
- expectancy is positive;
- the result spans multiple UTC days and regimes;
- it is not entirely dependent on one symbol;
- removing the best symbol does not erase the whole result;
- removing the best month or regime does not erase the whole result;
- drawdown is compatible with approximately 250 USDT starting capital;
- online computation fits comfortably inside the decision cadence;
- the model has deterministic restart-safe state.

Do not tune specifically to barely cross these floors.

If the complete integrated mechanism cannot pass, return `B29_ECONOMIC_NO_PASS`.

## 14. Independent live shadow

If one candidate passes, freeze:

- data inputs;
- event definitions;
- marks;
- intensity specification;
- latent-state specification;
- break detector;
- prediction rule;
- entry rule;
- exit rule;
- universe;
- costs;
- hashes and versions.

Start an independent B29 shadow process.

It must not share B27.2R's authoritative state.

Provide:

```powershell
python -m b29alpha status
```

The status must focus on operation and economics:

- model/freeze hash;
- process state;
- last event;
- latent state;
- break probability;
- LONG/SHORT/FLAT;
- closed trades;
- gross PnL;
- net PnL;
- PF;
- drawdown;
- data health;
- next action.

Use the existing Binance public collector read-only where compatible. Add a separate public spot or external-venue collector only when required by the frozen model.

## 15. Demo path

Do not place orders without explicit human authorization.

A B29 candidate may become eligible for Binance Futures Demo only after:

- historical economic acceptance;
- independent shadow remains net positive;
- multiple UTC days and a nontrivial number of outcomes exist;
- state, PnL, and process operation reconcile;
- the existing safe Demo runtime can consume the frozen signal.

Demo constraints remain:

- Binance Futures Demo only;
- no mainnet;
- no real money;
- isolated margin;
- one-way mode;
- one simultaneous position initially;
- small fixed risk;
- lowest practical leverage;
- no leverage rescue;
- hard stop;
- reduce-only exits;
- mandatory daily flat;
- restart recovery;
- kill switch on stale data or state failure.

## 16. Minimal controls

Only controls necessary to protect economic truth or capital are required:

- causal event ordering;
- no obvious leakage;
- realistic costs;
- chronological fitting;
- deterministic state;
- PnL reconciliation;
- process isolation from B27.2R;
- no credentials before human authorization;
- no mainnet;
- no sealed data;
- clean Git.

Do not create:

- an audit campaign;
- a requirement-test matrix;
- a general framework;
- a broad literature report;
- duplicate Obsidian notes;
- multiple procedural PRs.

## 17. Compact deliverables

Deliver only economically useful artifacts:

1. exact historical datasets and periods used;
2. one concise mathematical specification;
3. code for the integrated model;
4. ablation economics;
5. final economic table;
6. selected candidate or NO_PASS;
7. frozen artifact if selected;
8. independent shadow and status command if selected;
9. one concise canonical/Obsidian state update;
10. Git commit, PR, merge, branch cleanup, and final state.

## 18. Git workflow

Codex owns the complete workflow in the B29 worktree.

Requirements:

- fetch current `origin/main`;
- create B29 worktree and branch from `origin/main`;
- leave the B27.2R runtime checkout untouched;
- incorporate this mission;
- implement;
- run focal economic and operational tests;
- run one canonical suite before merge;
- review staged and remote diffs;
- commit;
- push;
- PR;
- merge;
- delete branch;
- leave the B29 worktree clean;
- do not update the pinned B27.2R runtime checkout.

Use one PR unless a genuine external blocker makes separation unavoidable.

## 19. Effort allocation

Approximate allocation:

- 80% event-level model and economic experimentation;
- 12% shadow integration;
- 8% focal safety, tests, Git, and minimal documentation.

## 20. Final states

Return exactly one:

- `B29_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY`
- `B29_CANDIDATE_POSITIVE_SHADOW_BLOCKED`
- `B29_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION`
- `B29_ECONOMIC_NO_PASS`
- `B29_BLOCKED_BY_EVENT_DATA`

## 21. Non-negotiables

- One integrated mechanism, developed deeply.
- No shallow model zoo.
- No thirty-minute declaration that an entire mathematical field failed.
- No retuning B27.2R or B28.
- No mainnet.
- No real money.
- No credentials without explicit human authorization.
- No sealed VALIDATION, TEST, or OOS.
- No leverage rescue.
- No profitability guarantee.

## 22. Terminal result

B29 processed 280,466,704 official native aggTrades across 42
regime-balanced UTC days for BTCUSDT and ETHUSDT. The integrated
Hawkes→Student-t state→CUSUM mechanism produced positive aggregate economics,
but no exit formulation satisfied every predeclared stability floor.

The final causal adaptive 2–8h rule closed 32 trades with gross
+12.079099 USDT, net +7.886958, adverse-cost net +6.845870, PF 1.784569 and
maximum drawdown 2.724794. Its ETH contribution was +11.785134 while BTC was
−3.898176, so removing the best symbol erased the result. The fixed 8h
benchmark was positive for both symbols and after removing the best month,
but closed only 27 trades versus the predeclared minimum 30.

No threshold, sample floor or concentration rule was relaxed. No candidate
was frozen, no B29 shadow was started and Demo remains blocked. Full external
evidence is under the isolated B29 data root; the compact tracked authority is
[`../evidence/B29_HISTORICAL_RESULT.json`](../evidence/B29_HISTORICAL_RESULT.json).

Terminal state: `B29_ECONOMIC_NO_PASS`.
