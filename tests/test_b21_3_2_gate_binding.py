"""B21.3.2 — the Demo gate must bind CODE, and survive a documentation commit.

The gate validated the whole ``operational_hashes`` dict, including
``git_commit``.  The supervisor revalidates the gate on every restart, so
committing a document or a piece of evidence — which cannot change one byte of
executed code — invalidated the authorisation and would have left the bot unable
to come back up.  Under a mandate to operate persistently that is a fragility,
not strictness.

Every hash that determines behaviour still binds.  Only the provenance field
stops being a validity condition, and it is still required to be present.
"""
from __future__ import annotations

import unittest

from b21_3bot.runtime import (
    GATE_BINDING_HASHES, _binding_hashes, _operational_hashes)


class BindingScopeTests(unittest.TestCase):
    def test_every_behaviour_determining_hash_binds(self):
        for field in (
                "package_sha256", "config_sha256", "champion_sha256",
                "schema_sha256", "adapter_api_contract_sha256"):
            self.assertIn(
                field, GATE_BINDING_HASHES,
                f"{field} determines behaviour and must bind the gate")

    def test_git_commit_does_not_bind(self):
        self.assertNotIn("git_commit", GATE_BINDING_HASHES)

    def test_git_commit_is_still_recorded(self):
        self.assertIn("git_commit", _operational_hashes())

    def test_a_commit_alone_does_not_change_the_binding(self):
        """The exact scenario that broke the probe."""
        current = _operational_hashes()
        after_a_doc_commit = {**current, "git_commit": "0" * 40}
        self.assertEqual(
            _binding_hashes(after_a_doc_commit), _binding_hashes(current),
            "a commit that touches no code must not invalidate the gate")

    def test_a_package_change_does_change_the_binding(self):
        current = _operational_hashes()
        tampered = {**current, "package_sha256": "1" * 64}
        self.assertNotEqual(
            _binding_hashes(tampered), _binding_hashes(current),
            "changed runtime code MUST invalidate the gate")

    def test_a_champion_or_config_change_changes_the_binding(self):
        current = _operational_hashes()
        for field in ("config_sha256", "champion_sha256",
                      "adapter_api_contract_sha256", "schema_sha256"):
            with self.subTest(field=field):
                tampered = {**current, field: "2" * 64}
                self.assertNotEqual(
                    _binding_hashes(tampered), _binding_hashes(current))

    def test_binding_ignores_unknown_extra_fields(self):
        """A future field must not silently become a binding condition."""
        current = _operational_hashes()
        self.assertEqual(
            _binding_hashes({**current, "something_new": "x"}),
            _binding_hashes(current))

    def test_a_missing_binding_field_is_not_equal_to_a_present_one(self):
        current = _operational_hashes()
        without = {
            key: value for key, value in current.items()
            if key != "package_sha256"}
        self.assertNotEqual(
            _binding_hashes(without), _binding_hashes(current),
            "an absent code hash must never compare equal to a real one")


if __name__ == "__main__":
    unittest.main()
