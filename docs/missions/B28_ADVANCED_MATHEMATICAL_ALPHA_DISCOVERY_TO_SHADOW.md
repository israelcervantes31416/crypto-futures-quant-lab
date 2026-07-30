---
title: B28 Advanced Mathematical Alpha Discovery to Shadow
mission_id: B28
status: COMPLETED
owner: Codex
project: crypto-futures-quant-lab
priority: economic
created: 2026-07-29
updated: 2026-07-30
depends_on:
  - "[[B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR]]"
related:
  - "[[CURRENT_PROJECT_STATE]]"
  - "[[RESEARCH_INDEX]]"
  - "[[B25_B26_ECONOMIC_ATTRIBUTION]]"
evidence:
  - "existing public historical market data"
  - "existing 15-minute multi-asset datasets"
  - "current public collector data"
next_action: No candidate passed; do not start shadow or Demo without a new USER-authorized economic mission.
tags:
  - mission
  - trading
  - alpha
  - stochastic-processes
  - state-space
  - lead-lag
  - machine-learning
  - economic
---

# B28 — ADVANCED MATHEMATICAL ALPHA DISCOVERY TO SHADOW

**Terminal result:** `B28_ECONOMIC_NO_PASS`. H failed gross edge despite
favorable funding attribution; S had negligible gross expectancy relative to
costs; L failed gross, net and drawdown. No candidate was frozen, and no B28
shadow or Demo process was started. Compact evidence:
[`../evidence/B28_HISTORICAL_RESULT.json`](../evidence/B28_HISTORICAL_RESULT.json).

## 1. Objective

Discover, implement, and operate at least one intraday crypto-futures alpha candidate with positive net economics after realistic costs.

This mission must use advanced applied mathematics where it has a clear economic purpose. It must not become a literature review, model zoo, audit campaign, governance exercise, or documentation project.

The required path is:

```text
economic mechanism
→ historical development data
→ advanced model
→ gross edge
→ realistic costs
→ net PnL
→ independent shadow
→ Binance Futures Demo if the operational evidence supports promotion
```

The primary horizon is approximately four hours. Fixed auxiliary horizons of two and eight hours may be used to understand timing and improve abstention. Positions must remain intraday and flat before the UTC day boundary.

## 2. Economic success condition

B28 succeeds only if it produces one candidate that:

- has positive gross edge;
- remains net positive after realistic taker costs;
- is not profitable only because of one symbol or one short period;
- has a tolerable drawdown relative to its return;
- produces deterministic LONG/SHORT/FLAT decisions;
- can be evaluated online with available public data;
- is deployed to a separate live shadow process;
- may progress to Binance Futures Demo when the mission's economic and operational conditions are met.

If none of the authorized model families produces positive net economics, stop and return economic NO_PASS. Do not create a new framework or add complexity to manufacture a PASS.

## 3. Protect the running B27.2R campaign

B27.2R is already running prospectively from a clean immutable epoch.

Do not:

- modify its frozen V1/V2/V3 candidates;
- modify its epoch, journal, snapshots, ledger, collector root, shadow root, or process scripts;
- stop its collector or shadow unless an actual process failure is detected;
- reuse its prospective outcomes for B28 model tuning;
- access its terminal decision before its frozen sample completes.

B28 must run from a separate Git worktree and use separate state, logs, ledgers, process names, paths, and operator commands.

The current collector's public market data may be read non-destructively. B28 may also obtain additional public historical data without credentials.

## 4. Worktree requirement

Create and use a separate worktree, preferably:

```text
C:\Users\israe\OneDrive\Escritorio\Trading_B28
```

Use one focal branch:

```text
b28/advanced-mathematical-alpha-discovery
```

The original repository at:

```text
C:\Users\israe\OneDrive\Escritorio\Trading
```

must remain on synchronized `main` so B27.2R continues running from an unchanged codebase.

Move this mission into the worktree and incorporate it in the B28 branch.

## 5. Data strategy: use history to accelerate

Do not wait for B27.2R's prospective sample before developing B28.

Use existing authorized historical development data first:

- existing 15-minute multi-asset bars;
- existing funding, premium, open-interest, and cross-asset data;
- existing public microstructure segments;
- official public historical aggregate trades when required;
- current public collector data only as online input or post-freeze shadow evidence.

No credentials are authorized for data acquisition.

Do not access sealed VALIDATION, TEST, or OOS partitions.

If historical event data are insufficient for one family, obtain the smallest practical official public dataset needed to test the mechanism. Do not launch a general data-collection project.

## 6. Fixed target and execution semantics

Primary economic target:

```text
net executable return over approximately four hours
```

Auxiliary fixed horizons:

- two hours;
- eight hours.

The model should estimate one or more of:

