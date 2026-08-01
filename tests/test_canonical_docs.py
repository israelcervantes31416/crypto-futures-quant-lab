from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bibliografia"))

import validate_research as validator  # noqa: E402


ENGINEERING_PATHS = sorted(
    set(validator.REQUIREMENT_AUTHORITIES.values()) | {"docs/theory/EVIDENCE_MAP.md"}
)


def engineering_documents() -> dict[str, str]:
    return {path: (ROOT / path).read_text(encoding="utf-8") for path in ENGINEERING_PATHS}


def canonical_text() -> str:
    return """# Document

**Estado:** ACTIVE_CANONICAL
**Canónico para:** test authority
**Autoridad:** test
**Última revisión:** 2026-07-14
**Sustituye:** none
**No contiene:** results
"""


def record(path: str, canonical_for: str = "unique authority") -> dict[str, object]:
    return {
        "path": path,
        "title": "Test",
        "canonical_for": canonical_for,
        "status": "ACTIVE_CANONICAL",
        "authority": "test",
        "required_for_tasks": ["test"],
        "supersedes": [],
        "last_reviewed": "2026-07-14",
        "gate": "GLOBAL",
        "validation_ids": ["TEST-001"],
    }


def assert_preserved_assets(
    testcase: unittest.TestCase, expected: set[str]
) -> None:
    """Historical assets stay present without inflating the active-doc canon."""
    for path in expected:
        testcase.assertTrue((ROOT / path).is_file(), path)
    manifest = json.loads(
        (ROOT / "docs" / "CANONICAL_DOCS.json").read_text(encoding="utf-8")
    )
    testcase.assertEqual(
        manifest["canonical_document_count"], len(manifest["documents"])
    )
    testcase.assertLess(manifest["canonical_document_count"], 50)


