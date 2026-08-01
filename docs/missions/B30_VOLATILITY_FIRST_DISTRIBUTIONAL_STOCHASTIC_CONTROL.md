---
title: B30 Volatility-First Distributional Path Law and Stochastic Control
mission_id: B30
status: PROPOSED
owner: Claude Code
project: crypto-futures-quant-lab
priority: economic
created: 2026-07-30
updated: 2026-07-30
depends_on:
  - "[[B29_CROSS_MARKET_EVENT_LEVEL_LATENT_INTENSITY_ALPHA]]"
  - "[[B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR]]"
related:
  - "[[CURRENT_PROJECT_STATE]]"
  - "[[RESEARCH_INDEX]]"
  - "[[NO_PASS_REGISTRY]]"
evidence:
  - "docs/evidence/B29_HISTORICAL_RESULT.json"
  - "B29 event-level dataset and source manifest outside Git"
  - "existing authorized WARMUP+TRAIN multi-year market panel"
next_action: Model the conditional law of future paths, volatility, jumps, barriers, and losses; derive a cost-aware stochastic-control policy; deploy only a robust net-positive candidate to independent shadow.
tags:
  - mission
  - claude-code
  - volatility
  - uncertainty
  - probability
  - stochastic-processes
  - time-series
  - machine-learning
  - statistics
  - mathematical-finance
  - stochastic-control
  - economic
---

# B30 — VOLATILITY-FIRST DISTRIBUTIONAL PATH LAW AND STOCHASTIC CONTROL

## 1. Mission

Construct a volatility-first probabilistic trading system that models the conditional distribution of future intraday price paths and converts that distribution into economically optimal LONG, SHORT, or FLAT decisions under transaction costs, tail risk, model uncertainty, and mandatory daily flat.

B30 must not be another point-return predictor with volatility added as a feature or confidence score.

The central object is:

\[
\mathcal{L}_t
=
\mathcal{L}\left(
\left\{
R_{t+u},
V_{t+u},
J_{t+u},
L_{t+u},
B_{t+u}
\right\}_{0<u\leq H}
\mid \mathcal{F}_t
\right),
\]

where:

- \(R\) is the future return path;
- \(V\) is latent and realized volatility;
- \(J\) represents jumps and extreme event intensity;
- \(L\) represents liquidity, spread, adverse selection, and impact;
- \(B\) represents basis, premium, funding, and leveraged positioning state;
- \(H\) lies inside the fixed intraday envelope of two to eight hours;
- \(\mathcal{F}_t\) contains only causally available information.

From this conditional path law, derive:

- terminal return distributions at 2h, 4h, and 8h;
- integrated variance;
- upside and downside semivariance;
- jump probability and jump sign;
- maximum favorable excursion;
- maximum adverse excursion;
- time to first profit or loss barrier;
- probability that take-profit is reached before stop-loss and daily flat;
- expected shortfall and tail loss;
- probability that gross movement covers all costs;
- aleatoric uncertainty;
- epistemic uncertainty;
- structural or regime uncertainty.

Then solve the trading decision as a stochastic-control problem:

```text
conditional path distribution
→ barrier and hitting-time probabilities
→ expected utility and tail risk
→ direction, size, stop, target, and horizon
→ optimal continuation or exit
→ net PnL
```

The mission succeeds only through demonstrable net economics. Mathematical sophistication without executable edge is a NO_PASS.

## 2. Scientific and creative autonomy

Claude Code is the primary scientific architect, probabilistic modeler, quantitative engineer, and implementation owner.

Use full practical autonomy to:

- reason from first principles;
- challenge weak assumptions in this mission;
- derive the mathematical specification before committing to code;
- use deeper theory when the data support it;
- replace a proposed component with a stronger one when the replacement remains inside the volatility-first path-distribution mechanism;
- design focal experiments that distinguish genuine stochastic structure from overfit;
- integrate stochastic processes, time-series analysis, probability, statistics, machine learning, and mathematical finance coherently;
- continue beyond a quick prototype;
- pursue the strongest economically plausible implementation that can operate online.

