![Crypto Futures Quant Lab](docs/assets/quant-lab.svg)

# Crypto Futures Quant Lab

[![Apache 2.0 license](https://img.shields.io/badge/license-Apache_2.0-125D65)](LICENSE)
[![Python 3.12–3.14](https://img.shields.io/badge/Python-3.12%E2%80%933.14-1C537D)](docs/PUBLIC_QUICKSTART.md)
[![Offline archive checks](https://github.com/israelcervantes31416/crypto-futures-quant-lab/actions/workflows/offline-checks.yml/badge.svg?branch=main)](https://github.com/israelcervantes31416/crypto-futures-quant-lab/actions/workflows/offline-checks.yml)

**An open research archive for crypto futures, with small offline examples of execution costs, point-in-time data and account reconciliation.**

I started this as my first project to build an automated trading bot. It became a laboratory for a harder question: can a trading result be traced back to the data available at the time, the assumptions about execution and the costs in the ledger?

The archive keeps the code, tests and records from that work. It is for people who build or review trading research in Python. You can run the examples now, reuse the tested modules, or read how each study ended. **The research did not demonstrate a profitable strategy**, and this is not a trading bot to deploy.

## Try it

You need Git and Python 3.12, 3.13 or 3.14. There is nothing to install, and no account or market data is involved.

```console
git clone https://github.com/israelcervantes31416/crypto-futures-quant-lab.git
cd crypto-futures-quant-lab
python -m examples.execution_costs
python -m examples.temporal_validation
python -m examples.offline_reconciliation
```

Use `py` on Windows or `python3` on Linux if `python` is not found. The [quick start](docs/PUBLIC_QUICKSTART.md) has the steps for each system, the expected output and fixes for common errors.

![Two charts generated from the examples: shortfall and fee for three cost scenarios, and the time window in which a synthetic contract is usable](docs/assets/offline-examples.svg)

| Example | What it shows |
| --- | --- |
| [Execution costs](examples/execution_costs.py) | The same order under three cost assumptions, with price shortfall and trading fee kept apart. |
| [Temporal validation](examples/temporal_validation.py) | A contract becomes usable when its details are known, not when they take effect, and stops at expiry. |
| [Offline reconciliation](examples/offline_reconciliation.py) | A ledger explains one balance change, flags another that it cannot explain, and saves a report verified by SHA-256. |

The numbers are invented. [Units and metrics](docs/UNITS_AND_METRICS.md) gives the formulas behind them.

## What you can reuse

These modules use only the standard library. Their tests run on Ubuntu and Windows for every change.

| Module | Use it for |
| --- | --- |
| [`g4sim`](g4sim/) | Decimal arithmetic for simulated fills, fees, positions, margin and risk vetoes |
| [`g3data/quality.py`](g3data/quality.py) | Checks for misaligned, duplicated, incomplete or prematurely available bars |
| [`b21_3bot/accounting.py`](b21_3bot/accounting.py) | Attributing every change in account equity and exposing what is left over |
| [`b26engine/durable.py`](b26engine/durable.py) | Atomic, checksummed artifacts and staged work that can resume safely |

## How it fits together

```mermaid
flowchart TB
    subgraph run["Examples you can run"]
        costs["execution_costs"]
        time["temporal_validation"]
        recon["offline_reconciliation"]
    end
    subgraph tested["Modules tested on every change"]
        g4["g4sim"]
        ledger["b21_3bot.accounting"]
        store["b26engine.durable"]
    end
    subgraph archive["Preserved research, not running"]
        g5["g5eval, g6eval"]
        research["b26engine, b28alpha, b30alpha, b31final, b32engine"]
        b25["b25engine"]
    end
    costs --> g4
    time --> g4
    recon --> ledger
    recon --> store
    g5 --> g4
    research --> b25
```

Arrows mean "imports from". Folder names follow the numbering of the original campaigns, because tests, checksums and evidence depend on those paths. The [repository map](docs/REPOSITORY_MAP.md) groups every folder by purpose.

## Research status

The research is closed: no campaign, data collector or trading process runs from here. The repository itself stays open to fixes, tests and documentation.

| Study | Outcome |
| --- | --- |
| B25, B26 | Did not pass on development data. Their statistical methods and durable data collection were kept. |
| B27 | Did not pass. The live-data sample was incomplete and reconciliation failed. |
| B28–B32 | Did not pass. No candidate met its preset economic criteria. |
| B33 | Inconclusive. It first reported a negative result, but an [audit](01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md) found defects in latency, cost accounting and control tests. |

The exact verdicts and figures are in the [canonical state](docs/CURRENT_STATE.md) (in Spanish) and the [final evidence export](artifacts/legacy_final_export/).

Three limits matter if you go further:

- **Data.** The original market data is not included, so historical results cannot be fully rerun from this repository.
- **Tests.** The public checks cover the examples and the modules above. The full historical suite has [known failures](docs/operations/TEST_SUITE_BASELINE.md).
- **Runtime.** Code that once connected to exchanges is kept as a record. Nothing in the quick start uses it.

## Contribute

Good contributions include a synthetic counterexample, a portability fix or a clearer link between a result and its evidence. Read [CONTRIBUTING.md](CONTRIBUTING.md), then pick a [good first issue](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) or one marked [help wanted](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22).

For a security or privacy concern, follow [SECURITY.md](SECURITY.md). The project's own code is under the [Apache License 2.0](LICENSE). [Release provenance](docs/PUBLIC_RELEASE_PROVENANCE.md) explains what the public history contains and what it leaves out.