- expected gross return;
- probability that gross return exceeds estimated round-trip cost;
- downside quantiles;
- expected adverse excursion;
- probability of LONG, SHORT, or abstention.

Execution assumptions during discovery:

- conservative taker entry and exit;
- observed spread where available;
- explicit fees;
- conservative slippage;
- impact allowance;
- funding when applicable;
- mandatory intraday flat;
- no leverage rescue.

Do not spend effort on maker optimization until a candidate demonstrates sufficient gross edge.

## 7. Authorized model families

Build exactly three serious candidate families. Each family should have one principal implementation and one simple internal baseline only when needed for attribution.

Do not create dozens of variants or a broad hyperparameter sweep.

### 7.1 Family H — Marked multivariate Hawkes order-flow state

Economic hypothesis:

Aggressive trades cluster and excite future activity asymmetrically. The difference between expected buy and sell event intensity may distinguish informative continuation, exhaustion, and toxic flow better than a static volume imbalance.

Model at least:

- aggressive buy events;
- aggressive sell events;
- event notional or size marks;
- optional volatility or spread state as exogenous context;
- cross-excitation between buy and sell intensity.

Permitted implementations:

- exponential-kernel multivariate Hawkes;
- marked Hawkes with a small fixed mark representation;
- stable regularized estimation;
- rolling or expanding causal estimation.

Required outputs:

- buy intensity;
- sell intensity;
- intensity imbalance;
- branching or excitation summary;
- expected near-future order-flow imbalance;
- uncertainty or model-fit state sufficient for abstention.

Avoid excessive kernel families. Prefer a stable model that can run online.

### 7.2 Family S — Robust state-space pressure with online change points

Economic hypothesis:

Observed returns, flow, liquidity, funding, and open interest are noisy measurements of latent pressure, volatility, crowding, and regime. A causal latent-state model may filter noise and abstain around structural breaks.

Model a compact latent state containing only economically useful components such as:

- directional pressure;
- liquidity state;
- volatility state;
- crowding or positioning pressure;
- regime stability.

Permitted implementations:

- robust Kalman filter;
- dynamic linear model;
- heavy-tailed observation noise;
- time-varying process variance;
- Bayesian online change-point detection or an equivalent causal detector.

Required outputs:

- filtered latent pressure;
- filtered uncertainty;
- change-point probability;
- regime age;
- LONG/SHORT/FLAT score;
- abstention during unstable transitions.

Do not recreate the harmful learned router from B26. Regime information should filter or scale a signal, not act as an unconstrained strategy selector.

### 7.3 Family L — Cross-asset lead-lag distributional model

Economic hypothesis:

Information does not arrive simultaneously across BTC, ETH, SOL, BNB, and the broader liquid universe. Relative flow, returns, volatility, open interest, and premium may predict delayed reactions in other instruments.

Use a compact multivariate representation containing economically interpretable features such as:

- lagged returns;
- relative momentum and reversal;
- cross-sectional residual returns;
- volatility shocks;
- funding or premium changes;
- open-interest changes;
- BTC or market-factor innovations;
- flow shocks when available.

Permitted implementations:

- sparse dynamic regression;
- regularized VAR or dynamic factor model;
- local or rolling lead-lag coefficients;
- distributional linear or nonlinear tabular prediction;
- quantile or expectile prediction;
- adaptive conformal abstention applied to the predictive distribution.

Required outputs:

- expected return;
- probability of covering round-trip cost;
- downside quantile;
- uncertainty or conformity score;
- LONG/SHORT/FLAT decision.

Do not use graph neural networks or transformers unless the available sample and a strong simpler baseline clearly justify them within this same family. Complexity requires an economic gain, not novelty.

## 8. Development procedure

Use a fixed, causal chronological development procedure inside authorized historical data.

The purpose is economic selection, not a separate validation campaign.

Requirements:

- fit only on observations available before each prediction;
- use rolling or expanding estimation;
- prevent overlapping-target leakage;
- keep the primary model and a small fixed parameter set;
- record every tried economic candidate;
- do not tune until a threshold is barely crossed;
- do not select using B27.2R prospective outcomes;
- do not use sealed partitions.

For each family, perform a rapid kill-or-continue decision.

Kill a family when:

- gross edge is absent;
- costs dominate by a wide margin;
- performance is produced by one symbol or one short interval;
- the online implementation is impractical;
- the model is unstable or non-identifiable.

Do not spend the entire mission rescuing a failed family.

## 9. Economic comparison

Produce one compact comparison containing at least:

- candidate family;
- symbols;
- time span;
- closed trades;
- LONG/SHORT/FLAT counts;
- gross PnL;
- fees;
- spread/slippage;
- impact;
- funding;
- net PnL;
- profit factor;
- expectancy;
- turnover;
- maximum drawdown;
- return-to-drawdown;
- best and worst period;
- net PnL without the best symbol;
- net PnL under a conservative adverse-cost scenario;
- runtime and data requirements.

