"""Frozen B7-C02 liquidity shock rejection reversal, TRAIN exact-once only.

The module mirrors the B7-C01 runner: metadata-only preflight/arming is kept
separate from the single economic read of TRAIN.  VALIDATION and TEST rows are
never parsed by this runner; the CSV loader stops after the exact frozen TRAIN
prefix.  Every window, multiplier and inequality is taken literally from the
frozen candidate config; nothing is re-tuned.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b34 import extension_180d as b34ext


CANDIDATE_ID = "B7-C02"
CANDIDATE_NAME = "LIQUIDITY_SHOCK_REJECTION_REVERSAL_15M"
CAMPAIGN_ID = "B7-ALPHA-RESEARCH-2026-01"
SLOT = "2/3"
BUDGET_CONSUMED = 2
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b7_c02_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b7_candidate.schema.json")
CAMPAIGN_RELATIVE = Path("configs/track_b/b7_alpha_research_campaign_v1.0.json")
CAMPAIGN_SCHEMA_RELATIVE = Path(
    "schemas/track_b_b7_alpha_research_campaign.schema.json")
RESULT_SCHEMA_RELATIVE = Path("schemas/track_b_b7_c02_result.schema.json")
DEFAULT_DATA_RELATIVE = Path("data/track_b/b34")
DEFAULT_OUTPUT_RELATIVE = Path("data/track_b/b7")
DAY_MS = 86_400_000
INTERVAL_MS = 900_000
EXPECTED_CONFIG_FILE_SHA256 = (
    "bcaea326bf0289f9725c58e56ee2474b92b9e349bf453a7d37bb4ef99f8a31ac")
EXPECTED_ANALYTIC_MANIFEST_SHA256 = (
    "2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c")
EXPECTED_CAMPAIGN_STATE = "C01_CONSUMED_C02_ONLY"
EXPECTED_CAMPAIGN_CANDIDATE_STATES = [
    "CONSUMED_TRAIN_SCREEN_FAIL", "NOT_EXECUTED", "NOT_EXECUTED"]
EXPECTED_NEXT_AUTHORIZED_SCOPE = "B7_C02_ONLY"
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "utc_day", "range_fraction",
    "prior_range_baseline", "range_expansion_ok", "recent_low_min",
    "recent_high_max", "swept_low", "swept_high", "lower_wick_ratio",
    "upper_wick_ratio", "close_location", "volume", "volume_median",
    "volume_ok", "features_ready", "raw_signal", "requested_exposure",
    "executed_exposure", "bars_held", "entry_count_day", "last_exit_bar_index",
    "cooldown_elapsed", "blocked_by_daily_limit", "blocked_by_cooldown",
    "time_exit", "forced_flat", "reason",
]
TECHNICAL_COUNT_FIELDS = (
    "causal_or_integrity_failures",
    "feature_recomputation_violations",
    "same_bar_execution_violations",
    "invalid_exposure_violations",
    "flip_or_reversal_violations",
    "pyramid_or_addon_violations",
    "daily_limit_violations",
    "cooldown_violations",
    "holding_limit_violations",
    "forced_flat_violations",
    "overnight_positions",
    "scenario_exposure_mismatches",
    "config_hash_mismatches",
    "dataset_hash_mismatches",
    "validation_consumed",
    "test_consumed",
    "oos_consumed",
)


class B7C02Error(RuntimeError):
    pass


class ConfigError(B7C02Error):
    pass


class IntegrityError(B7C02Error):
    pass


class ExactOnceError(B7C02Error):
    pass


class OutputConflictError(B7C02Error):
    pass


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ConfigError(f"invalid {label}: expected object")
    return value


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(b2art.canonical_json_bytes(value)).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _git_execution_commit(root: Path) -> str:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ExactOnceError(f"cannot establish execution commit: {exc}") from None
    if len(head) != 40 or any(ch not in "0123456789abcdef" for ch in head):
        raise ExactOnceError("execution commit must be a full lowercase Git SHA")
    if dirty:
        raise ExactOnceError("arming/execution requires a clean Git tree")
    return head


def load_frozen_inputs(root: Path | None = None) -> dict:
    """Validate config, schemas, campaign order and immutable file hashes."""
    base = (root or repo_root()).resolve()
    config_path = base / CONFIG_RELATIVE
    campaign_path = base / CAMPAIGN_RELATIVE
    config = _load_object(config_path, "B7-C02 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B7 candidate schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B7-C02 config/schema mismatch: " + "; ".join(errors))
    campaign = _load_object(campaign_path, "B7 campaign")
    campaign_schema = _load_object(
        base / CAMPAIGN_SCHEMA_RELATIVE, "B7 campaign schema")
    errors = b2art.validate_json_schema(campaign, campaign_schema)
    if errors:
        raise ConfigError("B7 campaign/schema mismatch: " + "; ".join(errors))

    config_file_sha = _sha256_file(config_path)
    campaign_file_sha = _sha256_file(campaign_path)
    candidates = campaign.get("candidates", [])
    by_id = {item.get("candidate_id"): item for item in candidates
             if isinstance(item, dict)}
    if (campaign.get("campaign_id") != CAMPAIGN_ID
            or campaign.get("state") != EXPECTED_CAMPAIGN_STATE
            or campaign.get("budget_total") != 3
            or campaign.get("budget_consumed") != 1
            or campaign.get("candidate_order")
            != ["B7-C01", "B7-C02", "B7-C03"]
            or [item.get("execution_state") for item in candidates]
            != EXPECTED_CAMPAIGN_CANDIDATE_STATES):
        raise ConfigError("B7 campaign is not the C01-consumed C02-authorized state")
    if (by_id.get(CANDIDATE_ID, {}).get("config_sha256") != config_file_sha
            or config_file_sha != EXPECTED_CONFIG_FILE_SHA256):
        raise ConfigError("B7-C02 file hash differs from campaign freeze")
    _assert_frozen_contract(config, campaign)
    return {
        "config": config,
        "campaign": campaign,
        "config_file_sha256": config_file_sha,
        "config_canonical_sha256": _canonical_sha256(config),
        "campaign_file_sha256": campaign_file_sha,
        "campaign_canonical_sha256": _canonical_sha256(campaign),
    }


def _assert_frozen_contract(config: dict, campaign: dict) -> None:
    params = config.get("frozen_parameters", {})
    expected_params = {
        "range_baseline_bars": 32,
        "range_expansion_multiple": "2.5",
        "extreme_sweep_lookback_bars": 4,
        "minimum_rejection_wick_ratio": "0.60",
        "long_minimum_close_location": "0.75",
        "short_maximum_close_location": "0.25",
        "volume_baseline_bars": 32,
        "volume_minimum_multiple_of_median": "1.0",
        "maximum_entries_per_utc_day": 1,
        "post_exit_cooldown_bars": 16,
        "maximum_holding_bars": 2,
        "execution_lag_bars": 1,
        "parameter_overrides_allowed": False,
    }
    expected_costs = {
        "fee_taker_per_side": "0.0005",
        "slippage_bps_per_side": {
            "BASE": {"BTCUSDT": 1, "ETHUSDT": 2},
            "ADVERSE": {"BTCUSDT": 3, "ETHUSDT": 5},
            "STRESS": {"BTCUSDT": 8, "ETHUSDT": 12},
        },
        "funding_separate": True,
    }
    auth = config.get("authorizations", {})
    if (config.get("candidate_id") != CANDIDATE_ID
            or config.get("name") != CANDIDATE_NAME
            or config.get("family") != "PRICE_SHOCK_REJECTION"
            or params != expected_params
            or config.get("exposure_set") != [-1, 0, 1]
            or config.get("maximum_holding") != {"bars": 2, "minutes": 30}
            or config.get("forced_flat") != {
                "utc_bar_open": "23:45", "authority": "b34.backtester",
                "overnight_allowed": False}
            or config.get("turnover_control", {}).get(
                "maximum_entries_per_symbol_per_utc_day") != 1
            or config.get("turnover_control", {}).get(
                "post_exit_cooldown_bars") != 16
            or config.get("cost_model_reference", {}).get(
                "fee_taker_per_side") != expected_costs["fee_taker_per_side"]
            or config.get("cost_model_reference", {}).get(
                "slippage_bps_per_side") != expected_costs["slippage_bps_per_side"]
            or config.get("cost_model_reference", {}).get(
                "funding_separate") is not True
            or config.get("decisive_symbol") != "BTCUSDT"
            or config.get("replication_symbol") != "ETHUSDT"
            or config.get("replication_decides") is not False
            or config.get("data_contract", {}).get("economic_split") != "TRAIN"
            or config.get("data_contract", {}).get("decision_interval") != "15m"
            or config.get("execution_state") != "NOT_EXECUTED"):
        raise ConfigError("B7-C02 frozen parameters/scope differ from authority")
    forbidden_auth = (
        "validation_allowed", "test_allowed", "oos_allowed", "testnet_allowed",
        "live_allowed", "real_orders_allowed", "real_money_allowed")
    if any(auth.get(key) is not False for key in forbidden_auth):
        raise ConfigError("unsafe B7-C02 authorization enabled")
    next_increment = campaign.get("next_increment", {})
    if (next_increment.get("only_candidate") != CANDIDATE_ID
            or next_increment.get("next_authorized_scope")
            != EXPECTED_NEXT_AUTHORIZED_SCOPE):
        raise ConfigError("B7-C02 is not the sole next exact-once increment")


def verify_dataset_metadata(*, root: Path | None = None,
                            data_root: Path | None = None) -> dict:
    """Verify the canonical manifest and metadata without opening bar rows."""
    base = (root or repo_root()).resolve()
    frozen = load_frozen_inputs(base)
    config = frozen["config"]
    dataset_id = config["data_contract"]["analytic_dataset_id"]
    root_path = (data_root or (base / DEFAULT_DATA_RELATIVE)).resolve()
    dataset_dir = root_path / "analytic" / dataset_id
    manifest_path = dataset_dir / "analytic_manifest.json"
    if _sha256_file(manifest_path) != EXPECTED_ANALYTIC_MANIFEST_SHA256:
        raise IntegrityError("analytic manifest hash differs from B7 freeze")
    manifest = _load_object(manifest_path, "analytic manifest")
    if (manifest.get("analytic_dataset_id") != dataset_id
            or manifest.get("state") != "COMPLETE"
            or manifest.get("decision_interval") != "15m"
            or manifest.get("economic_metrics_computed") is not False
            or manifest.get("validation_consumed") is not False
            or manifest.get("test_consumed") is not False):
        raise IntegrityError("analytic manifest identity/state is unsafe")
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        raise IntegrityError("analytic artifact inventory missing")
    by_path = {item.get("relative_path"): item for item in artifacts
               if isinstance(item, dict)}
    expected_paths = {
        "bars/BTCUSDT_15m.csv", "bars/ETHUSDT_15m.csv",
        "quality_report.json", "split_manifest.json", "preservation_report.json"}
    if set(by_path) != expected_paths:
        raise IntegrityError("analytic artifact inventory differs from contract")
    for relative, item in by_path.items():
        target = dataset_dir / Path(relative)
        if (Path(relative).is_absolute() or ".." in Path(relative).parts
                or not target.is_file() or target.stat().st_size != item.get("byte_size")):
            raise IntegrityError(f"analytic artifact size/path mismatch: {relative}")
        # Metadata contains no market rows and can be hashed completely.  Bar
        # files are size-checked here; their frozen full hashes remain pinned in
        # the verified manifest so arming never reads reserved OOS bytes.
        if not relative.startswith("bars/") and _sha256_file(target) != item.get("sha256"):
            raise IntegrityError(f"analytic metadata hash mismatch: {relative}")
    splits = _load_object(dataset_dir / "split_manifest.json", "split manifest")
    quality = _load_object(dataset_dir / "quality_report.json", "quality report")
    preservation = _load_object(
        dataset_dir / "preservation_report.json", "preservation report")
    split_rows = splits.get("splits", [])
    if [item.get("label") for item in split_rows] != ["TRAIN", "VALIDATION", "TEST"]:
        raise IntegrityError("analytic split order differs from frozen contract")
    train = split_rows[0]
    if (train.get("bars_per_symbol") != {
            "BTCUSDT": config["data_contract"]["expected_train_bars_per_symbol"],
            "ETHUSDT": config["data_contract"]["expected_train_bars_per_symbol"]}
            or train.get("economic_consumption_allowed") is not True):
        raise IntegrityError("TRAIN count/authorization differs from freeze")
    if any(item.get("economic_consumption_allowed") is not False
           for item in split_rows[1:]):
        raise IntegrityError("reserved split is economically enabled")
    if (quality.get("state") != "COMPLETE"
            or any(quality.get(key) != 0 for key in (
                "duplicates", "gaps", "incomplete_bars", "ordering_errors"))
            or preservation.get("state") != "COMPLETE"
            or preservation.get("economic_metrics_computed") is not False
            or preservation.get("validation_consumed") is not False
            or preservation.get("test_consumed") is not False):
        raise IntegrityError("analytic quality/preservation metadata is unsafe")
    return {
        **frozen,
        "dataset_id": dataset_id,
        "dataset_dir": dataset_dir,
        "analytic_manifest_sha256": EXPECTED_ANALYTIC_MANIFEST_SHA256,
        "analytic_manifest": manifest,
        "artifact_inventory": by_path,
        "train_start_ms": int(train["start_ms"]),
        "train_end_ms_exclusive": int(train["end_ms_exclusive"]),
        "train_bars_per_symbol": int(train["bars_per_symbol"]["BTCUSDT"]),
        "reserved_split_metadata_verified": True,
        "reserved_market_rows_opened": False,
    }


def _runtime_paths(output_root: Path) -> dict[str, Path]:
    runtime = output_root.resolve() / "runtime" / CAMPAIGN_ID / CANDIDATE_ID
    return {
        "runtime": runtime,
        "freeze": runtime / "execution_freeze.json",
        "control": runtime / "control.json",
    }


def build_execution_freeze(metadata: dict, execution_commit_sha: str,
                           armed_at_utc: str) -> dict:
    config = metadata["config"]
    return {
        "schema": "track-b-b7-c02-execution-freeze-v1",
        "state": "ARMED_NOT_EXECUTED",
        "campaign_id": CAMPAIGN_ID,
        "candidate_id": CANDIDATE_ID,
        "candidate_name": CANDIDATE_NAME,
        "slot": SLOT,
        "candidate_config_file_sha256": metadata["config_file_sha256"],
        "candidate_config_canonical_sha256": metadata["config_canonical_sha256"],
        "campaign_config_file_sha256": metadata["campaign_file_sha256"],
        "campaign_config_canonical_sha256": metadata["campaign_canonical_sha256"],
        "dataset_id": metadata["dataset_id"],
        "dataset_manifest_sha256": metadata["analytic_manifest_sha256"],
        "dataset_artifact_hashes_from_manifest": {
            symbol: metadata["artifact_inventory"][
                f"bars/{symbol}_15m.csv"]["sha256"] for symbol in EXECUTION_ORDER},
        "dataset_artifact_sizes": {
            symbol: metadata["artifact_inventory"][
                f"bars/{symbol}_15m.csv"]["byte_size"] for symbol in EXECUTION_ORDER},
        "execution_commit_sha": execution_commit_sha,
        "economic_split": "TRAIN",
        "train_start_ms": metadata["train_start_ms"],
        "train_end_ms_exclusive": metadata["train_end_ms_exclusive"],
        "train_bars_per_symbol": metadata["train_bars_per_symbol"],
        "symbols": list(EXECUTION_ORDER),
        "decisive_symbol": "BTCUSDT",
        "replication_symbol": "ETHUSDT",
        "replication_decides": False,
        "thresholds": copy.deepcopy(config["train_screen"]),
        "costs": copy.deepcopy(config["cost_model_reference"]),
        "armed_at_utc": armed_at_utc,
        "validation_allowed": False,
        "test_allowed": False,
        "oos_allowed": False,
        "rerun_allowed": False,
        "overwrite_allowed": False,
    }


def create_armed_runtime(*, output_root: Path, freeze: dict) -> dict:
    """Atomically create immutable freeze + mutable control, never overwrite."""
    paths = _runtime_paths(Path(output_root))
    if paths["runtime"].exists():
        raise ExactOnceError("B7-C02 runtime already exists; re-arm forbidden")
    paths["runtime"].mkdir(parents=True, exist_ok=False)
    freeze_body = b2art.canonical_json_bytes(freeze)
    freeze_sha = hashlib.sha256(freeze_body).hexdigest()
    control = {
        "schema": "track-b-b7-c02-exact-once-control-v1",
        "campaign_id": CAMPAIGN_ID,
        "candidate_id": CANDIDATE_ID,
        "state": "ARMED_NOT_EXECUTED",
        "attempts_started": 0,
        "execution_freeze_sha256": freeze_sha,
        "execution_commit_sha": freeze["execution_commit_sha"],
        "armed_at_utc": freeze["armed_at_utc"],
        "started_at_utc": None,
        "completed_at_utc": None,
        "final_state": None,
        "rerun_allowed": False,
        "overwrite_allowed": False,
    }
    b2art.atomic_create_bytes(paths["freeze"], freeze_body)
    b2art.atomic_create_bytes(paths["control"], b2art.canonical_json_bytes(control))
    return {
        "freeze": freeze,
        "freeze_sha256": freeze_sha,
        "control": control,
        "runtime_path": paths["runtime"],
        "freeze_path": paths["freeze"],
        "control_path": paths["control"],
    }


def arm_execution(*, output_root: Path, root: Path | None = None,
                  data_root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    metadata = verify_dataset_metadata(root=base, data_root=data_root)
    execution_commit = _git_execution_commit(base)
    freeze = build_execution_freeze(metadata, execution_commit, _utc_now())
    return create_armed_runtime(output_root=Path(output_root), freeze=freeze)


def _read_armed_runtime(output_root: Path) -> tuple[dict, dict, dict[str, Path]]:
    paths = _runtime_paths(output_root)
    freeze = _load_object(paths["freeze"], "B7-C02 execution freeze")
    control = _load_object(paths["control"], "B7-C02 exact-once control")
    freeze_sha = _sha256_file(paths["freeze"])
    if (freeze.get("state") != "ARMED_NOT_EXECUTED"
            or freeze.get("rerun_allowed") is not False
            or freeze.get("overwrite_allowed") is not False
            or control.get("state") != "ARMED_NOT_EXECUTED"
            or control.get("attempts_started") != 0
            or control.get("execution_freeze_sha256") != freeze_sha
            or control.get("rerun_allowed") is not False
            or control.get("overwrite_allowed") is not False):
        raise ExactOnceError("B7-C02 ledger is not pristine ARMED_NOT_EXECUTED")
    return freeze, control, paths


def _replace_control(path: Path, control: dict) -> None:
    b2art.atomic_replace_json(path, control)


def _load_train_prefix(metadata: dict, symbol: str) -> tuple[list[dict], str]:
    """Read exactly the TRAIN prefix and stop before the first reserved row."""
    if symbol not in EXECUTION_ORDER:
        raise IntegrityError("unexpected symbol")
    path = metadata["dataset_dir"] / "bars" / f"{symbol}_15m.csv"
    expected_count = metadata["train_bars_per_symbol"]
    expected_open = metadata["train_start_ms"]
    rows: list[dict] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != analytic.ANALYTIC_COLUMNS:
            raise IntegrityError(f"analytic columns changed for {symbol}")
        for _ in range(expected_count):
            try:
                row = next(reader)
            except StopIteration:
                raise IntegrityError(f"TRAIN prefix is short for {symbol}") from None
            try:
                opened = int(row["bar_open_ms"])
                decision = int(row["decision_time_ms"])
            except (KeyError, TypeError, ValueError):
                raise IntegrityError(f"invalid TRAIN timestamp for {symbol}") from None
            if (row.get("symbol") != symbol or row.get("split_label") != "TRAIN"
                    or opened != expected_open or decision != opened + INTERVAL_MS
                    or row.get("source_bar_count") != "15"
                    or row.get("is_complete") != "true"):
                raise IntegrityError(f"TRAIN prefix structural mismatch for {symbol}")
            rows.append(row)
            expected_open += INTERVAL_MS
    if (len(rows) != expected_count
            or expected_open != metadata["train_end_ms_exclusive"]
            or int(rows[-1]["decision_time_ms"])
            != metadata["train_end_ms_exclusive"]):
        raise IntegrityError(f"TRAIN bounds/count differ for {symbol}")
    prefix_sha = hashlib.sha256(
        analytic.csv_bytes(rows, analytic.ANALYTIC_COLUMNS)).hexdigest()
    return rows, prefix_sha


def _price(row: dict, key: str) -> Decimal:
    return analytic._decimal(row.get(key), key, positive=True)


def _volume(row: dict) -> Decimal:
    return analytic._decimal(row.get("volume"), "volume", nonnegative=True)


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        raise IntegrityError("median of empty window")
    middle = count // 2
    if count % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal(2)


def _compute_features(opens: list[Decimal], highs: list[Decimal],
                      lows: list[Decimal], closes: list[Decimal],
                      volumes: list[Decimal], index: int, params: dict) -> dict:
    """Literal causal B7-C02 feature vector for bar ``index`` (uses <= t-1 only
    for baselines/extremes and the complete candle t)."""
    baseline_bars = params["range_baseline_bars"]
    sweep_bars = params["extreme_sweep_lookback_bars"]
    volume_bars = params["volume_baseline_bars"]
    expansion_multiple = Decimal(params["range_expansion_multiple"])
    min_wick = Decimal(params["minimum_rejection_wick_ratio"])
    long_min_close = Decimal(params["long_minimum_close_location"])
    short_max_close = Decimal(params["short_maximum_close_location"])
    volume_multiple = Decimal(params["volume_minimum_multiple_of_median"])
    warmup = max(baseline_bars, sweep_bars, volume_bars)
    empty = {
        "ready": False, "range_fraction": None, "prior_range_baseline": None,
        "lower_wick_ratio": None, "upper_wick_ratio": None,
        "close_location": None, "volume_median": None, "recent_low_min": None,
        "recent_high_max": None, "range_expansion_ok": None, "swept_low": None,
        "swept_high": None, "volume_ok": None, "range_zero": None, "raw": "NONE",
    }
    if index < warmup:
        return empty
    open_t, high_t, low_t, close_t = (
        opens[index], highs[index], lows[index], closes[index])
    volume_t = volumes[index]
    range_t = high_t - low_t
    prior_fractions = [
        (highs[j] - lows[j]) / opens[j]
        for j in range(index - baseline_bars, index)]
    baseline = _median(prior_fractions)
    volume_median = _median([volumes[j] for j in range(index - volume_bars, index)])
    recent_low_min = min(lows[index - sweep_bars:index])
    recent_high_max = max(highs[index - sweep_bars:index])
    range_fraction = range_t / open_t
    range_expansion_ok = range_fraction >= expansion_multiple * baseline
    swept_low = low_t < recent_low_min
    swept_high = high_t > recent_high_max
    volume_ok = volume_t >= volume_multiple * volume_median
    result = {
        "ready": True, "range_fraction": range_fraction,
        "prior_range_baseline": baseline, "volume_median": volume_median,
        "recent_low_min": recent_low_min, "recent_high_max": recent_high_max,
        "range_expansion_ok": range_expansion_ok, "swept_low": swept_low,
        "swept_high": swept_high, "volume_ok": volume_ok,
        "range_zero": range_t == 0, "lower_wick_ratio": None,
        "upper_wick_ratio": None, "close_location": None, "raw": "NONE",
    }
    if range_t == 0:
        return result
    lower_wick = (min(open_t, close_t) - low_t) / range_t
    upper_wick = (high_t - max(open_t, close_t)) / range_t
    close_location = (close_t - low_t) / range_t
    result.update({
        "lower_wick_ratio": lower_wick, "upper_wick_ratio": upper_wick,
        "close_location": close_location,
    })
    long_setup = (range_expansion_ok and swept_low and lower_wick >= min_wick
                  and close_location >= long_min_close and volume_ok)
    short_setup = (range_expansion_ok and swept_high and upper_wick >= min_wick
                   and close_location <= short_max_close and volume_ok)
    if long_setup:
        result["raw"] = "LONG"
    elif short_setup:
        result["raw"] = "SHORT"
    return result


def _decimal_text(value: Decimal | None) -> str:
    return "" if value is None else analytic.decimal_text(value)


def _bool_text(value) -> str:
    return "" if value is None else ("true" if value else "false")


def _feature_text(features: dict) -> dict:
    return {
        "range_fraction": _decimal_text(features["range_fraction"]),
        "prior_range_baseline": _decimal_text(features["prior_range_baseline"]),
        "lower_wick_ratio": _decimal_text(features["lower_wick_ratio"]),
        "upper_wick_ratio": _decimal_text(features["upper_wick_ratio"]),
        "close_location": _decimal_text(features["close_location"]),
        "volume_median": _decimal_text(features["volume_median"]),
        "features_ready": "true" if features["ready"] else "false",
    }


def generate_targets(rows: list[dict], *, symbol: str, config: dict) -> dict:
    """Generate the literal causal B7-C02 target vector without computing P&L."""
    params = config["frozen_parameters"]
    max_daily = params["maximum_entries_per_utc_day"]
    cooldown_bars = params["post_exit_cooldown_bars"]
    max_hold = params["maximum_holding_bars"]
    if not rows:
        raise IntegrityError("TRAIN rows are empty")
    pending = 0
    previous_executed = 0
    prior_held = 0
    last_exit_index: int | None = None
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    opens: list[Decimal] = []
    highs: list[Decimal] = []
    lows: list[Decimal] = []
    closes: list[Decimal] = []
    volumes: list[Decimal] = []
    targets: list[int] = []
    signals: list[dict] = []
    prior_open: int | None = None

    for index, row in enumerate(rows):
        if row.get("symbol") != symbol or row.get("split_label") != "TRAIN":
            raise IntegrityError("signals may consume homogeneous TRAIN rows only")
        opened = int(row["bar_open_ms"])
        decision = int(row["decision_time_ms"])
        if decision != opened + INTERVAL_MS:
            raise IntegrityError("decision timestamp incompatible")
        if prior_open is not None and opened != prior_open + INTERVAL_MS:
            raise IntegrityError("TRAIN rows are not contiguous and ordered")
        prior_open = opened
        open_t = _price(row, "open")
        high_t = _price(row, "high")
        low_t = _price(row, "low")
        close_t = _price(row, "close")
        volume_t = _volume(row)
        if low_t > high_t or high_t < max(open_t, close_t) or low_t > min(open_t, close_t):
            raise IntegrityError("OHLC candle is incoherent")
        opens.append(open_t); highs.append(high_t); lows.append(low_t)
        closes.append(close_t); volumes.append(volume_t)

        forced = backtester.is_forced_flat_bar(opened)
        executed = 0 if forced else pending
        if previous_executed != 0 and executed not in {0, previous_executed}:
            raise IntegrityError("direct flip/reversal is forbidden")
        if previous_executed != 0 and executed == 0:
            last_exit_index = index
        if previous_executed == 0 and executed != 0:
            day = opened // DAY_MS
            entries_by_day[day] += 1
            if entries_by_day[day] > max_daily:
                raise IntegrityError("daily entry limit was violated")
        if executed == 0:
            bars_held = 0
        elif executed == previous_executed:
            bars_held = prior_held + 1
        else:
            bars_held = 1
        if bars_held > max_hold:
            raise IntegrityError("maximum holding was exceeded")

        features = _compute_features(opens, highs, lows, closes, volumes, index, params)
        raw = features["raw"]

        day = opened // DAY_MS
        cooldown_elapsed = (
            last_exit_index is None or index - last_exit_index > cooldown_bars)
        daily_available = entries_by_day[day] < max_daily
        requested = executed
        blocked_daily = blocked_cooldown = False
        time_exit = False
        reason = "HOLD" if executed else ("WARMUP" if not features["ready"] else "FLAT_NO_SIGNAL")
        if forced:
            requested, reason = 0, "FORCED_FLAT"
        elif executed != 0 and bars_held >= max_hold:
            requested, time_exit, reason = 0, True, "TIME_EXIT"
        elif executed != 0:
            requested, reason = executed, "POSITION_HELD"
        elif raw in {"LONG", "SHORT"}:
            if not cooldown_elapsed:
                requested, blocked_cooldown, reason = 0, True, "COOLDOWN_BLOCKED"
            elif not daily_available:
                requested, blocked_daily, reason = 0, True, "DAILY_LIMIT_BLOCKED"
            else:
                requested = 1 if raw == "LONG" else -1
                reason = "ENTRY_REQUESTED"
        if requested not in {-1, 0, 1}:
            raise IntegrityError("invalid requested exposure")
        targets.append(requested)
        text = _feature_text(features)
        signals.append({
            "symbol": symbol,
            "bar_open_ms": opened,
            "decision_time_ms": decision,
            "utc_day": datetime.fromtimestamp(
                (opened // DAY_MS) * DAY_MS / 1000,
                tz=timezone.utc).date().isoformat(),
            "range_fraction": text["range_fraction"],
            "prior_range_baseline": text["prior_range_baseline"],
            "range_expansion_ok": _bool_text(features["range_expansion_ok"]),
            "recent_low_min": _decimal_text(features["recent_low_min"]),
            "recent_high_max": _decimal_text(features["recent_high_max"]),
            "swept_low": _bool_text(features["swept_low"]),
            "swept_high": _bool_text(features["swept_high"]),
            "lower_wick_ratio": text["lower_wick_ratio"],
            "upper_wick_ratio": text["upper_wick_ratio"],
            "close_location": text["close_location"],
            "volume": analytic.decimal_text(volume_t),
            "volume_median": text["volume_median"],
            "volume_ok": _bool_text(features["volume_ok"]),
            "features_ready": text["features_ready"],
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "bars_held": bars_held,
            "entry_count_day": entries_by_day[day],
            "last_exit_bar_index": "" if last_exit_index is None else last_exit_index,
            "cooldown_elapsed": "true" if cooldown_elapsed else "false",
            "blocked_by_daily_limit": "true" if blocked_daily else "false",
            "blocked_by_cooldown": "true" if blocked_cooldown else "false",
            "time_exit": "true" if time_exit else "false",
            "forced_flat": "true" if forced else "false",
            "reason": reason,
        })
        previous_executed = executed
        prior_held = bars_held
        pending = 0 if forced else requested
    return {
        "targets": targets,
        "signals": signals,
        "csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
        "source_rows": rows,
    }


def _holding_lengths(exposures: list[int]) -> list[int]:
    lengths: list[int] = []
    current = 0
    count = 0
    for exposure in exposures + [0]:
        if exposure != 0 and exposure == current:
            count += 1
        else:
            if current != 0:
                lengths.append(count)
            current = exposure
            count = 1 if exposure else 0
    return lengths


def clean_technical_context() -> dict[str, int]:
    return {**{field: 0 for field in TECHNICAL_COUNT_FIELDS},
            "maximum_holding_bars": 0}


def derive_technical_violations(build: dict, ledger: list[dict],
                                config: dict) -> dict[str, int]:
    result = clean_technical_context()
    params = config["frozen_parameters"]
    max_hold = params["maximum_holding_bars"]
    signals = build["signals"]
    result["causal_or_integrity_failures"] += int(len(signals) != len(ledger))
    previous_requested = 0
    previous_executed = 0
    executions: list[int] = []
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    last_exit_index: int | None = None
    cooldown = params["post_exit_cooldown_bars"]
    max_daily = params["maximum_entries_per_utc_day"]
    source_rows = build.get("source_rows", [])
    if len(source_rows) != len(signals):
        result["causal_or_integrity_failures"] += 1
    opens: list[Decimal] = []
    highs: list[Decimal] = []
    lows: list[Decimal] = []
    closes: list[Decimal] = []
    volumes: list[Decimal] = []
    recompute_ready = len(source_rows) == len(signals)
    if recompute_ready:
        try:
            for source in source_rows:
                opens.append(_price(source, "open"))
                highs.append(_price(source, "high"))
                lows.append(_price(source, "low"))
                closes.append(_price(source, "close"))
                volumes.append(_volume(source))
        except (analytic.B34Error, KeyError, TypeError, ValueError):
            recompute_ready = False
    for index, (signal, row) in enumerate(zip(signals, ledger)):
        try:
            opened = int(row["bar_open_ms"])
            requested = int(row["requested_exposure"])
            executed = int(row["executed_exposure"])
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
        if (row.get("symbol") != signal.get("symbol")
                or row.get("split_label") != "TRAIN"
                or int(row.get("decision_time_ms", -1)) != opened + INTERVAL_MS
                or requested != int(signal.get("requested_exposure", 9))
                or executed != int(signal.get("executed_exposure", 9))):
            result["causal_or_integrity_failures"] += 1
        if recompute_ready and index < len(source_rows):
            try:
                expected = _feature_text(_compute_features(
                    opens, highs, lows, closes, volumes, index, params))
                if any(signal.get(key) != expected[key] for key in expected):
                    result["feature_recomputation_violations"] += 1
            except (KeyError, TypeError, ValueError, analytic.B34Error):
                result["feature_recomputation_violations"] += 1
        forced = backtester.is_forced_flat_bar(opened)
        expected_execution = 0 if forced else previous_requested
        if executed != expected_execution:
            result["same_bar_execution_violations"] += 1
        result["invalid_exposure_violations"] += int(requested not in {-1, 0, 1})
        result["invalid_exposure_violations"] += int(executed not in {-1, 0, 1})
        if previous_executed != 0 and executed not in {0, previous_executed}:
            result["flip_or_reversal_violations"] += 1
        if previous_executed != 0 and executed == 0:
            last_exit_index = index
        if previous_executed == 0 and executed != 0:
            entries_by_day[opened // DAY_MS] += 1
            if last_exit_index is not None and index - 1 - last_exit_index <= cooldown:
                result["cooldown_violations"] += 1
        result["forced_flat_violations"] += int(
            forced and (requested != 0 or executed != 0))
        executions.append(executed)
        previous_requested = requested
        previous_executed = executed
    result["daily_limit_violations"] = sum(
        max(0, count - max_daily) for count in entries_by_day.values())
    for index in range(len(executions) - 1):
        current_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
        next_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        result["overnight_positions"] += int(
            current_day != next_day and executions[index] != 0)
    holdings = _holding_lengths(executions)
    result["maximum_holding_bars"] = max(holdings, default=0)
    result["holding_limit_violations"] = sum(length > max_hold for length in holdings)
    result["pyramid_or_addon_violations"] = sum(
        abs(cur) > 1 or (prev == cur != 0 and abs(cur) != 1)
        for prev, cur in zip([0] + executions[:-1], executions))
    return result


def derive_technical_context(*, builds: dict, runs: dict, config: dict,
                             config_hash_ok: bool, dataset_hash_ok: bool) -> dict:
    context = clean_technical_context()
    expected = {(symbol, scenario) for symbol in EXECUTION_ORDER
                for scenario in SCENARIO_ORDER}
    actual = {(symbol, scenario) for symbol, scenarios in runs.items()
              for scenario in scenarios}
    context["causal_or_integrity_failures"] += len(expected ^ actual)
    per_run_fields = TECHNICAL_COUNT_FIELDS[:11]
    for symbol, scenario in sorted(expected & actual):
        check = derive_technical_violations(
            builds[symbol], runs[symbol][scenario]["ledger"], config)
        for field in per_run_fields:
            context[field] = max(context[field], check[field])
        context["maximum_holding_bars"] = max(
            context["maximum_holding_bars"], check["maximum_holding_bars"])
    for symbol in EXECUTION_ORDER:
        base = runs.get(symbol, {}).get("BASE", {}).get("ledger", [])
        base_vector = tuple((row.get("requested_exposure"), row.get("executed_exposure"))
                            for row in base)
        for scenario in SCENARIO_ORDER[1:]:
            other = runs.get(symbol, {}).get(scenario, {}).get("ledger", [])
            other_vector = tuple((row.get("requested_exposure"), row.get("executed_exposure"))
                                 for row in other)
            context["scenario_exposure_mismatches"] += int(base_vector != other_vector)
    context["config_hash_mismatches"] = int(not config_hash_ok)
    context["dataset_hash_mismatches"] = int(not dataset_hash_ok)
    return context


def _scenario_engine_config(base_config: dict, candidate: dict,
                            scenario: str) -> dict:
    if scenario not in SCENARIO_ORDER:
        raise ConfigError("unknown cost scenario")
    result = copy.deepcopy(base_config)
    costs = candidate["cost_model_reference"]
    if result["costs"]["fee_taker_per_side"] != costs["fee_taker_per_side"]:
        raise IntegrityError("B34 fee differs from B7 freeze")
    result["costs"]["slippage_scenario"] = scenario
    result["costs"]["residual_slippage_bps_per_side"] = copy.deepcopy(
        costs["slippage_bps_per_side"][scenario])
    if (result["execution"]["execution_lag_bars"] != 1
            or result["execution"]["allowed_exposures"] != [-1, 0, 1]
            or result["execution"]["flat_utc"] != "23:45"):
        raise IntegrityError("B34 execution seam differs from B7 freeze")
    return result


def summarize_result(*, scenario: str, symbol: str, build: dict,
                     engine_result: dict, config: dict,
                     fingerprint: str, execution_commit_sha: str) -> dict:
    ledger = engine_result["rows"]
    technical = derive_technical_violations(build, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entry_indexes = [index for index, (previous, current) in enumerate(
        zip([0] + exposures[:-1], exposures)) if previous == 0 and current != 0]
    holdings = _holding_lengths(exposures)
    engine = engine_result["summary"]
    summary = {
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit_sha,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "entries": len(entry_indexes),
        "active_utc_days": len({
            int(ledger[index]["bar_open_ms"]) // DAY_MS for index in entry_indexes}),
        "long_bars": Counter(exposures)[1],
        "short_bars": Counter(exposures)[-1],
        "flat_bars": Counter(exposures)[0],
        "gross_return": engine["total_return_gross"],
        "fees": engine["total_fees"],
        "slippage": engine["total_slippage"],
        "funding": engine["funding_net"],
        "net_return": engine["total_return_net"],
        "final_equity": engine["final_equity"],
        "max_drawdown": engine["max_drawdown"],
        "turnover": engine["turnover"],
        "average_holding_bars": (analytic.decimal_text(
            Decimal(sum(holdings)) / Decimal(len(holdings))) if holdings else "0"),
        "maximum_holding_bars": max(holdings, default=0),
        "overnight_positions": technical["overnight_positions"],
        "rule_violations": sum(technical[field] for field in TECHNICAL_COUNT_FIELDS[:11]),
    }
    summary["deterministic_hash"] = _canonical_sha256({
        "summary": summary,
        "ledger_sha256": engine["determinism_sha256"],
    })
    return summary


def evaluate_train_screen(summaries: dict, config: dict,
                          technical: dict, execution_commit_sha: str) -> dict:
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    rule_violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS)
    checks = {
        "gross_return_gt_0": Decimal(base["gross_return"]) > Decimal("0"),
        "base_net_return_gt_0": Decimal(base["net_return"]) > Decimal("0"),
        "adverse_net_return_gt_0": Decimal(adverse["net_return"]) > Decimal("0"),
        "entries_gte_20": base["entries"] >= screen["minimum_entries"],
        "entries_lte_80": base["entries"] <= screen["maximum_entries"],
        "active_utc_days_gte_20": (
            base["active_utc_days"] >= screen["minimum_active_utc_days"]),
        "turnover_lte_160": (
            Decimal(base["turnover"]) <= Decimal(screen["maximum_turnover"])),
        "base_max_drawdown_lt_0_06": (
            Decimal(base["max_drawdown"])
            < Decimal(screen["base_max_drawdown_strictly_less_than"])),
        "overnight_positions_eq_0": technical["overnight_positions"] == 0,
        "rule_violations_eq_0": rule_violations == 0,
    }
    if rule_violations:
        state = "TECHNICALLY_INVALID"
    elif not checks["entries_gte_20"] or not checks["active_utc_days_gte_20"]:
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif all(checks.values()):
        state = "TRAIN_SCREEN_PASS"
    else:
        state = "TRAIN_SCREEN_FAIL"
    reason_codes = [name.upper() for name, passed in checks.items() if not passed]
    if not reason_codes:
        reason_codes = ["ALL_FROZEN_THRESHOLDS_PASS"]
    return {
        "schema": "track-b-b7-c02-train-screen-v1",
        "campaign_id": CAMPAIGN_ID,
        "candidate_id": CANDIDATE_ID,
        "execution_commit_sha": execution_commit_sha,
        "state": state,
        "decisive_symbol": "BTCUSDT",
        "replication_symbol": "ETHUSDT",
        "replication_decides": False,
        "threshold_evaluations": checks,
        "reason_codes": reason_codes,
        "stress_net_return_diagnostic_only": stress["net_return"],
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "rule_violations": rule_violations,
        "validation_consumed": False,
        "test_consumed": False,
        "oos_consumed": False,
        "slot_consumed": True,
        "slot": SLOT,
    }


def _render_result_markdown(result: dict) -> bytes:
    btc = result["metrics"]["BTCUSDT"]
    eth = result["metrics"]["ETHUSDT"]
    checks = result["threshold_evaluations"]
    lines = [
        "# B7-C02 — resultado TRAIN exact-once",
        "",
        f"**Estado final:** `{result['final_state']}`",
        "",
        f"Campaña `{CAMPAIGN_ID}`; slot **{SLOT} consumido**; execution commit "
        f"`{result['execution_commit_sha']}`. BTCUSDT decide y ETHUSDT es réplica "
        "locked no decisora.",
        "",
        "## Métricas",
        "",
        "| Símbolo | Gross | BASE net | ADVERSE net | STRESS net | Entradas | Días | Turnover | MaxDD BASE |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        (f"| BTCUSDT | {btc['gross_return']} | {btc['BASE']['net_return']} | "
         f"{btc['ADVERSE']['net_return']} | {btc['STRESS']['net_return']} | "
         f"{btc['entries']} | {btc['active_utc_days']} | {btc['turnover']} | "
         f"{btc['BASE']['max_drawdown']} |"),
        (f"| ETHUSDT | {eth['gross_return']} | {eth['BASE']['net_return']} | "
         f"{eth['ADVERSE']['net_return']} | {eth['STRESS']['net_return']} | "
         f"{eth['entries']} | {eth['active_utc_days']} | {eth['turnover']} | "
         f"{eth['BASE']['max_drawdown']} |"),
        "",
        "## Pantalla congelada",
        "",
    ]
    lines.extend(f"- `{name}`: `{str(value).lower()}`" for name, value in checks.items())
    lines.extend([
        "",
        f"Reason codes: `{', '.join(result['reason_codes'])}`.",
        "",
        "VALIDATION/TEST/OOS no se abrieron ni consumieron. STRESS es diagnóstico. "
        "No hubo testnet, live, órdenes reales ni dinero real. El slot no admite rerun.",
        "",
        f"Siguiente alcance documental: `{result['next_authorized_scope']}`. "
        "Este resultado no abre VALIDATION automáticamente.",
        "",
    ])
    return "\n".join(lines).encode("utf-8")


def _metrics_view(summaries: dict) -> dict:
    view: dict[str, dict] = {}
    for symbol in EXECUTION_ORDER:
        base = summaries[symbol]["BASE"]
        view[symbol] = {
            "gross_return": base["gross_return"],
            "entries": base["entries"],
            "active_utc_days": base["active_utc_days"],
            "turnover": base["turnover"],
            "average_holding_bars": base["average_holding_bars"],
            "maximum_holding_bars": base["maximum_holding_bars"],
            "overnight_positions": base["overnight_positions"],
            "rule_violations": base["rule_violations"],
            "funding": base["funding"],
        }
        for scenario in SCENARIO_ORDER:
            summary = summaries[symbol][scenario]
            view[symbol][scenario] = {
                "net_return": summary["net_return"],
                "max_drawdown": summary["max_drawdown"],
                "fees": summary["fees"],
                "slippage": summary["slippage"],
                "funding": summary["funding"],
            }
    return view


def _next_authorized_scope(state: str) -> str:
    if state == "TRAIN_SCREEN_PASS":
        return "HUMAN_REVIEW_BEFORE_VALIDATION"
    if state in {"TRAIN_SCREEN_FAIL", "TRAIN_INSUFFICIENT_ACTIVITY"}:
        return "B7_C03_ONLY"
    return "HUMAN_REVIEW_TECHNICALLY_INVALID"


def run_once(*, output_root: Path, root: Path | None = None,
             data_root: Path | None = None) -> dict:
    """Consume B7-C02 once.  The ledger is consumed before TRAIN is opened."""
    base = (root or repo_root()).resolve()
    output = Path(output_root).resolve()
    freeze, control, paths = _read_armed_runtime(output)
    metadata = verify_dataset_metadata(root=base, data_root=data_root)
    execution_commit = _git_execution_commit(base)
    if (execution_commit != freeze.get("execution_commit_sha")
            or metadata["config_file_sha256"]
            != freeze.get("candidate_config_file_sha256")
            or metadata["campaign_file_sha256"]
            != freeze.get("campaign_config_file_sha256")
            or metadata["analytic_manifest_sha256"]
            != freeze.get("dataset_manifest_sha256")):
        raise ExactOnceError("armed hashes/commit no longer match")
    fingerprint = _canonical_sha256({
        "campaign_id": CAMPAIGN_ID,
        "candidate_id": CANDIDATE_ID,
        "config_file_sha256": metadata["config_file_sha256"],
        "campaign_file_sha256": metadata["campaign_file_sha256"],
        "dataset_manifest_sha256": metadata["analytic_manifest_sha256"],
    })
    candidate_dir = output / "candidates" / CANDIDATE_ID / fingerprint
    if candidate_dir.exists():
        raise OutputConflictError("candidate result already exists; overwrite forbidden")

    started = _utc_now()
    control.update({
        "state": "EXECUTION_STARTED_CONSUMED",
        "attempts_started": 1,
        "started_at_utc": started,
    })
    _replace_control(paths["control"], control)
    try:
        candidate_dir.mkdir(parents=True, exist_ok=False)
        config = metadata["config"]
        b34_config, _ = b34ext.load_config_and_schema(base)
        artifact_entries: list[dict] = []

        def publish(relative: str, body: bytes) -> None:
            target = analytic._safe_relative(candidate_dir, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            b2art.atomic_create_bytes(target, body)
            artifact_entries.append({
                "relative_path": relative,
                "byte_size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            })

        publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(config))
        publish("execution_freeze.snapshot.json", paths["freeze"].read_bytes())
        source_reference = {
            "schema": "track-b-b7-c02-source-reference-v1",
            "analytic_dataset_id": metadata["dataset_id"],
            "analytic_manifest_sha256": metadata["analytic_manifest_sha256"],
            "economic_split_consumed": "TRAIN",
            "train_start_ms": metadata["train_start_ms"],
            "train_end_ms_exclusive": metadata["train_end_ms_exclusive"],
            "train_bars_per_symbol": metadata["train_bars_per_symbol"],
            "reserved_split_metadata_verified": True,
            "reserved_market_rows_opened": False,
            "validation_consumed": False,
            "test_consumed": False,
            "oos_consumed": False,
        }
        publish("source_manifest_reference.json",
                b2art.canonical_json_bytes(source_reference))
        train_prefix_hashes: dict[str, str] = {}
        builds: dict[str, dict] = {}
        runs: dict[str, dict[str, dict]] = {}
        summaries: dict[str, dict[str, dict]] = {}
        for symbol in EXECUTION_ORDER:
            rows, prefix_sha = _load_train_prefix(metadata, symbol)
            train_prefix_hashes[symbol] = prefix_sha
            build = generate_targets(rows, symbol=symbol, config=config)
            builds[symbol] = build
            publish(f"signals/{symbol}.csv", build["csv_bytes"])
            runs[symbol] = {}
            summaries[symbol] = {}
            for scenario in SCENARIO_ORDER:
                engine = backtester.run_backtest(
                    rows, build["targets"], symbol=symbol,
                    config=_scenario_engine_config(b34_config, config, scenario))
                summary = summarize_result(
                    scenario=scenario, symbol=symbol, build=build,
                    engine_result=engine, config=config, fingerprint=fingerprint,
                    execution_commit_sha=execution_commit)
                runs[symbol][scenario] = {"ledger": engine["rows"]}
                summaries[symbol][scenario] = summary
                publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
                publish(f"summaries/{scenario}/{symbol}.json",
                        b2art.canonical_json_bytes(summary))
            if (_sha256_file(base / CONFIG_RELATIVE)
                    != freeze["candidate_config_file_sha256"]):
                raise IntegrityError("candidate config mutated between symbols")

        technical = derive_technical_context(
            builds=builds, runs=runs, config=config,
            config_hash_ok=(_sha256_file(base / CONFIG_RELATIVE)
                            == freeze["candidate_config_file_sha256"]),
            dataset_hash_ok=(_sha256_file(
                metadata["dataset_dir"] / "analytic_manifest.json")
                == freeze["dataset_manifest_sha256"]))
        screen = evaluate_train_screen(
            summaries["BTCUSDT"], config, technical, execution_commit)
        publish("train_screen.json", b2art.canonical_json_bytes(screen))
        completed = _utc_now()
        next_scope = _next_authorized_scope(screen["state"])
        result = {
            "schema": "track-b-b7-c02-result-v1",
            "campaign_id": CAMPAIGN_ID,
            "candidate_id": CANDIDATE_ID,
            "candidate_name": CANDIDATE_NAME,
            "slot": SLOT,
            "final_state": screen["state"],
            "budget_total": 3,
            "budget_consumed": BUDGET_CONSUMED,
            "decisive_symbol": "BTCUSDT",
            "replication_symbol": "ETHUSDT",
            "replication_decides": False,
            "candidate_fingerprint": fingerprint,
            "candidate_config_file_sha256": metadata["config_file_sha256"],
            "candidate_config_canonical_sha256": metadata["config_canonical_sha256"],
            "campaign_config_file_sha256_at_execution": metadata["campaign_file_sha256"],
            "campaign_config_canonical_sha256_at_execution": metadata["campaign_canonical_sha256"],
            "execution_freeze_sha256": control["execution_freeze_sha256"],
            "execution_commit_sha": execution_commit,
            "dataset_id": metadata["dataset_id"],
            "dataset_manifest_sha256": metadata["analytic_manifest_sha256"],
            "train_prefix_sha256": train_prefix_hashes,
            "economic_split": "TRAIN",
            "train_start_ms": metadata["train_start_ms"],
            "train_end_ms_exclusive": metadata["train_end_ms_exclusive"],
            "train_bars_per_symbol": metadata["train_bars_per_symbol"],
            "armed_at_utc": freeze["armed_at_utc"],
            "started_at_utc": started,
            "completed_at_utc": completed,
            "metrics": _metrics_view(summaries),
            "threshold_evaluations": screen["threshold_evaluations"],
            "reason_codes": screen["reason_codes"],
            "technical_context": technical,
            "stress_part_of_pass": False,
            "validation_consumed": False,
            "test_consumed": False,
            "oos_consumed": False,
            "testnet_used": False,
            "live_used": False,
            "real_orders_sent": False,
            "real_money_used": False,
            "exact_once": True,
            "rerun_allowed": False,
            "overwrite_allowed": False,
            "next_authorized_scope": next_scope,
        }
        result_schema = _load_object(
            base / RESULT_SCHEMA_RELATIVE, "B7-C02 result schema")
        errors = b2art.validate_json_schema(result, result_schema)
        if errors:
            raise IntegrityError("B7-C02 result/schema mismatch: " + "; ".join(errors))
        result_body = b2art.canonical_json_bytes(result)
        markdown_body = _render_result_markdown(result)
        publish("result.json", result_body)
        publish("result.md", markdown_body)
        expected_paths = {
            "candidate_config.snapshot.json", "execution_freeze.snapshot.json",
            "source_manifest_reference.json", "train_screen.json", "result.json",
            "result.md", *(f"signals/{symbol}.csv" for symbol in EXECUTION_ORDER),
            *(f"ledgers/{scenario}/{symbol}.csv" for scenario in SCENARIO_ORDER
              for symbol in EXECUTION_ORDER),
            *(f"summaries/{scenario}/{symbol}.json" for scenario in SCENARIO_ORDER
              for symbol in EXECUTION_ORDER),
        }
        if {item["relative_path"] for item in artifact_entries} != expected_paths:
            raise IntegrityError("published B7-C02 artifact set differs from contract")
        manifest = {
            "schema": "track-b-b7-c02-candidate-manifest-v1",
            "state": "COMPLETE",
            "campaign_id": CAMPAIGN_ID,
            "candidate_id": CANDIDATE_ID,
            "candidate_fingerprint": fingerprint,
            "execution_commit_sha": execution_commit,
            "candidate_config_file_sha256": metadata["config_file_sha256"],
            "campaign_config_file_sha256_at_execution": metadata["campaign_file_sha256"],
            "analytic_dataset_id": metadata["dataset_id"],
            "analytic_manifest_sha256": metadata["analytic_manifest_sha256"],
            "execution_order": list(EXECUTION_ORDER),
            "scenarios": list(SCENARIO_ORDER),
            "economic_split_consumed": "TRAIN",
            "validation_consumed": False,
            "test_consumed": False,
            "oos_consumed": False,
            "slot_consumed": True,
            "slot": SLOT,
            "train_screen_state": screen["state"],
            "rerun_allowed": False,
            "artifacts": sorted(artifact_entries,
                                key=lambda item: item["relative_path"]),
        }
        manifest_body = b2art.canonical_json_bytes(manifest)
        b2art.atomic_create_bytes(candidate_dir / "candidate_manifest.json", manifest_body)
        manifest_sha = hashlib.sha256(manifest_body).hexdigest()
        control.update({
            "state": "CONSUMED",
            "completed_at_utc": completed,
            "final_state": screen["state"],
            "candidate_fingerprint": fingerprint,
            "candidate_manifest_sha256": manifest_sha,
            "result_sha256": hashlib.sha256(result_body).hexdigest(),
        })
        _replace_control(paths["control"], control)
        return {
            "candidate_dir": candidate_dir,
            "manifest": manifest,
            "manifest_sha256": manifest_sha,
            "result": result,
            "result_markdown": markdown_body,
            "control": control,
        }
    except Exception as exc:
        control.update({
            "state": "TECHNICALLY_INVALID_CONSUMED",
            "completed_at_utc": _utc_now(),
            "final_state": "TECHNICALLY_INVALID",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        })
        _replace_control(paths["control"], control)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "arm", "run"))
    parser.add_argument("--output-root", type=Path,
                        default=repo_root() / DEFAULT_OUTPUT_RELATIVE)
    parser.add_argument("--data-root", type=Path,
                        default=repo_root() / DEFAULT_DATA_RELATIVE)
    args = parser.parse_args(argv)
    if args.action == "preflight":
        value = verify_dataset_metadata(data_root=args.data_root)
        print(json.dumps({
            "state": "PREFLIGHT_PASS_NOT_ARMED",
            "candidate_id": CANDIDATE_ID,
            "config_file_sha256": value["config_file_sha256"],
            "config_canonical_sha256": value["config_canonical_sha256"],
            "campaign_file_sha256": value["campaign_file_sha256"],
            "dataset_id": value["dataset_id"],
            "dataset_manifest_sha256": value["analytic_manifest_sha256"],
            "reserved_market_rows_opened": False,
        }, sort_keys=True))
    elif args.action == "arm":
        value = arm_execution(output_root=args.output_root, data_root=args.data_root)
        print(json.dumps({
            "state": value["control"]["state"],
            "execution_commit_sha": value["freeze"]["execution_commit_sha"],
            "freeze_sha256": value["freeze_sha256"],
        }, sort_keys=True))
    else:
        value = run_once(output_root=args.output_root, data_root=args.data_root)
        print(json.dumps({
            "state": value["result"]["final_state"],
            "candidate_manifest_sha256": value["manifest_sha256"],
            "candidate_dir": str(value["candidate_dir"]),
        }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
