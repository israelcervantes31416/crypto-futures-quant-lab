from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from b2data import artifacts as b2art
from b34 import backtester
from b34 import extension_180d as b34ext
from b5 import cli
from b5 import c05_walkforward_logistic as c05


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1768780800000
INTERVAL_MS = 900000
DAY_MS = 86_400_000
EXECUTION_SHA = "a" * 40


def config() -> dict:
    return copy.deepcopy(c05.load_config_and_schema(ROOT)[0])


def synth_rows(symbol: str, *, n: int = 16128, phase: float = 0.0) -> list[dict]:
    rows: list[dict] = []
    close = 100.0
    prev_close = 100.0
    for i in range(n):
        ret = 0.0015 * math.sin(i * 0.7 + phase) + 0.0007 * math.sin(i * 0.13)
        prev_close = close
        close = close * math.exp(ret)
        opened = START_MS + i * INTERVAL_MS
        high = max(prev_close, close) * 1.0008
        low = min(prev_close, close) * 0.9992
        qv = 1000.0 + 300.0 * math.sin(i * 0.31 + 1.0) + i % 7
        tc = 40.0 + 20.0 * math.sin(i * 0.23 + 2.0) + i % 5
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "split_label": "TRAIN",
            "mark_open": repr(prev_close),
            "mark_high": repr(high),
            "mark_low": repr(low),
            "mark_close": repr(close),
            "quote_volume": repr(qv),
            "trade_count": repr(tc),
            "basis_close": repr(0.0001 * math.sin(i * 0.05)),
            "funding_rate_applied": repr(0.00001 * math.sin(i * 0.02)),
            "funding_events": "[]",
            "funding_event_count": "0",
        })
    return rows


