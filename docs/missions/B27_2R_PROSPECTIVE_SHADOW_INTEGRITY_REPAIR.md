---
title: B27.2R Prospective Shadow Integrity Repair
mission_id: B27.2R
status: AUTHORIZED
owner: Codex
project: crypto-futures-quant-lab
priority: critical
created: 2026-07-29
updated: 2026-07-30
depends_on:
  - "[[B27_2_PROSPECTIVE_ORDER_FLOW_SHADOW_TO_DEMO]]"
related:
  - "[[B27_1_ORDER_FLOW_ALPHA_TO_DEMO_SPRINT]]"
  - "[[CURRENT_PROJECT_STATE]]"
  - "[[RESEARCH_INDEX]]"
evidence:
  - "b27flow/prospective.py"
  - "b27flow/__main__.py"
  - "docs/gates/b27/B27_2_FROZEN_CANDIDATES.json"
  - "docs/gates/b27/B27_2R_REQUIREMENT_TEST_MAP.json"
  - "tests/test_b27_2r_integrity.py"
next_action: Repair prospective validity, quarantine any contaminated shadow state, and restart a trustworthy frozen campaign.
tags:
  - mission
  - codex
  - trading
  - order-flow
  - prospective
  - integrity-repair
---

# B27.2R — PROSPECTIVE SHADOW INTEGRITY REPAIR

## 1. Mission objective

Repair the B27.2 prospective order-flow shadow so that every observation, decision, outcome, progress metric, promotion gate, and terminal decision is causally valid, restart-safe, uniquely counted, operationally observable, and impossible to reinterpret retrospectively.

This is a focused scientific-engineering repair. It is not a new alpha campaign, a general audit, or an invitation to add model complexity.

The collector may continue gathering public data. No mainnet, real money, authenticated market call, order transmission, VALIDATION, TEST, or OOS access is authorized.

## 2. Why this repair is mandatory

The existing implementation contains defects capable of invalidating a favorable prospective result:

1. book and depth observations are indexed at second resolution even though the scan extends beyond the decision boundary, allowing a same-second observation after `t0` to become the selected feature value;
2. automatic backfill can include boundaries before the immutable prospective start;
3. a missing exit reference is marked as settled and silently excluded from economic metrics;
4. the promotion gate does not actually enforce timestamp causality or journal-ledger reconciliation;
5. elapsed time between first and last boundary is treated as consecutive operational time;
6. valid market events are counted once per candidate, multiplying one symbol-boundary event by three;
7. status does not verify exactly one shadow writer;
8. the next-action message may say “keep collecting” while shadow is stopped;
9. final `decide` can be run repeatedly on changing samples and overwrite the prior verdict;
10. permissive JSONL reading can silently discard malformed durable records.

A prospective campaign that does not correct these issues cannot authorize Demo.

## 3. Authority and frozen economics

The economic content of B27.2 remains frozen:

- V1, V2, and V3 only;
- original signs, formulas, thresholds, universe, event grid, four-hour horizon, eligibility rules, and cost model;
- no sign reversal;
- no threshold retuning;
- no additional candidate;
- no new model class;
- no maker-fill assumption;
- no leverage rescue.

This repair may change only data semantics, causal indexing, durability, accounting, status, process supervision, and promotion-gate correctness.

## 4. Required reasoning standard

Work from primary evidence and reconstruct the exact state transitions of:

```text
collector row
→ causal feature snapshot
→ symbol-boundary market event
→ candidate decision
→ delayed execution reference
→ four-hour outcome
→ cost attribution
→ ledger settlement
→ sample progress
→ terminal promotion decision
```

Use adversarial reasoning. For every favorable path, attempt to construct a counterexample involving:

- same-second future data;
- process restart;
- duplicated line;
- truncated JSONL row;
- missing exit;
- stale feed;
- collector gap;
- shadow gap;
- two writers;
- clock discontinuity;
- repeated final decision;
- partial migration from an earlier build.

Do not merely patch symptoms. Establish invariants and enforce them in code and focal tests.

## 5. Required repairs

### 5.1 Millisecond-causal market state

Replace second-only selection semantics for book and depth with full exchange timestamp semantics.

For any feature evaluated at boundary `t0`:

```text
selected_exchange_time_ms <= t0
```

must be mechanically enforced.

Requirements:

- retain `exchange_time_ms` for each usable book and depth observation;
- select the latest non-stale observation not later than `t0`;
- never overwrite an earlier same-second value with a later post-boundary value and then use it at `t0`;
- preserve the delayed execution reference separately;
- add a test where pre-boundary and post-boundary updates share the same integer second.

The delayed entry/exit execution reference may occur after the boundary only according to the frozen publication-delay and lookup rule. Feature state may not.

### 5.2 Immutable prospective epoch

Create one durable prospective epoch record containing at least:

