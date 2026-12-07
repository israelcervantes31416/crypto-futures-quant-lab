![Crypto Futures Quant Lab, an archived research project](docs/assets/quant-lab.svg)

# Crypto Futures Quant Lab

**A Python research archive for crypto futures, from market data and simulation to execution controls and evidence.**

I started this as my first project to build an automated trading bot. It grew into a research laboratory for testing trading ideas, reconciling simulated and observed state, and preserving enough evidence to understand why a result did or did not hold up.

The laboratory is archived. **It did not demonstrate a profitable strategy.** The repository preserves its architecture, experiments, negative results, and known defects. Start with the offline example or follow the historical evidence.

## Try the offline example

With Git and Python 3.12–3.14, open a terminal at the repository root. The example uses the standard library, synthetic balances and temporary local files.

```console
python -m examples.offline_reconciliation
python -m unittest tests.test_b21_3_3_campaign_integrity tests.test_b26_durable_recovery
```

```text
Matched balance: PASS, unexplained 0.00
Unmatched balance: FAIL, unexplained -0.25
Saved artifact: SHA-256 verified
```

The example assigns one unit of loss to a technical cost, then reconciles two synthetic equity observations. It saves the resulting report, computes the SHA-256 digest, and checks the published bytes. See [setup and validation](docs/PUBLIC_QUICKSTART.md) for a clean environment, focused tests, and historical data boundaries.

## Read the architecture

| Area | Preserved components | Start here |
| --- | --- | --- |
| Data and provenance | Public-market data interfaces, normalization, collectors, quality reports, durable artifacts | [Data contracts and tooling](docs/DOCS_INDEX.md), [B26 storage](b26engine/durable.py) |
| Research controls | Time boundaries, purge and embargo, costs, statistical tests and trial registries | [B25 folds](b25engine/folds.py), [G5 evaluation](g5eval/), [preserved capabilities](docs/engineering/PRESERVED_CAPABILITIES.md) |
| Simulation | Historical fill, risk and accounting models, with explicit evidence by campaign | [G4 simulation](g4sim/), [research results](artifacts/legacy_final_export/KNOWN_ECONOMIC_FAILURES.md) |
| Runtime resilience | Scheduler, intent and order lifecycle, journal/checkpoint recovery, equity reconciliation | [Runtime contracts](artifacts/legacy_final_export/RUNTIME_CONTRACTS.json), [B21.3 runtime](b21_3bot/), [accounting](b21_3bot/accounting.py) |
| Scientific record | Terminal decisions, frozen candidate identifiers, and why certain evidence could not be promoted | [Canonical state](docs/CURRENT_STATE.md), [documentation map](docs/DOCS_INDEX.md) |

```mermaid
flowchart LR
    A[Public market data interfaces] --> B[Normalization and data checks]
    B --> C[Research partitions and replay]
    C --> D[Evidence and terminal decisions]
    E[Historical runtime] --> F[Journal, checkpoint and accounting]
    F --> D
```

The diagram groups responsibilities across the archive. Each campaign's documentation governs its specific data, code, and authority.

## What the archive found

| Baseline or campaign | Recorded conclusion |
| --- | --- |
| B21.3.4 | Historical technical runtime baseline for single-writer recovery and resilience. |
| B25 | `B25_TRAIN_NO_PASS`. The statistical baseline was preserved. |
| B26 | `B26_TRAIN_NO_PASS`. The collector and durability mechanisms were preserved independently of the economic outcome. |
| B27 | `NO_PASS`. The operational sample was incomplete and reconciliation failed. |
| B31 | `NO_PASS`. The confirmation result was negative after costs. |
| B32 | `NO_PASS`. No finalist cleared selection and confirmation stayed unopened. |
| B33 | `INCONCLUSIVE_REPLAY_DEFECTS`. The historical output was retained. Audited latency, cost-accounting and null-control defects limit its economic interpretation. |

For the governing scope and the evidence behind these statements, read [Start Here](docs/START_HERE.md), the [canonical state](docs/CURRENT_STATE.md), and the [B33 adversarial audit](01_KNOWLEDGE/50_final_canon/B33_ADVERSARIAL_AUDIT.md). This is research and educational software. Historical runtime and exchange integration code is preserved for inspection. The repository grants no authority for trading or opening sealed data.

## Contribute or review

Start with [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Helpful reviews include synthetic accounting cases, filesystem portability tests, and checking the trace from a documented result to its source.

The project's original code is provided under [Apache License 2.0](LICENSE). See the [release provenance](docs/PUBLIC_RELEASE_PROVENANCE.md) and [bibliography redistribution policy](bibliografia/REDISTRIBUTION_POLICY.md) for the treatment of source materials and third-party rights.
