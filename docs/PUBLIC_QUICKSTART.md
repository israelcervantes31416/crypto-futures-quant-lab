# Offline quick start

The examples and checks need Git and CPython 3.12, 3.13 or 3.14. They use only the standard library. After cloning, they need no network, account or market data.

- [Windows (PowerShell)](#windows-powershell)
- [Linux](#linux)
- [Try the examples](#try-the-examples)
- [Verify a checkout](#verify-a-checkout)
- [Troubleshooting](#troubleshooting)

## Windows (PowerShell)

```powershell
git clone https://github.com/israelcervantes31416/crypto-futures-quant-lab.git
cd crypto-futures-quant-lab
py -3.14 --version
py -3.14 -m examples.execution_costs
py -3.14 -m examples.temporal_validation
py -3.14 -m examples.offline_reconciliation
```

Replace `3.14` with `3.13` or `3.12` if that is the version you have. If `py` is not installed, check `python --version` and use `python` instead of `py -3.14`.

A virtual environment is optional. You can call its interpreter by path, so there is no activation script to allow and no execution policy to change:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m examples.execution_costs
```

## Linux

```bash
git clone https://github.com/israelcervantes31416/crypto-futures-quant-lab.git
cd crypto-futures-quant-lab
python3 --version
python3 -m examples.execution_costs
python3 -m examples.temporal_validation
python3 -m examples.offline_reconciliation
```

If `python3` is older than 3.12, use a versioned name such as `python3.12`. The optional virtual environment works the same way. Debian and Ubuntu may ask you to install their `python3-venv` package first:

```bash
python3 -m venv .venv
.venv/bin/python -m examples.execution_costs
```

## Try the examples

The commands below say `python`. Use the interpreter you chose above.

### Execution costs

`python -m examples.execution_costs` prints:

```text
scenario  fill price  shortfall  fee
base         1000.20       0.40  0.80
adverse      1000.80       1.60  0.80
stress       1002.00       4.00  0.80
```

A synthetic order buys 2 units at a reference price of 1,000. Each scenario assumes a worse fill, by 2, 8 or 20 basis points. `shortfall` is the total cost of that worse price. `fee` is 4 basis points of the filled value. Both are in quote units and rounded to two decimals.

### Temporal validation

`python -m examples.temporal_validation` prints:

```text
decision (ms)  contract usable
          100  no
          119  no
          120  yes
          179  yes
          180  no
```

The synthetic contract takes effect at 100 ms, but its details are only known at 120 ms. A decision at 119 ms cannot use them. The contract expires at 180 ms, and that instant is excluded.

### Offline reconciliation

`python -m examples.offline_reconciliation` prints:

```text
Matched balance: PASS, unexplained 0.00
Unmatched balance: FAIL, unexplained -0.25
Saved artifact: SHA-256 verified
```

The account starts at 100 and the ledger records a cost of 1. A balance of 99 is fully explained. A balance of 98.75 leaves −0.25 without a cause, so that `FAIL` is the expected result. The report is written to a temporary folder, checked and removed.

[Units and metrics](UNITS_AND_METRICS.md) explains the formulas and sign conventions.

## Verify a checkout

Run these from the repository root. They are the checks that CI runs on Ubuntu and Windows with each supported Python version.

```console
python bibliografia/validate_research.py --mode repo
python scripts/validate_knowledge.py
python -m unittest tests.test_canonical_docs tests.test_b21_3_3_campaign_integrity tests.test_b26_durable_recovery tests.test_public_examples
python -m unittest tests.test_public_surface tests.test_g3_quality tests.test_g4_accounting tests.test_g4_risk_execution
git diff --check
```

The first command starts its report with `PASS [repo]`, the second prints `Knowledge validation passed.`, and both `unittest` commands end with `OK`. The last one prints nothing. One test covers Windows short file names, so it is reported as skipped on Linux and on Windows volumes that do not create them.

If you change an example, regenerate its figure with `python scripts/render_offline_examples.py`. Add `--check` to compare without writing.

These checks do not cover the full historical suite, which has [known failures](operations/TEST_SUITE_BASELINE.md).

## Troubleshooting

**`python` or `py` is not found.** On Linux, try `python3`. On Windows, try the other of the two names. If neither works, install a supported version from [python.org](https://www.python.org/downloads/).

**The version is not supported.** CI tests only 3.12, 3.13 and 3.14. `py --list` shows the versions installed on Windows.

**`No module named 'examples'` or `No module named 'g4sim'`.** Run the command from the repository root, and use `python -m examples.execution_costs` rather than the path to the file.

**`cannot load ratified Git baseline g1-ratified`.** The validator compares some decisions with the `g1-ratified` tag, and your clone does not have it. `git tag --list g1-ratified` prints the name when the tag is present. To add missing tags:

```console
git fetch --tags origin
```

If `git rev-parse --is-shallow-repository` prints `true`, fetch the rest of the history as well:

```console
git fetch --unshallow --tags origin
```

Neither command changes your files. A ZIP download has no Git history, so the examples work there but the validators do not.

**Git shows whole files as changed.** Text files here use LF line endings, except PowerShell scripts. Set your editor to keep the existing line endings. `git diff --check` reports trailing whitespace before you commit.

## Historical environments

You do not need any of this for the steps above. The [G5 v2.1 dependency lock](../configs/g5/v2.1/dependencies.lock.txt) and `requirements-b8.txt` record environments from past experiments. The lock includes versions with known advisories, so do not install it for new work.

Paths such as `~/TradingData` in historical documents point to data that is not distributed. The [scope rules](NEXT_MISSION.md) (in Spanish) keep the historical runtimes and sealed data closed.
