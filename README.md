![Crypto Futures Quant Lab](docs/assets/quant-lab.svg)

# Crypto Futures Quant Lab

[![Apache 2.0 license](https://img.shields.io/badge/license-Apache_2.0-125D65)](LICENSE)
[![Python 3.12–3.14](https://img.shields.io/badge/Python-3.12%E2%80%933.14-1C537D)](docs/PUBLIC_QUICKSTART.md)
[![Offline examples](https://img.shields.io/badge/examples-offline-236848)](docs/PUBLIC_QUICKSTART.md#try-the-examples)
[![Offline archive checks](https://github.com/israelcervantes31416/crypto-futures-quant-lab/actions/workflows/offline-checks.yml/badge.svg?branch=main)](https://github.com/israelcervantes31416/crypto-futures-quant-lab/actions/workflows/offline-checks.yml)

**An open research archive for crypto futures, from market-data integrity to the mechanics of a simulated fill.**

I started this as my first project to build an automated trading bot. It became a laboratory for an even harder question: could I trace a trading result back to the data available at the time, the assumptions about execution, and the costs recorded in the ledger?

The archive preserves the software and the evidence needed to investigate that question. It includes market-data tooling, statistical research, simulation and risk models, and a historical runtime. **The research did not demonstrate a profitable strategy.** The repository welcomes improvements to the code, tests, and documentation.

## Contribute

Interested in Python, quantitative finance, statistics, or reproducible research? Open tasks are available for newcomers and experienced reviewers. No exchange account or market data is needed for the supported offline contribution path.

- [Good first issues](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22): documentation, synthetic fixtures, and execution-cost tests.
- [Help wanted](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22): temporal validation, reproducibility, risk diagnostics, and historical evidence review.
- Read [CONTRIBUTING.md](CONTRIBUTING.md) and comment on an issue with your proposed approach before submitting a focused pull request.

This is an archived research toolbox, not a live trading bot. Contributions must preserve frozen research evidence and use synthetic, offline examples.

## Try the examples

From a full Git clone with Python 3.12–3.14, run:

```console
python -m examples.execution_costs
python -m examples.temporal_validation
python -m examples.offline_reconciliation
```

All three use the standard library, synthetic inputs, and the original research modules.

| Example | What you can verify |
| --- | --- |
| [Execution costs](examples/execution_costs.py) | Three hypothetical cost assumptions change an entry price. The table reports shortfall and trading fees separately. |
| [Temporal validation](examples/temporal_validation.py) | A synthetic contract becomes usable only after its availability time and stops being usable at the exclusive expiry boundary. |
| [Reconciliation and persistence](examples/offline_reconciliation.py) | The ledger reconciles one synthetic balance and flags a second. A SHA-256 check verifies the saved report. |

![Synthetic execution costs and contract availability, derived from the examples](docs/assets/offline-examples.svg)

[Setup, test commands and example outputs](docs/PUBLIC_QUICKSTART.md)

## Architecture

```mermaid
flowchart LR
    source[Public-market data interfaces] --> quality[Normalization and data quality]
    quality --> partitions[Time partitions and provenance]
    partitions --> research[Statistical research]
    partitions --> sim[Simulation, costs and risk]
    research --> evidence[Evidence and terminal decisions]
    sim --> evidence
    runtime[Historical runtime] --> ledger[Journal, recovery and reconciliation]
    ledger --> evidence
```

These are responsibilities drawn from the preserved code. Each campaign documents its own inputs, scope and evidence.

| Layer | What is preserved | Entry points |
| --- | --- | --- |
| Market data | Public-market interfaces, OHLCV and funding normalization, coverage checks, acquisition records | [Interfaces](b2data/), [quality controls](g3data/), [schema registry](schemas/) |
| Durability | Segmented collection, staged artifacts, checksums and recovery | [B26 collector](b26engine/collector.py), [artifact store](b26engine/durable.py) |
| Temporal evaluation | Exclusive time boundaries, partition access controls, rolling-origin folds with purge and embargo | [G5 partitions](g5eval/partitions.py), [B25 folds](b25engine/folds.py) |
| Statistical modeling | Feature and regime research, state-space estimation, forecasts and validation | [B25 engine](b25engine/), [preserved capabilities](docs/engineering/PRESERVED_CAPABILITIES.md) |
| Simulation and risk | Decimal execution arithmetic, fill fees and shortfall, position and margin accounting, risk vetoes | [Simulation](g4sim/), [costs](g4sim/costs.py), [risk](g4sim/risk.py) |
| Evidence and backtesting | Research trials, replay math, stress checks, and campaign-specific terminal evidence | [G5 evaluation](g5eval/), [G6 evaluation](g6eval/), [research record](artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md) |
| Historical execution | Scheduler, intent and order lifecycle, journal recovery, reconciliation and state guards | [B21.3 runtime](b21_3bot/), [runtime contracts](artifacts/legacy_final_export/RUNTIME_CONTRACTS.json) |

The offline interface runs on Python's standard library, including `decimal` for execution mechanics and `hashlib` for provenance. The historical numerical research uses NumPy. The historical streaming tree includes `websocket-client`. Git, JSON/JSONL, JSON Schema, and PowerShell support evidence tracking, interchange, and legacy tooling. The [environment notes](docs/PUBLIC_QUICKSTART.md#historical-environments) explain which dependencies belong to past experiments.

## Methodology and results

- **Time and information availability.** The B25 fold implementation applies chronological evaluation, purges observations around splits and imposes an embargo. G5 guards partitions and records access. These controls make an assumption reviewable in code. [Folds](b25engine/folds.py) · [partition guard](g5eval/partitions.py)
- **Execution and accounting boundaries.** G4 computes shortfall through the simulated execution price and calculates trading fees separately. The historical runtime accounts for strategy, technical costs and other adjustments in distinct buckets. [G4 costs](g4sim/costs.py) · [attribution ledger](b21_3bot/accounting.py)
- **Evidence before promotion.** The statistical and runtime baselines each have their own authority. Results document when sample size, execution accounting or control construction limits the conclusion. [Canonical state](docs/CURRENT_STATE.md) · [final evidence export](artifacts/legacy_final_export/)

| Baseline or study | Outcome |
| --- | --- |
| B21.3.4 | Technical baseline for single-writer recovery and resilience. |
| B25 | `B25_TRAIN_NO_PASS`. Statistical infrastructure was preserved. |
| B26 | `B26_TRAIN_NO_PASS`. Data collection and durability were preserved. |
| B27 | `NO_PASS`. The operational sample was incomplete and reconciliation failed. |
| B31 | `NO_PASS`. Confirmation was negative after costs. |
| B32 | `NO_PASS`. No finalist passed selection. Confirmation stayed sealed. |
| B33 | `INCONCLUSIVE_REPLAY_DEFECTS`. Reviewed latency, cost accounting and null-control defects limit interpretation of the historical output. |

Read the [B33 adversarial audit](01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md) for the specific defects and [Start Here](docs/START_HERE.md) for the governing data and operational limits.

## Navigate and contribute

- `examples/` contains the synthetic entry points. `tests/` holds the historical tests and focused regressions. See the [test baseline](docs/operations/TEST_SUITE_BASELINE.md) for inherited constraints.
- `docs/`, `01_KNOWLEDGE/` and `bibliografia/` contain the [documentation map](docs/DOCS_INDEX.md), [knowledge index](01_KNOWLEDGE/INDEX.md) and [bibliographic notes](bibliografia/README.md).
- `configs/`, `schemas/` and `artifacts/legacy_final_export/` preserve research contracts, evidence and their provenance.

A useful first contribution is a synthetic counterexample, a portability regression test, or a clearer link from a reported result to its evidence. Start with [CONTRIBUTING.md](CONTRIBUTING.md) and use [private reporting](SECURITY.md) for security or privacy concerns. The original code is available under [Apache License 2.0](LICENSE). See the [release provenance](docs/PUBLIC_RELEASE_PROVENANCE.md) for historical checksums and redistribution restrictions.