Do not interpret the listed methods as a checklist or a model zoo. They are an authorized mathematical toolbox. Select and combine them according to evidence and economic purpose.

Do not stop because code compiles, a likelihood improves, a volatility forecast is accurate, or an academic metric is impressive. Stop only at:

1. a robust historically net-positive candidate running in independent shadow;
2. a deep economic NO_PASS of the integrated mechanism;
3. a genuine data or computational blocker that cannot be resolved within the mission.

No prompt can guarantee unprecedented intelligence or profitability. The mission is structured to remove unnecessary constraints while preserving causal truth, capital safety, and economic accountability.

## 3. Protect the running B27.2R campaign

B27.2R remains a live prospective campaign pinned to its original runtime checkout.

Do not modify, update, stop, restart, or contaminate:

- its collector;
- its shadow;
- its epoch;
- its frozen V1/V2/V3 candidates;
- its journal, snapshots, ledger, locks, or process scripts;
- the checkout at:

```text
C:\Users\israe\OneDrive\Escritorio\Trading
```

The local runtime `main` may deliberately remain behind `origin/main`.

B30 must use an isolated worktree:

```text
C:\Users\israe\OneDrive\Escritorio\Trading_B30
```

Create the focal branch from current `origin/main`, not from the pinned local runtime commit:

```text
b30/volatility-first-distributional-control
```

B30 must have separate:

- data roots where new artifacts are required;
- caches;
- fitted states;
- evidence;
- logs;
- process names;
- locks;
- journals;
- ledgers;
- shadow state;
- status command.

The B27 public feed may be read non-destructively only after a B30 candidate is frozen for shadow. B27 outcomes must not be used for B30 development or selection.

## 4. Starting evidence and interpretation

B29 processed 280,466,704 official events over 42 complete UTC days and found:

- a positive gross edge;
- positive net PnL under baseline and adverse costs;
- weak transversal stability in the adaptive stopping formulation;
- a fixed 8h formulation that was positive across BTC and ETH but had only 27 trades, below its predeclared minimum;
- degradation caused by an inadequately specified continuation/stopping layer.

Treat B29 as evidence that:

- the market may contain a persistent conditional path effect;
- the central unresolved problem is not merely direction;
- volatility state, path uncertainty, barrier timing, and continuation value need a better model;
- B29 formulas and thresholds are not candidates for retuning;
- the B29 event-level data infrastructure is reusable where causally valid.

Do not retrospectively promote B29.

## 5. Core economic hypothesis

Test one integrated hypothesis:

> Conditional volatility, volatility-of-volatility, jump intensity, directional semivariance, liquidity state, basis dislocation, and order-flow asymmetry jointly determine the distribution of future path excursions and barrier-hitting times. A strategy can earn positive net PnL by trading only when the posterior probability and payoff of a favorable barrier event materially dominate adverse path risk and all execution costs.

The deterministic conditional mean is secondary.

A candidate must be driven by at least one of these monetizable structures:

- volatility expansion with directional persistence;
- volatility expansion with asymmetric breakout probability;
- transient jump/liquidity shock followed by probabilistic mean reversion;
- cross-market volatility transmission;
- conditional dispersion across assets;
- basis/funding opportunity with bounded jump and tail risk;
- superior sizing and stopping from path-distribution forecasts.

A volatility forecast alone is not alpha. The model must connect uncertainty to a tradable payoff.

## 6. Data architecture

Use a multi-resolution causal data design.

### 6.1 Event-level layer

Reuse the B29 official spot and USD-M event-level sources and their manifests when valid:

- BTCUSDT;
- ETHUSDT;
- native spot microsecond timestamps where present;
- native futures millisecond timestamps;
- aggressive trade side;
- price;
- quantity and notional;
- spot/perpetual synchronization;
- 5-second causal state construction;
- premium, mark, index, funding, open interest, and positioning observations at their publication times.

Extend to SOLUSDT and BNBUSDT only if necessary for cross-sectional dispersion or concentration control and only after the two-symbol core is computationally stable.

