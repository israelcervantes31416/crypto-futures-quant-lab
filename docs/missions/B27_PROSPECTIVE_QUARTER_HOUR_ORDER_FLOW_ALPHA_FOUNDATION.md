---
title: B27 Prospective Quarter-Hour Order-Flow Alpha Foundation
mission_id: B27
status: PROPOSED
owner: Claude Code
verification_owner: Codex
project: crypto-futures-quant-lab
created: 2026-07-29
authority: durable_mission
scope: prospective foundation only
---

# B27 — PROSPECTIVE QUARTER-HOUR ORDER-FLOW ALPHA FOUNDATION

## 1. Purpose

Build the prospective data, preregistration, feature, shadow-decision, testing, and evidence foundation required to evaluate one new economic mechanism:

> Concentrated order-flow pressure around UTC quarter-hour boundaries may contain net intraday predictive information for future returns centered around approximately four hours.

This mission does **not** authorize Demo orders, live orders, strategy promotion, VALIDATION/TEST/OOS access, or claims of profitability.

## 2. Canonical Working Method

The project follows this sequence:

1. **Obsidian and canonical Markdown route the work.**
2. **Claude Code designs and implements one focal scientific unit.**
3. **Codex independently reproduces, measures, audits, and attempts to refute it.**
4. **Only Codex-confirmed findings are promoted back into Obsidian and canonical state.**

Claude Code and Codex must not write simultaneously to the same checkout or branch.

## 3. Binding Scientific State

Verify these facts against primary evidence before changing anything:

- `profitable_strategy_demonstrated = false`.
- B21.3.4 remains the canonical technical runtime baseline.
- B25 remains the canonical statistical research control and is `B25_TRAIN_NO_PASS`.
- B26 remains `B26_TRAIN_NO_PASS`, while its public collector and durability capabilities may be reused.
- The B25→B26 economic attribution is complete.
- Latest canonical main after attribution: `946dc22323db84f135ad69372b34dbc0e7a0bbe3`.
- B26 saved costs but destroyed substantially more gross alpha than it saved.
- E1, multi-horizon targets, and structural averaging are research clues only; they are not promoted strategies.
- The learned router, current competing hazards, and harmful standalone experts must not be inherited into the active path.
- VALIDATION, TEST, OOS, Demo trading, mainnet, and real money remain closed.

Primary attribution evidence:

- `docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`
- `docs/gates/b26/attribution/B25_B26_ATTRIBUTION_RESULT_2026-07-29.json`
- `docs/gates/b26/attribution/B25_B26_ATTRIBUTION_ARM_METRICS_2026-07-29.csv`

## 4. Research Question

Does public microstructure information concentrated around each UTC quarter-hour boundary contain prospective, causal, net intraday alpha for a primary holding horizon centered near four hours?

The mission must separately test:

1. predictive information;
2. gross economic value;
3. trading costs;
4. net economic value;
5. stability across time and symbols;
6. implementation feasibility;
7. shadow/runtime parity.

## 5. Economic Mechanism

```text
synchronized algorithmic activity
→ concentrated aggressive flow
→ pressure relative to available liquidity
→ incomplete short-horizon price adjustment
→ subsequent intraday return
```

This is a mechanism-first study. Do not start with model complexity.

## 6. Initial Reading Route

Read progressively. Start with no more than these files:

1. `AGENTS.md`
2. `docs/START_HERE.md`
3. `docs/NEXT_MISSION.md`
4. `01_KNOWLEDGE/INDEX.md`
5. `docs/gates/b26/attribution/B25_B26_ATTRIBUTION_REPORT_2026-07-29.md`
6. `docs/gates/b26/attribution/B25_B26_ATTRIBUTION_RESULT_2026-07-29.json`

Then use indexes, `rg`, direct references, and source ownership to open only what the mission requires.

Do not reconstruct the entire repository.

## 7. Scope

### 7.1 Collector Audit

Verify in code, manifests, tests, and durable logs whether B26 currently captures:

- aggregate trades;
- best bid/ask;
- order-book depth or depth snapshots/updates;
- liquidation events;
- mark price;
- funding state;
- open interest;
- exchange timestamps;
- local receive timestamps;
- sequence numbers;
- gaps;
- disconnects;
- resynchronization;
- clock drift.

Produce a binding matrix:

| Stream | Present | Source | Frequency | Exchange timestamp | Receive timestamp | Gap handling | Causal use | Quality verdict |
|---|---:|---|---|---|---|---|---|---|

Implement only public-data capabilities that are genuinely missing and indispensable.

### 7.2 Prospective Preregistration

Before inspecting future returns or computing economic results, freeze:

- exact universe;
- symbol eligibility;
- prospective collection start;
- development interval;
- untouched prospective confirmation interval;
- UTC quarter-hour event definition;
- observation window before/around the event;
- primary target horizon centered near four hours;
- any diagnostic horizon;
- signed aggressive flow;
- order-flow imbalance;
- depth imbalance;
- pressure-to-capacity ratio;
- spread;
- volatility state;
- liquidation intensity;
- open-interest change;
- funding state;
- LONG/SHORT/FLAT semantics;
- abstention;
- entry and exit timestamps;
- conservative taker execution;
- fees;
- spread/slippage;
- funding;
- impact proxy;
- purge and embargo;
- multiplicity family;
- statistical gates;
- economic gates;
- stopping rule;
- minimum event count;
- minimum sample duration.

