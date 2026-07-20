"""Build and read-only verification of the versioned 180-day B34 dataset."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from b2data import artifacts as b2art
from b2data import extension_180d as b2ext
from . import analytic


CONFIG_REL = "configs/track_b/b34_backtester_180d_v1.0.json"
SCHEMA_REL = "schemas/track_b_b34_backtester_180d.schema.json"
DEFAULT_B2_OUTPUT_REL = "data/track_b/b2"
DEFAULT_OUTPUT_REL = "data/track_b/b34"
SHA40 = re.compile(r"^[0-9a-f]{40}$")


class ExtensionAnalyticError(RuntimeError):
    """The 180-day analytic dataset or preservation proof is invalid."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ExtensionAnalyticError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ExtensionAnalyticError(f"invalid {label}: expected object")
    return value


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = _load(base / CONFIG_REL, "180d B34 config")
    schema = _load(base / SCHEMA_REL, "180d B34 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ExtensionAnalyticError("180d B34 config/schema mismatch: " + "; ".join(errors))
    return config, schema


def _git_head(base: Path) -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=base,
                            capture_output=True, text=True, encoding="utf-8", check=True)
    value = result.stdout.strip()
    if not SHA40.fullmatch(value):
        raise ExtensionAnalyticError("execution commit is not a full lowercase Git SHA")
    return value


def _page_rows(dataset_dir: Path, pages: list[dict]) -> list:
    rows = []
    for meta in pages:
        try:
            value = json.loads((dataset_dir / meta["relative_path"]).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError, KeyError) as exc:
            raise ExtensionAnalyticError(f"cannot parse verified B2 page: {exc}") from None
        if not isinstance(value, list):
            raise ExtensionAnalyticError("verified B2 page is not a JSON array")
        rows.extend(value)
    return rows