Do not fabricate order-book history.

### 6.2 Long-history layer

Use the authorized WARMUP+TRAIN multi-year panel to estimate slow volatility and regime structure:

- 15-minute returns;
- high/low/open/close when available;
- volume;
- aggressive flow aggregates;
- funding and premium;
- cross-asset returns;
- public positioning measures.

Do not access sealed VALIDATION, TEST, or OOS.

The long-history layer may estimate:

- slow volatility persistence;
- regime transition priors;
- long-memory parameters;
- cross-asset covariance structure;
- tail thresholds;
- seasonal effects.

It must not leak future information into event-level predictions.

### 6.3 Optional implied-volatility layer

Use option-implied or external volatility information only when:

- the source is official or otherwise reliable;
- timestamp and publication semantics are causal;
- coverage is sufficient;
- it produces incremental economic value over realized-volatility and event-level states.

Prior inconclusive BVOL work is not a reason to exclude implied volatility, but no static BVOL feature should be accepted without attribution.

### 6.4 Data quality and timing

Preserve:

- exchange event time;
- receive time when genuinely observed;
- source timestamp resolution;
- publication timestamp;
- sequence identifiers where available.

Quantify:

- gaps;
- duplicates;
- timestamp collisions;
- event-time uncertainty;
- stale observations;
- coverage by symbol and regime.

These are embedded data truths, not a separate audit campaign.

## 7. Realized measures and path statistics

Construct a coherent realized-measure state from event-level and intraday data.

At minimum evaluate:

### 7.1 Variation measures

- realized variance;
- realized volatility;
- positive realized semivariance;
- negative realized semivariance;
- realized bipower variation;
- jump variation;
- realized quarticity;
- median or threshold realized variation robust to jumps;
- volatility of volatility;
- signed jump variation;
- continuous-versus-jump decomposition.

### 7.2 Path measures

- maximum favorable excursion;
- maximum adverse excursion;
- intrahorizon maximum drawdown;
- intrahorizon maximum run-up;
- time under water;
- first-passage time to fixed and volatility-scaled barriers;
- range and range-based variance;
- return path roughness;
- directional persistence after volatility shocks.

### 7.3 Cross-market and cross-asset measures

- spot-perpetual realized covariance;
- lead-lag covariance;
- beta-adjusted residual variation;
- common and idiosyncratic volatility;
- cross-sectional dispersion;
- co-jump indicators;
- basis volatility;
- funding/premium volatility;
- liquidity-adjusted volatility.

Use multiple intraday scales only when mathematically justified. Avoid uncontrolled feature proliferation.

## 8. Probabilistic architecture

Build one integrated distributional architecture with interpretable baselines and a stronger principal model.

### 8.1 Baseline volatility models

Use compact baselines for attribution, not as separate campaigns:

- HAR-RV;
- HARQ;
- HAR with positive and negative semivariance;
- asymmetric GARCH or realized-GARCH where appropriate;
- simple stochastic-volatility state-space baseline.

The baselines establish whether complexity adds forecast and economic value.

### 8.2 Principal latent stochastic process

Model price and volatility as a semimartingale with:

- stochastic volatility;
- mean reversion in volatility or log-volatility;
- leverage correlation;
- jumps;
- state-dependent jump intensity;
- heavy-tailed innovations;
- liquidity and basis covariates.

A general representation is:

\[
\frac{dS_t}{S_{t^-}}
=
\mu_t\,dt
+
\sqrt{V_t}\,dW_t
+
dJ_t,
\]

with a latent volatility process such as:

\[
d\log V_t
=
\kappa_t(\theta_t-\log V_t)\,dt
+
\xi_t\,dB_t,
\qquad
dW_t\,dB_t=\rho_t\,dt.
\]

The exact specification may be:

- continuous-time stochastic volatility with jumps;
- regime-switching stochastic volatility;
- rough or fractional volatility;
- realized stochastic volatility;
- affine or non-affine jump diffusion;
- particle-filtered nonlinear state-space model;
- another rigorous equivalent.

