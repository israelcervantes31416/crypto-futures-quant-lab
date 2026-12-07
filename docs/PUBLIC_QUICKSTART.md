# Offline quick start

Clone the repository with its tags. The examples and focused checks support CPython 3.12–3.14 and use only the standard library.

## Try the examples

From the repository root:

```console
python -m examples.execution_costs
python -m examples.temporal_validation
python -m examples.offline_reconciliation
```

- **Execution costs.** The example uses a synthetic reference price of 1,000, a quantity of two, and a 4 bp fee rate. The base, adverse and stress assumptions are 2, 8 and 20 bp of per-unit shortfall. The output shows fill prices of 1,000.20, 1,000.80 and 1,002.00. Shortfall totals are 0.40, 1.60 and 4.00. The fee is calculated on filled notional and displayed to two decimals.
- **Temporal validation.** The synthetic contract is declared effective at 100 ms, becomes known at 120 ms and expires at 180 ms. Decision times 120 and 179 ms are eligible. Times 100, 119 and 180 ms are ineligible.
- **Reconciliation.** The output shows a matched balance with a zero residual, a failed balance with a residual of −0.25, and verification of the saved artifact's SHA-256 digest. The temporary directory is automatically removed.

A virtual environment is optional. Create one with `python -m venv .venv` and use `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on Linux. Use `py -3.14` if Windows exposes CPython through the launcher.

## Verify a checkout

```console
python bibliografia/validate_research.py --mode repo
python scripts/validate_knowledge.py
python -m unittest tests.test_canonical_docs tests.test_b21_3_3_campaign_integrity tests.test_b26_durable_recovery tests.test_public_examples
git diff --check
```

The repository check uses the `g1-ratified` tag. See the [test baseline](operations/TEST_SUITE_BASELINE.md) for inherited limits and the scope of historical tests.

## Historical environments

The G5 v2.1 dependency lock records a past environment and includes versions with known advisories. The legacy streaming requirement is also an archival record. Keep these files with their historical evidence. The supported offline examples run without either environment, data feeds, or credentials.

Path placeholders identify locations whose original filesystem is held separately. The scope rules in [NEXT_MISSION](NEXT_MISSION.md) govern access to historical runtimes and data.