def verify_b2_sources(config: dict, *, b2_output_root: Path,
                      root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    history = b2ext.verify_history(output_root=b2_output_root, root=base)
    public = b2ext.verify_public_feeds(output_root=b2_output_root, root=base)
    if (history["dataset_id"] != config["source_datasets"]["history_dataset_id"]
            or public["dataset_id"] != config["source_datasets"]["public_feeds_dataset_id"]):
        raise ExtensionAnalyticError("B2 source dataset IDs differ from B34 config")
    trade, mark, index, funding = {}, {}, {}, {}
    window = config["window"]
    for symbol in config["symbols"]:
        trade[symbol] = analytic.parse_kline_rows(
            _page_rows(history["store"].dataset_dir,
                       history["progress"]["symbols"][symbol]["pages"]),
            source=f"{symbol}.trade", with_volume=True)
        mark[symbol] = analytic.parse_kline_rows(
            _page_rows(public["store"].dataset_dir,
                       public["progress"]["series"]["mark_price_klines"][symbol]["pages"]),
            source=f"{symbol}.mark", with_volume=False)
        index[symbol] = analytic.parse_kline_rows(
            _page_rows(public["store"].dataset_dir,
                       public["progress"]["series"]["index_price_klines"][symbol]["pages"]),
            source=f"{symbol}.index", with_volume=False)
        funding[symbol] = analytic.parse_funding_rows(
            _page_rows(public["store"].dataset_dir,
                       public["progress"]["series"]["funding_rate"][symbol]["pages"]),
            symbol=symbol, start_ms=window["start_ms"],
            end_ms_exclusive=window["end_ms_exclusive"])
    return {"trade": trade, "mark": mark, "index": index, "funding": funding,
            "history_manifest_sha256": history["manifest_sha256"],
            "feeds_manifest_sha256": public["manifest_sha256"]}


def _old_dataset(output_root: Path, config: dict, base: Path) -> dict:
    old = analytic.verify_analytic_dataset(output_root=output_root, root=base)
    preservation = config["preservation"]
    if old["analytic_dataset_id"] != preservation["prior_analytic_dataset_id"]:
        raise ExtensionAnalyticError("frozen analytic dataset ID differs from preservation lineage")
    if old["manifest_sha256"] != preservation["prior_manifest_sha256"]:
        raise ExtensionAnalyticError("frozen analytic manifest SHA-256 differs from lineage")
    return old


def _selected_csv(rows: list[dict], start_ms: int, end_ms: int) -> bytes:
    selected = [row for row in rows if start_ms <= int(row["bar_open_ms"]) < end_ms]
    return analytic.csv_bytes(selected, analytic.ANALYTIC_COLUMNS)


def _preservation_report(config: dict, rows: dict[str, list[dict]], old: dict) -> dict:
    preserve = config["preservation"]
    symbols = {}
    for symbol in config["symbols"]:
        old_overlap_rows = [row for row in old["rows_by_symbol"][symbol]
                            if preserve["overlap_start_ms"] <= int(row["bar_open_ms"])
                            < preserve["overlap_end_ms_exclusive"]]
        old_oos_rows = [row for row in old["rows_by_symbol"][symbol]
                        if preserve["validation_start_ms"] <= int(row["bar_open_ms"])
                        < preserve["overlap_end_ms_exclusive"]]
        old_overlap = _selected_csv(old["rows_by_symbol"][symbol],
                                    preserve["overlap_start_ms"],
                                    preserve["overlap_end_ms_exclusive"])
        new_overlap = _selected_csv(rows[symbol], preserve["overlap_start_ms"],
                                    preserve["overlap_end_ms_exclusive"])
        old_oos = _selected_csv(old["rows_by_symbol"][symbol],
                                preserve["validation_start_ms"],
                                preserve["overlap_end_ms_exclusive"])
        new_oos = _selected_csv(rows[symbol], preserve["validation_start_ms"],
                                preserve["overlap_end_ms_exclusive"])
        if old_overlap != new_overlap or old_oos != new_oos:
            raise ExtensionAnalyticError(f"frozen overlap/OOS changed for {symbol}")
        symbols[symbol] = {
            "overlap_rows": len(old_overlap_rows),
            "overlap_sha256": hashlib.sha256(new_overlap).hexdigest(),
            "oos_rows": len(old_oos_rows),
            "oos_sha256": hashlib.sha256(new_oos).hexdigest(),
            "byte_value_order_label_identical": True,
        }
    return {
        "schema": "track-b-b34-180d-preservation-v1",
        "state": "COMPLETE",
        "prior_analytic_dataset_id": preserve["prior_analytic_dataset_id"],
        "prior_manifest_sha256": preserve["prior_manifest_sha256"],
        "overlap_start_ms": preserve["overlap_start_ms"],
        "overlap_end_ms_exclusive": preserve["overlap_end_ms_exclusive"],
        "validation_start_ms": preserve["validation_start_ms"],
        "test_start_ms": preserve["test_start_ms"],
        "economic_metrics_computed": False,
        "validation_consumed": False,
        "test_consumed": False,
        "symbols": symbols,
    }


def _publish(dataset_dir: Path, relative: str, body: bytes,
             listed: list[dict]) -> None:
    target = dataset_dir / Path(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    b2art.atomic_create_bytes(target, body)
    listed.append({"relative_path": relative, "byte_size": len(body),
                   "sha256": hashlib.sha256(body).hexdigest()})


def build(*, b2_output_root: Path, output_root: Path,
          root: Path | None = None, source_bundle: dict | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config, schema = load_config_and_schema(base)
    dataset_id = analytic.analytic_dataset_id(config, schema)
    dataset_dir = Path(output_root).resolve() / "analytic" / dataset_id
    if (dataset_dir / "analytic_manifest.json").exists():
        return verify(output_root=output_root, root=base,
                      b2_output_root=b2_output_root)
    if dataset_dir.exists():
        raise ExtensionAnalyticError(f"incomplete analytic output exists; overwrite forbidden: {dataset_id}")
    sources = source_bundle or verify_b2_sources(config, b2_output_root=b2_output_root, root=base)
    rows = {symbol: analytic.aggregate_symbol(
        symbol, sources["trade"][symbol], sources["mark"][symbol],
        sources["index"][symbol], sources["funding"][symbol], config)
        for symbol in config["symbols"]}
    old = _old_dataset(Path(output_root), config, base)
    preservation = _preservation_report(config, rows, old)
    split_manifest = analytic._split_manifest(config, rows)
    quality = analytic._quality_report(config, rows, sources)
    if quality["total_bars"] != config["window"]["expected_analytic_bars_total"]:
        raise ExtensionAnalyticError("180d analytic quality count mismatch")
    dataset_dir.mkdir(parents=True, exist_ok=False)
    listed: list[dict] = []
    for symbol in config["symbols"]:
        _publish(dataset_dir, f"bars/{symbol}_15m.csv",
                 analytic.csv_bytes(rows[symbol], analytic.ANALYTIC_COLUMNS), listed)
    _publish(dataset_dir, "quality_report.json", b2art.canonical_json_bytes(quality), listed)
    _publish(dataset_dir, "split_manifest.json", b2art.canonical_json_bytes(split_manifest), listed)
    _publish(dataset_dir, "preservation_report.json",
             b2art.canonical_json_bytes(preservation), listed)
    manifest = {
        "schema": "track-b-b34-analytic-180d-manifest-v1",
        "state": "COMPLETE",
        "analytic_dataset_id": dataset_id,
        "execution_commit": _git_head(base),
        "config_sha256": hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest(),
        "schema_sha256": hashlib.sha256(b2art.canonical_json_bytes(schema)).hexdigest(),
        "source_dataset_ids": config["source_datasets"],
        "source_manifest_sha256": {
            "history": sources["history_manifest_sha256"],
            "public_feeds": sources["feeds_manifest_sha256"],
        },
        "prior_analytic_dataset_id": config["preservation"]["prior_analytic_dataset_id"],
        "prior_manifest_sha256": config["preservation"]["prior_manifest_sha256"],
        "window": config["window"], "decision_interval": config["decision_interval"],
        "economic_metrics_computed": False,
        "validation_consumed": False, "test_consumed": False,
        "artifacts": sorted(listed, key=lambda item: item["relative_path"]),
    }
    b2art.atomic_create_bytes(dataset_dir / "analytic_manifest.json",
                              b2art.canonical_json_bytes(manifest))
    return verify(output_root=output_root, root=base,
                  b2_output_root=b2_output_root)


def _manifest_files(dataset_dir: Path, manifest: dict) -> None:
    listed = manifest.get("artifacts")
    if not isinstance(listed, list):
        raise ExtensionAnalyticError("analytic manifest artifacts invalid")
    expected = set()
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise ExtensionAnalyticError("analytic artifact metadata invalid")
        relative = item["relative_path"]
        target = dataset_dir / Path(relative)
        if relative in expected or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ExtensionAnalyticError("analytic artifact path unsafe/duplicate")
        expected.add(relative)
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise ExtensionAnalyticError(f"analytic artifact mismatch: {relative}")
    required = {"quality_report.json", "split_manifest.json", "preservation_report.json"} | {
        f"bars/{symbol}_15m.csv" for symbol in ("BTCUSDT", "ETHUSDT")}
    actual = {p.relative_to(dataset_dir).as_posix() for p in dataset_dir.rglob("*")
              if p.is_file() and p.name != "analytic_manifest.json"}
    if expected != required or actual != required:
        raise ExtensionAnalyticError("analytic manifest/filesystem set differs from contract")


def _verify_manifest_header(manifest: dict, *, config: dict, schema: dict,
                            dataset_id: str) -> None:
    """The manifest header must match the frozen 180d config field by field."""
    if (manifest.get("schema") != "track-b-b34-analytic-180d-manifest-v1"
            or manifest.get("state") != "COMPLETE"
            or manifest.get("analytic_dataset_id") != dataset_id
            or not isinstance(manifest.get("execution_commit"), str)
            or not SHA40.fullmatch(manifest["execution_commit"])
            or manifest.get("economic_metrics_computed") is not False
            or manifest.get("validation_consumed") is not False
            or manifest.get("test_consumed") is not False):
        raise ExtensionAnalyticError("180d analytic manifest metadata/state invalid")
    if (manifest.get("config_sha256") != hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest()
            or manifest.get("schema_sha256") != hashlib.sha256(b2art.canonical_json_bytes(schema)).hexdigest()):
        raise ExtensionAnalyticError("180d analytic config/schema hash mismatch")
    if (manifest.get("source_dataset_ids") != config["source_datasets"]
            or manifest.get("prior_analytic_dataset_id")
            != config["preservation"]["prior_analytic_dataset_id"]
            or manifest.get("prior_manifest_sha256")
            != config["preservation"]["prior_manifest_sha256"]
            or manifest.get("window") != config["window"]
            or manifest.get("decision_interval") != config["decision_interval"]):
        raise ExtensionAnalyticError("180d analytic manifest header differs from frozen config")


def _reconcile_against_sources(dataset_dir: Path, config: dict, sources: dict,
                               old: dict) -> dict[str, list[dict]]:
    """H-01: rebuild every analytic bar from the verified B2 sources with the
    same aggregation authority used by the build and require byte-for-byte
    equality of the published bars and of the canonical reports."""
    expected_rows = {symbol: analytic.aggregate_symbol(
        symbol, sources["trade"][symbol], sources["mark"][symbol],
        sources["index"][symbol], sources["funding"][symbol], config)
        for symbol in config["symbols"]}
    for symbol in config["symbols"]:
        published = (dataset_dir / f"bars/{symbol}_15m.csv").read_bytes()
        if published != analytic.csv_bytes(expected_rows[symbol], analytic.ANALYTIC_COLUMNS):
            raise ExtensionAnalyticError(
                f"analytic bars differ from verified B2 reconstruction for {symbol}")
    regenerated = {
        "quality_report.json": analytic._quality_report(config, expected_rows, sources),
        "split_manifest.json": analytic._split_manifest(config, expected_rows),
        "preservation_report.json": _preservation_report(config, expected_rows, old),
    }
    for name, expected in regenerated.items():
        body = (dataset_dir / name).read_bytes()
        try:
            published_object = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ExtensionAnalyticError(f"invalid {name}: {exc}") from None
        if published_object != expected or body != b2art.canonical_json_bytes(expected):
            raise ExtensionAnalyticError(
                f"{name} differs from report regenerated from verified sources")
    return expected_rows


def verify(*, output_root: Path, root: Path | None = None,
           b2_output_root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config, schema = load_config_and_schema(base)
    dataset_id = analytic.analytic_dataset_id(config, schema)
    dataset_dir = Path(output_root).resolve() / "analytic" / dataset_id
    manifest = _load(dataset_dir / "analytic_manifest.json", "180d analytic manifest")
    _verify_manifest_header(manifest, config=config, schema=schema, dataset_id=dataset_id)
    b2_root = (Path(b2_output_root).resolve() if b2_output_root is not None
               else base / config["source_datasets"]["root_relative"])
    sources = verify_b2_sources(config, b2_output_root=b2_root, root=base)
    if manifest.get("source_manifest_sha256") != {
            "history": sources["history_manifest_sha256"],
            "public_feeds": sources["feeds_manifest_sha256"]}:
        raise ExtensionAnalyticError("analytic source manifest hashes differ from verified B2")
    _manifest_files(dataset_dir, manifest)
    old = _old_dataset(Path(output_root), config, base)
    _reconcile_against_sources(dataset_dir, config, sources, old)
    rows = {}
    expected_counts = {item["label"]: item["expected_bars_per_symbol"]
                       for item in config["splits"]}
    for symbol in config["symbols"]:
        with (dataset_dir / f"bars/{symbol}_15m.csv").open(
                "r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != analytic.ANALYTIC_COLUMNS:
                raise ExtensionAnalyticError(f"analytic columns changed for {symbol}")
            data = list(reader)
        if len(data) != config["window"]["expected_analytic_bars_per_symbol"]:
            raise ExtensionAnalyticError(f"analytic count mismatch for {symbol}")
        expected_open = config["window"]["start_ms"]
        split_counts: Counter[str] = Counter()
        for row in data:
            opened = int(row["bar_open_ms"])
            if (row["symbol"] != symbol or opened != expected_open
                    or int(row["bar_close_ms"]) != opened + config["interval_ms"] - 1
                    or int(row["decision_time_ms"]) != opened + config["interval_ms"]
                    or row["split_label"] != analytic.split_label(config, opened)
                    or row["source_bar_count"] != "15" or row["is_complete"] != "true"):
                raise ExtensionAnalyticError(f"analytic structural mismatch for {symbol}")
            split_counts[row["split_label"]] += 1
            expected_open += config["interval_ms"]
        if dict(split_counts) != expected_counts:
            raise ExtensionAnalyticError(f"split counts mismatch for {symbol}")
        rows[symbol] = data
    quality = _load(dataset_dir / "quality_report.json", "180d quality report")
    splits = _load(dataset_dir / "split_manifest.json", "180d split manifest")
    preservation = _load(dataset_dir / "preservation_report.json", "preservation report")
    if (quality.get("state") != "COMPLETE"
            or quality.get("total_bars") != config["window"]["expected_analytic_bars_total"]
            or splits.get("state") != "COMPLETE"
            or preservation.get("state") != "COMPLETE"
            or preservation.get("economic_metrics_computed") is not False
            or preservation.get("validation_consumed") is not False
            or preservation.get("test_consumed") is not False):
        raise ExtensionAnalyticError("analytic reports are not exact/COMPLETE/sealed")
    if preservation != _preservation_report(config, rows, old):
        raise ExtensionAnalyticError("preservation report differs from frozen overlap/OOS")
    return {"analytic_dataset_id": dataset_id, "dataset_dir": dataset_dir,
            "manifest": manifest,
            "manifest_sha256": b2art.sha256_file(dataset_dir / "analytic_manifest.json"),
            "quality_report": quality, "split_manifest": splits,
            "preservation_report": preservation, "rows_by_symbol": rows}


def acquire_build(*, b2_output_root: Path, output_root: Path,
                  root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    b2 = b2ext.acquire_all(output_root=b2_output_root, root=base)
    analytic_result = build(b2_output_root=b2_output_root, output_root=output_root, root=base)
    return {"b2": b2, "analytic": analytic_result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B34 180-day analytic extension")
    parser.add_argument("action", choices=("acquire-build", "build", "verify"))
    parser.add_argument("--b2-output-root", default=str(repo_root() / DEFAULT_B2_OUTPUT_REL))
    parser.add_argument("--output-root", default=str(repo_root() / DEFAULT_OUTPUT_REL))
    args = parser.parse_args(argv)
    try:
        if args.action == "acquire-build":
            result = acquire_build(b2_output_root=Path(args.b2_output_root),
                                   output_root=Path(args.output_root))["analytic"]
        elif args.action == "build":
            result = build(b2_output_root=Path(args.b2_output_root),
                           output_root=Path(args.output_root))
        else:
            result = verify(output_root=Path(args.output_root),
                            b2_output_root=Path(args.b2_output_root))
        print(f"analytic_dataset_id={result['analytic_dataset_id']}")
        print(f"analytic_manifest_sha256={result['manifest_sha256']}")
        return 0
    except Exception as exc:
        print(f"B34 180D FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
