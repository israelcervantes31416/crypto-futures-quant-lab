---
title: B31 result — chief scientist autonomous final bot synthesis
mission_id: B31
status: CLOSED
final_state: B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS
owner: Claude Code
authority: USER 2026-07-30
created: 2026-07-30
updated: 2026-07-30
evidence:
  - "docs/evidence/B31_FINAL_RESULT.json"
  - "configs/track_b/b31_final_candidate_v1.json"
related:
  - "[[B31_CHIEF_SCIENTIST_AUTONOMOUS_FINAL_BOT_SYNTHESIS]]"
  - "[[B30_RESULT]]"
tags: [mission, result, synthesis, reversion, volatility, no-pass]
---

# B31 — result

**Final state:** `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`.
`profitable_strategy_demonstrated=false`. No shadow started, no freeze promoted, no Demo,
no credentials, no orders, no mainnet, no sealed split opened, no B27.2R outcome used for
selection. The pinned B27.2R runtime was verified read-only and never modified.

```powershell
python -m b31final verify-data
python -m b31final experiment
python -m b31final summarise
python -m b31final diagnose
python -m b31final status
```

## 1. Chief scientist diagnosis

**HECHO.** The strongest economic finding from B1–B30 is negative and it is consistent:
across B22, B24, B25, B26, B28, B29 and B30 no mechanism produced a gross edge that
materially exceeded realistic round-trip cost at intraday horizons. B27.2R corroborates it
live: after 279 settled prospective outcomes its three frozen candidates stand at
PF 0.702, 0.880 and 0.662.

**HECHO.** The strongest technically reusable assets are the B21.3.x safe runtime, the B26
collector and durability layer, and — the decisive one for B31 — the **B24 hash-verified
fifteen-minute WARMUP+TRAIN panel**: 40 symbols, 2019-09 to 2024-12, point-in-time
universe, 187,104 bars, already on disk. No prior *economic* campaign screened a directional
hypothesis on it at intraday cadence.

**DECISIÓN.** B31's highest-information experiment was therefore not a new model family but
a high-power test of the one direction B30 left open, on data with roughly 190,000
independent 8h windows instead of B30's 252.

### 1.1 B30's central finding is a selection artefact

**HECHO.** At 40-symbol, 1,706-independent-day scale, momentum conditioned on volatility
runs *opposite* to B30's conclusion. Reversing the sign convention, gross basis points per
decision with day-clustered inference:

| volatility state | 2h | 4h | 8h |
| --- | --- | --- | --- |
| all | −1.84 (t=−3.53) | −3.04 (t=−3.32) | −1.08 (t=−0.71) |
| bottom 30% | +0.63 (t=1.64) | +0.99 (t=1.65) | +1.69 (t=1.74) |
| top 30% | **−8.25 (t=−4.06)** | **−13.70 (t=−4.03)** | −6.29 (t=−1.05) |
| top 10% | **−17.42 (t=−3.18)** | **−30.95 (t=−3.20)** | −9.54 (t=−0.51) |

Momentum in high volatility is *negative* with t≈−4. B30 measured +46.75 bps (t=3.98) for
the same signal because its 42 days were sampled on regime extremes that **included extreme
monthly returns**, which mechanically selects days that trended. This is the cleanest
refutation the project has produced, and it closes B30's direction.

**INFERENCIA.** The corollary — high-volatility states *revert* — became B31's thesis.

### 1.2 What the bottleneck actually is

**HECHO.** Not signal, data, regime duration or statistical power. It is **cost against
excursion**. Measured on one-minute execution data, harvesting the reversion requires
enduring a mean maximum adverse excursion of **−274 bps** to collect roughly **+20 bps** of
gross, against a volatility-scaled round-trip cost of **~18 bps**.

**HECHO.** The mandatory hard stop and the edge are therefore mutually exclusive. A stop
wide enough not to be hit (the −274 bps average excursion implies far wider than 300 bps)
does not protect 250 USDT of capital; the 300 bps stop that does protect it is hit on 34%
of trades and removes ~7 bps of the ~20 bps of gross. **The stop that protects the capital
destroys the edge.** That is a structural conclusion, not a tuning problem.

## 2. Component ledger, B1–B31