The main ranking criterion is robust net economic value, not predictive accuracy.

A high IC, likelihood, AUC, or calibration score does not compensate for negative net PnL.

## 10. Candidate selection

Select at most one candidate across the three families.

A candidate is eligible for independent shadow only if:

- net PnL is positive after baseline costs;
- net PnL remains positive under a reasonable adverse-cost scenario;
- profit factor is greater than 1;
- the result is not entirely dependent on one symbol or one short period;
- removing the best symbol does not destroy the entire economic result;
- drawdown is compatible with the available capital;
- the signal is causal and computable online;
- the implementation is deterministic and restart-safe.

These are economic floors, not parameter-tuning targets.

If no candidate passes, return `B28_ECONOMIC_NO_PASS`.

## 11. Independent B28 shadow

If one candidate passes, freeze:

- formula;
- model specification;
- fitted-state update rule;
- feature definitions;
- thresholds;
- universe;
- horizon;
- cost model;
- version/hash.

Start a separate B28 shadow process without touching B27.2R.

Persist:

- market event;
- model state;
- predictive distribution;
- LONG/SHORT/FLAT;
- abstention reason;
- entry and exit references;
- gross and net PnL;
- costs;
- model uncertainty;
- process heartbeat;
- reconciliation state.

Provide a compact command:

```powershell
python -m b28alpha status
```

The command must show:

- active family and hash;
- process state;
- latest event;
- decisions;
- closed outcomes;
- gross PnL;
- net PnL;
- PF;
- drawdown;
- uncertainty;
- data health;
- Demo eligibility;
- next action.

## 12. Demo promotion

Binance Futures Demo may be used only if the selected B28 candidate:

- remains net positive in independent shadow;
- has enough closed outcomes to reject a trivial lucky sample;
- operates across more than one UTC day;
- has no unresolved accounting or process failure;
- uses the existing safe runtime;
- respects current exchange filters and Demo balance;
- receives explicit human authorization for credentials and order transmission.

Demo constraints:

- Demo only;
- isolated margin;
- one-way mode;
- one simultaneous position initially;
- small fixed risk;
- lowest practical leverage;
- no leverage rescue;
- hard stop;
- reduce-only exits;
- restart recovery;
- mandatory daily flat;
- kill switch on stale data, model failure, collector failure, or reconciliation failure.

Do not claim that Demo profitability guarantees live profitability.

## 13. Minimal controls only

Controls must remain embedded and focal.

Required:

- no obvious future leakage;
- chronological fitting;
- realistic costs;
- deterministic output;
- restart-safe state;
- PnL reconciliation;
- separate process/state from B27.2R;
- no mainnet;
- no real money;
- no sealed data access;
- clean Git.

Do not create a separate audit package, requirement matrix, governance campaign, or documentation hierarchy.

## 14. Deliverables

Keep deliverables compact and economically useful:

1. historical data actually used;
2. exact definitions of H, S, and L;
3. implementation;
4. compact economic comparison;
5. killed families and economic reason;
6. selected candidate or NO_PASS;
7. frozen candidate artifact if selected;
8. independent shadow runner;
9. status command;
10. Demo state;
11. minimal canonical and Obsidian state update;
12. commit, PR, merge, branch cleanup, synchronized main, and clean worktree.

## 15. Git workflow

Codex owns the full workflow inside the separate worktree:

- create or verify the focal branch;
- move and incorporate this mission into the branch;
- implement;
- run focal economic and operational tests;
- run the canonical suite once before merge;
- inspect the staged and remote diff;
- commit;
- push;
- create PR;
- review PR;
- merge;
- delete the focal branch;
- preserve the original B27.2R runtime repository;
- leave both repositories in an understandable clean state.

Do not merge partial infrastructure without an economic result unless a genuine external data blocker prevents the experiment.

## 16. Effort allocation

Allocate effort approximately:

- 75% model, signal, and economic experimentation;
- 15% online shadow integration;
- 10% focal safety, tests, Git, and minimal documentation.

## 17. Final status

Return exactly one:

- `B28_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY`
- `B28_DEMO_OPERATING_POSITIVE_SO_FAR`
- `B28_CANDIDATE_POSITIVE_SHADOW_BLOCKED`
- `B28_ECONOMIC_NO_PASS`
- `B28_BLOCKED`

## 18. Non-negotiables

- Do not touch the running B27.2R campaign.
- No new audit mission.
- No general literature review.
- No model zoo.
- No retrospective promotion from B25 or B26.
- No mainnet.
- No real money.
- No credentials without explicit human authorization.
- No sealed VALIDATION, TEST, or OOS.
- No leverage rescue.
- No profitability guarantee.
