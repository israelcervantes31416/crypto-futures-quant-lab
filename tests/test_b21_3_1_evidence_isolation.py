"""B21.3.1 — B21.3 evidence must be read-only from this runtime.

Found during final state verification: `run_probe` wrote its result to the
hardcoded path `docs/gates/b21_3/evidence/B21_3_REAL_DEMO_PROBE_2026-07-25.json`,
so running a probe under B21.3.1 silently overwrote B21.3's committed evidence
with a different run.  That is evidence corruption across a preserved rollback
gate, and it is exactly the kind of defect a dirty-tree check catches only by
luck.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "b21_3bot"
B21_3_EVIDENCE = re.compile(r"docs/gates/b21_3/evidence/")

# policy_eval reproduces the frozen B21.3 policy-selection artefact on
# purpose; it is the provenance of the champion and is not a B21.3.1 output.
ALLOWED_WRITERS = {"policy_eval.py"}


def _write_sites(text: str) -> list[str]:
    """Lines that pass a B21.3 evidence path to an artefact writer."""
    sites = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not B21_3_EVIDENCE.search(line):
            continue
        window = "\n".join(lines[max(0, index - 6):index + 6])
        if "_atomic_json" in window or "write_text" in window \
                or "write_bytes" in window:
            sites.append(line.strip())
    return sites


class EvidenceIsolationTests(unittest.TestCase):
    def test_no_module_writes_into_b21_3_evidence(self):
        offenders = {}
        for path in sorted(PACKAGE.glob("*.py")):
            if path.name in ALLOWED_WRITERS:
                continue
            sites = _write_sites(path.read_text(encoding="utf-8"))
            if sites:
                offenders[path.name] = sites
        self.assertEqual(
            offenders, {},
            "B21.3 evidence is a preserved rollback gate and must never be "
            f"written from the B21.3.1 runtime: {offenders}")

    def test_probe_writes_into_the_b21_3_1_evidence_directory(self):
        text = (PACKAGE / "runtime.py").read_text(encoding="utf-8")
        self.assertIn("docs/gates/b21_3_1/evidence/", text)
        self.assertIn("B21_3_1_REAL_DEMO_PROBE.json", text)
        self.assertNotIn("B21_3_REAL_DEMO_PROBE_2026-07-25.json", text)

    def test_b21_3_parity_artefact_is_only_read(self):
        """The champion parity artefact is provenance: read, never rewritten."""
        text = (PACKAGE / "runtime.py").read_text(encoding="utf-8")
        self.assertIn("B21_3_CHAMPION_PARITY_2026-07-25.json", text)
        index = text.index("B21_3_CHAMPION_PARITY_2026-07-25.json")
        window = text[index:index + 400]
        self.assertIn("read_text", window)
        self.assertNotIn("_atomic_json", window)


if __name__ == "__main__":
    unittest.main()
