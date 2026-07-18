"""Focal guard for B0.1 canonical consistency.

Prevents the canonical documentation from silently regressing to the Track A
G2-G6 operative posture after the intraday realignment. The checks are
*semantic* (canonical claims), not positional: they never assert exact line
numbers and never duplicate whole documents. They only assert the minimal set
of canonical facts that must remain true so that neither Claude Code nor Codex
can be misled back into G2-G6.

Established invariants after B0.1:
  * Track A (TSMOM 4h, G0-G6) is paused and preserved as a historical snapshot.
  * B0 is completed; B1 is the single authorized next operative step.
  * docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md is the sole primary operative
    roadmap; docs/core/ROADMAP.md is a Track A historical roadmap only.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

CURRENT_STATE = ROOT / "docs" / "core" / "CURRENT_STATE.md"
OPEN_DECISIONS = ROOT / "docs" / "core" / "OPEN_DECISIONS.md"
TRACK_A_ROADMAP = ROOT / "docs" / "core" / "ROADMAP.md"
INTRADAY_ROADMAP = ROOT / "docs" / "roadmap" / "INTRADAY_AUTOMATION_ROADMAP.md"
DOCS_INDEX = ROOT / "docs" / "DOCS_INDEX.md"
MANIFEST = ROOT / "docs" / "CANONICAL_DOCS.json"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def manifest_by_path() -> dict[str, dict]:
    documents = json.loads(read(MANIFEST))["documents"]
    return {record["path"]: record for record in documents}


class IntradayRoadmapIsOperativeAndB1IsNext(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(INTRADAY_ROADMAP)

    def test_does_not_reassert_we_are_in_b0(self) -> None:
        self.assertIsNone(
            re.search(r"estamos\s+en\s+b0", self.text, re.IGNORECASE),
            "INTRADAY roadmap must not reassert 'estamos en B0'",
        )

    def test_b0_completed_and_b1_is_current_next(self) -> None:
        self.assertRegex(self.text, r"B0[^\n]*COMPLETADO")
        self.assertRegex(self.text, r"B1[^\n]*(ACTUAL|SIGUIENTE)")

    def test_declares_itself_the_primary_operative_roadmap(self) -> None:
        self.assertRegex(self.text, r"(?i)roadmap operativo principal")


class OpenDecisionsPointOnlyToB1(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(OPEN_DECISIONS)

    def test_no_longer_says_only_g6_audit_proceeds(self) -> None:
        self.assertIsNone(
            re.search(r"solo\s+procede", self.text, re.IGNORECASE),
            "OPEN_DECISIONS must not say a gate/audit 'solo procede' now",
        )
        self.assertIsNone(
            re.search(r"auditor[ií]a\s+independiente\s+del\s+freeze\s+g6",
                      self.text, re.IGNORECASE),
            "OPEN_DECISIONS must not schedule the G6 freeze audit as current work",
        )

    def test_sequence_is_b1_ratification_b2(self) -> None:
        self.assertRegex(
            self.text,
            r"B1\s*→\s*ratificaci[oó]n\s+humana\s*→\s*B2",
        )


class CurrentStateReflectsPausedTrackA(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(CURRENT_STATE)

    def test_track_a_gate_detail_is_labeled_historical_snapshot(self) -> None:
        self.assertRegex(self.text, r"(?i)snapshot\s+hist[oó]rico\s+de\s+track\s+a")

    def test_n1_is_consumed_not_intact_as_current_state(self) -> None:
        self.assertIn("N=1 consumido", self.text)
        self.assertNotIn(
            "N=1 intacto",
            self.text,
            "CURRENT_STATE must not present 'N=1 intacto' as the current state",
        )

    def test_b1_is_the_single_next_step_and_global_gate_is_null(self) -> None:
        self.assertRegex(self.text, r"(?i)B1 es el único siguiente paso autorizado")
        self.assertRegex(
            self.text,
            r"(?i)next_allowed_gate[^\n]*global[^\n]*null",
        )

    def test_does_not_present_g3_or_g6_as_the_next_global_gate(self) -> None:
        # The historical Track A G2 row legitimately keeps next_allowed_gate="G3";
        # what must never appear is G3/G5/G6 asserted as the *next global* step.
        self.assertIsNone(
            re.search(r"(?i)siguiente\s+(?:gate|paso|acci[oó]n)\s+global[^.\n]*\bG[356]\b",
                      self.text),
            "CURRENT_STATE must not name G3/G5/G6 as the next global step",
        )
        self.assertIsNone(
            re.search(r"(?i)pr[oó]xim\w+\s+(?:gate|paso|acci[oó]n)[^.\n]*\bG[36]\b",
                      self.text),
            "CURRENT_STATE must not name G3/G6 as the next step",
        )
        # And it must explicitly deny G3-as-global-next.
        self.assertRegex(self.text, r"(?i)no\s+(?:es\s+)?el\s+siguiente\s+paso\s+global")


class RoadmapsAreNotBothPrimary(unittest.TestCase):
    def test_track_a_roadmap_is_reclassified_historical(self) -> None:
        text = read(TRACK_A_ROADMAP)
        self.assertRegex(text, r"(?i)no\s+es\s+el\s+roadmap\s+operativo\s+principal")
        self.assertRegex(text, r"(?i)no\s+autoriza\s+acciones")
        self.assertRegex(text, r"(?i)hist[oó]ric\w*\s+de\s+track\s+a|track\s+a[^\n]*hist[oó]ric")
        self.assertRegex(text, r"(?i)no\s+debe\s+usarse\s+para\s+decidir\s+el\s+siguiente\s+paso\s+global")
        self.assertIn("TRACK_A_TSMOM_STATUS.md", text)

    def test_intraday_roadmap_is_the_only_primary_operative_one(self) -> None:
        intraday = read(INTRADAY_ROADMAP)
        track_a = read(TRACK_A_ROADMAP)
        self.assertRegex(intraday, r"(?i)roadmap operativo principal")
        # Track A roadmap must not affirmatively claim to be the primary one.
        self.assertIsNone(
            re.search(r"(?i)(?<!no\s)es\s+el\s+roadmap\s+operativo\s+principal\s+actual",
                      track_a),
        )


class DocsIndexRoutesOperativeWorkToTrackB(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(DOCS_INDEX)
        self.routes = [line for line in self.text.splitlines()
                       if line.lstrip().startswith("- **")]

    def _route(self, needle: str) -> str:
        for line in self.routes:
            if re.search(needle, line, re.IGNORECASE):
                return line
        self.fail(f"no reading route matching {needle!r}")

    def test_current_operative_route_leads_to_track_b(self) -> None:
        route = self._route(r"continuidad operativa actual")
        self.assertIn("INTRADAY_AUTOMATION_ROADMAP.md", route)
        self.assertRegex(route, r"(?i)track b")

    def test_current_operative_route_never_ends_in_g2_to_g6(self) -> None:
        route = self._route(r"continuidad operativa actual")
        self.assertIsNone(re.search(r"gates/g2|core/ROADMAP\.md|\bG[3-6]\b", route),
                          "current operative route must not route into G2-G6")

    def test_gate_route_and_historical_roadmap_are_labeled_track_a(self) -> None:
        self._route(r"decisi[oó]n de gate \(track a")
        self.assertRegex(self.text, r"(?i)core/ROADMAP\.md[^\n]*hist[oó]rico")


class ManifestClassifiesAuthorityCorrectly(unittest.TestCase):
    def setUp(self) -> None:
        self.records = manifest_by_path()

    def test_track_a_roadmap_is_historical_not_operative_authority(self) -> None:
        record = self.records["docs/core/ROADMAP.md"]
        canonical_for = record["canonical_for"].lower()
        self.assertIn("historical", canonical_for)
        self.assertIn("track a", canonical_for)
        self.assertEqual(record["gate"], "TRACK_A")
        self.assertNotIn("primary operative roadmap", canonical_for)

    def test_intraday_roadmap_is_the_primary_operative_roadmap(self) -> None:
        canonical_for = self.records[
            "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md"]["canonical_for"].lower()
        self.assertIn("primary operative roadmap", canonical_for)

    def test_current_state_and_open_decisions_reflect_track_b(self) -> None:
        current = self.records["docs/core/CURRENT_STATE.md"]["canonical_for"].lower()
        self.assertIn("current global operational state", current)
        opens = self.records["docs/core/OPEN_DECISIONS.md"]["canonical_for"].lower()
        self.assertIn("b1", opens)


if __name__ == "__main__":
    unittest.main()