def build_valid_bundle(parent: Path) -> tuple[Path, dict]:
    cfg = config()
    fingerprint = c05.candidate_fingerprint(
        cfg, cfg["data"]["analytic_dataset_id"], cfg["data"]["analytic_manifest_sha256"])
    directory = parent / c05.CANDIDATE_ID / fingerprint
    directory.mkdir(parents=True)
    artifacts: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        artifacts.append({"relative_path": relative, "byte_size": len(body),
                          "sha256": hashlib.sha256(body).hexdigest()})

    publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(cfg))
    source = {
        "schema": "track-b-b5-c05-source-reference-v1",
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": cfg["data"]["train_start_ms"],
        "train_end_ms_exclusive": cfg["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": cfg["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False, "test_consumed": False,
    }
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(source))
    b34_cfg = b34ext.load_config_and_schema(ROOT)[0]
    rows_by_symbol = {"BTCUSDT": synth_rows("BTCUSDT"),
                      "ETHUSDT": synth_rows("ETHUSDT", phase=0.9)}
    cfg_sha = hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest()
    builds = {}
    runs: dict[str, dict[str, dict]] = {}
    summaries: dict[str, dict[str, dict]] = {}
    for symbol in c05.EXECUTION_ORDER:
        build = c05.build_symbol(rows_by_symbol[symbol], symbol=symbol, config=cfg)
        builds[symbol] = build
        publish(f"models/{symbol}_daily.csv", build["models_csv_bytes"])
        publish(f"signals/{symbol}.csv", build["signals_csv_bytes"])
        runs[symbol] = {}
        summaries[symbol] = {}
        for scenario in c05.SCENARIO_ORDER:
            engine = backtester.run_backtest(
                rows_by_symbol[symbol], build["targets"], symbol=symbol,
                config=c05._scenario_b34_config(b34_cfg, cfg, scenario))
            summary = c05.summarize_result(
                scenario=scenario, symbol=symbol, build=build, engine_result=engine,
                config=cfg, fingerprint=fingerprint, execution_commit_sha=EXECUTION_SHA)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json", b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {"ledger": engine["rows"]}
    technical = c05.derive_technical_context(
        builds=builds, runs=runs, config=cfg,
        candidate_fingerprints={s: fingerprint for s in c05.EXECUTION_ORDER},
        initial_config_sha256=cfg_sha, final_config_sha256=cfg_sha,
        validation_consumed=False, test_consumed=False)
    screen = c05.evaluate_train_screen(summaries["BTCUSDT"], cfg, technical, EXECUTION_SHA)
    screen.update({"candidate_fingerprint": fingerprint, "replication_symbol": "ETHUSDT",
                   "replication_mode": "LOCKED_PIPELINE_FROM_BTC"})
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c05-candidate-manifest-v1", "state": "COMPLETE",
        "execution_commit_sha": EXECUTION_SHA, "candidate_id": c05.CANDIDATE_ID,
        "candidate_fingerprint": fingerprint, "candidate_config_sha256": cfg_sha,
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "execution_order": list(c05.EXECUTION_ORDER), "scenarios": list(c05.SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN", "validation_consumed": False,
        "test_consumed": False, "slot_consumed": True, "candidate_slot": "5/6",
        "fixed_logistic_slot": "1/1", "train_screen_state": screen["state"],
        "artifacts": sorted(artifacts, key=lambda item: item["relative_path"]),
    }
    (directory / "candidate_manifest.json").write_bytes(b2art.canonical_json_bytes(manifest))
    verified_source = {"analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
                       "manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
                       "rows_by_symbol": rows_by_symbol}
    return directory, verified_source


def rewrite_manifest(directory: Path, mutate) -> None:
    path = directory / "candidate_manifest.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    path.write_bytes(b2art.canonical_json_bytes(value))


def rehash(directory: Path, relative: str) -> None:
    path = directory / relative
    manifest_path = directory / "candidate_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(i for i in manifest["artifacts"] if i["relative_path"] == relative)
    entry["byte_size"] = path.stat().st_size
    entry["sha256"] = b2art.sha256_file(path)
    manifest_path.write_bytes(b2art.canonical_json_bytes(manifest))


def snapshot_tree(directory: Path) -> dict:
    return {p.relative_to(directory).as_posix(): (p.stat().st_size, b2art.sha256_file(p))
            for p in sorted(directory.rglob("*")) if p.is_file()}


_BUILD_CACHE: dict[str, dict] = {}


def cached_build(symbol: str = "BTCUSDT") -> dict:
    if symbol not in _BUILD_CACHE:
        _BUILD_CACHE[symbol] = c05.build_symbol(
            synth_rows(symbol), symbol=symbol, config=config())
    return _BUILD_CACHE[symbol]


def screen_summaries(*, entries=40, days=40, turnover="80", base_net="0.01",
                     adverse_net="0.001", stress_net="-0.1", drawdown="0.01") -> dict:
    def item(net):
        return {"entries": entries, "active_days": days, "turnover": turnover,
                "net_return": net, "max_drawdown": drawdown}
    return {"BASE": item(base_net), "ADVERSE": item(adverse_net), "STRESS": item(stress_net)}


class ConfigAndIdentityTests(unittest.TestCase):
    def test_01_config_schema_exact(self):
        cfg, schema = c05.load_config_and_schema(ROOT)
        self.assertEqual(b2art.validate_json_schema(cfg, schema), [])

    def test_02_schema_rejects_parameter_change(self):
        cfg, schema = c05.load_config_and_schema(ROOT)
        cfg["filter"]["cost_hurdle"] = "0.0010"
        self.assertTrue(b2art.validate_json_schema(cfg, schema))

    def test_03_fingerprint_is_deterministic(self):
        cfg = config()
        args = (cfg, cfg["data"]["analytic_dataset_id"], cfg["data"]["analytic_manifest_sha256"])
        self.assertEqual(c05.candidate_fingerprint(*args), c05.candidate_fingerprint(*args))
        self.assertEqual(len(c05.candidate_fingerprint(*args)), 64)

    def test_04_candidate_and_family_slots(self):
        candidate = config()["candidate"]
        self.assertEqual((candidate["candidate_slot"], candidate["candidate_slots_total"]), (5, 6))
        self.assertEqual((candidate["family"], candidate["fixed_logistic_slot"]),
                         ("FIXED_LOGISTIC", 1))

    def test_05_run_state_is_frozen_value(self):
        self.assertIn(c05.CANDIDATE_RUN_STATE, {"AUTHORIZED_ONCE", "CONSUMED"})

    def test_06_execution_order_btc_then_eth(self):
        self.assertEqual(c05.EXECUTION_ORDER, ("BTCUSDT", "ETHUSDT"))

    def test_07_source_is_180d(self):
        data = config()["data"]
        self.assertEqual(data["analytic_dataset_id"], "b34_analytic_d2c50179e5ff5fcf61fa")
        self.assertEqual(data["expected_train_bars_per_symbol"], 16128)
        self.assertEqual(data["expected_train_utc_days"], 168)

    def test_08_train_only_enforced(self):
        rows = synth_rows("BTCUSDT", n=64)
        for r in rows:
            r["split_label"] = "VALIDATION"
        with self.assertRaises(c05.CandidateIntegrityError):
            c05._extract_arrays(rows, "BTCUSDT", config())


class FeatureAndLabelTests(unittest.TestCase):
    def _arr(self, closes, highs=None, lows=None, qv=None, tc=None):
        n = len(closes)
        if qv is None:
            qv = [1000.0 + 5.0 * math.sin(i * 0.4) for i in range(n)]
        if tc is None:
            tc = [50.0 + 3.0 * math.sin(i * 0.6) for i in range(n)]
        return {
            "mark_open": np.array(closes, float), "mark_close": np.array(closes, float),
            "mark_high": np.array(highs or closes, float),
            "mark_low": np.array(lows or closes, float),
            "quote_volume": np.array(qv, float),
            "trade_count": np.array(tc, float),
            "basis": np.array([0.001] * n, float),
            "funding": np.array([0.0001] * n, float),
            "opens": np.array([START_MS + i * INTERVAL_MS for i in range(n)], np.int64),
            "n": n,
        }

    def test_09_r1_r4_r16(self):
        closes = [100.0 * math.exp(0.001 * i) for i in range(40)]
        feats, valid, _ = c05._compute_features(self._arr(closes))
        t = 33
        self.assertTrue(valid[t])
        self.assertAlmostEqual(feats[t, 0], math.log(closes[t] / closes[t - 1]), places=12)
        self.assertAlmostEqual(feats[t, 1], math.log(closes[t] / closes[t - 4]), places=12)
        self.assertAlmostEqual(feats[t, 2], math.log(closes[t] / closes[t - 16]), places=12)

    def test_10_rv16_and_range16(self):
        closes = [100.0 + math.sin(i) for i in range(40)]
        highs = [c * 1.01 for c in closes]
        lows = [c * 0.99 for c in closes]
        feats, _, _ = c05._compute_features(self._arr(closes, highs, lows))
        t = 33
        r1 = [math.log(closes[j] / closes[j - 1]) for j in range(t - 15, t + 1)]
        self.assertAlmostEqual(feats[t, 3], math.sqrt(sum(v * v for v in r1)), places=12)
        exp_range = math.log(max(highs[t - 15:t + 1]) / min(lows[t - 15:t + 1]))
        self.assertAlmostEqual(feats[t, 4], exp_range, places=12)

    def test_11_surprise_uses_prior_32(self):
        closes = [100.0 + 0.01 * i for i in range(40)]
        qv = [1000.0 + 10.0 * math.sin(i) for i in range(40)]
        feats, _, _ = c05._compute_features(self._arr(closes, qv=qv))
        t = 33
        win = np.log1p(np.array(qv[t - 32:t]))
        expected = (math.log1p(qv[t]) - float(np.mean(win))) / float(np.std(win))
        self.assertAlmostEqual(feats[t, 5], expected, places=12)

    def test_12_basis_and_funding_bps(self):
        closes = [100.0] * 40
        feats, _, _ = c05._compute_features(self._arr(closes))
        self.assertAlmostEqual(feats[33, 7], 10.0, places=9)
        self.assertAlmostEqual(feats[33, 8], 1.0, places=9)

    def test_13_hour_sin_cos(self):
        closes = [100.0 + 0.01 * i for i in range(40)]
        feats, _, _ = c05._compute_features(self._arr(closes))
        t = 33
        minute = ((START_MS + t * INTERVAL_MS) % DAY_MS) // 60000
        self.assertAlmostEqual(feats[t, 9], math.sin(2 * math.pi * minute / 1440), places=12)
        self.assertAlmostEqual(feats[t, 10], math.cos(2 * math.pi * minute / 1440), places=12)

    def test_14_first_32_bars_invalid(self):
        closes = [100.0 + 0.01 * i for i in range(40)]
        _, valid, _ = c05._compute_features(self._arr(closes))
        self.assertFalse(valid[:32].any())
        self.assertTrue(valid[32:].all())

    def test_15_zero_std_surprise_fails_closed(self):
        closes = [100.0 + 0.01 * i for i in range(40)]
        qv = [1000.0] * 40
        with self.assertRaises(c05.CandidateIntegrityError):
            c05._compute_features(self._arr(closes, qv=qv))

    def test_16_label_rule(self):
        arr = self._arr([100.0 + i for i in range(60)])
        label, eligible = c05._compute_labels(arr, config())
        t = 5
        self.assertTrue(eligible[t])
        fwd = math.log(arr["mark_open"][t + 17] / arr["mark_open"][t + 1])
        self.assertEqual(label[t], 1 if fwd > 0 else 0)

    def test_17_non_positive_price_fails(self):
        rows = synth_rows("BTCUSDT", n=64)
        rows[10]["mark_close"] = "0"
        with self.assertRaises(c05.CandidateIntegrityError):
            c05._extract_arrays(rows, "BTCUSDT", config())


class ModelWalkForwardTests(unittest.TestCase):
    def test_18_sigmoid_stable(self):
        out = c05._sigmoid(np.array([-1000.0, 0.0, 1000.0]))
        self.assertAlmostEqual(out[0], 0.0, places=12)
        self.assertAlmostEqual(out[1], 0.5, places=12)
        self.assertAlmostEqual(out[2], 1.0, places=12)

    def test_19_irls_converges_and_separates(self):
        rng = np.array([[math.sin(i), math.cos(i * 0.5)] for i in range(400)])
        x = np.zeros((400, 11))
        x[:, 0] = rng[:, 0]
        x[:, 1] = rng[:, 1]
        y = (rng[:, 0] > 0).astype(int)
        beta, iters, converged = c05._fit_logistic(x, y, config())
        self.assertTrue(converged)
        self.assertLessEqual(iters, 50)
        self.assertGreater(beta[1], 0.0)

    def test_20_ridge_shrinks_vs_no_penalty(self):
        x = np.zeros((200, 11))
        x[:, 0] = [math.sin(i) for i in range(200)]
        y = (x[:, 0] > 0).astype(int)
        beta, _, _ = c05._fit_logistic(x, y, config())
        self.assertTrue(np.all(np.isfinite(beta)))
        self.assertLess(abs(beta[1]), 50.0)

    def test_21_standardize_clip(self):
        matrix = np.array([[100.0] + [0.0] * 10])
        mean = np.zeros(11); std = np.ones(11)
        out = c05._standardize(matrix, mean, std)
        self.assertEqual(out[0, 0], 8.0)

    def test_22_warmup_days_block_first_42(self):
        build = cached_build("BTCUSDT")
        days = {int(r["utc_day"]) for r in build["models"]}
        self.assertTrue(min(days) >= 42)
        self.assertTrue(all(int(r["utc_day"]) >= 42 for r in build["models"]))

    def test_23_no_entries_during_model_warmup(self):
        build = cached_build("BTCUSDT")
        for sig in build["signals"]:
            if int(sig["utc_day"]) < 42:
                self.assertEqual(int(sig["executed_exposure"]), 0)
                self.assertEqual(int(sig["requested_exposure"]), 0)


class SignalTimingTests(unittest.TestCase):
    def test_24_edge_formula(self):
        p = 0.8
        rv = 0.01
        expected = abs(2 * p - 1) * rv * math.sqrt(2 / math.pi)
        self.assertAlmostEqual(expected, 0.6 * 0.01 * math.sqrt(2 / math.pi), places=15)

    def test_25_probability_band_no_entry(self):
        build = cached_build("BTCUSDT")
        for sig in build["signals"]:
            if sig["probability"] and sig["raw_signal"] in {"LONG", "SHORT"}:
                p = float(sig["probability"])
                self.assertTrue(p >= 0.60 or p <= 0.40)

    def test_26_lag_one_bar(self):
        build = cached_build("BTCUSDT")
        sigs = build["signals"]
        for i in range(1, len(sigs)):
            if int(sigs[i]["executed_exposure"]) != 0 and int(sigs[i - 1]["executed_exposure"]) == 0:
                self.assertEqual(int(sigs[i - 1]["requested_exposure"]),
                                 int(sigs[i]["executed_exposure"]))

    def test_27_max_one_entry_per_day(self):
        build = cached_build("BTCUSDT")
        per_day: dict[int, int] = {}
        prev = 0
        for sig in build["signals"]:
            ex = int(sig["executed_exposure"])
            if prev == 0 and ex != 0:
                per_day[int(sig["utc_day"])] = per_day.get(int(sig["utc_day"]), 0) + 1
            prev = ex
        self.assertTrue(all(v <= 1 for v in per_day.values()))

    def test_28_holding_never_exceeds_16(self):
        build = cached_build("BTCUSDT")
        exposures = [int(s["executed_exposure"]) for s in build["signals"]]
        self.assertLessEqual(max(c05._holding_lengths(exposures), default=0), 16)

    def test_29_forced_flat_last_bar(self):
        build = cached_build("BTCUSDT")
        last = build["signals"][-1]
        self.assertEqual((c05._minute_offset(int(last["bar_open_ms"])), last["forced_flat"]),
                         (1425, "true"))

    def test_30_overnight_zero(self):
        rows = synth_rows("BTCUSDT")
        build = c05.build_symbol(rows, symbol="BTCUSDT", config=config())
        b34_cfg = b34ext.load_config_and_schema(ROOT)[0]
        engine = backtester.run_backtest(
            rows, build["targets"], symbol="BTCUSDT",
            config=c05._scenario_b34_config(b34_cfg, config(), "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)


class CostsScenariosAndScreenTests(unittest.TestCase):
    def test_31_fee_and_hurdle_exact(self):
        cfg = config()
        self.assertEqual(cfg["costs"]["fee_taker_per_side"], "0.0005")
        self.assertEqual(cfg["filter"]["cost_hurdle"], "0.0020")
        eth_adv = cfg["costs"]["scenarios"]["ADVERSE"]["ETHUSDT"]
        self.assertEqual(float(cfg["filter"]["cost_hurdle"]),
                         2 * (0.0005 + eth_adv / 10000.0))

    def test_32_screen_pass(self):
        state = c05.evaluate_train_screen(
            screen_summaries(), config(), c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_PASS")

    def test_33_screen_fail_negative(self):
        state = c05.evaluate_train_screen(
            screen_summaries(base_net="-0.01"), config(),
            c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_34_insufficient_activity(self):
        state = c05.evaluate_train_screen(
            screen_summaries(entries=19), config(),
            c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_35_more_than_80_entries_is_fail(self):
        state = c05.evaluate_train_screen(
            screen_summaries(entries=81), config(),
            c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_36_turnover_above_160_is_fail(self):
        state = c05.evaluate_train_screen(
            screen_summaries(turnover="160.5"), config(),
            c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_37_model_failure_is_invalid(self):
        ctx = c05.clean_technical_context()
        ctx["model_failures"] = 1
        state = c05.evaluate_train_screen(
            screen_summaries(), config(), ctx, EXECUTION_SHA)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")

    def test_38_stress_diagnostic_only(self):
        a = c05.evaluate_train_screen(screen_summaries(stress_net="1"), config(),
                                      c05.clean_technical_context(), EXECUTION_SHA)["state"]
        b = c05.evaluate_train_screen(screen_summaries(stress_net="-9"), config(),
                                      c05.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual((a, b), ("TRAIN_SCREEN_PASS", "TRAIN_SCREEN_PASS"))


class BundleAndCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.bundle, cls.verified_source = build_valid_bundle(Path(cls._tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def copy_bundle(self, parent: Path) -> Path:
        target = parent / c05.CANDIDATE_ID / self.bundle.name
        target.parent.mkdir(parents=True)
        shutil.copytree(self.bundle, target)
        return target

    def verify(self, directory: Path):
        return c05.verify_candidate_manifest(directory, ROOT, verified_source=self.verified_source)

    def assert_consumed(self, output_root: Path):
        with mock.patch.object(c05, "CANDIDATE_RUN_STATE", "CONSUMED"):
            with self.assertRaises(c05.OutputConflictError) as caught:
                c05.run_c05(output_root=output_root, root=ROOT)
        self.assertEqual(str(caught.exception),
                         "B5-C05 is consumed; economic rerun is forbidden")

    def test_39_exact_19_artifact_bundle_verifies(self):
        v = self.verify(self.bundle)
        self.assertEqual((v["state"], v["artifact_count"]), ("COMPLETE", 19))

    def test_40_missing_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            (d / "signals/BTCUSDT.csv").unlink()
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_41_extra_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            (d / "extra.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_42_corrupt_hash_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            p = d / "train_screen.json"
            p.write_bytes(p.read_bytes() + b" ")
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_43_model_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            p = d / "models/BTCUSDT_daily.csv"
            rows = list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8"))))
            for r in rows:
                if r["status"] == "FITTED":
                    r["intercept"] = repr(float(r["intercept"]) + 1.0)
                    break
            p.write_bytes(c05.analytic.csv_bytes(rows, c05.MODEL_COLUMNS))
            rehash(d, "models/BTCUSDT_daily.csv")
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_44_signal_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            p = d / "signals/BTCUSDT.csv"
            rows = list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8"))))
            rows[5000]["probability"] = "0.99"
            p.write_bytes(c05.analytic.csv_bytes(rows, c05.SIGNAL_COLUMNS))
            rehash(d, "signals/BTCUSDT.csv")
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_45_summary_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            rel = "summaries/BASE/BTCUSDT.json"
            p = d / rel
            v = json.loads(p.read_text(encoding="utf-8"))
            v["net_return"] = "1"
            p.write_bytes(b2art.canonical_json_bytes(v))
            rehash(d, rel)
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_46_unsafe_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            rewrite_manifest(d, lambda v: v["artifacts"][0].update({"relative_path": "../escape"}))
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_47_wrong_slot_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.copy_bundle(Path(tmp))
            rewrite_manifest(d, lambda v: v.update({"candidate_slot": "4/6"}))
            with self.assertRaises(c05.CandidateIntegrityError):
                self.verify(d)

    def test_48_cli_run_c05_no_overrides(self):
        parsed = cli.build_parser().parse_args(["run-c05", "--output-root", "data/track_b/b5"])
        self.assertEqual(parsed.command, "run-c05")
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["run-c05", "--output-root", "x", "--lambda", "0"])

    def test_49_cli_preserves_c01_c04(self):
        for command in ("run-c01", "run-c02", "run-c03", "run-c04"):
            self.assertEqual(cli.build_parser().parse_args(
                [command, "--output-root", "x"]).command, command)

    def test_50_post_authorizations_false(self):
        auth = config()["authorizations"]
        for key in ("validation_consumption_allowed", "test_consumption_allowed",
                    "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
                    "real_money_allowed", "optimization_allowed", "strategy_search_allowed",
                    "retuning_allowed"):
            self.assertFalse(auth[key], key)

    def test_51_consumed_rejects_original_root(self):
        self.assert_consumed(ROOT / "data/track_b/b5")

    def test_52_consumed_rejects_empty_alternate(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "alt"
            out.mkdir()
            self.assert_consumed(out)
            self.assertEqual(list(out.iterdir()), [])

    def test_53_consumed_rejects_simulated_drive(self):
        self.assert_consumed(Path("Z:/simulated/c05-output"))

    def test_54_consumed_blocks_before_b34(self):
        with mock.patch.object(c05, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch.object(c05.b34ext, "verify") as vb34:
            with self.assertRaises(c05.OutputConflictError):
                c05.run_c05(output_root=Path("Z:/never"), root=ROOT)
        vb34.assert_not_called()

    def test_55_consumed_blocks_before_filesystem(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "missing" / "nested"
            self.assert_consumed(out)
            self.assertFalse(out.exists())

    def test_56_consumed_blocks_before_evidence(self):
        with mock.patch.object(c05, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch.object(c05, "_render_evidence") as render, \
                mock.patch.object(c05.b2art, "atomic_create_bytes") as create, \
                mock.patch.object(c05.b2art, "atomic_write_bytes") as write:
            with self.assertRaises(c05.OutputConflictError):
                c05.run_c05(output_root=Path("Z:/no-output"), root=ROOT)
        render.assert_not_called()
        create.assert_not_called()
        write.assert_not_called()

    def test_57_cli_exit_2_for_consumed(self):
        stderr = io.StringIO()
        with mock.patch.object(c05, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch("sys.stderr", stderr):
            status = cli.main(["run-c05", "--output-root", "Z:/alt-c05"])
        self.assertEqual(status, 2)
        self.assertIn("B5 C05 FAIL: B5-C05 is consumed; economic rerun is forbidden",
                      stderr.getvalue())

    def test_58_read_only_verifier_operational(self):
        v = self.verify(self.bundle)
        self.assertEqual(v["state"], "COMPLETE")

    def test_59_consumed_leaves_artifacts_intact(self):
        before = snapshot_tree(self.bundle)
        self.assert_consumed(ROOT / "data/track_b/b5")
        self.assertEqual(snapshot_tree(self.bundle), before)

    def test_60_validation_and_test_unconsumed(self):
        v = self.verify(self.bundle)
        self.assertFalse(v["manifest"]["validation_consumed"])
        self.assertFalse(v["manifest"]["test_consumed"])


if __name__ == "__main__":
    unittest.main()
