# Contributing

Fixes, tests and documentation are welcome. The research itself is closed, so contributions improve what is already here rather than add new strategies. I review them as time allows.

## Before you start

1. Run the [quick start](docs/PUBLIC_QUICKSTART.md). It needs only Git and Python 3.12–3.14.
2. Use the [repository map](docs/REPOSITORY_MAP.md) to find the code or document you want to change.
3. Comment on an [open issue](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues), or open one, with a short description of your approach. For a typo or a broken link, go straight to a pull request.

## What helps most

- A small synthetic case that shows a bug or an untested boundary.
- A portability problem on Windows or Linux, with the exact command and error.
- A clearer explanation, or a better link between a result and its evidence.

For a bug, include your revision, operating system, Python version, and what you expected to happen.

## What to leave unchanged

- Historical verdicts, frozen protocols, checksums and evidence files. If one looks wrong, open an issue and point to the source.
- The names and locations of campaign folders.
- The retired collectors, runtimes and exchange connections. Do not start them, and do not open sealed data.

Do not submit credentials, account records, market datasets or material that you cannot redistribute.

Some files, such as `AGENTS.md`, mention `~/research-workspace` or other private paths. Those instructions are for the maintainer. You do not need that workspace to contribute.

## Submit a pull request

1. Branch from `main` and keep the change to one topic.
2. For a code fix, add a test that fails before the change and passes after it. Use only the standard library and synthetic inputs in the public checks.
3. Register any new `.py` file in `EXPECTED_PYTHON_FILES` in `bibliografia/validate_research.py`. The checks reject unlisted files.
4. Run the commands in [Verify a checkout](docs/PUBLIC_QUICKSTART.md#verify-a-checkout) and list the results in the pull request.

CI repeats those checks on Ubuntu and Windows. The full historical suite has [known failures](docs/operations/TEST_SUITE_BASELINE.md), so you do not need to run it.

By submitting original code, you offer it under the [Apache 2.0 license](LICENSE). Name any third-party material and its license.