The untouched prospective confirmation interval must not be opened during this mission.

### 7.3 Feature and Event Contracts

Implement deterministic causal contracts for:

- UTC quarter-hour alignment;
- signed trade classification;
- aggregation windows;
- book reconstruction;
- stale-book rejection;
- gap invalidation;
- cross-stream synchronization;
- publication delay;
- feature availability;
- missingness;
- symbol eligibility;
- target availability;
- no-future-data enforcement.

Every feature must have a documented timestamp meaning and publication rule.

### 7.4 Baseline Model

Use the simplest interpretable baseline capable of testing the mechanism.

Permitted initially:

- signed score;
- linear or regularized linear model;
- monotone threshold rule;
- simple fixed aggregation;
- explicit abstention.

Prohibited in this mission:

- mixture-of-experts;
- learned routers;
- competing hazards;
- reinforcement learning;
- transformers;
- deep neural networks;
- massive hyperparameter search;
- retrospective horizon selection;
- maker-fill assumptions without empirical evidence;
- retrospective promotion of E1, H48, structural averaging, or any B25/B26 arm.

### 7.5 Shadow Protocol

Implement public-data-only shadow decisions with:

- zero orders;
- zero authenticated endpoints;
- zero credential access;
- deterministic decision IDs;
- causal feature snapshot;
- LONG/SHORT/FLAT decision;
- abstention reason;
- observable entry reference;
- observable exit reference;
- conservative cost estimate;
- incremental ledger;
- restart-safe journaling;
- end-of-day accounting;
- reproducible replay.

Do not declare economic PASS while data collection is still underway.

## 8. Testing Requirements

At minimum add focal tests for:

- quarter-hour event alignment;
- exchange vs receive timestamps;
- no future leakage;
- publication-delay enforcement;
- depth-sequence gaps;
- reconnect and resync;
- stale data;
- deterministic feature reconstruction;
- signed-flow calculation;
- book imbalance;
- cross-stream synchronization;
- missing-data fail-closed behavior;
- zero authenticated calls;
- zero orders;
- sealed-partition protection;
- deterministic shadow decisions;
- ledger reconciliation;
- restart recovery;
- no overnight position semantics in later runtime integration.

Run focal tests first and the canonical suite before freeze or merge.

## 9. Required Artifacts

Create durable, reviewable artifacts for:

1. collector capability matrix;
2. prospective preregistration JSON;
3. data contract;
4. event contract;
5. feature schema;
6. shadow protocol;
7. test evidence;
8. security and sealed-partition evidence;
9. implementation report;
10. Codex verification handoff;
11. minimal canonical-state update;
12. minimal Obsidian update.

The Codex handoff must state precisely:

- what changed;
- what did not change;
- exact files and commits;
- exact hypotheses;
- exact frozen parameters;
- exact untouched confirmation data;
- exact commands to reproduce;
- known limitations;
- claims Claude is not authorized to make.

## 10. Git Workflow

Claude Code owns the complete Git workflow:

1. verify clean synchronized `main`;
2. create one focal branch;
3. preregister before economic inspection;
4. implement the smallest sufficient diff;
5. run focal validation;
6. run canonical validation before commit;
7. inspect staged diff;
8. commit;
9. push;
10. create PR;
11. inspect remote diff and checks;
12. merge only if technical gates pass;
13. synchronize `main`;
14. delete local and remote branch;
15. leave the working tree clean.

No direct unreviewed development on `main`.

## 11. Acceptance Criteria

The mission passes only when:

- the collector audit is primary-evidence based;
- all indispensable public streams are available or explicitly blocked;
- the prospective protocol is frozen before outcome inspection;
- an untouched prospective confirmation interval is defined and preserved;
- features are causal and deterministically reconstructible;
- shadow mode cannot place orders;
- no credentials are accessed;
- no sealed partition is opened;
- focal and canonical tests pass;
- artifacts are complete;
- the Codex handoff is reproducible;
- Git is clean and synchronized.

## 12. Explicit Non-Goals

This mission must not:

- claim that a profitable strategy exists;
- open VALIDATION, TEST, OOS, or the prospective confirmation interval;
- place Demo or live orders;
- change mainnet protections;
- increase leverage;
- use leverage to rescue economics;
- tune against already observed confirmation results;
- combine many mechanisms;
- build the final portfolio;
- delete frozen B25/B26 components required for reproduction;
- rewrite the whole documentation system;
- start a second campaign.

## 13. Completion Status

Return exactly one:

- `B27_PROSPECTIVE_FOUNDATION_READY`
- `B27_PROSPECTIVE_FOUNDATION_READY_WITH_RESERVATIONS`
- `B27_PROSPECTIVE_FOUNDATION_BLOCKED`

## 14. Next Step After Claude

After Claude completes this mission, stop.

Codex must then receive a separate verification mission to:

- reproduce the collector and feature contracts;
- audit timestamps and leakage;
- verify preregistration timing;
- recompute deterministic outputs;
- inspect Git and evidence;
- attempt to falsify the mechanism;
- confirm that the prospective confirmation interval remained untouched;
- classify the foundation as PASS, PASS_WITH_RESERVATIONS, or BLOCKED.

Only Codex-confirmed facts may be promoted into Obsidian as canonical.