Choose based on data, identifiability, online feasibility, and economic gain.

Rough volatility is authorized but not mandatory. Use it only if long-memory diagnostics and out-of-sample probabilistic performance justify it.

### 8.3 Event and jump intensity

Use point-process structure where it is economically appropriate:

- aggressive-flow intensity;
- jump intensity;
- liquidation-like extreme-flow clusters;
- co-jump intensity;
- spot-to-perpetual shock transmission.

A marked Hawkes or mutually exciting point process may enter as the jump-intensity component of the stochastic-volatility system.

Do not let Hawkes become the entire price model.

### 8.4 Sequential inference

Trading decisions must use filtered, not smoothed, states.

Permitted inference:

- robust Kalman variants;
- particle filters;
- Rao-Blackwellized particle filters;
- sequential Monte Carlo;
- variational filtering with explicit causal constraints;
- Bayesian parameter updating;
- online ensemble filtering.

Track parameter or state uncertainty explicitly.

## 9. Separate uncertainty types

The system must represent three distinct uncertainties.

### 9.1 Aleatoric uncertainty

Irreducible path randomness:

- diffusion noise;
- stochastic volatility;
- jumps;
- heavy tails;
- microstructure noise.

It controls predictive dispersion and payoff probabilities.

### 9.2 Epistemic uncertainty

Uncertainty from limited knowledge:

- parameter uncertainty;
- limited regime examples;
- extrapolation;
- model disagreement;
- sparse tail observations.

Estimate it using one justified mechanism, such as:

- Bayesian posterior dispersion;
- block bootstrap ensemble;
- deep ensemble;
- model averaging;
- conformal residual expansion;
- posterior predictive simulation.

Epistemic uncertainty must reduce position size or force FLAT.

### 9.3 Structural uncertainty

Uncertainty that the data-generating mechanism has changed:

- regime transition;
- liquidity discontinuity;
- cross-market leadership reversal;
- volatility dynamics break;
- exchange or feed microstructure change.

Use one causal structural detector or switching process. Structural uncertainty may reset filters or suspend trading.

Do not collapse these three uncertainties into one generic confidence score.

## 10. Distributional machine learning

Machine learning must improve the conditional distribution or decision map, not replace causal economic structure blindly.

Authorized roles:

- estimate nonlinear parameters of the conditional distribution;
- forecast quantiles or expectiles;
- model conditional skewness and tail thickness;
- correct residual misspecification of the stochastic model;
- estimate barrier probabilities;
- estimate MFE/MAE distributions;
- combine multiscale realized measures;
- estimate epistemic uncertainty;
- learn state-dependent transaction-cost response.

Candidate tools include:

- quantile gradient boosting;
- distributional forests;
- NGBoost or equivalent probabilistic boosting;
- mixture-density networks;
- normalizing flows;
- temporal convolutional or recurrent distributional models;
- transformer-based probabilistic models;
- neural SDEs;
- deep state-space models.

Use advanced neural approaches only when:

- sample size and computation support them;
- a causal chronological implementation is feasible;
- they beat strong statistical baselines on proper scoring rules;
- they improve adverse-cost net economics;
- their uncertainty is usable online.

Do not use a neural model merely because it is more complex.

A hybrid residual design is encouraged:

```text
structural stochastic model
+ distributional ML residual correction
```

## 11. Predictive path law

For each eligible decision time and symbol, generate a predictive distribution over complete paths or sufficient path functionals for 2h, 4h, and 8h.

Use one or a combination of:

- posterior path simulation;
- conditional Monte Carlo;
- particle forecasts;
- learned conditional path generator;
- analytical approximation where justified.

Estimate at least:

- \(P(R_H > 0)\);
- \(P(R_H < 0)\);
- \(E[R_H]\);
- quantiles of \(R_H\);
- expected integrated variance;
- jump probability;
- upside/downside semivariance;
- MFE and MAE quantiles;
- probability of reaching each candidate take-profit before stop-loss;
- expected hitting time;
- probability of neither barrier before daily flat;
- expected net PnL for each admissible action;
- Expected Shortfall;
- probability of model or regime invalidity.