- schema;
- campaign ID;
- frozen candidate hash;
- repaired code commit;
- collector build;
- `prospective_start_ms`;
- `prospective_start_utc`;
- universe;
- event grid;
- horizon;
- cost-model hash;
- creation timestamp.

The epoch must be immutable after the first accepted prospective boundary.

No decision may be journaled for:

```text
boundary_ms < prospective_start_ms
```

The runner must fail closed if the epoch is missing, inconsistent, or points to a different frozen hash.

### 5.3 Safe backfill

Backfill is permitted only to recover boundaries that:

- are at or after the immutable prospective start;
- belong to the current frozen campaign;
- were missed because of a restart or transient process failure;
- can be reconstructed from already durable causal data.

Backfill must never import pre-freeze or pre-epoch observations.

The default shadow startup must not silently backfill arbitrary historical hours.

### 5.4 Existing shadow-state disposition

Inspect the current B27.2 shadow directory before modifying it.

Determine whether any existing decision may be affected by:

- same-second look-ahead;
- pre-epoch backfill;
- invalid elapsed-time accounting;
- duplicated event counting;
- missing-exit exclusion;
- incompatible build semantics.

Do not edit existing JSONL records in place.

If validity cannot be proven for every existing decision:

1. stop the shadow safely;
2. preserve the collector;
3. move the complete existing shadow state to a timestamped quarantine directory;
4. write a compact quarantine manifest with hashes, row counts, build, reason, and original path;
5. create a clean shadow directory;
6. establish the repaired immutable prospective epoch;
7. restart from the next valid quarter-hour boundary.

Do not selectively remove losing or problematic rows.

### 5.5 Missing exit semantics

A missing exit reference must never disappear silently from evaluation.

Implement explicit states such as:

- `PENDING_EXIT`;
- `RETRYABLE_MISSING_EXIT`;
- `TERMINAL_INVALID_DATA`;
- `SETTLED`.

Requirements:

- a retryable missing exit is not added to the terminal-settled identity set;
- retry continues within a bounded, documented recovery window;
- after the window, the outcome becomes terminally invalid;
- any terminally invalid actionable trade fails the promotion-validity gate;
- metrics report pending, invalid, and settled counts separately;
- no missing exit is silently omitted from reconciliation.

### 5.6 Strict durable-record integrity

Keep tolerant reading only for non-authoritative diagnostic views if necessary.

For journal, snapshot, ledger, epoch, and final decision authority:

- reject malformed JSON;
- detect truncated trailing rows;
- detect duplicate IDs;
- detect duplicate symbol-boundary snapshots;
- detect conflicting duplicates;
- verify schema;
- verify frozen hash;
- verify campaign ID;
- report exact file and line;
- fail promotion on any unresolved integrity error.

Do not silently `continue` past malformed authoritative rows.

### 5.7 Journal-ledger reconciliation

Implement an explicit reconciliation result covering:

- every actionable journal decision;
- exactly zero or one current ledger state per decision;
- no unknown ledger decision ID;
- no duplicate terminal settlement;
- causal entry timestamp;
- causal exit timestamp;
- correct four-hour boundary relation;
- consistent symbol, side, notional, and candidate;
- recomputed gross PnL;
- recomputed fees, spread, slippage, impact, funding, total cost, and net PnL;
- pending and terminal-invalid counts;
- aggregate arithmetic equality.

The promotion gate must require reconciliation PASS.

### 5.8 Consecutive operational hours

Replace endpoint elapsed time with actual contiguous coverage.

Define a documented tolerance around the quarter-hour schedule.

Requirements:

- track eligible boundaries in order;
- identify interruptions;
- compute the longest current consecutive run;
- reset or break the run when the allowed gap is exceeded;
- report total span and consecutive operational time separately;
- use consecutive operational time for the frozen 72-hour condition.

Collector uptime alone is not sufficient. Shadow boundary coverage and required market-data fitness must support the interval.

### 5.9 Unique valid-event counting

Define one valid market event as:

```text
(symbol, boundary_ms)
```

with causally valid feature state.

Count that event once, regardless of the number of frozen candidates evaluated on it.

Report separately:

- unique valid market events;
- candidate evaluations;
- actionable decisions;
- FLAT decisions;
- abstentions;
- settled round trips.

Use unique valid market events for the 1,000-event minimum.

### 5.10 Single-writer process authority

Add explicit process supervision for the shadow.

Status must detect:

- zero shadow writers;
- exactly one shadow writer;
- more than one shadow writer;
- stale heartbeat;
- process alive but heartbeat stale;
- heartbeat fresh but process absent;
- build mismatch;
- campaign/epoch mismatch.

The operational state is RUNNING only when exactly one correct shadow process exists and its heartbeat is fresh.

The start script must refuse to launch a second writer.

