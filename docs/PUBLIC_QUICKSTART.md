# Offline quick start

Use a local Git clone with its tags and a CPython 3.12–3.14 interpreter. From the repository root:

```console
python --version
python -m examples.offline_reconciliation
python -m unittest tests.test_canonical_docs tests.test_b21_3_3_campaign_integrity tests.test_b26_durable_recovery
python bibliografia/validate_research.py --mode repo
python scripts/validate_knowledge.py
git diff --check
```

A virtual environment is optional for these commands. To create one, run `python -m venv .venv` and use `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on Linux and macOS in place of `python`. Use `py -3.14` if Windows exposes CPython through the launcher.

The offline example and these checks use the standard library, the tracked tree, tags, and temporary local paths. The historical numerical and websocket packages have separate requirements. Consult the implementation and historical environment records for those components. The example requires no market data or account information.

The dependency lock under `configs/g5/v2.1/` is an archival record. A dependency audit reported advisories for packages in that lock. Use the standard-library route above for the verified setup.

Paths shown with `~` identify locations under the current user's home or historical evidence whose original filesystem is held separately. The location placeholders are for reading the archive. The scope rules in [NEXT_MISSION](NEXT_MISSION.md) govern whether any historical runtime may be used.

If the canonical check cannot resolve `g1-ratified`, start from the complete Git candidate with tags. If the full historical suite has issues, use the [documented baseline](operations/TEST_SUITE_BASELINE.md) to determine which evidence and workflows the focused checks cover.