| component | source | decision | evidence |
| --- | --- | --- | --- |
| B21.3.x intent authority, position book, lifecycle, ledger, reconciliation, restart recovery, single-writer locks | B21.3.1–B21.3.4 | **PRESERVE_CORE** | canonical technical runtime baseline; unchanged by B31 |
| B26 public collector, durable segments, hashes, manifests, recovery | B26 | **PRESERVE_CORE** | live and healthy under B27.2R |
| B24 fifteen-minute multiyear panel + point-in-time universe | B24 | **PRESERVE_CORE** | the asset that made B31's high-power test possible |
| B25 causal folds, purging, block bootstrap, calibration discipline | B25 | **PRESERVE_CORE** | methodology reused throughout B31 |
| B29 event-level acquisition and five-second causal builder | B29 | **PRESERVE_OPTIONAL** | valid engineering; its 42-day *sample design* is the problem, not its code |
| B30 volatility scale law (HAR + robust latent filter), calibration harness | B30 | **PRESERVE_OPTIONAL** | scale forecasting is genuinely strong (oos R² 0.62–0.66) but not monetisable alone |
| One-minute official monthly kline execution panel | B31 | **PRESERVE_CORE** | 2,630,880 minutes, 100% coverage, zero gaps; the first honest fill layer in the project |
| Volatility-scaled cost model | B31 | **PRESERVE_CORE** | flat cost is optimistic for any policy that trades extreme volatility |
| B30 volatility-conditioned **momentum** | B30 | **DO_NOT_REPEAT** | refuted at t≈−4 with 190k windows; was a day-selection artefact |
| Regime-extreme day sampling as a development design | B29/B30 | **REJECT_HARMFUL** | it inverted the sign of the conditional effect and produced two campaigns of false direction |
| B30 causal optimal stopping | B30 | **REJECT_ECONOMIC** | already refuted in B30's own evaluation months |
| B30 distributional ML residual correction | B30 | **REJECT_ECONOMIC** | gate edge fell 46.4→23.3 bps, t 2.81→1.07 |
| B26 learned router, MoE, mean-CVaR selection | B26 | **REJECT_ECONOMIC** | net −504.79, worse than a simple average |
| B28 marked Hawkes, state-space pressure, lead-lag | B28 | **REJECT_ECONOMIC** | no gross edge or gross below cost |
| B29 integrated event-level mechanism | B29 | **REJECT_ECONOMIC** | ETH-dependent; 27 trades against a floor of 30 |
| B31 volatility-conditioned **reversion** | B31 | **REJECT_ECONOMIC** | real in gross on bar-close prices; does not survive one-minute fills, a hard stop and volatility-scaled cost |
| Instantaneous fills at the signal bar's close | B22–B30 implicitly | **REJECT_HARMFUL** | the single largest source of illusory edge found in this project |

## 3. Data plan actually executed

**HECHO.** Screening layer: B24 panel, read-only, `b24_multiyear_c5837d35e1ebe8836e05`,
2019-09-01…2024-12-31, 40 symbols, 15-minute. Sealed VALIDATION and TEST were never
opened; the loader refuses them structurally.

**HECHO.** Execution layer acquired for B31: `b31_minute_48a8dc4b6f146784` — official
public monthly one-minute USD-M perpetual klines, BTCUSDT and ETHUSDT, 2020-01…2024-12,
120 of 128 monthly archives (the four 2019 months predate the archive), each verified
against its published CHECKSUM. 2,630,880 minutes, coverage 1.000, longest gap 0 minutes.
Plus public funding history, 5,819 and 5,585 rows. GET only, no credentials.

**DECISIÓN.** External macro (Nasdaq, VIX, DXY, rates) was **not** acquired: no
credential-free official archive of comparable trustworthiness exists inside this pipeline,
and importing a weaker series would have contaminated the cost/benefit test it was meant to
inform. Cross-asset information was instead tested with additional Binance perpetuals from
the same authorised source — the 40-symbol tier comparison in §4.

## 4. Development evidence

**HECHO.** The reversion effect measured on the fifteen-minute panel with bar-close fills,
one-hour look-back, four-hour hold, top-10% causal volatility state, 2019-09…2022-12:

| tier | gross bps | t | p05 | trades/day |
| --- | --- | --- | --- | --- |
| BTCUSDT + ETHUSDT | +27.77 | 5.41 | +19.36 | 11.4 |
| top-10 liquid | +23.78 | 6.70 | +18.17 | 37.7 |
| all 40 symbols | +17.97 | 6.67 | +13.44 | 82.1 |

**HECHO.** It was *stronger* in the most liquid symbols, positive in 2020, 2021 and 2022
separately, and undamaged by a 30-minute execution delay. That is why it was worth building.

**HECHO.** Under the real engine — one-minute fills, one minute of latency, intrabar stop
ordering, mandatory daily flat with the full horizon required, volatility-scaled cost,
funding, one position, a daily loss limit — every one of the six predeclared candidates
collapsed. Development gross per trade fell to +20.73 bps against a mean cost of 18.26 bps,
t = 0.19.

## 5. Selection, freeze and confirmation

**HECHO.** On SELECTION (2023) **all six candidates had negative adverse-cost net PnL**:
C1 −1.17, C2 −67.91, C3 −123.16, C4 −89.16, C5 −16.41, C6 −78.04 USDT. The predeclared rule
ranked by adverse-cost net PnL and selected C1 — the least negative — on **17 trades**.

**LIMITACIÓN.** This is the process defect of B31. The contract specified a selection
*criterion* but not a selection *floor*, so a candidate set that had already failed was
allowed to proceed to confirmation, and the winner was chosen on a 17-trade sample that
carries no information. A future mission must require a positive selection-block result
before spending confirmation.

**HECHO.** Frozen candidate `dfb5cf0219b6a410…`: C1, expanding volatility reference, gate
quantile 0.95, four-hour hold, 300 bps hard stop. CONFIRMATION (2024) was then opened once:

| metric | value |
| --- | --- |
| closed trades | 61 over 33 trading days, 9 months |
| long / short | 40 / 21 |
| gross PnL | **+3.383 USDT** |
| net PnL | **−7.197 USDT** |
| adverse-cost net PnL | **−28.477 USDT** |
| profit factor | 0.899 |
| gross per trade | +5.55 bps against 17.31 bps of cost |
| maximum drawdown | 23.08 USDT |
| risk of ruin | 0.000 |
| exits | 44 horizon, 17 hard stop |
| by symbol | BTC +0.22, ETH −7.42 |

Nine predeclared floors failed, including `positive_net`, `positive_adverse_net`,
`profit_factor_above_one` and every concentration floor. Leave-one-out stress is negative
throughout (worst day −17.33, worst month −15.31, single symbol −7.42, worst-case fill
−28.48).

**DECISIÓN.** Confirmation is spent. The frozen artifact, its trade list and the result were
preserved before any analysis, as `PRESERVED_first_*` under the B31 research root. No second
confirmation was created and no parameter was retuned.

## 6. Cause analysis

Reproduce with `python -m b31final diagnose` — DEVELOPMENT only, run after preservation.
Each row changes exactly one assumption:

| variant | trades | net USDT | gross bps | t | stops |
| --- | --- | --- | --- | --- | --- |
| as confirmed | 760 | +20.5 | +20.81 | 0.20 | 261 |
| latency 0 minutes | 776 | −31.8 | +14.05 | −0.38 | 265 |
| hourly instead of 15-minute cadence | 618 | −128.8 | −2.72 | −1.58 | 214 |
| no hard stop | 605 | +42.2 | +24.65 | 0.53 | 0 |
| no funding charged | 760 | +19.4 | +20.81 | 0.19 | 261 |
| no daily loss limit | 760 | +20.5 | +20.81 | 0.20 | 261 |
| gate elevated ≥2 bars | 674 | +126.7 | +37.35 | 1.24 | 220 |
| gate elevated ≥4 bars | 536 | −35.7 | +12.44 | −0.46 | 205 |
| gate elevated ≥8 bars | 434 | −38.0 | +10.91 | −0.49 | 180 |

**HECHO.** Gross edge by volatility quartile *inside* the gate is **non-monotone**:
+32.57, −6.53, +10.78, +63.70 bps. `thesis_super_linearity_supported: false`.

**INFERENCIA.** The economic argument that justified trading only the extreme tail — that
reversion grows super-linearly in the volatility state while cost grows linearly — is not
supported once fills are realistic. The one variant that looks profitable, "gate elevated
≥2 bars" at +126.7 USDT, is non-monotone in its own tuning dimension (≥4 and ≥8 are
negative), reaches only t = 1.24, and would additionally require removing the mandatory
hard stop to hold up. It is noise, and it is recorded here so no future session mistakes it
for a lead.

**HECHO.** Funding and the daily loss limit are irrelevant (±1 USDT). Latency *helps*
slightly. The two things that matter are the hard stop and where inside a volatility episode
the position is opened.

## 7. Why this is a NO_PASS rather than a blocker

Data and compute were sufficient and are delivered: 190,000 independent windows, a gapless
one-minute execution panel, honest state-dependent costs. The mechanism was measured
precisely and it is economically insufficient.

**LIMITACIÓN.** The exploratory screen in §1.1 aggregated over the whole B24 TRAIN span
including 2024. No parameter was fitted there, and all design, fitting and bounded selection
used development and selection only, but the *sign* of the effect was observed with 2024
present. Disclosed in the contract as `exploratory_screening_disclosure`.

**LIMITACIÓN.** After confirmation was preserved, a mandatory-daily-flat clamp was corrected
and the reporting, status and cause-analysis modules were added, so the delivered package's
source hash (`245f8b69…`) postdates the confirmed hash (`f42e8c2c…`). Confirmation was not
re-run.

**PENDIENTE.** The one direction this mission did not exhaust: reversion executed with
**limit orders** rather than market orders. A mean reversion strategy naturally wants to post
inside the spread, which converts the dominant cost term from paid spread into earned rebate
and would change the ~18 bps cost materially. B31 did not test it because the one-minute
panel cannot establish fill probability for a resting order, and fabricating one would have
manufactured exactly the kind of optimistic fill this mission set out to eliminate. That
requires order-book or trade-level queue data and an explicit mandate.

## 8. What the final bot would have contained, and why it does not exist

The integrated candidate was: causal volatility state from a four-window realised-variance
blend; direction from the negative sign of the one-hour trailing return with **zero fitted
parameters**; a bounded gate on the causal volatility percentile; a fixed four-hour hold
with the whole horizon required before mandatory daily flat; a 300 bps hard stop triggered
on observed one-minute extremes; 100 USDT fixed notional on 250 USDT reference capital; one
position; a daily loss limit; volatility-scaled costs and realised funding.

It is not shipped because its gross edge on untouched history was +5.55 bps against 17.31
bps of cost. Promoting it because development looked good, or because removing the hard stop
would rescue it, is precisely the retrospective rescue the mission forbids.