Do not choose the most favorable simulated horizon retrospectively.

## 12. Calibration and statistical truth

Before economic selection, verify that the predictive distribution is usable.

Use appropriate proper scoring and calibration tools:

- log predictive score;
- CRPS;
- quantile or pinball loss;
- interval coverage;
- PIT diagnostics;
- barrier-probability calibration;
- Brier score for hitting events;
- tail exceedance calibration;
- conditional calibration by volatility regime.

These metrics are not the final objective. They prevent a miscalibrated distribution from producing fictitious utility and barrier probabilities.

A model with slightly weaker point accuracy but superior calibrated tails and net PnL may be preferred.

Use temporal block methods, not IID resampling, where uncertainty estimates require resampling.

## 13. Barrier construction

Derive candidate stop-loss and take-profit barriers from the predictive path distribution.

Barriers may depend on:

- posterior volatility;
- downside semivariance;
- jump risk;
- liquidity;
- time remaining;
- uncertainty;
- expected impact;
- symbol filters.

Do not optimize arbitrary barrier grids until one barely passes.

Use a bounded family of economically interpretable barriers, such as:

- volatility-scaled symmetric barriers;
- asymmetric barriers based on semivariance and skew;
- posterior quantile barriers;
- utility-optimal barriers.

Mandatory constraints:

- hard maximum loss;
- intraday close;
- exchange-feasible price and quantity;
- no leverage rescue.

## 14. Decision theory and stochastic control

For each action \(a\), evaluate posterior economic utility:

\[
a_t^*
=
\arg\max_{a\in\mathcal A_t}
\left[
\mathbb E_t[U(W_{t+H}^{a})]
-
\lambda_t\,\operatorname{ES}_{\alpha,t}(L^{a})
-
C_t(a)
-
\Gamma_t(a)
\right],
\]

where:

- \(\mathcal A_t\) includes LONG, SHORT, and FLAT with admissible sizes and barriers;
- \(U\) is a concave utility or robust growth objective;
- \(\operatorname{ES}\) is Expected Shortfall;
- \(C_t\) contains fees, spread, slippage, impact, and funding;
- \(\Gamma_t\) penalizes epistemic and structural uncertainty.

### 14.1 Position sizing

Compare:

- fixed small notional baseline;
- volatility targeting;
- robust fractional Kelly;
- utility-optimal sizing with hard capital constraints.

Sizing must shrink under:

- high epistemic uncertainty;
- high jump risk;
- low liquidity;
- structural breaks;
- high correlation with existing exposure.

Never use full Kelly.

### 14.2 Optimal stopping

Derive continuation versus exit from the posterior path law.

Authorized methods:

- Snell-envelope approximation;
- least-squares Monte Carlo;
- dynamic programming over a compact filtered state;
- posterior continuation thresholds;
- finite-horizon stochastic control.

Evaluate decisions at causal checkpoints inside 2–8h.

Do not reuse an entry-time model as a continuation-value model unless mathematically valid. Train or derive continuation values at their actual checkpoint states.

No unrestricted reinforcement learning.

### 14.3 Risk of ruin

For the approximately 250 USDT reference capital, estimate:

- drawdown distribution;
- probability of breaching capital floors;
- losing-streak distribution;
- conditional risk of ruin;
- expected recovery time.

Risk-of-ruin controls must influence position sizing and promotion.

## 15. Economic strategy forms

Allow the probabilistic controller to discover which of these interpretations the same path law supports:

- continuation breakout;
- volatility-conditioned trend;
- jump-exhaustion mean reversion;
- asymmetric long versus short response;
- cross-sectional relative-value trade;
- basis/funding trade with bounded path risk.

These are decision expressions of one conditional path model, not separate alpha families.

The controller must not select among dozens of unrelated legacy strategies.

## 16. Chronological scientific design

Use authorized development history only.

