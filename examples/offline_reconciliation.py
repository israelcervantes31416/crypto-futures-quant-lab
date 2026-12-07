"""Reconcile synthetic balances and verify the resulting offline artifact."""

from pathlib import Path
from tempfile import TemporaryDirectory

from b21_3bot.accounting import AccountAttributionLedger
from b26engine.durable import atomic_write, canonical_json, sha256_file


def main() -> None:
    reports = {}
    for label, equity in (("Matched", 99.0), ("Unmatched", 98.75)):
        ledger = AccountAttributionLedger(baseline_equity=100.0)
        ledger.attribute("TECHNICAL_PROBE", -1.0, reason="synthetic technical cost")
        report = ledger.reconcile(exchange_equity=equity)
        reports[label.lower()] = report
        print(f"{label} balance: {report['status']}, unexplained {report['unattributed']:.2f}")

    with TemporaryDirectory() as directory:
        path = Path(directory) / "reconciliation.json"
        expected = atomic_write(path, canonical_json(reports))
        if sha256_file(path) != expected:
            raise RuntimeError("published reconciliation digest differs")
        print("Saved artifact: SHA-256 verified")


if __name__ == "__main__":
    main()
