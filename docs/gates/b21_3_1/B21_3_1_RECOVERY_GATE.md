# B21.3.1 — Autonomous economic runtime recovery gate

**Status:** TECHNICAL_HARDENING_COMPLETE; Demo preflight, live real-slot
observation and the order-lifecycle probe all PASS; the hold-across-real-closes
probe with a live position and the natural campaign remain pending
**Canonical for:** the B21.3.1 defect recovery, its evidence and the identity
binding of any later gate.
**Authority:** USER mandate 2026-07-25 (autonomous economic runtime recovery).
**Supersedes:** nothing. B21.3 and PR #63 are preserved untouched.
**Does not contain:** any profitability claim, any authorisation for mainnet or
real money, or any `B21_3_1_DEMO_RUNTIME_RUNNING` declaration.

## Identity binding

| Field | Value |
|---|---|
| Worktree | `C:\Users\israe\OneDrive\Escritorio\Trading-b21-3-1` |
| Branch | `bot/b21-3-1-autonomous-economic-runtime` |
| Base HEAD | `0ba96aef84bcb5a6842aaa55e40d54ae9db2bea8` (B21.3) |
| Draft PR | #64 → `bot/b21-3-aggressive-live-decision-runtime` |
| Runtime root | `…\track_b\b21_3_1` (B21.3 root untouched) |
| Frozen config SHA-256 | `0fbdfad70e23c6a61204652fb5a7409ce69364687346181f0b8c6478b98208aa` (unchanged) |
| Champion SHA-256 | `f7da639e917dd6fb6212c0e2411601a1373f666e71c6fb1a24094335f0e1188a` (unchanged) |
| Runtime contract | `b21-3-1-autonomous-economic-runtime-v1` |
| Intent model | `b21-3-1-intent-v1` |
| Account | Binance Futures **Demo** only, `https://demo-fapi.binance.com` |

The economic freeze is deliberately **unchanged**: champion, candidate,
leverage table and universe are byte-identical to B21.3, so any economic
difference must come from the runtime rather than from a quietly retuned
policy. What B21.3.1 versions is the *operational* contract.

## P0 — premature exit (reproduced, then removed)

Root cause: `Decision.targets` was populated only from **new entry signals**,
and the frozen champion emits entry candidates only on hourly closes
(`strategy.py:495`). `runtime.py:2676-2695` treated a symbol's absence from
that dict as an exit instruction, so an empty dict meant *close everything*.
`FrozenChampion.book` was serialised and restored but never assigned anywhere:
dead state, not desired-position persistence.

Reproduction on the base HEAD, before any fix
(`docs/gates/b21_3_1/evidence/B21_3_1_P0_REPRODUCTION.json`): entry at 16:00
(DAY_TSMOM LONG, z=4.114, net edge +0.002864, level 3 / 4x), then
`CHAMPION_TARGET_EXIT` dispatched at 16:15, 16:30 and 16:45, surviving a
checkpoint round trip and restart.

Fix: `b21_3bot/intent.py` — explicit intention model
(`entry_candidates / entry_signals / desired_positions /
maintained_positions / resize_intents / explicit_exit_signals / risk_exits`),
durable `PositionRecord`, `HoldingHorizons` and an `IntentResolver` giving
every open position exactly one explicit action per slot. `targets` was
renamed to `entry_targets` and `signals` to `entry_signals` so an empty dict
can no longer be mistaken for a close instruction.

### Horizon contract, reconciled with the frozen policy

| Horizon | Value |
|---|---|
| Minimum ordinary hold | 2 h from first fill |
| Central review | ~4 h |
| Ordinary maximum | `min(first_fill + 8 h, next 23:45 decision)` |
| Absolute hard cap | 23 h from first fill |
| Midnight crossing | **not permitted** — the frozen policy is daily forced-flat |
| `RESIZE_UP` | **disabled**; no replay has shown scaling into a winner is valid |

Before `minimum_hold_until` only stop, take profit, safety, forced flat and the
hard cap may exit. An ordinary score decay can no longer cut a position short.

## P1 — contradictory STOPPED status (fixed)

`service.status()` now separates `last_known_state` (historical, nothing
deleted), `current_operational_state`, `data_freshness`, `process_liveness`,
`account_state` and `execution_capability`. A capability requires a live
engine **and** fresh evidence; nothing is inherited from the snapshot. The
STOPPED floor is applied by construction, not with `assert`.
`dashboard.required_view` had the same defect and was fixed the same way.

## Additional defects found and fixed

