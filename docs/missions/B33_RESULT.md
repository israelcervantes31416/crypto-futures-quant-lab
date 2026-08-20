---
title: B33 result — futures flow, positioning and microstructure alpha
mission_id: B33
status: CLOSED
final_state: B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH
authority: USER 2026-07-30
created: 2026-07-31
evidence:
  - "docs/evidence/B33_FINAL_RESULT.json"
  - "docs/evidence/B33_ARTIFACT_MANIFEST.json"
related:
  - "[[B33_FUTURES_FLOW_POSITIONING_MICROSTRUCTURE_ALPHA]]"
  - "[[B33_SCIENTIFIC_OPINION]]"
tags: [mission, result, futures, open-interest, funding, microstructure, no-pass]
---

# B33 — result

**Final state:** `B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH`.
`profitable_strategy_demonstrated=false`. CONFIRMATION was never opened. No
freeze, leverage profile, shadow, Demo, credential, order or real money was used
at any point.

## What was asked and what was answered

B33 asked whether futures flow, positioning and microstructure contain alpha that
price alone does not. The answer is specific rather than rhetorical, and it is
worse for the hypothesis than "not enough":

**Conditioning on open interest, positioning and funding did not merely fail to
add value over a price-only policy trading at the same frequency — it subtracted
value.** Across all twelve finalists, the frequency-matched OHLCV-only control
earned more, by a factor of 2.3× to 3.4× on the best candidate. The new
information's job was to filter; what it filtered out was profitable.

## The preregistered opinion, and how it fared

The opinion registered before any search named open interest as the one variable
mechanically orthogonal to OHLCV: price says where trades happened and volume
says how much, but only open interest says whether a trade *created* or
*destroyed* risk. The economic actor was the levered position closing under
margin pressure, which cannot wait for a better price.

It named three falsification conditions. Two of the three fired.

## Data gate: PASS, with two categories proven absent

18,930 official Binance Vision archives, every one verified against its published
SHA-256 before being committed. Zero missing, zero failed. Ten USD-M perpetuals,
2021-12-01 to 2026-07-01, 481,824 five-minute bars per symbol, 50,265 settled
funding events with no duplicates and strictly increasing timestamps.

Two categories were proven absent by probing the archive rather than assumed:

- **USD-M liquidation history is not published at all.** Forced flow is therefore
  proxied by open-interest change and never fabricated. COIN-M publishes
  liquidations only for 2023-06-25 to 2024-10-14, on different instruments.
- **USD-M best bid/ask exists only for 2023-05-16 to 2024-03-30**, 320 days, and
  no L2 depth deltas are published at any date. Queue position is unknowable, so
  **maker was not modelled and every fill in B33 crosses the spread.**

Coverage limits are recorded rather than smoothed: price 99.70–100%, open
interest 99.86–99.93%, premium 99.82%, global long/short ratio 98.7%, and the
top-trader ratios only 80.7% with gaps up to 102 days.

## Mechanism study, before any model

Conditional on a price move of a given size, does knowing whether open interest
rose or fell change what happens next?

Yes, and the structure is coherent. Of 240 cells, 34 separated from zero against
12 expected by chance at 95%. The strongest is a **forced long unwind**: a drop of
at least 3σ over 4–12 hours with open interest falling is followed by a bounce of
**+25 to +57 bps over the next 1–12 hours**, hit rates 0.60–0.64, medians close to
the means. The same-sized drop without the open-interest condition returns only
+3.7 to +24 bps. At three days the sign flips hard negative: unwinds continue over
multi-day windows even where they bounce over hours.

But the honest aggregate is the one that matters. Across all 240 cells, the median
incremental value of conditioning on the open-interest state, over conditioning on
the same price move alone, is **+1.9 to +4.4 bps** depending on the state. The
adverse round trip is 16 bps.

A note on discipline: a single-symbol BTC preview run before the full panel existed
suggested the *opposite* direction for this state. The sign was left for the full
ten-symbol panel to decide, and it reversed.

## Where the primary hypothesis actually died

The forced-unwind bounce reached DEVELOPMENT screening with a real gross edge:
824 campaigns, **30.70 bps mean gross** against the 16 bps adverse round trip, net
+12,401, profit factor 1.177.

It was discarded for chronological instability, and the split is the finding:
**−3,137 in the first half of DEVELOPMENT and +15,538 in the second.** The first
half is 2022 — the year of the largest forced liquidations in the sample. The
mechanism failed precisely when the mechanism should have been strongest, which
means the state was not identifying a mechanical bounce; it was identifying
conditional long beta.

## Families

- **A — aggressor flow and liquidity: zero survivors** out of 216 trials. This
  reproduces B22, B27 and B28 on a different panel and a longer window.
