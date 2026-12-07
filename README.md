# Crypto Futures Quant Lab

**the research project — the first repository in my journey to build an automated crypto futures trading bot.**

A quantitative research laboratory for realistic execution modelling, systematic trading experiments, and reproducible negative results.

> Historical research toolbox — no profitable strategy demonstrated. Not a live trading bot.

[![Python](https://img.shields.io/badge/Python-quantitative%20research-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
![Research](https://img.shields.io/badge/Research-historical%20archive-blue)
![Execution](https://img.shields.io/badge/Execution-inactive-lightgrey)

## The journey: the research project — Foundations

This was my first repository created with the goal of building an automated trading bot for crypto futures. I started with a question: can a systematic trading idea survive realistic transaction costs, uncertainty, and rigorous out-of-sample testing?

Rather than presenting a finished or profitable bot, this first chapter shares the foundations, experiments, engineering challenges, and lessons learned along the way. It is intended to stand on its own as a research and learning resource. Future public chapters may explore different approaches as the research evolves; their scope and release dates are not announced here.

If you are building your own trading research tools, learning quantitative finance, or exploring Python and AI-assisted development, contributions that improve reproducibility and understanding are welcome.

## Why this project exists

A promising backtest is not necessarily a profitable trading strategy. Crypto futures expose a strategy to fees, spread, slippage, market impact, funding, liquidity constraints, latency and margin risk. This laboratory investigates whether systematic LONG, SHORT or FLAT policies can retain positive net expectancy under realistic assumptions and chronological out-of-sample evaluation.

The central question is not whether a model predicts prices, but whether predictions translate into defensible economic value after costs.

```text
Net PnL = Gross PnL − fees − spread − slippage − market impact − funding
```

## Architecture and research workflow

```mermaid
flowchart TB
    A["Market data and provenance"] --> B["Data validation and universe construction"]
    B --> C["Hypotheses and feature engineering"]
    C --> D["Chronological splits and walk-forward evaluation"]
    D --> E["Replay and execution-cost modelling"]
    E --> F["Risk and portfolio constraints"]
    F --> G["Accounting and reconciliation"]
    G --> H["Scientific evidence and limitations"]
```

The diagram summarizes the historical research workflow, not an independently validated production system.

## Capabilities

| Area | Research and engineering scope |
|---|---|
| Data engineering | Historical and prospective ingestion, provenance, manifests, checksums, gap and duplicate detection |
| Quantitative research | Momentum, mean reversion, volatility, order flow, regime filters and cross-sectional relationships |
| Statistical evaluation | Chronological train/validation/test splits, walk-forward evaluation, null controls and robustness checks |
| Economic replay | Fees, spread, slippage, funding, market impact and order/fill simulation |
| Risk management | Position sizing, exposure, leverage constraints, drawdown and tail risk |
| Execution engineering | Order and position lifecycle, partial fills, reduce-only orders and reconciliation |
| Operational durability | Restart recovery, journal semantics, position isolation and accounting consistency |
| Research reproducibility | Preserved experiment records, known defects and documented negative results |

## What makes the research useful

- Net economic expectancy, rather than gross returns or prediction accuracy alone.
- Explicit temporal separation and attention to look-ahead bias, overfitting and selection bias.
- FLAT as a legitimate decision when uncertainty, costs or risk outweigh expected returns.
- Ledger-level reconciliation between fills, positions, equity and reported metrics.
- Explicit acknowledgement of inconclusive experiments and replay defects.

## Scientific evidence

**No profitable strategy was demonstrated.** Historical campaigns include unsuccessful and inconclusive experiments.

| Campaign | Historical verdict |
|---|---|
| B27 | NO_PASS |
| B31 | NO_PASS |
| B32 | NO_PASS |
| B33 | INCONCLUSIVE_REPLAY_DEFECTS |

Known replay defects concern latency application, potential double-counting of costs, funding, causal ordering and accounting. These findings limit the interpretation of historical backtests.

The documented historical full-suite baseline is 2,992 tests, with 11 failures, 10 errors and 10 skips. These figures are historical, not a current CI result. The repository is a reference for studying methodology and failure modes, not a validated execution system.

## Getting started: inspect and validate the research

Read the [canonical starting guide](docs/START_HERE.md) and [documentation index](docs/DOCS_INDEX.md) before executing anything. The historical documentation identifies the following focused checks, after installing the required dependencies:

```powershell
python .\bibliografia\validate_research.py --mode repo
python -m unittest tests.test_canonical_docs
python scripts/validate_knowledge.py
git diff --check
```

A clean-clone dependency installation guide and these checks must be validated before a public release. Do not start collectors, trading sessions, new research campaigns or exchange connections from this repository.

## Documentation

- [Canonical starting guide](docs/START_HERE.md)
- [Documentation index](docs/DOCS_INDEX.md)
- [Final research status](docs/CURRENT_STATE.md)
- [Preserved engineering capabilities](docs/engineering/PRESERVED_CAPABILITIES.md)
- [Historical test baseline](docs/operations/TEST_SUITE_BASELINE.md)

## Contributing

We welcome substantive contributions within the documented maintenance scope: reproducibility, documentation, isolated synthetic-data tests, accounting invariants and independently verifiable bug reports. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The author's original project code is intended for release under the [Apache License 2.0](LICENSE). Third-party data, publications, dependencies and other materials retain their own terms. Public distribution is contingent on the repository's release audit and clearance of restricted historical material.

## Disclaimer

Experimental research, not financial advice or an investment recommendation. Crypto futures involve significant risk, including loss of capital. No claim of profitability or suitability for live trading is made.