class PythonAllowlistIntegrityTests(unittest.TestCase):
    def test_tracked_python_files_match_validator_allowlist(self) -> None:
        results = validator.Results()
        tracked = validator.git_tracked(results)
        self.assertEqual(results.failures, [], results.failures)
        actual = {path for path in tracked if Path(path).suffix.lower() == ".py"}
        expected = validator.EXPECTED_PYTHON_FILES
        extra = sorted(actual - expected)
        missing = sorted(expected - actual)
        self.assertEqual(
            actual,
            expected,
            f"Python allowlist drift: extra={extra}, missing={missing}",
        )

    def test_b2_public_data_files_are_allowlisted(self) -> None:
        # B2.1/B2.2/B2.3a public read-only acquisition is authorized data code, not trading code.
        b2_files = {
            "b2data/__init__.py",
            "b2data/artifacts.py",
            "b2data/binance_usdm_public.py",
            "b2data/cli.py",
            "b2data/history.py",
            "b2data/public_feeds.py",
            "tests/test_b2_historical_continuity.py",
            "tests/test_b2_public_feeds.py",
            "tests/test_b2_public_rest_foundation.py",
        }
        self.assertTrue(b2_files <= validator.EXPECTED_PYTHON_FILES,
                        sorted(b2_files - validator.EXPECTED_PYTHON_FILES))

    def test_b26_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b26engine/__init__.py",
            "b26engine/__main__.py",
            "b26engine/acquisition.py",
            "b26engine/campaign.py",
            "b26engine/cli.py",
            "b26engine/collector.py",
            "b26engine/evaluation.py",
            "b26engine/features.py",
            "b26engine/gate.py",
            "b26engine/governance.py",
            "b26engine/model.py",
            "b26engine/paths.py",
            "b26engine/pipeline.py",
            "b26engine/portfolio.py",
            "b26engine/protocol.py",
            "b26engine/regime.py",
            "b26engine/router.py",
            "b26engine/stats.py",
            "b26engine/survival.py",
            "tests/test_b26_data_collector.py",
            "tests/test_b26_models_governance.py",
            "tests/test_b26_regime_features.py",
            "tests/test_b26_router_portfolio.py",
        }
        self.assertTrue(
            expected <= validator.EXPECTED_PYTHON_FILES,
            sorted(expected - validator.EXPECTED_PYTHON_FILES),
        )
        self.assertNotIn("b26engine/**", validator.EXPECTED_PYTHON_FILES)
        self.assertEqual(
            validator.B26_READONLY_NETWORK_FILES,
            {
                "b26engine/collector.py",
                "tests/test_b26_data_collector.py",
            },
        )
        self.assertEqual(
            validator.B26_ENDPOINT_ENFORCEMENT_FILES,
            {"tests/test_b26_data_collector.py"},
        )
        self.assertTrue(
            validator.is_readonly_live_endpoint_allowed(
                "b26engine/collector.py"
            )
        )
        self.assertFalse(
            validator.is_readonly_live_endpoint_allowed(
                "b26engine/evaluation.py"
            )
        )

    def test_b2_history_artifacts_are_registered_once_in_canon(self) -> None:
        expected = {
            "configs/track_b/b2_history_v1.0.json",
            "schemas/track_b_b2_history.schema.json",
            "docs/gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md",
            "tests/test_b2_historical_continuity.py",
        }
        assert_preserved_assets(self, expected)

    def test_b2_public_feeds_artifacts_are_registered_once_in_canon(self) -> None:
        expected = {
            "configs/track_b/b2_public_feeds_v1.0.json",
            "schemas/track_b_b2_public_feeds.schema.json",
            "docs/gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md",
            "tests/test_b2_public_feeds.py",
        }
        assert_preserved_assets(self, expected)

    def test_b2_public_feeds_live_host_allowlist_is_explicit(self) -> None:
        expected = {
            "configs/track_b/b2_public_feeds",
            "schemas/track_b_b2_public_feeds",
            "tests/test_b2_public_feeds",
        }
        self.assertTrue(expected <= set(validator.B2_READONLY_ALLOWED_PREFIXES))
        self.assertNotIn("configs/track_b/", validator.B2_READONLY_ALLOWED_PREFIXES)
        self.assertNotIn("tests/", validator.B2_READONLY_ALLOWED_PREFIXES)
        for path in (
            "configs/track_b/b2_public_feeds_v1.0.json",
            "schemas/track_b_b2_public_feeds.schema.json",
            "tests/test_b2_public_feeds.py",
        ):
            self.assertTrue(validator.is_readonly_live_endpoint_allowed(path), path)
        self.assertFalse(validator.is_readonly_live_endpoint_allowed("configs/unrelated.json"))

    def test_b34_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b34/__init__.py",
            "b34/analytic.py",
            "b34/backtester.py",
            "b34/cli.py",
            "tests/test_b34_analytic_backtester.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b34/**", validator.EXPECTED_PYTHON_FILES)

    def test_b34_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b34_backtester_v1.0.json",
            "schemas/track_b_b34_backtester.schema.json",
            "docs/specs/INTRADAY_B34_ANALYTIC_BACKTEST_CONTRACT.md",
            "docs/gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md",
            "tests/test_b34_analytic_backtester.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c01_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/__init__.py",
            "b5/c01_breakout.py",
            "b5/cli.py",
            "tests/test_b5_c01_breakout.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c01_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c01_v1.0.json",
            "schemas/track_b_b5_c01.schema.json",
            "docs/specs/INTRADAY_B5_C01_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md",
            "tests/test_b5_c01_breakout.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c02_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/c02_basis_mean_reversion.py",
            "tests/test_b5_c02_basis_mean_reversion.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c02_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c02_v1.0.json",
            "schemas/track_b_b5_c02.schema.json",
            "docs/specs/INTRADAY_B5_C02_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md",
            "tests/test_b5_c02_basis_mean_reversion.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c03_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/c03_prev_utc_breakout.py",
            "tests/test_b5_c03_prev_utc_breakout.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c03_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c03_v1.0.json",
            "schemas/track_b_b5_c03.schema.json",
            "docs/specs/INTRADAY_B5_C03_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C03_TRAIN_RESULT_2026-07-19.md",
            "tests/test_b5_c03_prev_utc_breakout.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c04_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/c04_cumulative_vwap_reversion.py",
            "tests/test_b5_c04_cumulative_vwap_reversion.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c04_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c04_v1.0.json",
            "schemas/track_b_b5_c04.schema.json",
            "docs/specs/INTRADAY_B5_C04_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md",
            "tests/test_b5_c04_cumulative_vwap_reversion.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c05_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/c05_walkforward_logistic.py",
            "tests/test_b5_c05_walkforward_logistic.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c05_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c05_v1.0.json",
            "schemas/track_b_b5_c05.schema.json",
            "docs/specs/INTRADAY_B5_C05_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md",
            "tests/test_b5_c05_walkforward_logistic.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_c06_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/c06_microstructure_flow.py",
            "tests/test_b5_c06_microstructure_flow.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_c06_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_c06_v1.0.json",
            "schemas/track_b_b5_c06.schema.json",
            "docs/specs/INTRADAY_B5_C06_CONTRACT.md",
            "docs/gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md",
            "tests/test_b5_c06_microstructure_flow.py",
        }
        assert_preserved_assets(self, expected)

    def test_b5_1_c01_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b5/b51_c01_flow_exhaustion.py",
            "tests/test_b51_c01_flow_exhaustion.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b5/**", validator.EXPECTED_PYTHON_FILES)

    def test_b5_1_c01_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b5_1_c01_v1.0.json",
            "schemas/track_b_b5_1_c01.schema.json",
            "docs/specs/INTRADAY_B5_1_C01_CONTRACT.md",
            "docs/gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md",
            "tests/test_b51_c01_flow_exhaustion.py",
        }
        assert_preserved_assets(self, expected)

    def test_b2_aggtrades_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b2data/aggtrades_archive.py",
            "tests/test_b2_aggtrades_archive.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b2data/**", validator.EXPECTED_PYTHON_FILES)

    def test_b2_aggtrades_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b2_aggtrades_180d_v1.0.json",
            "schemas/track_b_b2_aggtrades_180d.schema.json",
            "docs/specs/INTRADAY_B2_AGGTRADES_180D_CONTRACT.md",
            "docs/gates/b2/decisions/B2_AGGTRADES_RECONCILIATION_ADR_2026-07-20.md",
            "docs/gates/b2/evidence/B2_AGGTRADES_180D_2026-07-20.md",
            "tests/test_b2_aggtrades_archive.py",
        }
        assert_preserved_assets(self, expected)

    def test_b6_paper_files_are_exactly_allowlisted(self) -> None:
        expected = {
            "b6paper/__init__.py", "b6paper/events.py", "b6paper/config.py",
            "b6paper/clock.py", "b6paper/replay.py", "b6paper/strategy.py",
            "b6paper/portfolio.py", "b6paper/journal.py", "b6paper/artifacts.py",
            "b6paper/broker.py", "b6paper/engine.py", "b6paper/cli.py",
            "b6paper/risk.py", "b6paper/killswitch.py", "b6paper/checkpoint.py",
            "b6paper/reconcile.py", "b6paper/scenarios.py",
            "tests/test_b6_foundation.py", "tests/test_b6_risk_reconciliation.py",
            "tests/test_b6_replay_e2e.py",
        }
        self.assertTrue(expected <= validator.EXPECTED_PYTHON_FILES,
                        sorted(expected - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b6paper/**", validator.EXPECTED_PYTHON_FILES)

    def test_b6_paper_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b6_paper_v1.0.json",
            "schemas/track_b_b6_paper.schema.json",
            "docs/specs/INTRADAY_B6_PAPER_CONTRACT.md",
            "docs/gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json",
            "docs/gates/b6/decisions/B6_PAPER_LOCAL_V1_CLOSEOUT_2026-07-22.md",
            "tests/test_b6_foundation.py",
            "tests/test_b6_risk_reconciliation.py",
            "tests/test_b6_replay_e2e.py",
        }
        assert_preserved_assets(self, expected)

    def test_b8_realtime_files_and_network_paths_are_exactly_allowlisted(self) -> None:
        modules = {
            "b8realtime/__init__.py", "b8realtime/artifacts.py",
            "b8realtime/bar_builder.py", "b8realtime/checkpoint.py",
            "b8realtime/cli.py", "b8realtime/clock_sync.py",
            "b8realtime/config.py", "b8realtime/demo_auth.py",
            "b8realtime/demo_orders.py", "b8realtime/demo_reconcile.py",
            "b8realtime/demo_rest.py", "b8realtime/demo_runtime.py",
            "b8realtime/demo_user_stream.py", "b8realtime/events.py",
            "b8realtime/gap_recovery.py", "b8realtime/interfaces.py",
            "b8realtime/journal.py", "b8realtime/market_stream.py",
            "b8realtime/rest_client.py", "b8realtime/risk.py",
            "b8realtime/shadow_runner.py", "b8realtime/state.py",
            "b8realtime/supervisor.py", "tests/test_b8_realtime_shadow_demo.py",
        }
        self.assertTrue(modules <= validator.EXPECTED_PYTHON_FILES,
                        sorted(modules - validator.EXPECTED_PYTHON_FILES))
        self.assertNotIn("b8realtime/**", validator.EXPECTED_PYTHON_FILES)
        for path in (
            "b8realtime/config.py",
            "configs/track_b/b8_realtime_shadow_demo_v1.0.json",
            "tests/test_b8_realtime_shadow_demo.py",
        ):
            self.assertTrue(validator.is_b8_network_path(path), path)
        self.assertFalse(validator.is_b8_network_path("configs/track_b/unrelated.json"))

    def test_b8_realtime_canonical_artifacts_are_registered_once(self) -> None:
        expected = {
            "configs/track_b/b8_realtime_shadow_demo_v1.0.json",
            "schemas/track_b_b8_realtime_shadow_demo.schema.json",
            "schemas/track_b_b8_realtime_shadow_demo_result.schema.json",
            "docs/specs/INTRADAY_B8_REALTIME_DEMO_CONTRACT.md",
            "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json",
            "docs/gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md",
            "docs/runbooks/BINANCE_FUTURES_DEMO_SETUP.md",
            "docs/runbooks/B8_REALTIME_OPERATIONS.md",
            "tests/test_b8_realtime_shadow_demo.py",
        }
        assert_preserved_assets(self, expected)


class CanonicalManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "one.md").write_text(canonical_text(), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_manifest_valid(self) -> None:
        manifest = {"schema_version": "1.0", "documents": [record("docs/one.md")]}
        self.assertEqual(validator.validate_canonical_manifest(manifest, self.root), [])

    def test_missing_document_is_rejected(self) -> None:
        manifest = {"schema_version": "1.0", "documents": [record("docs/missing.md")]}
        self.assertTrue(any("missing" in error for error in validator.validate_canonical_manifest(manifest, self.root)))

    def test_duplicate_authority_is_rejected(self) -> None:
        (self.root / "docs" / "two.md").write_text(canonical_text(), encoding="utf-8")
        manifest = {
            "schema_version": "1.0",
            "documents": [record("docs/one.md", "same"), record("docs/two.md", "same")],
        }
        self.assertIn("duplicate canonical authority", validator.validate_canonical_manifest(manifest, self.root))

    def test_missing_metadata_is_rejected(self) -> None:
        (self.root / "docs" / "one.md").write_text("# Bare\n", encoding="utf-8")
        manifest = {"schema_version": "1.0", "documents": [record("docs/one.md")]}
        self.assertTrue(any("metadata" in error for error in validator.validate_canonical_manifest(manifest, self.root)))


class CanonicalConsolidationTests(unittest.TestCase):
    def test_compact_manifest_is_exact_and_bounded(self) -> None:
        manifest = json.loads(
            (ROOT / "docs" / "CANONICAL_DOCS.json").read_text(encoding="utf-8")
        )
        paths = [item["path"] for item in manifest["documents"]]
        self.assertEqual(manifest["schema_version"], "2.0")
        self.assertEqual(manifest["canonical_document_count"], len(paths))
        self.assertLess(manifest["canonical_document_count"], 50)
        self.assertEqual(len(paths), len(set(paths)))
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path)

    def test_unique_operational_entrypoints(self) -> None:
        manifest = json.loads(
            (ROOT / "docs" / "CANONICAL_DOCS.json").read_text(encoding="utf-8")
        )
        paths = [item["path"] for item in manifest["documents"]]
        expected = {
            "docs/START_HERE.md",
            "docs/CURRENT_STATE.md",
            "docs/NEXT_MISSION.md",
            "docs/engineering/PRESERVED_CAPABILITIES.md",
        }
        for path in expected:
            self.assertEqual(paths.count(path), 1, path)
        self.assertIn(
            "Empieza únicamente por `docs/START_HERE.md`",
            (ROOT / "CLAUDE.md").read_text(encoding="utf-8"),
        )

    def test_entrypoint_line_budgets(self) -> None:
        budgets = {
            "README.md": 250,
            "docs/START_HERE.md": 200,
            "docs/CURRENT_STATE.md": 180,
        }
        for path, limit in budgets.items():
            lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
            self.assertLess(len(lines), limit, path)

    def test_consolidation_json_is_parseable(self) -> None:
        paths = {
            "docs/CANONICAL_DOCS.json",
            "docs/engineering/CODE_PROVENANCE.json",
            "docs/consolidation/ACTIVE_CODE_SURFACE.json",
            "docs/consolidation/WORKTREE_DISPOSITION.json",
            "docs/consolidation/PR_DISPOSITION.json",
            "docs/consolidation/REMOVED_DOCUMENTS.json",
        }
        for path in paths:
            with self.subTest(path=path):
                json.loads((ROOT / path).read_text(encoding="utf-8"))

    def test_active_code_surface_classifies_the_full_root(self) -> None:
        surface = json.loads(
            (ROOT / "docs" / "consolidation" / "ACTIVE_CODE_SURFACE.json")
            .read_text(encoding="utf-8")
        )
        allowed = {
            "REPOSITORY_METADATA",
            "ACTIVE_RUNTIME",
            "ACTIVE_RESEARCH",
            "ACTIVE_COLLECTOR",
            "TRANSITIVE_DEPENDENCY",
            "PAUSED_TRACK_A_PRESERVED",
            "HISTORICAL_RESEARCH_PRESERVED",
            "TEST_INFRASTRUCTURE",
            "DOCUMENTATION",
            "CONFIGURATION",
            "LOCAL_ONLY_EXTERNALIZE",
            "SECRET_EXAMPLE_ONLY",
            "REMOVE_IF_REDUNDANT",
        }
        required = {
            "references.bib", "b25engine", "b26engine", "b8realtime",
            "b13bot", "b20bot", "b21_1bot", "b21_2bot", "b21_3bot",
            "b22lab", "b24alpha", "bibliografia", "docs", "schemas",
            "tests", "tools", "b9alpha", "b10alpha", "b11alpha", "b28alpha",
            "b29alpha",
            "b12alpha", "b5", "b6paper", "data", "g5evidence",
            "g6eval", "g3data", "b34", "g5eval", "g4sim", "b2data",
            "configs", "artifacts", "evidence_local", "secrets", ".agents",
            ".claude", ".githooks", "scripts", "runtime",
        }
        paths = [item["path"] for item in surface["top_level_paths"]]
        self.assertEqual(surface["schema"], "active-code-surface-v2")
        self.assertEqual(
            surface["canonical_main"],
            "06f71a06921ecf7d57ac4c9b4d8c833ee44ea26e",
        )
        self.assertEqual(
            surface["canonical_tag"], "intraday-canonical-2026-07-28"
        )
        self.assertNotIn("source_heads", surface)
        self.assertEqual(surface["parse_errors"], [])
        self.assertEqual(len(paths), len(set(paths)))
        self.assertTrue(required <= set(paths), sorted(required - set(paths)))
        self.assertTrue(
            all(item["classification"] in allowed for item in surface["top_level_paths"])
        )

    def test_required_provenance_heads_are_complete(self) -> None:
        provenance = json.loads(
            (ROOT / "docs" / "engineering" / "CODE_PROVENANCE.json")
            .read_text(encoding="utf-8")
        )
        entries = {item["id"]: item for item in provenance["capabilities"]}
        required = {
            "B21_3_SCHEDULER_RUNTIME_BASE",
            "B24_MULTIYEAR_DATA_FOUNDATION",
        }
        self.assertTrue(required <= set(entries), sorted(required - set(entries)))
        for identifier in required:
            entry = entries[identifier]
            for field in (
                "commit", "tag", "files", "functions", "tests", "evidence",
                "dependencies", "economic_state", "current_classification",
            ):
                self.assertIn(field, entry, f"{identifier}:{field}")

    def test_collector_operations_are_unique_and_credential_free(self) -> None:
        scripts = {
            "scripts/project_status.ps1",
            "scripts/collector_start.ps1",
            "scripts/collector_status.ps1",
            "scripts/collector_stop.ps1",
            "scripts/collector_verify.ps1",
            "scripts/install_git_hooks.ps1",
            ".githooks/pre-push",
        }
        for path in scripts:
            self.assertTrue((ROOT / path).is_file(), path)
        expected = json.loads(
            (ROOT / "runtime" / "collector.expected.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(expected["mode"], "public_only")
        self.assertEqual(
            expected["expected_main_commit"],
            "DERIVE_FROM_ORIGIN_MAIN_AT_RUNTIME",
        )
        self.assertIs(expected["credentials"], False)
        self.assertIs(expected["authenticated_endpoints"], False)
        self.assertIs(expected["order_transmission"], False)
        self.assertIs(expected["strategy_runtime"], False)
        hook = (ROOT / ".githooks" / "pre-push").read_text(encoding="utf-8")
        self.assertIn("ALLOW_CANONICAL_MAIN_PUSH", hook)
        self.assertIn("non-fast-forward/force push", hook)
        self.assertIn("deletion of main", hook)

    def test_branch_hygiene_policy_is_explicit(self) -> None:
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        start = (ROOT / "docs" / "START_HERE.md").read_text(encoding="utf-8")
        for marker in (
            "No crear un worktree por experimento",
            "No abrir B27 automáticamente",
            "no ejecutar investigación desde `main`",
        ):
            self.assertIn(marker.casefold(), (agents + start).casefold())

    def test_b26_terminal_economics_are_immutable(self) -> None:
        state = (ROOT / "docs" / "CURRENT_STATE.md").read_text(encoding="utf-8")
        for value in (
            "B26_TRAIN_NO_PASS",
            "−220.91724258430054",
            "283.87458265946856",
            "−504.79182524376915",
            "0.7904797430245277",
            "2/7",
            "profitable_strategy_demonstrated=false",
        ):
            self.assertIn(value, state)
        self.assertIn("no mejora B25", state)


class G3ProvenanceValidatorTests(unittest.TestCase):
    def test_public_readonly_source_url_is_allowed(self) -> None:
        text = '{"source_url":"https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT"}'
        self.assertEqual(validator.validate_g3_provenance_urls(text), [])

    def test_private_or_nonallowlisted_provenance_is_rejected(self) -> None:
        private = '{"source_url":"https://fapi.binance.com/fapi/v1/%6Frder"}'
        evil = '{"source_url":"https://evil.example.com/data"}'
        self.assertTrue(validator.validate_g3_provenance_urls(private))
        self.assertTrue(validator.validate_g3_provenance_urls(evil))


class DocumentationPolicyTests(unittest.TestCase):
    def test_active_archive_link_requires_lineage_section(self) -> None:
        bad = "# Active\n\n## Details\n\n[old](../archive/old.md)\n"
        good = "# Active\n\n## Linaje histórico\n\n[old](../archive/old.md)\n"
        self.assertTrue(validator.validate_active_archive_links(bad))
        self.assertEqual(validator.validate_active_archive_links(good), [])

    def test_archive_banner_is_required(self) -> None:
        self.assertTrue(validator.validate_archive_banner("# Old\n"))
        valid = (
            "> HISTÓRICO / NO OPERATIVO.\n"
            "> No usar como instrucción actual.\n"
            "> Sustituido por: `docs/DOCS_INDEX.md`.\n"
        )
        self.assertEqual(validator.validate_archive_banner(valid), [])

    def test_claude_import_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("# Missing import\n", encoding="utf-8")
            (root / "README.md").write_text("# Readme\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("import" in error for error in validator.validate_agent_entrypoints(root)))

    def test_oversized_agents_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("\n".join(["line"] * 161), encoding="utf-8")
            (root / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            (root / "README.md").write_text("# Readme\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("160" in error for error in validator.validate_agent_entrypoints(root)))

    def test_moved_routes_exist_and_legacy_routes_do_not(self) -> None:
        self.assertTrue((ROOT / "docs" / "core" / "DECISIONS.md").is_file())
        self.assertTrue((ROOT / "docs" / "gates" / "g2" / "README.md").is_file())
        self.assertFalse((ROOT / "02_DECISIONS.md").exists())
        self.assertFalse((ROOT / "docs" / "preregistration").exists())


class GateAndSkillTests(unittest.TestCase):
    def test_current_g2_is_closed_and_g3_authorized_not_started(self) -> None:
        state = json.loads((ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_STATUS.json").read_text(encoding="utf-8"))
        self.assertEqual(state["schema_version"], "1.2")
        self.assertEqual(state["status"], "G2_CLOSED_G3_AUTHORIZED")
        self.assertEqual(state["preregistration_version"], "0.3-draft")
        self.assertIs(state["ratified"], True)
        self.assertIs(state["frozen"], True)
        self.assertIs(state["g3_transition_authorized"], True)
        self.assertIs(state["g3_blocked"], False)
        self.assertEqual(state["freeze_version"], "1.0")
        self.assertEqual(state["unresolved_decisions"], [])
        self.assertEqual(
            state["ratification_record_path"],
            "docs/gates/g2/ratifications/G2_RATIFICATION_2026-07-15.md",
        )
        self.assertEqual(state["next_allowed_gate"], "G3")
        self.assertEqual(
            state["g3_authorization_record_path"],
            "docs/gates/g2/authorizations/G3_AUTHORIZATION_2026-07-15.md",
        )
        self.assertIs(state["results_present"], False)
        self.assertIs(state["backtests_authorized"], False)
        self.assertIs(state["signals_authorized"], False)
        self.assertIs(state["test_final_locked"], True)
        self.assertIs(state["testnet_authorized"], False)
        self.assertIs(state["live_authorized"], False)
        self.assertIs(state["real_money_authorized"], False)

    def test_ratification_candidate_and_verified_freeze_exist(self) -> None:
        record = ROOT / "docs" / "gates" / "g2" / "ratifications" / "G2_RATIFICATION_2026-07-15.md"
        candidate = ROOT / "docs" / "gates" / "g2" / "candidate" / "G2_PREREGISTRATION_v1.0.md"
        frozen = ROOT / "docs" / "gates" / "g2" / "frozen" / "G2_PREREGISTRATION_v1.0.md"
        manifest = ROOT / "docs" / "gates" / "g2" / "frozen" / "G2_PREREGISTRATION_v1.0.sha256"
        freeze_record = ROOT / "docs" / "gates" / "g2" / "freezes" / "G2_FREEZE_2026-07-15.md"
        authorization = ROOT / "docs" / "gates" / "g2" / "authorizations" / "G3_AUTHORIZATION_2026-07-15.md"
        self.assertTrue(record.is_file())
        self.assertTrue(candidate.is_file())
        self.assertTrue(frozen.is_file())
        self.assertTrue(manifest.is_file())
        self.assertTrue(freeze_record.is_file())
        self.assertTrue(authorization.is_file())
        self.assertIn("CANDIDATE_FOR_FREEZE", candidate.read_text(encoding="utf-8"))
        self.assertEqual(candidate.read_bytes(), frozen.read_bytes())
        digest = hashlib.sha256(frozen.read_bytes()).hexdigest()
        self.assertEqual(
            manifest.read_text(encoding="ascii").splitlines(),
            [f"{digest}  docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"],
        )
        self.assertIn("G2_CLOSED_G3_AUTHORIZED", authorization.read_text(encoding="utf-8"))

    def test_incoherent_g2_is_rejected(self) -> None:
        state = json.loads((ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_STATUS.json").read_text(encoding="utf-8"))
        state["frozen"] = False
        self.assertTrue(validator.validate_preregistration_state(state))

    def test_g2_metric_and_cost_contract_is_complete(self) -> None:
        packet = (ROOT / "docs" / "gates" / "g2" / "G2_DECISION_PACKET.md").read_text(encoding="utf-8")
        template = (ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_TEMPLATE.md").read_text(encoding="utf-8")
        self.assertEqual(validator.validate_g2_protocol_contract(packet, template), [])

    def test_g2_incompatible_metric_variants_are_rejected(self) -> None:
        packet = (ROOT / "docs" / "gates" / "g2" / "G2_DECISION_PACKET.md").read_text(encoding="utf-8")
        template = (ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_TEMPLATE.md").read_text(encoding="utf-8")
        mutations = {
            "bootstrap block": template.replace(
                "`BOOTSTRAP_RESAMPLE_BLOCK_LENGTH: 180`",
                "`BOOTSTRAP_RESAMPLE_BLOCK_LENGTH: 179`",
            ),
            "benchmark weighting": template.replace(
                "mismo universo, reloj, `sigma30`, ponderación inversa a volatilidad, normalización bruta, costos y elegibilidad",
                "mismo universo y reloj, pero ponderación equal-weight",
            ),
            "negative classification": template.replace(
                "**Umbral de rechazo:** únicamente límite superior 95 % base `<=0`.",
                "**Umbral de rechazo:** límite superior base `<=0` o media adversa `<=0`.",
            ),
            "fee fallback": template.replace("`CONSERVATIVE_FEE_BACKFILL`", "`GENERIC_FEE_BACKFILL`"),
        }
        for name, altered in mutations.items():
            with self.subTest(name=name):
                self.assertNotEqual(altered, template)
                self.assertTrue(validator.validate_g2_protocol_contract(packet, altered))

    def test_altered_g1_decision_is_rejected(self) -> None:
        current = (ROOT / "docs" / "core" / "DECISIONS.md").read_text(encoding="utf-8")
        tagged = subprocess.check_output(["git", "show", "g1-ratified:02_DECISIONS.md"], cwd=ROOT).decode("utf-8")
        self.assertEqual(validator.validate_g1_protected_decisions(current, tagged), [])
        altered = current.replace("el contrato del MVP es el **perpetuo", "el contrato del MVP NO es el **perpetuo", 1)
        self.assertTrue(any("D-20" in error for error in validator.validate_g1_protected_decisions(altered, tagged)))

    def test_malformed_skill_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".agents" / "skills" / "bad" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("# No frontmatter\n", encoding="utf-8")
            self.assertTrue(validator.validate_skill_file(path, root))

    def test_missing_skill_workflow_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".agents" / "skills" / "demo" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(
                "---\nname: demo\ndescription: Use for a sufficiently detailed repository audit workflow.\n---\n\n"
                "Read `../../../docs/workflows/MISSING.md`. Run validator and `git diff --check`. Never authorize gates.\n",
                encoding="utf-8",
            )
            self.assertTrue(any("workflow missing" in error for error in validator.validate_skill_file(path, root)))


class EvidenceCoverageTests(unittest.TestCase):
    def test_evidence_map_cannot_overstate_ledger(self) -> None:
        ledger = "| Clave | P | Estado real | Cobertura |\n|---|---|---|---|\n| source2026 | P1 | DIRECTED_READING | nota |\n"
        valid = "| Fuente | Evidencia | Cobertura |\n|---|---|---|\n| Source [@source2026] | x | DIRECTED_READING + nota |\n"
        invalid = valid.replace("DIRECTED_READING", "COMPLETE_ARTICLE")
        self.assertEqual(validator.validate_evidence_map_coverage(valid, ledger), [])
        self.assertTrue(validator.validate_evidence_map_coverage(invalid, ledger))

    def test_unledgered_source_must_be_explicit(self) -> None:
        evidence = "| Fuente | Evidencia | Cobertura |\n|---|---|---|\n| Source [@missing2026] | x | AVAILABLE |\n"
        self.assertTrue(any("NOT_LEDGERED" in error for error in validator.validate_evidence_map_coverage(evidence, "")))

    def test_evidence_states_use_exact_catalog(self) -> None:
        evidence = (ROOT / "docs" / "theory" / "EVIDENCE_MAP.md").read_text(encoding="utf-8")
        self.assertEqual(validator.validate_evidence_states(evidence), [])
        invalid = evidence.replace("ACCESS_PENDING", "PENDING_ACCESS", 1)
        self.assertTrue(any("canonical state" in error or "obsolete" in error for error in validator.validate_evidence_states(invalid)))


class EngineeringContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.documents = engineering_documents()

    def assert_contract_rejects(self, path: str, old: str, new: str, expected: str) -> None:
        changed = self.documents.copy()
        self.assertIn(old, changed[path])
        changed[path] = changed[path].replace(old, new, 1)
        errors = validator.validate_engineering_contracts(changed)
        self.assertTrue(any(expected in error for error in errors), errors)

    def test_current_engineering_contracts_are_valid(self) -> None:
        self.assertEqual(validator.validate_engineering_contracts(self.documents), [])

    def test_accounting_exclusivity_is_required(self) -> None:
        changed = self.documents.copy()
        changed["docs/theory/DOMAIN_MODEL.md"] = changed["docs/theory/DOMAIN_MODEL.md"].replace(
            "pending_cashflows_t", "pending_cashflows"
        )
        errors = validator.validate_engineering_contracts(changed)
        self.assertTrue(any("DOMAIN_MODEL accounting" in error for error in errors), errors)
        self.assert_contract_rejects(
            "docs/specs/BACKTEST_CONTRACT.md",
            "| `cashflow_exact_once` |",
            "| `cashflow_policy` |",
            "BACKTEST ledger missing structured row: cashflow_exact_once",
        )

    def test_single_temporal_resolution_is_required(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md", "La única representación temporal normalizada", "ns/ms declarado. La única representación temporal normalizada", "ambiguous normalized"
        )
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md",
            "| `available_time` | `int64` epoch ms UTC |",
            "| `available_time` | `int64` epoch ns UTC |",
            "temporal field is not canonical",
        )

    def test_bar_interval_semantics_are_structural(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md",
            "`interval_end` exclusivo y `event_time=interval_end`",
            "`interval_end` inclusivo y `event_time=interval_end`",
            "DATA temporal contract row barras",
        )

    def test_funding_datasets_must_remain_distinct(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md", "| `funding_settlement` |", "| `funding` |", "funding_settlement"
        )

    def test_liquidation_model_cannot_depend_on_cost_model(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/SYSTEM_ARCHITECTURE.md",
            "`LedgerStateSnapshot`, mark, tier y specs versionados",
            "`LedgerStateSnapshot`, CostModel, mark, tier y specs versionados",
            "must not include CostModel",
        )

    def test_confirmed_flat_requires_state_machine_contract(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/RISK_POLICY.md", "`CONFIRMED_FLAT`", "`FLAT`", "RISK pause state machine"
        )

    def test_universal_funding_clock_is_rejected(self) -> None:
        changed = self.documents.copy()
        changed["docs/specs/TEST_STRATEGY.md"] += "\nFunding siempre ocurre a 00/08/16.\n"
        self.assertTrue(any("representative fixture" in error for error in validator.validate_engineering_contracts(changed)))

    def test_numeric_serialization_contract_is_required(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/BACKTEST_CONTRACT.md",
            "## Contrato numérico y de serialización",
            "## Notas numéricas",
            "BACKTEST numeric contract",
        )

    def test_rounding_intents_are_structural(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/BACKTEST_CONTRACT.md", "| precio ejecutable buy |", "| precio ejecutable |", "precio ejecutable buy"
        )

    def test_live_boundary_and_g5_freeze_are_structural(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/SYSTEM_ARCHITECTURE.md", "| SA-007 | G0–G9", "| SA-007 | G9", "SA-007"
        )
        self.assert_contract_rejects(
            "docs/specs/TEST_STRATEGY.md", "G5 | verifica", "G5 | congela", "G5 acceptance"
        )

    def test_lagged_liquidity_and_hash_layers_are_required(self) -> None:
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md", "ventana estrictamente rezagada", "ventana contemporánea", "DATA point-in-time universe"
        )
        self.assert_contract_rejects(
            "docs/specs/DATA_CONTRACT.md", "`normalized_logical_hash`", "`dataset_hash`", "DATA hash layers"
        )


class RequirementCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.documents = engineering_documents()
        self.strategy = self.documents["docs/specs/TEST_STRATEGY.md"]

    def test_current_coverage_is_individual_and_complete(self) -> None:
        errors, counts = validator.validate_requirement_coverage(self.documents, self.strategy)
        self.assertEqual(errors, [])
        self.assertEqual(
            counts,
            {"SA": 8, "DATA": 10, "BT": 12, "CF": 9, "RP": 10, "RM": 8, "TS": 5,
             "EQ-DOM": 7, "G5": 15},
        )

    def test_ranges_missing_or_orphan_ids_are_rejected(self) -> None:
        ranged = self.strategy.replace("SA-001, SA-002", "SA-001…SA-002", 1)
        self.assertTrue(any("ranges" in error for error in validator.validate_requirement_coverage(self.documents, ranged)[0]))
        missing = self.strategy.replace(", SA-008", "", 1)
        self.assertTrue(any("without individual" in error for error in validator.validate_requirement_coverage(self.documents, missing)[0]))
        orphan = self.strategy.replace("SA-008", "SA-008, SA-999", 1)
        self.assertTrue(any("orphan" in error for error in validator.validate_requirement_coverage(self.documents, orphan)[0]))

    def test_duplicate_and_malformed_ids_are_rejected(self) -> None:
        duplicate = self.strategy.replace("SA-001, SA-002", "SA-001, SA-001, SA-002", 1)
        self.assertTrue(any("duplicate individual" in error for error in validator.validate_requirement_coverage(self.documents, duplicate)[0]))
        malformed_documents = self.documents.copy()
        malformed_documents["docs/specs/SYSTEM_ARCHITECTURE.md"] = malformed_documents[
            "docs/specs/SYSTEM_ARCHITECTURE.md"
        ].replace("| SA-008 |", "| SA-08 |", 1)
        self.assertTrue(any("malformed" in error for error in validator.validate_requirement_coverage(malformed_documents, self.strategy)[0]))


class ArchiveIndexTests(unittest.TestCase):
    def test_archive_inventory_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archived = root / "docs" / "archive" / "old.md"
            archived.parent.mkdir(parents=True)
            archived.write_text("historical\n", encoding="utf-8")
            sha = hashlib.sha256(archived.read_bytes()).hexdigest()
            tracked = {"docs/archive/ARCHIVE_INDEX.md", "docs/archive/old.md"}
            index = (
                "| Original | Archived | Class | Date | Canon | Extracted | Reason | SHA | Commit |\n"
                "|---|---|---|---|---|---|---|---|---|\n"
                f"| `old.md` | `docs/archive/old.md` | LEGACY | 2026-07-14 | `docs/x.md` | x | x | `{sha}` | `abc` |\n"
            )
            self.assertEqual(validator.validate_archive_index(index, root, tracked), [])
            archived.write_text("changed\n", encoding="utf-8")
            self.assertTrue(any("hash mismatch" in error for error in validator.validate_archive_index(index, root, tracked)))


if __name__ == "__main__":
    unittest.main()
