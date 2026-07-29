"""Guards against mutating frozen economic sources.

Commit ``a41c584`` fixed B26 by editing ``b25engine/replay.py``, a frozen source
of the B25 protocol.  Nothing failed at the time, so the breakage of B25's
reproducibility contract stayed invisible until the campaign was reproduced.
These tests make that class of change loud instead of silent.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import protocol_identity  # noqa: E402

B25_FREEZE_PATH = ROOT / "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"
B26_CONFIRMATION_2_FREEZE_PATH = (
    ROOT / "docs/gates/b26/evidence/confirmation_2/B26_PROTOCOL_FREEZE.json"
)
#: Content identity of the stored freezes, independent of ``created_utc``.
B25_FREEZE_CONTENT_SHA256 = (
    "bebeb1b80a132acbeca032a81e1c5cc0c9d0f6d7bca4f2d517b0dacd85955f20"
)
B26_CONFIRMATION_2_CONTENT_SHA256 = (
    "012192a4680c989e944a1d1a8182288f15b9237a6e2d1273a4b073e9d214c1db"
)
#: ``run_replay`` as isolated from commit ``a41c584``.
B26_RUN_REPLAY_SHA256 = (
    "9b9c3e39423541e410877b8523f9e3c5ac1a04419c68917cb1fd24666f3f0756"
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FrozenB25SourcesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.freeze = json.loads(B25_FREEZE_PATH.read_text(encoding="utf-8"))

    def test_every_frozen_economic_source_matches_the_freeze(self) -> None:
        """The reproducibility boundary: no engine may edit B25's economics."""
        drift = {
            name: {"frozen": expected, "head": sha256_file(ROOT / "b25engine" / name)}
            for name, expected in sorted(self.freeze["code_hashes"].items())
            if sha256_file(ROOT / "b25engine" / name) != expected
        }
        self.assertEqual(drift, {}, f"frozen B25 economic sources drifted: {drift}")

    def test_frozen_inventory_is_complete(self) -> None:
        self.assertEqual(len(self.freeze["code_hashes"]), 21)
        for name in self.freeze["code_hashes"]:
            self.assertTrue((ROOT / "b25engine" / name).is_file(), name)

    def test_b25_does_not_depend_on_b26(self) -> None:
        """A frozen engine importing a newer one would reintroduce the coupling."""
        offenders = [
            path.name
            for path in sorted((ROOT / "b25engine").glob("*.py"))
            if "b26engine" in path.read_text(encoding="utf-8")
        ]
        self.assertEqual(offenders, [])


class IsolatedB26SemanticsTests(unittest.TestCase):
    def test_isolated_run_replay_is_the_original_body(self) -> None:
        from b26engine.replay import B26_RUN_REPLAY_SHA256 as pinned, run_replay

        source = inspect.getsource(run_replay)
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        self.assertEqual(digest, B26_RUN_REPLAY_SHA256)
        self.assertEqual(pinned, B26_RUN_REPLAY_SHA256)

    def test_shared_types_come_from_the_frozen_module(self) -> None:
        import b25engine.replay as frozen
        import b26engine.replay as isolated

        for name in ("EvaluationMode", "ReplayConfig", "MarketContext", "SignalBundle"):
            self.assertIs(getattr(isolated, name), getattr(frozen, name), name)

    def test_b26_campaign_uses_the_isolated_runner(self) -> None:
        import b26engine.campaign as campaign
        import b26engine.replay as isolated

        self.assertIs(campaign.run_replay, isolated.run_replay)


class ProtocolIdentityTests(unittest.TestCase):
    def test_content_digest_ignores_run_scoped_fields(self) -> None:
        payload = {"scope": "TRAIN_ONLY", "created_utc": "2026-07-28T21:18:04+00:00"}
        later = dict(payload, created_utc="2026-07-29T15:49:59+00:00")
        later["protocol_sha256"] = "0" * 64
        self.assertEqual(
            protocol_identity.content_digest(payload),
            protocol_identity.content_digest(later),
        )

    def test_content_digest_detects_a_real_change(self) -> None:
        payload = {"scope": "TRAIN_ONLY", "created_utc": "2026-07-28T21:18:04+00:00"}
        mutated = dict(payload, scope="TRAIN_AND_VALIDATION")
        self.assertNotEqual(
            protocol_identity.content_digest(payload),
            protocol_identity.content_digest(mutated),
        )

    def test_stored_freezes_keep_their_content_identity(self) -> None:
        b25 = json.loads(B25_FREEZE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            protocol_identity.content_digest(b25), B25_FREEZE_CONTENT_SHA256
        )
        b26 = json.loads(
            B26_CONFIRMATION_2_FREEZE_PATH.read_text(encoding="utf-8")
        )
        self.assertEqual(
            protocol_identity.content_digest(b26), B26_CONFIRMATION_2_CONTENT_SHA256
        )

    def test_compare_identity_separates_the_two_questions(self) -> None:
        frozen = {
            "scope": "TRAIN_ONLY",
            "created_utc": "2026-07-28T21:18:04+00:00",
            "protocol_sha256": "a" * 64,
        }
        recomputed = {
            "scope": "TRAIN_ONLY",
            "created_utc": "2026-07-29T15:49:59+00:00",
            "protocol_sha256": "b" * 64,
        }
        verdict = protocol_identity.compare_identity(frozen, recomputed)
        self.assertFalse(verdict["protocol_sha256_matches"])
        self.assertTrue(verdict["content_matches"])


class SealedSplitsTests(unittest.TestCase):
    def test_sealed_splits_stay_sealed(self) -> None:
        from b25engine.data import SEALED_SPLITS, UNSEAL_RECORD_PATH

        self.assertEqual(set(SEALED_SPLITS), {"VALIDATION", "TEST"})
        self.assertFalse(
            UNSEAL_RECORD_PATH.exists(),
            f"an unseal record exists: {UNSEAL_RECORD_PATH}",
        )

    def test_terminal_results_record_no_opened_split(self) -> None:
        for relative in (
            "docs/gates/b25/evidence/B25_TRAIN_RESULT.json",
            "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json",
        ):
            payload = json.loads((ROOT / relative).read_text(encoding="utf-8"))
            opened = payload.get("sealed_splits_opened")
            if opened is None:
                opened = payload.get("dataset", {}).get("sealed_splits_opened")
            self.assertEqual(opened, [], relative)


if __name__ == "__main__":
    unittest.main()