The stop script must identify the correct campaign process and leave a durable stop record.

### 5.11 Correct next-action logic

The next action must prioritize operational truth:

1. collector absent/stale;
2. collector writer count invalid;
3. shadow writer count invalid;
4. epoch mismatch;
5. frozen hash mismatch;
6. integrity/reconciliation failure;
7. sample incomplete;
8. final decision available;
9. human Demo authorization required.

Never say “keep collecting” when the shadow process is not validly running.

### 5.12 Exactly-once terminal decision

The final promotion decision must be immutable and exactly once.

At the first terminal evaluation, persist:

- schema;
- campaign ID;
- epoch hash;
- frozen candidate hash;
- code commit;
- exact cutoff boundary;
- sample counts;
- consecutive operational hours;
- journal hash;
- snapshot hash;
- ledger hash;
- reconciliation result;
- candidate metrics;
- all gate checks;
- selected candidate or NO_PASS;
- creation timestamp.

After this terminal record exists:

- `decide` must return the existing result;
- it must not reevaluate a larger sample;
- it must not overwrite the file;
- changing the result requires a new explicitly authorized campaign.

`SAMPLE_INCOMPLETE` may remain a nonterminal read-only evaluation and must not create a terminal decision.

## 6. Operator surface

Keep one compact command:

```powershell
python -m b27flow status
```

It must report at least:

- repository HEAD;
- collector build and writer count;
- shadow build and writer count;
- epoch/campaign ID;
- prospective start;
- heartbeat age;
- latest boundary;
- unique valid events / 1,000;
- candidate evaluations;
- actionable decisions;
- settled, pending, and invalid outcomes;
- current consecutive operational hours / 72;
- total observed span;
- V1/V2/V3 net PnL and PF;
- integrity state;
- reconciliation state;
- gate state;
- Demo state;
- exact next action.

Keep JSON output for machine-readable inspection.

## 7. Advanced mathematics boundary

Do not implement Hawkes, advanced state-space, change-point, Bayesian, transformer, neural-SDE, optimal-stopping, or multivariate lead-lag models inside this repair.

Those methods require a separate post-B27.2 economic mission because adding them now would:

- alter the frozen campaign;
- contaminate prospective interpretation;
- combine mechanism discovery with infrastructure repair;
- prevent attribution of improvement.

At completion, record only a concise `next_action` stating that the next alpha mission, if authorized, should evaluate:

1. marked multivariate Hawkes order-flow state;
2. robust online state-space filtering;
3. online change-point detection;
4. distributional prediction with adaptive conformal abstention;
5. later, optimal stopping/execution.

Do not create a large literature report.

## 8. Tests required

Add focused tests for at least:

- same-second pre/post-boundary causality;
- no pre-epoch decision;
- safe post-epoch backfill;
- duplicate decision ID;
- conflicting duplicate snapshot;
- malformed/truncated authoritative JSONL;
- missing exit retry;
- terminal invalid exit;
- promotion blocked by invalid outcome;
- journal-ledger mismatch;
- PnL recomputation mismatch;
- consecutive-hours interruption;
- unique event counting across three candidates;
- zero, one, and two shadow writers;
- stale-heartbeat combinations;
- build or epoch mismatch;
- exactly-once terminal decision;
- second `decide` returning the immutable original result.

Run focal tests first and the canonical suite once before merge.

## 9. Git workflow

Use one focal branch and one PR unless a genuine safety blocker requires isolation.

Codex owns:

- clean synchronized `main`;
- incorporation of this mission;
- targeted implementation;
- focal tests;
- quarantine and repaired operational restart when required;
- one canonical suite run;
- diff review;
- commit;
- push;
- PR;
- remote review;
- merge;
- branch deletion;
- synchronized `main`;
- clean working tree.

Do not merge if the repaired prospective shadow is not operationally observable.

## 10. Deliverables

Provide a compact final report containing:

1. confirmed defects;
2. exact code corrections;
3. disposition of the existing shadow state;
4. quarantine path and hashes if used;
5. new prospective epoch;
6. collector continuity;
7. shadow process and build;
8. causal and reconciliation tests;
9. status output;
10. new sample counters;
11. files changed;
12. tests;
13. commit, PR, merge, and final Git state;
14. one next action.

## 11. Completion states

Return exactly one:

- `B27_2R_REPAIRED_PROSPECTIVE_RESTARTED`
- `B27_2R_REPAIRED_READY_TO_START`
- `B27_2R_BLOCKED`

## 12. Non-negotiables

- Preserve public collector data.
- No in-place rewriting of existing authoritative shadow records.
- No selective deletion of outcomes.
- No retuning.
- No new candidate.
- No new alpha model.
- No Demo orders during repair.
- No mainnet.
- No real money.
- No credentials.
- No VALIDATION, TEST, or OOS.
- No profitability claim.
