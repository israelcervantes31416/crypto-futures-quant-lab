"""Offline contract guards for the B2/B34 public 180-day extension."""
from __future__ import annotations

import copy
import csv
import hashlib
import inspect
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from b2data import artifacts
from b2data import extension_180d as b2ext
from b2data import history as hist
from b34 import analytic
from b34 import extension_180d as b34ext


ROOT = Path(__file__).resolve().parents[1]


def load(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def sha256(relative: str) -> str:
    return hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()


def analytic_row(timestamp: int, split: str, *, close: str = "100") -> dict:
    values = {column: "0" for column in analytic.ANALYTIC_COLUMNS}
    values.update({
        "symbol": "BTCUSDT", "bar_open_ms": timestamp,
        "bar_close_ms": timestamp + 899999,
        "decision_time_ms": timestamp + 900000,
        "open": "100", "high": "101", "low": "99", "close": close,
        "volume": "1", "quote_volume": "100", "trade_count": 1,
        "mark_open": "100", "mark_high": "101", "mark_low": "99",
        "mark_close": "100", "index_open": "100", "index_high": "101",
        "index_low": "99", "index_close": "100", "basis_close": "0",
        "funding_rate_applied": "0", "funding_event_count": 0,
        "funding_events": "[]", "source_bar_count": 15,
        "is_complete": "true", "split_label": split,
    })
    return values


class B234ExtensionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history, cls.history_schema, cls.feeds, cls.feeds_schema = b2ext.load_configs(ROOT)
        cls.b34, cls.b34_schema = b34ext.load_config_and_schema(ROOT)

    def test_001_exact_180_day_source_window_and_counts(self):
        for config, start_key, end_key, count_key in (
                (self.history, "start_utc", "end_utc_exclusive", "expected_bars_per_symbol"),
                (self.feeds, "klines_start_utc", "klines_end_utc_exclusive", "expected_klines_per_symbol")):
            self.assertEqual(config[start_key], "2026-01-19T00:00:00Z")
            self.assertEqual(config[end_key], "2026-07-18T00:00:00Z")
            self.assertEqual(config[count_key], 259200)
            self.assertEqual(config["symbols"], ["BTCUSDT", "ETHUSDT"])
            self.assertEqual(config["interval"], "1m")
        self.assertEqual(self.history["expected_total_bars"], 518400)

    def test_002_prefix_and_overlap_are_exact_and_disjoint(self):
        for config in (self.history, self.feeds):
            extension = config["extension"]
            self.assertEqual(extension["missing_prefix_start_utc"], "2026-01-19T00:00:00Z")
            self.assertEqual(extension["missing_prefix_end_utc_exclusive"], "2026-06-18T00:00:00Z")
            self.assertEqual(extension["overlap_start_utc"], "2026-06-18T00:00:00Z")
            self.assertEqual(extension["overlap_end_utc_exclusive"], "2026-07-18T00:00:00Z")
            self.assertIs(extension["reuse_verified_raw_required"], True)

    def test_003_frozen_dataset_ids_and_new_ids_are_stable(self):
        self.assertEqual(artifacts.history_dataset_id(self.history),
                         "b2_history_3906454b27a12bbacec8")
        self.assertEqual(artifacts.public_feeds_dataset_id(self.feeds),
                         "b2_public_feeds_ef9f6a70d5a04e3d66dc")
        self.assertEqual(analytic.analytic_dataset_id(self.b34, self.b34_schema),
                         "b34_analytic_d2c50179e5ff5fcf61fa")
        self.assertEqual(self.history["extension"]["prior_dataset_id"],
                         "b2_history_cb1a4adb714db33995f5")
        self.assertEqual(self.feeds["extension"]["prior_dataset_id"],
                         "b2_public_feeds_3ac3e165b268e0c64988")

    def test_004_exact_schemas_reject_window_source_and_gate_overrides(self):
        mutations = [
            (self.history, self.history_schema, ("start_utc",), "2026-01-18T00:00:00Z"),
            (self.feeds, self.feeds_schema, ("authentication_allowed",), True),
            (self.b34, self.b34_schema,
             ("authorizations", "out_of_sample_consumption_allowed"), True),
        ]
        for original, schema, path, value in mutations:
            changed = copy.deepcopy(original)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            self.assertTrue(artifacts.validate_json_schema(changed, schema))

    def test_005_feed_surface_is_unchanged_public_and_read_only(self):
        self.assertEqual(set(self.feeds["feeds"]), {
            "mark_price_klines", "index_price_klines", "funding_rate",
            "book_ticker", "premium_index", "agg_trades"})
        self.assertEqual(self.feeds["feeds"]["agg_trades"]["status"], "DEFERRED_TO_B2_3B")
        self.assertFalse(self.feeds["websocket_allowed"])
        self.assertFalse(self.feeds["authentication_allowed"])
        self.assertNotIn("expected_funding", json.dumps(self.feeds).lower())
        for key, value in self.feeds["authorization"].items():
            if key != "data_acquisition_authorized":
                self.assertFalse(value, key)

    def test_006_b34_reuses_formulas_costs_and_execution_without_benchmarks(self):
        old = load("configs/track_b/b34_backtester_v1.0.json")
        self.assertEqual(self.b34["aggregation"], old["aggregation"])
        self.assertEqual(self.b34["execution"], old["execution"])
        self.assertEqual(self.b34["costs"], old["costs"])
        self.assertEqual(self.b34["required_sources"], old["required_sources"])
        self.assertEqual(self.b34["benchmarks"]["real_allowed"], [])
        self.assertFalse(self.b34["authorizations"]["minimal_engineering_benchmarks_authorized"])
        self.assertFalse(self.b34["authorizations"]["candidate_run_allowed"])

    def test_007_splits_extend_only_train_and_leave_oos_sealed(self):
        self.assertEqual([(item["label"], item["expected_bars_per_symbol"])
                          for item in self.b34["splits"]],
                         [("TRAIN", 16128), ("VALIDATION", 576), ("TEST", 576)])
        self.assertEqual(self.b34["window"]["expected_analytic_bars_per_symbol"], 17280)
        self.assertEqual(self.b34["window"]["expected_analytic_bars_total"], 34560)
        old = load("configs/track_b/b34_backtester_v1.0.json")
        self.assertEqual(self.b34["splits"][1:], old["splits"][1:])
        self.assertFalse(self.b34["authorizations"]["out_of_sample_consumption_allowed"])
        self.assertFalse(self.b34["benchmarks"]["validation_metrics_allowed"])
        self.assertFalse(self.b34["benchmarks"]["test_metrics_allowed"])

    def test_008_preservation_proof_accepts_exact_bytes_and_rejects_one_value(self):
        overlap = self.b34["preservation"]["overlap_start_ms"]
        validation = self.b34["preservation"]["validation_start_ms"]
        old_rows = [analytic_row(overlap, "TRAIN"), analytic_row(validation, "VALIDATION")]
        old = {"rows_by_symbol": {symbol: [dict(row, symbol=symbol) for row in old_rows]
                                  for symbol in self.b34["symbols"]}}
        new = copy.deepcopy(old["rows_by_symbol"])
        report = b34ext._preservation_report(self.b34, new, old)
        self.assertFalse(report["economic_metrics_computed"])
        self.assertTrue(all(item["byte_value_order_label_identical"]
                            for item in report["symbols"].values()))
        new["BTCUSDT"][1]["close"] = "100.01"
        with self.assertRaisesRegex(b34ext.ExtensionAnalyticError, "overlap/OOS changed"):
            b34ext._preservation_report(self.b34, new, old)

    def test_009_manifest_verifier_fails_on_extra_or_changed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            dataset = Path(tmp)
            body = b"verified\n"
            (dataset / "a").write_bytes(body)
            manifest_path = dataset / "dataset_manifest.json"
            listed = [{"relative_path": "a", "byte_size": len(body),
                       "sha256": hashlib.sha256(body).hexdigest()}]
            b2ext._verify_manifest_files(dataset, manifest_path, listed)
            (dataset / "extra").write_bytes(b"x")
            with self.assertRaisesRegex(b2ext.ExtensionError, "sets differ"):
                b2ext._verify_manifest_files(dataset, manifest_path, listed)

    def test_009a_gap_incomplete_and_out_of_range_rows_fail_closed(self):
        window = hist.validate_window(0, 180000)
        good = [
            [0, "1", "1", "1", "1", "1", 59999],
            [60000, "1", "1", "1", "1", "1", 119999],
            [120000, "1", "1", "1", "1", "1", 179999],
        ]
        self.assertTrue(hist.summarize_continuity(
            window, hist.validate_page(good, window=window)).complete)
        with self.assertRaises(hist.PageError):
            hist.validate_page([good[0], good[2]], window=window)
        with self.assertRaises(hist.PageError):
            hist.validate_page([good[0], good[1], [180000, "1", "1", "1", "1", "1", 239999]],
                               window=window)
        incomplete = hist.summarize_continuity(
            window, hist.validate_page(good[:2], window=window))
        self.assertFalse(incomplete.complete)

    def test_009b_resume_state_is_reloaded_and_overwrite_is_rejected(self):
        config = copy.deepcopy(self.history)
        config["symbols"] = ["BTCUSDT"]
        config["page_limit"] = 2
        window = hist.validate_window(0, 120000)
        rows = [[0, "1", "1", "1", "1", "1", 59999],
                [60000, "1", "1", "1", "1", "1", 119999]]
        bars = hist.validate_page(rows, window=window)
        body = json.dumps(rows, separators=(",", ":")).encode("utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            progress = store.load_progress()
            store.write_progress(progress)
            request = {"symbol": "BTCUSDT", "interval": "1m", "startTime": 0,
                       "endTime": 119999, "limit": 2}
            store.record_page(progress, symbol="BTCUSDT", sequence=1, body=body,
                              bars=bars, request=request, http_status=200,
                              receipt_time_ms=1, rate_weight_headers={}, window=window)
            resumed = store.load_progress()
            pages, resumed_bars = store.verified_symbol_pages(resumed, "BTCUSDT", window)
            self.assertEqual((len(pages), len(resumed_bars)), (1, 2))
            with self.assertRaises(artifacts.RunConflictError):
                artifacts.atomic_create_bytes(
                    store.dataset_dir / pages[0]["relative_path"], body)

    def test_010_frozen_30d_configs_and_evidence_are_byte_intact(self):
        expected = {
            "configs/track_b/b2_history_v1.0.json": "03e3c15d1348d119b6de4afd659bdf0c65e076ecb43133ed08ef78d572b43b51",
            "configs/track_b/b2_public_feeds_v1.0.json": "c73232a6be72251d4919d542c891c7dc973cc2bd9b4eed868fbd227b7777b0e7",
            "configs/track_b/b34_backtester_v1.0.json": "0a4ace360f4d03cc0ae83f05ede6a153503cc497513ea1ee7cbf90fe011c3c8b",
            "docs/gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md": "8418a507b996c6d6b1ccc5b8d89638457a36f58703d6bbb7e168523d66ce3252",
            "docs/gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md": "8b7740e6a37bb6b30abec46b1c06b0e373139eb5d20fcb6021c9fd095d0a25bf",
            "docs/gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md": "96b8f2ade53b34606c5b9fda4fcff10cdf43045e755e035c26ed882d383f499e",
        }
        self.assertEqual({path: sha256(path) for path in expected}, expected)

    def test_011_candidate_budget_results_and_closed_oos_remain_intact(self):
        state = (ROOT / "docs/core/CURRENT_STATE.md").read_text(encoding="utf-8")
        roadmap = (ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md").read_text(encoding="utf-8")
        for candidate in ("B5-C01", "B5-C02", "B5-C03"):
            self.assertIn(candidate, state)
        self.assertGreaterEqual(state.count("TRAIN_SCREEN_FAIL"), 3)
        self.assertIn("consumió C03 3/6", state)
        self.assertIn("requiere un acto humano nuevo", roadmap)
        self.assertIn("C01/C02/C03 no se retunean ni reejecutan", roadmap)
        self.assertIn("VALIDATION/TEST no se consumieron", state)
        # Acto USER 2026-07-20: C04 quedó congelado bajo su propio mandato;
        # su freeze es versionado y exact-once como C01-C03.
        self.assertTrue((ROOT / "configs/track_b/b5_c04_v1.0.json").exists())
        evidence = "\n".join((ROOT / path).read_text(encoding="utf-8") for path in (
            "docs/gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md",
            "docs/gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md",
            "docs/gates/b5/evidence/B5_C03_TRAIN_RESULT_2026-07-19.md"))
        for slot in ("C01", "C02", "C03"):
            self.assertIn(f"{slot} consumido", evidence)

    def test_012_extension_code_has_no_candidate_backtester_environment_or_metrics(self):
        b2_source = inspect.getsource(b2ext)
        b34_source = inspect.getsource(b34ext)
        combined = (b2_source + b34_source).lower()
        self.assertNotIn("os.environ", combined)
        self.assertNotIn("b5.", combined)
        self.assertNotIn("from . import backtester", combined)
        self.assertNotIn("net_return", combined)
        self.assertNotIn("max_drawdown", combined)
        self.assertLess(b34_source.index('"analytic_manifest.json"'),
                        b34_source.rindex('"analytic_manifest.json"'))


def parsed_source_rows(count: int, *, base: str = "100",
                       with_volume: bool = True) -> list[dict]:
    rows = []
    for index in range(count):
        price = Decimal(base) + Decimal(index % 7)
        row = {"open_time": index * 60000, "close_time": (index + 1) * 60000 - 1,
               "open": price, "high": price + Decimal("2"),
               "low": price - Decimal("1"), "close": price + Decimal("1")}
        if with_volume:
            row.update({"volume": Decimal("2"), "quote_volume": Decimal("200"),
                        "trade_count": 3})
        rows.append(row)
    return rows


def synthetic_analytic_package(root: Path) -> tuple[dict, dict, dict, list[dict]]:
    """Fully offline analytic package regenerable from its own synthetic sources."""
    bars = 4
    end = bars * 900000
    config = {
        "schema_version": "1.0",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "source_interval": "1m", "source_interval_ms": 60000,
        "decision_interval": "15m", "interval_ms": 900000,
        "window": {"start_ms": 0, "end_ms_exclusive": end,
                   "expected_source_bars_per_symbol": bars * 15,
                   "expected_analytic_bars_per_symbol": bars,
                   "expected_analytic_bars_total": bars * 2},
        "aggregation": {"source_bars_per_decision_bar": 15},
        "source_datasets": {"history_dataset_id": "h-synth",
                            "public_feeds_dataset_id": "p-synth"},
        "splits": [
            {"label": "TRAIN", "start_ms": 0, "end_ms_exclusive": 1800000,
             "expected_bars_per_symbol": 2, "economic_consumption_allowed": True},
            {"label": "VALIDATION", "start_ms": 1800000, "end_ms_exclusive": 2700000,
             "expected_bars_per_symbol": 1, "economic_consumption_allowed": False},
            {"label": "TEST", "start_ms": 2700000, "end_ms_exclusive": end,
             "expected_bars_per_symbol": 1, "economic_consumption_allowed": False},
        ],
        "preservation": {"prior_analytic_dataset_id": "prior-synth",
                         "prior_manifest_sha256": "0" * 64,
                         "overlap_start_ms": 900000,
                         "overlap_end_ms_exclusive": end,
                         "validation_start_ms": 1800000,
                         "test_start_ms": 2700000},
    }
    sources = {"trade": {}, "mark": {}, "index": {}, "funding": {},
               "history_manifest_sha256": "1" * 64,
               "feeds_manifest_sha256": "2" * 64}
    for symbol in config["symbols"]:
        sources["trade"][symbol] = parsed_source_rows(bars * 15)
        sources["mark"][symbol] = parsed_source_rows(bars * 15, base="200", with_volume=False)
        sources["index"][symbol] = parsed_source_rows(bars * 15, base="190", with_volume=False)
        sources["funding"][symbol] = []
    rows = {symbol: analytic.aggregate_symbol(
        symbol, sources["trade"][symbol], sources["mark"][symbol],
        sources["index"][symbol], sources["funding"][symbol], config)
        for symbol in config["symbols"]}
    old = {"rows_by_symbol": {
        symbol: [row for row in rows[symbol]
                 if int(row["bar_open_ms"]) >= config["preservation"]["overlap_start_ms"]]
        for symbol in config["symbols"]}}
    (root / "bars").mkdir()
    listed: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        (root / relative).write_bytes(body)
        listed.append({"relative_path": relative, "byte_size": len(body),
                       "sha256": hashlib.sha256(body).hexdigest()})

    for symbol in config["symbols"]:
        publish(f"bars/{symbol}_15m.csv",
                analytic.csv_bytes(rows[symbol], analytic.ANALYTIC_COLUMNS))
    publish("quality_report.json",
            artifacts.canonical_json_bytes(analytic._quality_report(config, rows, sources)))
    publish("split_manifest.json",
            artifacts.canonical_json_bytes(analytic._split_manifest(config, rows)))
    publish("preservation_report.json",
            artifacts.canonical_json_bytes(b34ext._preservation_report(config, rows, old)))
    return config, sources, old, listed


class B34ReconciliationTests(unittest.TestCase):
    def read_bars(self, root: Path, config: dict) -> dict[str, list[dict]]:
        disk = {}
        for symbol in config["symbols"]:
            with (root / f"bars/{symbol}_15m.csv").open(
                    "r", encoding="utf-8", newline="") as handle:
                disk[symbol] = list(csv.DictReader(handle))
        return disk

    def test_013_exact_synthetic_package_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, sources, old, _ = synthetic_analytic_package(root)
            rebuilt = b34ext._reconcile_against_sources(root, config, sources, old)
            self.assertEqual({symbol: len(rows) for symbol, rows in rebuilt.items()},
                             {"BTCUSDT": 4, "ETHUSDT": 4})

    def test_014_train_prefix_alteration_is_rejected_despite_manifest_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, sources, old, listed = synthetic_analytic_package(root)
            target = root / "bars/BTCUSDT_15m.csv"
            with target.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertLess(int(rows[0]["bar_open_ms"]),
                            config["preservation"]["overlap_start_ms"])
            rows[0]["close"] = "999"
            body = analytic.csv_bytes(rows, analytic.ANALYTIC_COLUMNS)
            target.write_bytes(body)
            for item in listed:
                if item["relative_path"] == "bars/BTCUSDT_15m.csv":
                    item.update(byte_size=len(body),
                                sha256=hashlib.sha256(body).hexdigest())
            b34ext._manifest_files(root, {"artifacts": listed})
            b34ext._preservation_report(config, self.read_bars(root, config), old)
            with self.assertRaisesRegex(b34ext.ExtensionAnalyticError,
                                        "reconstruction for BTCUSDT"):
                b34ext._reconcile_against_sources(root, config, sources, old)

    def test_015_quality_report_alteration_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, sources, old, _ = synthetic_analytic_package(root)
            quality = json.loads((root / "quality_report.json").read_text(encoding="utf-8"))
            quality["symbols"]["BTCUSDT"]["funding_event_count"] = 1
            (root / "quality_report.json").write_bytes(
                artifacts.canonical_json_bytes(quality))
            self.assertEqual((quality["state"], quality["total_bars"]), ("COMPLETE", 8))
            with self.assertRaisesRegex(b34ext.ExtensionAnalyticError,
                                        "quality_report.json differs"):
                b34ext._reconcile_against_sources(root, config, sources, old)

    def test_016_split_manifest_alteration_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config, sources, old, _ = synthetic_analytic_package(root)
            splits = json.loads((root / "split_manifest.json").read_text(encoding="utf-8"))
            splits["splits"][0]["economic_consumption_allowed"] = False
            (root / "split_manifest.json").write_bytes(
                artifacts.canonical_json_bytes(splits))
            self.assertEqual(splits["state"], "COMPLETE")
            with self.assertRaisesRegex(b34ext.ExtensionAnalyticError,
                                        "split_manifest.json differs"):
                b34ext._reconcile_against_sources(root, config, sources, old)

    def test_017_manifest_header_mutations_are_rejected(self):
        config, schema = b34ext.load_config_and_schema(ROOT)
        dataset_id = analytic.analytic_dataset_id(config, schema)
        manifest = {
            "schema": "track-b-b34-analytic-180d-manifest-v1",
            "state": "COMPLETE",
            "analytic_dataset_id": dataset_id,
            "execution_commit": "a" * 40,
            "config_sha256": hashlib.sha256(
                artifacts.canonical_json_bytes(config)).hexdigest(),
            "schema_sha256": hashlib.sha256(
                artifacts.canonical_json_bytes(schema)).hexdigest(),
            "source_dataset_ids": config["source_datasets"],
            "prior_analytic_dataset_id": config["preservation"]["prior_analytic_dataset_id"],
            "prior_manifest_sha256": config["preservation"]["prior_manifest_sha256"],
            "window": config["window"],
            "decision_interval": config["decision_interval"],
            "economic_metrics_computed": False,
            "validation_consumed": False,
            "test_consumed": False,
        }
        b34ext._verify_manifest_header(manifest, config=config, schema=schema,
                                       dataset_id=dataset_id)
        for key, value in (
                ("source_dataset_ids", dict(config["source_datasets"],
                                            history_dataset_id="tampered")),
                ("window", dict(config["window"], start_ms=0)),
                ("prior_manifest_sha256", "f" * 64),
                ("execution_commit", "not-a-full-git-sha"),
                ("economic_metrics_computed", True),
        ):
            changed = copy.deepcopy(manifest)
            changed[key] = value
            with self.subTest(key=key):
                with self.assertRaises(b34ext.ExtensionAnalyticError):
                    b34ext._verify_manifest_header(changed, config=config,
                                                   schema=schema, dataset_id=dataset_id)

    def test_018_reconciliation_computes_no_economic_metrics(self):
        source = inspect.getsource(b34ext)
        self.assertIn("_reconcile_against_sources", source)
        self.assertIn("aggregate_symbol", source)
        for token in ("gross_return", "net_return", "max_drawdown", "equity",
                      "run_backtest", "screen", "signal"):
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