- **B — positioning and open interest: 20 survivors** of 2,160. The survivor was
  not the mechanism the event study supported. It was `NEW_LONGS`, whose own
  mechanism cells show hit rates of 0.39–0.49 with negative medians beside
  positive means — a right tail, not an edge.
- **C — funding, premium and crowding: 20 survivors** of 288. All were long when
  three-day cumulative funding was deeply negative: taking the side the crowd
  pays. In DEVELOPMENT it earned +31,505 with a quarter of that from collected
  carry. Out of sample it decayed to +4,186 at best, and two of its finalists
  turned negative.

## SELECTION: zero eligible, unanimously

2,664 trials, 40 survivors, 40 exact replays, 12 finalists. Nothing was promoted.

Three criteria failed for **all twelve** finalists:

| Criterion | Finalists failing |
|---|---|
| `new_information_is_incremental` | 12 / 12 |
| `multiple_testing_adjusted` | 12 / 12 |
| `month_concentration` | 12 / 12 |
| `positive_quarters` | 10 / 12 |
| `both_halves_positive` | 8 / 12 |
| `symbol_dependence` | 8 / 12 |

The first is the one that answers the mission. The OHLCV-only control keeps the
candidate's side, lookback, exits and holding cap, differs only in never reading
open interest, positioning, funding or premium, and has its threshold calibrated
so the two trade about as often. **It beat every single finalist.** That is
falsification condition 1 from the preregistered opinion, met exactly.

The best candidate makes the size of it concrete:

| | Adverse net PnL |
|---|---|
| `B_POSITIONING` finalist | **+10,770** |
| Same policy with open interest removed | **+24,873 to +36,143** |
| Incremental value of open interest | **−14,102 to −25,373** |

The candidate is not weak in isolation. It earns +12,117 / +10,770 / +10,000 /
+8,566 across BASE, ADVERSE, PERTURBED and SEVERE — positive under every cost
scenario including the severe one. Profit factor 1.336 on 192 campaigns, Sharpe
0.85, drawdown 4.8%, Expected Shortfall 1.12%, risk of ruin 0.0000, five of six
quarters positive. It beats all five null controls decisively; every null is
heavily negative. On its own numbers it looks like a business.

It fails because the price-only version of itself is two to three times better.

The second failed criterion says no candidate's Deflated Sharpe reached 0.95
against the trial count — the best was 0.0026. The third says every candidate
depended on a single month for more than 35% of its net PnL; the best was 48.9%.

A necessary caveat against over-reading the control: the OHLCV-only policy that
wins here is essentially "buy after a strong twelve-hour up-move", which is B32
territory, and B32 already showed that family fails its own floor on stability.
The control winning does not make the control a strategy. It means the new
information subtracted.

Because `eligible_count = 0`, CONFIRMATION was never opened and 2025-07-01 to
2026-07-01 remains unconsumed. `python -m b33flow confirmation` refuses with
"no candidate cleared the immutable selection floor", and
`python -m b33flow leverage-profiles` refuses with "CONFIRMATION was never
opened; leverage cannot be evaluated".

## Why this is not B32 repeated

B32 failed on stability with price-only mechanisms. B33 failed on **incrementality**:
its candidates were not worse than B32's, they were indistinguishable from a
price-only policy trading at the same frequency. That is a different and more
useful negative result, because it prices the new information rather than merely
rejecting a candidate.

## Failure cause

Recorded in the evidence as `INSTABILITY`, with ten of twelve finalists
gross-positive and ten net-positive under adverse costs. It is not missing data —
the gate passed and the panel is dense. It is not absent gross edge — the
forced-unwind mechanism cleared cost gross, and most finalists made money.

The binding causes are **negative incremental value** and **chronological
instability**. The information is real and measurable; acting on it costs more
than it returns, and the periods where it works are not the periods where the
mechanism predicts it should.

This extends B31 rather than contradicting it. B31 established that cost against
excursion is the wall. B33 asked what genuinely new information would be worth
against that wall and measured the answer: a median of a few basis points in the
event studies, and a negative contribution once a policy has to act on it.

## What was preserved

Engine, checksum-verified acquisition, causal panel, data gate, mechanism studies,
complete trial registry including every failure and every discard reason, exact
replay with capacity, partial fills and cancellations, per-campaign ledgers, and
77 focal tests. The leverage wrappers were written and are tested, and they
refuse to run: they check CONFIRMATION first and it never passed.

Nine defects were found and fixed during construction, each committed separately.
Two mattered scientifically: DEVELOPMENT screening could let a campaign exit up to
three days into SELECTION, and a strict rolling-window rule let one missing bar in
a thousand delete half the z-scored history.