| # | Defect | Consequence if unfixed |
|---|---|---|
| 1 | `loss_state`, `current_level`, `adding_to_loser` and beta/ES penalties were never passed — dead parameters | losses could not reduce leverage |
| 2 | candidate beta used as portfolio beta in the binding leverage path | concentrated factor bets under-penalised |
| 3 | no edge safety margin | 5x/6x on a barely-positive point estimate |
| 4 | off-hour abstention reported `NO_POSITIVE_NET_EDGE_AT_FROZEN_THRESHOLD` | diagnostic falsehood: nothing was evaluated |
| 5 | `latest_intent`/`RUNTIME_CONTRACT` had no consumer; actions never reached status | operator cannot tell HOLD from "nothing happened" — how the P0 stayed invisible |

Two defects introduced during the change and fixed, recorded because they are
the same class: treating `NOT_RUN` reconciliation as failure would have
liquidated every tracked position on a cold start; and
`account["unknown_positions"]` is a **count**, so the first version would have
raised on `sorted(int)`.

## Evidence

| Artefact | Content |
|---|---|
| `evidence/B21_3_1_P0_REPRODUCTION.json` | P0 reproduction on the base HEAD, hashed |
| `evidence/B21_3_1_MUTATION_VALIDATION.json` | 11/11 mutations killed; two coverage gaps found and closed |
| `evidence/B21_3_1_VALIDATION_RESULT.json` | full-suite numbers and the triage of every failure |
| `evidence/B21_3_1_LIVE_DEMO_EVIDENCE.json` | preflight, real-slot observation and probe summaries with artefact hashes |
| runtime root `evidence/preflight.json` | Demo preflight, **PASS**, 0 orders |
| runtime root `evidence/real-slot-preflight.json` | 3 consecutive real closes + verified restart, **PASS** |
| runtime root `evidence/probe.json` | Demo order lifecycle probe, **PASS 23/23** |
| runtime root `evidence/stress-120000.json` | 120,000-event stress, 0 orders |

## Live Demo results

| Item | Result |
|---|---|
| Preflight | **PASS**, zero failing checks, 0 orders sent |
| Real-slot observation | **PASS** — 3 consecutive real 15-minute closes from exact closed bars, genuine process restart between them (PIDs 22584 → 11424), first post-restart decision was the next slot, natural abstention with 0 signals |
| Order-lifecycle probe | **PASS 23/23** — ISOLATED margin, leverage 2x then 3x, entry ack and fill over the authenticated stream, stop and take-profit Algo orders, exchange-verified protective coverage, Algo adjustment, reduceOnly exit, sibling cancellation, position/orders zero, final reconciliation PASS, restart posterior |
| Account | flat before and after; equity 4998.49917965 → 4998.45053902 USDT (probe fees 0.04864063, `strategy_pnl_credit=false`) |
| Unknowns | 0 positions, 0 orders |

What the probe does **not** cover: holding a live Demo position across
consecutive real 15-minute closes. That specific property — the one the P0
broke — is proven deterministically by the runtime tests (including restart
mid-exit) and by replay parity, but not yet with a live position on the
exchange.

## Validation

- 241 B21 tests PASS (28 inherited B21.3, 114 B21.1/B21.2, 99 new B21.3.1).
- Stress harness 120,000 events **PASS**; 0 Demo orders, 0 mainnet orders.
- Mutation testing: **11/11 killed**; the suite is demonstrably load-bearing.
- Replay ↔ runtime lifecycle parity: identical matrix SHA-256, comparator
  proven non-vacuous. `economic_parity_established=false` by design.
- Repo validator: **PASS [repo]**.
- `git diff --check` clean; `compileall b21_3bot` clean.
- Endpoint scan: the only `fapi.binance.com` is the public unauthenticated
  endpoint; authenticated access is pinned to `demo-fapi.binance.com`.
- Secret scan over the full diff: no findings.
- Demo account verified live read-only before any change: flat, equity
  4998.49917965 USDT, 0 positions, 0 normal orders, 0 algo orders, 0 unknowns.

## Deliberately NOT claimed

- No `B21_3_1_DEMO_RUNTIME_RUNNING`: the live probe across real 15-minute
  closes with a restart, and the natural campaign, are not complete.
- No economic classification and no `profitable_strategy_demonstrated=true`.
  Nothing in this gate is evidence of profitability.
- Unknown defects may remain. What can be said is narrower: no known P0 and no
  known P1 operational defect is open, the critical paths listed above are
  covered by tests whose strength was measured by mutation, and every claim
  here is backed by a durable artefact.

## Prohibitions still in force

Mainnet authenticated access, real money, deposits, withdrawals, transfers,
leverage above 1x on Demo beyond the frozen table, reuse of the B8 exact-once
state, merging any PR, and modifying B21.3 or its rollback worktree.
