---
title: B30 result — volatility-first distributional path law and stochastic control
mission_id: B30
status: CLOSED
final_state: B30_ECONOMIC_NO_PASS
owner: Claude Code
authority: USER 2026-07-30
created: 2026-07-30
updated: 2026-07-30
evidence:
  - "docs/evidence/B30_HISTORICAL_RESULT.json"
  - "configs/track_b/b30_volatility_first_v1.json"
related:
  - "[[B30_VOLATILITY_FIRST_DISTRIBUTIONAL_STOCHASTIC_CONTROL]]"
  - "[[B29_CROSS_MARKET_EVENT_LEVEL_LATENT_INTENSITY_ALPHA]]"
tags: [mission, result, volatility, stochastic-control, no-pass]
---

# B30 — result

**Final state:** `B30_ECONOMIC_NO_PASS`.
`profitable_strategy_demonstrated=false`. No orders, no credentials, no mainnet, no
sealed split opened, no B27.2R prospective outcome used, no shadow started.

Reproduce with `python -m b30alpha experiment`, then `python -m b30alpha status`.

## 1. What was tested

**HECHO.** The conditional law of future intraday paths on the hash-verified B29
five-second event panel: 42 complete UTC days, BTCUSDT and ETHUSDT, 280.5M official
events, opened read-only. 20,244 causal decision points on a five-minute grid, 69
features, primary horizon 8h fixed in advance from cost geometry.

**HECHO.** Round-trip cost is 13.0 bps baseline (10 fee + 2 spread/slippage + 1 impact)
and 16.0 bps under the adverse multiplier, plus realised funding.

## 2. Mathematical specification

Decision time $t$ uses only events through the end of its five-second bucket.

### 2.1 Scale law

Observation $y_t=\log \mathrm{RV}^{(5m)}_t$ per bucket. Latent level

$$h_t=\mu+\phi\,(h_{t-1}-\mu)+\eta_t,\qquad y_t=h_t+\varepsilon_t,\quad \varepsilon\sim t_\nu ,$$

filtered by a score-driven robust update with weight $w_t=\frac{\nu+1}{\nu+v_t^2/S_t}$,
reset at each UTC day boundary. $(\mu,\phi,q,s^2)$ are identified by method of moments
from the training window; $\nu=5$.

The horizon scale is a HAR-type ridge on multiscale realised measures plus the filtered
state, with the penalty chosen by **day-blocked cross-validation inside the training
window**:

$$\log \hat v_t=\theta'x_t,\qquad
\hat\sigma_{H,t}=c\cdot\sqrt{A_t\exp\!\big(\theta'x_t+\tfrac12 s_\theta^2\big)},$$

where $A_t=\min(H,\text{buckets to daily flat})$ and $c$ is a single chronological
closure factor, the training standard deviation of the standardised return.
$\sqrt{\mathbb E[\text{QV}]}$ is not the standard deviation of the horizon return, and
without $c$ every barrier probability is biased.

### 2.2 Drift law

Deliberately poor, because the effectively independent sample is three non-overlapping
8h windows per day-symbol:

$$\frac{\mathbb E_t[R_H]}{\hat\sigma_{H,t}}=m_t=(a+b\,g_t)\,T_t,\qquad
T_t=\tfrac12\!\left(z^{1h}_t+z^{4h}_t\right)\in[-3,3],$$

$z^{w}_t$ the $\hat\sigma$-normalised trailing return over $w$, $g_t$ the causal
expanding past-only percentile of the volatility state. Two free parameters, ridge-shrunk,
chronological weighted least squares. $T_t$ is not fitted.

### 2.3 Path law

Barrier and first-passage functionals depend on path shape, not on a marginal, so the
generator resamples **standardised realised path shapes** from complete past windows in
the same causal volatility tercile:

$$P^{(j)}_k=\hat\sigma_{H,t}\,\kappa_j\!\!\sum_{i\le k}\!\tilde d^{(j)}_i
\;+\;m_t\hat\sigma_{H,t}\frac{k}{S},\qquad
\tilde d^{(j)}=\frac{d^{(j)}}{\sqrt{\textstyle\sum_i (d^{(j)}_i)^2}}-\overline{\tilde d},$$

with $\kappa_j$ drawn from the empirical distribution of realised-over-forecast scale,
which restores volatility-of-volatility. Centring is applied to the **pool**, never to a
shape: a shape's terminal value *is* its realised drift and carries the aleatoric
randomness of the terminal return.

### 2.4 Uncertainty, kept separate

| type | estimator | effect |
| --- | --- | --- |
| aleatoric | predictive dispersion of the path law at fixed parameters | payoff probabilities, ES |
| epistemic | 48-member day-block bootstrap of the drift coefficients | haircut $\tilde m=\operatorname{sign}(m)\max(0,\lvert m\rvert-s_{\text{ep}})$, then size shrink |
| structural | two-sided causal CUSUM on settled standardised drift residuals, train-calibrated to a 5% false-alarm rate | forces FLAT, resets the filter |

### 2.5 Control

$$a^*_t=\arg\max_{a}\Big[\mathrm{CE}_\gamma(a)-\lambda\max\big(\mathrm{ES}_{0.95}(a)-\beta W_0,0\big)-\Gamma_t(a)\Big],$$

FLAT unless the maximum is positive. **DECISIÓN.** The Expected-Shortfall term is the
Lagrangian on a tail-risk budget $\beta W_0$, not a linear $\lambda\,\mathrm{ES}$: the CARA
certainty equivalent already prices dispersion and tails, so a linear term double-counts
risk aversion and, at a per-trade ES of a few USDT against an expectancy of a fraction of
a USDT, rejects every admissible action regardless of edge.

Barriers are a bounded family of three (hold-to-horizon with the hard cap, symmetric at
the training median MFE/$\sigma$, asymmetric at training quantiles 0.70 MFE and 0.55 MAE),
never a grid. Stops are clamped below 300 bps and above 39 bps — three round trips of cost,
since a closer stop is a cost generator rather than a risk control. Sizing compares fixed
notional, volatility target and quarter-Kelly. Continuation values are read from the drift
and scale laws whose own target horizon is the largest one not exceeding the time actually
remaining, and use the same epistemic haircut as entry.

## 3. Protocol

**DECISIÓN.** Three nested chronological phases. Parameters always fit on strictly prior
months; on top of that, *which components survive* is itself a fitted decision, so it is
confined to its own months.

| phase | months | purpose |
| --- | --- | --- |
| fit | 2026-01, 2026-02 | model parameters, expanding |
| design selection | 2026-03, 2026-04 | cumulative progression, then backward elimination |
| evaluation | 2026-05, 2026-06, 2026-07 | one unselected economic decision |

36 designs were scored on the selection months. Their economics are therefore selected and
are not out-of-sample. Only the evaluation row is clean.

**DECISIÓN.** Backward elimination, not forward selection. The components are not additive:
the volatility-state drift is undefined without a volatility state, the epistemic haircut
does not bite until the drift coefficient is state dependent, the barrier family does not
matter until the path law generates realistic excursions. A forward pass trials each
component against a design lacking its prerequisites and discards complementary parts; the
measured table confirms it, with base-plus-uncertainty scoring *below* base.

**DECISIÓN.** `uncertainty_decomposition` is mandatory and excluded from elimination,
because mission §27 and §9.2 require it. It is the one component the economics were not
allowed to remove, and on this sample it costs economics: the epistemic haircut cuts the
trade count roughly threefold because 42 days cannot make the drift posterior tight.

## 4. Results

### 4.1 The volatility channel is real

**HECHO.** Out-of-sample $R^2$ on log future realised variance is 0.62–0.66 at 2h, 4h and
8h (day-clustered correlation 0.79–0.81). Forecast standard deviation spans 48→309 bps
across deciles with realised $\mathbb E\lvert R\rvert$ tracking it monotonically 49→227 bps.
Terminal-distribution calibration on the evaluation months: 50% interval covers 0.549, 90%
covers 0.939, PIT maximum bin deviation 0.050, CRPS skill +0.024 over a zero-drift Gaussian
of the same scale.

### 4.2 Volatility alone provably cannot pay

**HECHO.** Under the optional-stopping theorem, any adapted barrier or stopping policy on a
martingale price has exactly zero gross expectancy, so net equals minus cost. A scale
forecast can gate affordability, place barriers and size positions; it cannot create edge.
B30 therefore lives or dies on a conditional drift.

### 4.3 The drift channel that survives is volatility-conditioned momentum

Reproduce with `python -m b30alpha channels`. Sign conventions were fixed by theory before
measurement; the estimator is $\mathbb E[s_t R_H]$ in basis points with day-clustered
bootstrap inference over 42 independent days, decomposed into
$\operatorname{Cov}(s,R)+\mathbb E[s]\mathbb E[R]$ so that a channel which merely bets on
the sample's own alternating monthly drift is visible as a tilt. 8h horizon, 13 bps hurdle:

| channel | gross bps | $t$ | covariance | tilt | months + |
| --- | --- | --- | --- | --- | --- |
| momentum, volatility expansion top 20% | **+51.30** | **3.46** | +48.50 | +2.80 | 7/7 |
| momentum, volatility top 30% | **+46.75** | **3.98** | +46.29 | +0.46 | 6/7 |
| momentum 4h | +37.80 | 2.97 | +36.67 | +1.13 | 7/7 |
| momentum 1h | +19.21 | 2.98 | +19.17 | +0.04 | 6/7 |
| momentum, rising open interest | +18.85 | 2.50 | +19.59 | −0.74 | 6/7 |
| spot flow imbalance 1h | +15.28 | 2.27 | +14.37 | +0.91 | 6/7 |
| perpetual flow imbalance 1h | +9.94 | 1.79 | +10.48 | −0.54 | 5/7 |
| funding carry | +21.93 | 1.29 | +18.59 | +3.35 | 5/7 |
| spot-perpetual lead-lag | +7.08 | 0.44 | −2.99 | **+10.06** | 4/7 |
| premium reversion | −14.51 | −0.62 | +0.14 | **−14.65** | 3/7 |
| basis reversion | −10.24 | −1.33 | −10.18 | −0.07 | 2/7 |
| reversion after flow shock | −32.59 | −2.81 | −30.89 | −1.70 | 2/7 |
| **momentum, volatility bottom 30%** | **−0.16** | **−0.04** | −0.07 | −0.09 | 3/7 |

**HECHO.** The volatility-first thesis is confirmed as a conditioning result, not as a
forecast: the same momentum signal earns −0.16 bps ($t$=−0.04) in the quiet state and
+46.75 bps ($t$=3.98) in the active state. Volatility does not predict direction; it
selects the states in which a direction is worth paying for.

**HECHO.** Basis reversion, premium reversion, funding carry and spot-perpetual lead-lag do
not survive. Premium reversion's apparent edge is *entirely* tilt: covariance +0.14 bps
against a tilt of −14.65 bps. Lead-lag is likewise +10.06 tilt against −2.99 covariance.

**HECHO.** After a 15-minute flow shock the price *continues* rather than reverting
(continuation +32.59 bps at 8h, $t$=2.81). The transient-impact mean-reversion hypothesis
of mission §5 is rejected at these scales.

**HECHO.** Variance ratios corroborate that the drift is a long-horizon phenomenon only:
VR(1h×8)=1.176 but VR(1h×4)=0.947 and VR(15m×4)=0.946.

### 4.4 The clean evaluation fails

**HECHO.** Gate-level economics on the unselected evaluation months, 18 independent days:

| design | gated decisions | gross bps | $t$ | 5% bound | net bps |
| --- | --- | --- | --- | --- | --- |
| base (HARQ) | 5066 | +23.88 | 1.46 | −1.29 | +10.88 |
| complete cumulative | 3840 | +20.31 | 0.93 | −16.19 | +7.31 |
| drift only, no control layer | 3130 | +33.97 | 1.52 | −1.46 | +20.97 |
| selected candidate | 3130 | +32.22 | 1.45 | −2.45 | +19.22 |

Every point estimate exceeds the 13 bps hurdle; no $t$ reaches 1.6 and every bootstrap 5%
lower bound is below zero.

**HECHO.** The selected candidate on the evaluation months: 45 trades, 15 trading days,
gross +6.543, net +0.694, **adverse-cost net −0.705 USDT**, profit factor 1.05, drawdown
4.21, risk of ruin 0.000. It fails four predeclared floors: `positive_adverse_net`,
`positive_without_best_month`, `positive_without_best_day`,
`direction_calibration_acceptable`. Removing the worst single day turns net to −3.504.

**HECHO.** Horizon monotonicity persists on the clean window — 2h −27.89 bps, 4h +21.34,
8h +32.22 — matching the predeclared fixed-cost against $\sqrt H$ geometry, but no horizon
is significant.

**HECHO.** Naive comparators all lose: always-long net −8.03, always-short −15.37,
unconditional momentum −14.24 USDT. The candidate does not inherit a directional tilt.

### 4.5 Where the selected policy loses the edge

**HECHO.** The gate says +19.22 bps net per eligible decision; the realised 45-trade policy
delivers +1.5 bps per trade. 42 of 45 exits are continuation exits at a mean hold of 111
minutes, and the horizon table shows there is no edge below 4h. The stopping layer was kept
because it helped on 2026-03/04 and it destroys the edge on 2026-05/07. This is a selection
artefact that the nested protocol exposed and that a single-span ablation would have shipped.

## 5. Why this is a NO_PASS and not a blocker

**LIMITACIÓN.** The binding constraint is statistical power, and it is arithmetic. With
mandatory daily flat, an 8h horizon admits three non-overlapping windows per day-symbol.
Measured by `python -m b30alpha channels`:

| horizon | non-overlapping windows available | horizon sd | Sharpe/trade needed for cost | independent outcomes needed for $t=2$ |
| --- | --- | --- | --- | --- |
| 2h | 1008 | 99.5 bps | 0.131 | 234 |
| 4h | 504 | 145.6 bps | 0.089 | 501 |
| 8h | **252** | 222.0 bps | 0.059 | **1166** |

At the primary horizon the sample supplies 252 independent outcomes against the 1166 needed,
and the evaluation window supplies roughly 110. **The dataset is about an order of magnitude
too small to establish this mechanism, by construction.** The 2h horizon is the only one with
adequate power, and it is the one horizon where the drift does not survive the cost — which
is exactly the bind: power and payoff move in opposite directions along the horizon axis.

**LIMITACIÓN.** The mechanism specification was chosen after exploratory measurement over
all seven months, so no part of this dataset is fully clean for the *mechanism* choice. The
nested protocol cleans component selection only.

**LIMITACIÓN.** Scale-model stability is regime dependent: standardised residual standard
deviation is 1.03–1.14 on the selection months (under-dispersed) and 0.73 on the evaluation
months (over-dispersed). Two months of history is not enough to fit the rich scale model.

Mission §19 is unconditional — if no policy passes, return `B30_ECONOMIC_NO_PASS`. That is
returned. It is not a claim that volatility modelling, distributional forecasting or
stochastic control failed: the scale law works and is well calibrated, the drift point
estimate is positive, theory-consistent and horizon-monotone on every split, and the exact
sample that would settle it is quantified above.

## 6. Killed components

| component | verdict | evidence |
| --- | --- | --- |
| distributional ML residual correction | **killed** | gate-level gross fell +46.4→+23.3 bps and $t$ 2.81→1.07; a depth-two booster with day-blocked early stopping cannot help at this sample size |
| rich event-intensity scale features | **killed** | +0.9 bps of gate edge over the latent model while breaking symbol robustness |
| latent robust filter | **killed by elimination** | removal improved adverse-cost net PnL on the selection months |
| symmetric and asymmetric barriers | **kept, but almost never chosen** | a take-profit truncates exactly the winners a trend drift needs; realised contribution +1.16 USDT of 45 trades |
| causal optimal stopping | **kept by selection, refuted by evaluation** | see §4.5 |
| volatility-state drift modulation | **essential** | removing it costs the largest single drop in every arrangement |

## 7. Reproduction

```powershell
python -m b30alpha verify-data
python -m b30alpha channels
python -m b30alpha experiment
python -m b30alpha summarise
python -m b30alpha export-evidence
python -m b30alpha status
```

`python -m b30alpha freeze` refuses fail-closed while no candidate clears the floors.
Large arrays, posterior samples and simulations stay outside Git under
`~/TradingData/crypto-futures-quant-lab-data/track_b/b30/`, hashed in the evidence record.