Requirements:

- expanding or rolling chronological estimation;
- purging for overlapping 2h/4h/8h outcomes;
- no random train/test shuffle;
- no future normalization;
- no smoothed state in decisions;
- no future regime labels;
- no access to sealed VALIDATION, TEST, or OOS;
- no use of B27.2R prospective outcomes;
- no retrospective modification of acceptance floors.

Use enough folds and regimes to evaluate:

- calibration;
- tail behavior;
- gross edge;
- cost coverage;
- stability;
- concentration;
- drawdown.

Do not declare an entire modeling area dead from one small prototype.

## 17. Progressive economic ablation

Evaluate one coherent progression:

1. realized-measure and HARQ baseline;
2. latent stochastic-volatility model;
3. stochastic volatility plus jumps/event intensity;
4. complete uncertainty decomposition;
5. distributional ML residual correction, only if justified;
6. barrier policy with fixed small size;
7. uncertainty-aware sizing;
8. causal optimal stopping.

At every stage ask:

- Did distribution calibration improve?
- Did barrier probability calibration improve?
- Did gross edge improve?
- Did adverse-cost net PnL improve?
- Did drawdown or risk of ruin improve?
- Did the result become more stable across symbols and regimes?
- Is online computation still practical?

Kill a component that adds complexity without probabilistic or economic value. Preserve useful components.

## 18. Costs and execution

Model from the beginning:

- taker fees on entry and exit;
- spread;
- slippage;
- impact;
- funding;
- mandatory daily flat;
- stale-data risk;
- exchange filters.

Use observed market conditions where available and conservative assumptions otherwise.

Report:

- gross PnL;
- fees;
- spread/slippage;
- impact;
- funding;
- baseline net PnL;
- adverse-cost net PnL.

Maker execution may be explored only after the taker formulation has positive gross edge and a credible net path.

Execution engineering cannot rescue absent edge.

## 19. Economic acceptance

A B30 candidate is eligible for independent shadow only if all are true:

- gross PnL is positive and materially larger than total costs;
- baseline net PnL is positive;
- adverse-cost net PnL is positive;
- profit factor exceeds 1;
- expected utility is positive;
- Expected Shortfall and drawdown are compatible with the reference capital;
- barrier probabilities are reasonably calibrated;
- interval and tail calibration are not grossly misspecified;
- results span multiple chronological folds and volatility regimes;
- no single symbol, month, day, or extreme event explains the entire result;
- net PnL remains positive without the best symbol;
- net PnL remains positive without the best period;
- LONG and SHORT behavior is economically understood;
- online inference and path simulation fit inside the decision cadence;
- restart-safe deterministic state is possible.

Do not tune specifically to cross these floors.

If no policy passes, return `B30_ECONOMIC_NO_PASS`.

## 20. Independent B30 shadow

If one candidate passes, freeze:

- source identities;
- realized measures;
- stochastic-process specification;
- parameter-estimation procedure;
- uncertainty decomposition;
- path generator;
- barrier family;
- action policy;
- size rule;
- stopping rule;
- universe;
- costs;
- hashes and versions.

Start an isolated B30 shadow process.

Provide:

```powershell
python -m b30alpha status
```

Status must show:

- freeze/model hash;
- process health;
- last market observation;
- current volatility state;
- jump probability;
- aleatoric uncertainty;
- epistemic uncertainty;
- structural-break state;
- action and size;
- stop and target;
- expected hitting times;
- closed trades;
- gross PnL;
- net PnL;
- adverse-cost estimate;
- PF;
- drawdown;
- Expected Shortfall;
- risk-of-ruin estimate;
- data health;
- Demo eligibility;
- next action.

B30 shadow must not share B27.2R authoritative state.

## 21. Demo progression

Do not transmit orders without explicit human authorization.

A B30 candidate may become eligible for Binance Futures Demo only after:

- historical economic acceptance;
- independent shadow remains positive after costs;
- multiple UTC days and a nontrivial number of outcomes exist;
- probability calibration does not collapse prospectively;
- accounting and process state reconcile;
- the existing safe Demo runtime can consume the frozen policy;
- the human explicitly authorizes credentials and order transmission.

Demo constraints:

- Binance Futures Demo only;
- no mainnet;
- no real money;
- isolated margin;
- one-way mode;
- one simultaneous position initially;
- small uncertainty-adjusted risk;
- lowest practical leverage;
- no leverage rescue;
- hard stop;
- reduce-only exits;
- mandatory daily flat;
- restart recovery;
- kill switch for stale data, filter failure, model invalidity, extreme epistemic uncertainty, or reconciliation failure.

## 22. Minimal controls only

Required controls are limited to what protects economic truth and capital:

- causal timestamps;
- chronological fitting;
- no obvious leakage;
- realistic costs;
- calibrated probabilities;
- deterministic freeze;
- restart-safe state;
- PnL reconciliation;
- isolated processes;
- no mainnet;
- no real money;
- no credentials without authorization;
- no sealed data;
- clean Git.

Do not create:

- an audit campaign;
- a governance campaign;
- a requirement matrix;
- a broad literature report;
- a general-purpose framework;
- duplicate canonical notes;
- multiple procedural PRs.

Consult primary mathematical and scientific literature only when needed to derive or implement the model. Preserve only the resulting specification, citations, and implementation decisions required for reproducibility.

## 23. Deliverables

Keep the final delivery compact but technically complete:

1. exact datasets, periods, resolutions, and source identities;
2. concise mathematical specification of the final path-law model;
3. uncertainty decomposition;
4. realized-measure definitions;
5. probabilistic calibration table;
6. economic ablation table;
7. final policy metrics;
8. concentration and stress results;
9. selected candidate or NO_PASS;
10. frozen artifact if selected;
11. independent shadow runner and status command if selected;
12. Demo eligibility;
13. minimal canonical and Obsidian state update;
14. commit, PR, merge, branch cleanup, and final clean state.

Large raw datasets, simulations, posterior samples, and model checkpoints remain outside Git with hashes and manifests.

## 24. Git workflow

Claude Code owns the complete Git workflow in the B30 worktree.

Requirements:

- verify the pinned B27.2R runtime without changing it;
- fetch current `origin/main`;
- create the B30 worktree and branch from `origin/main`;
- move and incorporate this mission into the B30 branch;
- implement and experiment inside the worktree;
- run focal scientific and economic tests;
- run one canonical suite before merge;
- review staged and remote diffs;
- commit;
- push;
- create and review one PR;
- merge;
- delete the focal branch;
- leave the B30 worktree clean;
- do not update the pinned B27.2R runtime checkout.

Use one PR unless a genuine external blocker makes separation unavoidable.

## 25. Effort allocation

Allocate effort approximately:

- 82% probability, volatility, stochastic-process modeling, distributional ML, and economic control;
- 10% shadow integration;
- 8% focal tests, safety, Git, and minimal documentation.

Do not spend the majority of the mission on infrastructure or validation.

## 26. Final states

Return exactly one:

- `B30_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY`
- `B30_CANDIDATE_POSITIVE_SHADOW_BLOCKED`
- `B30_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION`
- `B30_ECONOMIC_NO_PASS`
- `B30_BLOCKED_BY_DATA_OR_COMPUTE`

## 27. Non-negotiables

- Volatility and uncertainty are central objects, not filters.
- Model the distribution of future paths, not only expected direction.
- Distinguish aleatoric, epistemic, and structural uncertainty.
- Connect volatility forecasts to monetizable barrier or control decisions.
- Use probability, statistics, time series, stochastic processes, machine learning, and mathematical finance coherently.
- One integrated mechanism, developed deeply.
- No shallow model zoo.
- No quick declaration that a broad mathematical field failed.
- No retuning B27.2R, B28, or B29.
- No mainnet.
- No real money.
- No credentials without explicit authorization.
- No sealed VALIDATION, TEST, or OOS.
- No leverage rescue.
- No guarantee of profitability.
