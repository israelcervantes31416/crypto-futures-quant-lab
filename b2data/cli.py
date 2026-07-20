"""CLI pública B2 para sonda REST y datasets reanudables B2.2/B2.3a.

    python -m b2data.cli probe --output-root <RUTA_LOCAL_APROBADA>

No acepta API key, secret, símbolos, intervalos, límites ni fechas como
argumentos. No incluye trading. Todos los parámetros provienen de los configs
versionados B2.2/B2.3a.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import aggtrades_archive as aggt
from . import artifacts
from . import binance_usdm_public as pub
from . import history as hist
from . import public_feeds as feeds

CONFIG_REL = "configs/track_b/b2_data_v1.0.json"
SCHEMA_REL = "schemas/track_b_b2_data.schema.json"
HISTORY_CONFIG_REL = "configs/track_b/b2_history_v1.0.json"
HISTORY_SCHEMA_REL = "schemas/track_b_b2_history.schema.json"
_CREDENTIAL_TOKENS = ("apikey", "api-key", "api_key", "secret", "token", "signature", "passphrase", "private")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    root = root or repo_root()
    config = json.loads((root / CONFIG_REL).read_text(encoding="utf-8"))
    schema = json.loads((root / SCHEMA_REL).read_text(encoding="utf-8"))
    errors = artifacts.validate_json_schema(config, schema)
    if errors:
        raise SystemExit("B2 config fails schema:\n- " + "\n- ".join(errors))
    return config, schema


def build_client(config: dict, **overrides) -> pub.ReadOnlyPublicClient:
    http = config["http"]
    kwargs = dict(
        base_url=config["base_url"],
        user_agent=config["user_agent"],
        timeout_s=http["timeout_seconds"],
        max_retries=http["max_retries"],
        min_interval_ms=http["min_interval_ms"],
        max_response_bytes=http["max_response_bytes"],
    )
    kwargs.update(overrides)
    return pub.ReadOnlyPublicClient(**kwargs)


def load_history_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    root = root or repo_root()
    config = json.loads((root / HISTORY_CONFIG_REL).read_text(encoding="utf-8"))
    schema = json.loads((root / HISTORY_SCHEMA_REL).read_text(encoding="utf-8"))
    errors = artifacts.validate_json_schema(config, schema)
    if errors:
        raise SystemExit("B2 history config fails schema:\n- " + "\n- ".join(errors))
    return config, schema


def build_history_client(base_config: dict, history_config: dict, **overrides) -> pub.ReadOnlyPublicClient:
    http = base_config["http"]
    kwargs = dict(
        base_url=base_config["base_url"],
        user_agent=base_config["user_agent"],
        timeout_s=http["timeout_seconds"],
        max_retries=http["max_retries"],
        min_interval_ms=http["min_interval_ms"],
        max_response_bytes=http["max_response_bytes"],
        allowed_symbols=history_config["symbols"],
        historical_page_limit=history_config["page_limit"],
    )
    kwargs.update(overrides)
    return pub.ReadOnlyPublicClient(**kwargs)


def build_feeds_client(config: dict, **overrides) -> pub.ReadOnlyPublicClient:
    http = config["http"]
    kwargs = dict(
        base_url=config["base_url"],
        user_agent=config["user_agent"],
        timeout_s=http["timeout_seconds"],
        max_retries=http["max_retries"],
        min_interval_ms=http["min_interval_ms"],
        max_response_bytes=http["max_response_bytes"],
        allowed_symbols=config["symbols"],
        historical_page_limit=config["kline_page_limit"],
    )
    kwargs.update(overrides)
    return pub.ReadOnlyPublicClient(**kwargs)


def utc_text_to_ms(value: str) -> int:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise hist.WindowError(f"invalid UTC timestamp in history config: {value!r}") from None
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise hist.WindowError(f"history timestamp is not UTC: {value!r}")
    return int(parsed.timestamp() * 1000)


def history_window_from_config(config: dict) -> hist.HistoryWindow:
    window = hist.validate_window(
        utc_text_to_ms(config["start_utc"]),
        utc_text_to_ms(config["end_utc_exclusive"]),
        config["interval_ms"],
    )
    count = hist.expected_count(window)
    if count != config["expected_bars_per_symbol"]:
        raise hist.WindowError("history config expected_bars_per_symbol is inconsistent with its window")
    if count * len(config["symbols"]) != config["expected_total_bars"]:
        raise hist.WindowError("history config expected_total_bars is inconsistent with its symbols/window")
    return window


def _summary_dict(window: hist.HistoryWindow, bars: list[dict], page_count: int,
                  errors: list[str] | None = None) -> dict:
    summary = hist.summarize_continuity(window, bars)
    return {
        "expected_count": summary.expected_count,
        "actual_count": summary.actual_count,
        "first_open_ms": summary.first_open_ms,
        "last_open_ms": summary.last_open_ms,
        "expected_first_open_ms": window.start_ms,
        "expected_last_open_ms": window.end_ms_exclusive - window.interval_ms,
        "gap_count": summary.gap_count,
        "duplicate_count": summary.duplicate_count,
        "page_count": page_count,
        "complete": summary.complete,
        "errors": list(errors or []),
    }


def _continuity_report(config: dict, window: hist.HistoryWindow,
                       bars_by_symbol: dict[str, list[dict]],
                       pages_by_symbol: dict[str, list[dict]],
                       errors: list[str] | None = None) -> dict:
    symbol_reports = {}
    for symbol in config["symbols"]:
        bars = bars_by_symbol.get(symbol, [])
        provisional = hist.summarize_continuity(window, bars)
        symbol_errors = list(errors or []) if not provisional.complete else []
        symbol_reports[symbol] = _summary_dict(
            window, bars, len(pages_by_symbol.get(symbol, [])), symbol_errors)
    actual_total = sum(item["actual_count"] for item in symbol_reports.values())
    complete = (actual_total == config["expected_total_bars"]
                and all(item["complete"] for item in symbol_reports.values())
                and not errors)
    return {
        "schema": artifacts.HISTORY_REPORT_SCHEMA,
        "schema_version": config["schema_version"],
        "dataset_id": artifacts.history_dataset_id(config),
        "state": "COMPLETE" if complete else "INCOMPLETE",
        "expected_total_bars": config["expected_total_bars"],
        "actual_total_bars": actual_total,
        "complete": complete,
        "symbols": symbol_reports,
        "errors": list(errors or []),
    }


def _receipt_range(progress: dict) -> tuple[int, int]:
    values = []
    values.extend(item["receipt_time_ms"] for item in progress["controls"].values())
    for entry in progress["symbols"].values():
        values.extend(page["receipt_time_ms"] for page in entry["pages"])
    if not values:
        raise artifacts.ArtifactError("cannot complete a dataset without receipt timestamps")
    return min(values), max(values)


def run_history(*, config: dict, output_root: str,
                client: pub.ReadOnlyPublicClient | None = None,
                client_factory=None) -> dict:
    """Descarga/reanuda el único dataset histórico autorizado por el config."""
    if client is not None and client_factory is not None:
        raise artifacts.ArtifactError("provide client or client_factory, not both")
    window = history_window_from_config(config)
    store = artifacts.HistoryDatasetStore(Path(output_root), config)
    complete_manifest = store.verified_complete_manifest(window)
    if complete_manifest is not None:
        return {
            "dataset_id": store.dataset_id,
            "manifest": complete_manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "relative_path": f"history/{store.dataset_id}",
            "idempotent": True,
        }

    progress = store.load_progress()
    if not store.progress_path.exists():
        store.write_progress(progress)
    bars_by_symbol: dict[str, list[dict]] = {symbol: [] for symbol in config["symbols"]}
    pages_by_symbol: dict[str, list[dict]] = {symbol: [] for symbol in config["symbols"]}

    try:
        store.recover_pending_page(progress, window)
        for symbol in config["symbols"]:
            pages, bars = store.verified_symbol_pages(progress, symbol, window)
            pages_by_symbol[symbol] = pages
            bars_by_symbol[symbol] = bars
        store.assert_exact_registered_pages(progress)
        if client is None:
            if client_factory is None:
                raise artifacts.ArtifactError(
                    "incomplete history dataset requires a public client factory")
            client = client_factory()

        server_body = store.read_verified_control(progress, "server_time.raw.json")
        if server_body is None:
            server_resp = client.get_server_time()
            server_time_ms = pub.parse_server_time_ms(server_resp.body)
            if server_time_ms < window.end_ms_exclusive:
                raise hist.WindowError("history end_ms_exclusive is not completely in the exchange past")
            store.record_control(
                progress, name="server_time.raw.json", body=server_resp.body,
                endpoint=server_resp.endpoint, path=server_resp.path, params=server_resp.params,
                http_status=server_resp.status, receipt_time_ms=server_resp.receipt_time_ms,
                rate_weight_headers=server_resp.rate_weight_headers)
        else:
            server_time_ms = pub.parse_server_time_ms(server_body)
            if server_time_ms < window.end_ms_exclusive:
                raise hist.WindowError("stored server time does not place the history window in the past")

        exchange_body = store.read_verified_control(progress, "exchange_info.raw.json")
        if exchange_body is None:
            exchange_resp = client.get_exchange_info()
            try:
                exchange_info = json.loads(exchange_resp.body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise pub.IncoherentPayloadError(f"invalid exchangeInfo JSON: {exc}") from None
            pub.assert_symbols_supported(exchange_info, config["symbols"])
            store.record_control(
                progress, name="exchange_info.raw.json", body=exchange_resp.body,
                endpoint=exchange_resp.endpoint, path=exchange_resp.path, params=exchange_resp.params,
                http_status=exchange_resp.status, receipt_time_ms=exchange_resp.receipt_time_ms,
                rate_weight_headers=exchange_resp.rate_weight_headers,
                record_count=len(exchange_info.get("symbols", [])))
        else:
            try:
                exchange_info = json.loads(exchange_body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise pub.IncoherentPayloadError(f"invalid stored exchangeInfo JSON: {exc}") from None
            pub.assert_symbols_supported(exchange_info, config["symbols"])

        for symbol in config["symbols"]:
            verified_pages = pages_by_symbol[symbol]
            bars = bars_by_symbol[symbol]
            cursor = (hist.next_start_after(bars[-1]["open_time"], window.interval_ms)
                      if bars else window.start_ms)
            while cursor < window.end_ms_exclusive:
                remaining = (window.end_ms_exclusive - cursor) // window.interval_ms
                request_limit = min(config["page_limit"], remaining)
                end_inclusive = window.end_ms_exclusive - 1
                response, rows = client.get_historical_klines(
                    symbol, config["interval"], cursor, end_inclusive, request_limit)
                page_bars = hist.validate_page(rows, window=window, expected_remaining=remaining)
                if len(page_bars) != request_limit:
                    raise hist.PageError(
                        f"unexpected page count for {symbol}: {len(page_bars)} != {request_limit}")
                if page_bars[0]["open_time"] != cursor:
                    raise hist.BoundaryError(
                        f"page for {symbol} does not start at requested cursor {cursor}")
                if bars:
                    hist.validate_boundary(bars[-1]["open_time"], page_bars[0]["open_time"],
                                           window.interval_ms)
                    hist.assert_progress(bars[-1]["open_time"], page_bars[-1]["open_time"])
                expected_params = {
                    "symbol": symbol,
                    "interval": config["interval"],
                    "startTime": cursor,
                    "endTime": end_inclusive,
                    "limit": request_limit,
                }
                if response.params != expected_params:
                    raise artifacts.ArtifactError(f"HTTP request metadata mismatch for {symbol}")
                metadata = store.record_page(
                    progress, symbol=symbol, sequence=len(verified_pages) + 1,
                    body=response.body, bars=page_bars, request=expected_params,
                    http_status=response.status, receipt_time_ms=response.receipt_time_ms,
                    rate_weight_headers=response.rate_weight_headers, window=window)
                verified_pages.append(metadata)
                bars.extend(page_bars)
                cursor = hist.next_start_after(page_bars[-1]["open_time"], window.interval_ms)

            summary = hist.summarize_continuity(window, bars)
            expected_pages = ((config["expected_bars_per_symbol"] + config["page_limit"] - 1)
                              // config["page_limit"])
            if not summary.complete or len(verified_pages) != expected_pages:
                raise hist.HistoryError(
                    f"final continuity/count mismatch for {symbol}: "
                    f"complete={summary.complete}, pages={len(verified_pages)}/{expected_pages}")

        report = _continuity_report(config, window, bars_by_symbol, pages_by_symbol)
        if not report["complete"]:
            raise hist.HistoryError("global continuity report is not complete")
        store.write_continuity_report(report)
        receipt_min, receipt_max = _receipt_range(progress)
        symbol_summaries = {}
        for symbol, summary in report["symbols"].items():
            symbol_summaries[symbol] = dict(summary)
            symbol_summaries[symbol]["page_sha256"] = [
                page["sha256"] for page in pages_by_symbol[symbol]
            ]
        manifest_header = {
            "config_version": config["schema_version"],
            "schema_version": config["schema_version"],
            "venue": config["venue"],
            "symbols": config["symbols"],
            "interval": config["interval"],
            "interval_ms": config["interval_ms"],
            "start_utc": config["start_utc"],
            "end_utc_exclusive": config["end_utc_exclusive"],
            "start_ms": window.start_ms,
            "end_ms_exclusive": window.end_ms_exclusive,
            "expected_total_bars": config["expected_total_bars"],
            "actual_total_bars": report["actual_total_bars"],
            "gap_count": sum(item["gap_count"] for item in report["symbols"].values()),
            "duplicate_count": sum(item["duplicate_count"] for item in report["symbols"].values()),
            "symbol_summaries": symbol_summaries,
            "receipt_time_min_ms": receipt_min,
            "receipt_time_max_ms": receipt_max,
            "relative_path": f"history/{store.dataset_id}",
            "public_only": True,
            "authentication_allowed": False,
        }
        store.write_complete_manifest(manifest_header, progress)
        manifest = store.verified_complete_manifest(window)
        if manifest is None:  # pragma: no cover - publication invariant
            raise artifacts.ArtifactError("COMPLETE manifest disappeared after publication")
        return {
            "dataset_id": store.dataset_id,
            "manifest": manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "relative_path": f"history/{store.dataset_id}",
            "idempotent": False,
        }
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        try:
            current = store.load_progress()
            for symbol in config["symbols"]:
                try:
                    pages, bars = store.verified_symbol_pages(current, symbol, window)
                    pages_by_symbol[symbol] = pages
                    bars_by_symbol[symbol] = bars
                except Exception:
                    pass
            store.write_continuity_report(
                _continuity_report(config, window, bars_by_symbol, pages_by_symbol, [error]))
        except Exception:
            pass
        raise


def run_probe(*, client: pub.ReadOnlyPublicClient, config: dict, output_root: str) -> dict:
    symbols = config["symbols"]
    interval = config["interval"]
    per_symbol = config["probe_closed_bars_per_symbol"]
    max_total = config["max_probe_total_bars"]

    server_time_resp = client.get_server_time()
    server_time_ms = pub.parse_server_time_ms(server_time_resp.body)

    exchange_resp = client.get_exchange_info()
    exchange_info = json.loads(exchange_resp.body.decode("utf-8"))
    pub.assert_symbols_supported(exchange_info, symbols)

    records = [
        artifacts.ArtifactRecord(
            name="server_time.raw.json", body=server_time_resp.body, endpoint="server_time",
            method="GET", path=server_time_resp.path, params=server_time_resp.params,
            http_status=server_time_resp.status, receipt_time_ms=server_time_resp.receipt_time_ms,
            rate_weight_headers=server_time_resp.rate_weight_headers),
        artifacts.ArtifactRecord(
            name="exchange_info.raw.json", body=exchange_resp.body, endpoint="exchange_info",
            method="GET", path=exchange_resp.path, params=exchange_resp.params,
            http_status=exchange_resp.status, receipt_time_ms=exchange_resp.receipt_time_ms,
            rate_weight_headers=exchange_resp.rate_weight_headers,
            record_count=len(exchange_info.get("symbols", []))),
    ]

    total_bars = 0
    for symbol in symbols:
        resp, bars = client.get_closed_klines(symbol, interval, per_symbol, server_time_ms)
        total_bars += len(bars)
        if total_bars > max_total:
            raise pub.IncoherentPayloadError(f"probe exceeded max_probe_total_bars {max_total}")
        records.append(artifacts.ArtifactRecord(
            name=f"klines/{symbol}_1m.raw.json", body=resp.body, endpoint="klines_1m",
            method="GET", path=resp.path, params=resp.params, http_status=resp.status,
            receipt_time_ms=resp.receipt_time_ms, rate_weight_headers=resp.rate_weight_headers,
            record_count=len(bars), first_open_time_ms=bars[0]["open_time"],
            last_open_time_ms=bars[-1]["open_time"]))

    run_id = artifacts.run_id_from_ms(server_time_resp.receipt_time_ms)
    header = {
        "generated_by": "b2data.cli probe",
        "track": config["track"], "gate": config["gate"], "slice": config["slice"],
        "venue": config["venue"], "public_only": config["public_only"],
        "config_version": config["schema_version"], "symbols": symbols, "interval": interval,
        "probe_closed_bars_per_symbol": per_symbol, "exchange_server_time_ms": server_time_ms,
        "total_bars": total_bars,
    }
    writer = artifacts.ProbeRunWriter(Path(output_root))
    manifest = writer.write(run_id, records, header)
    return {"run_id": run_id, "output_root": output_root, "manifest": manifest,
            "server_time_ms": server_time_ms, "total_bars": total_bars}


def _print_summary(result: dict) -> None:
    manifest = result["manifest"]
    run_id = result["run_id"]
    by_name = {art["name"]: art for art in manifest["artifacts"]}
    print(f"run_id            : {run_id}")
    print(f"symbols           : {', '.join(manifest['symbols'])}")
    print(f"interval          : {manifest['interval']}  closed_only: true")
    print(f"server_time_ms    : {result['server_time_ms']}")
    print(f"total_closed_bars : {result['total_bars']}")
    for symbol in manifest["symbols"]:
        art = by_name.get(f"klines/{symbol}_1m.raw.json")
        if art:
            print(f"  {symbol}: rows={art['record_count']} "
                  f"first_open={art['first_open_time_ms']} ({artifacts.iso_utc(art['first_open_time_ms'])}) "
                  f"last_open={art['last_open_time_ms']} ({artifacts.iso_utc(art['last_open_time_ms'])}) "
                  f"sha256={art['sha256'][:12]}")
    for name in ("server_time.raw.json", "exchange_info.raw.json"):
        art = by_name.get(name)
        if art:
            weight = art.get("rate_weight_headers") or {}
            weight_note = f"  weight={weight}" if weight else ""
            print(f"  {name}: sha256={art['sha256'][:12]}{weight_note}")
    print(f"local_path        : {result['output_root']}/{run_id}  (local, not versioned)")


def _print_history_summary(result: dict) -> None:
    manifest = result["manifest"]
    print(f"dataset_id        : {result['dataset_id']}")
    for symbol in manifest["symbols"]:
        item = manifest["symbol_summaries"][symbol]
        page_hashes = ",".join(value[:12] for value in item["page_sha256"])
        print(
            f"  {symbol}: pages={item['page_count']} rows={item['actual_count']} "
            f"first_open={item['first_open_ms']} ({artifacts.iso_utc(item['first_open_ms'])}) "
            f"last_open={item['last_open_ms']} ({artifacts.iso_utc(item['last_open_ms'])}) "
            f"gaps={item['gap_count']} duplicates={item['duplicate_count']} "
            f"page_sha256={page_hashes}")
    print(f"state             : {manifest['state']}")
    print(f"manifest_sha256   : {result['manifest_sha256'][:12]}")
    print(f"local_path        : {result['relative_path']}  (local, not versioned)")
    if result.get("idempotent"):
        print("resume             : COMPLETE verified locally; no network requests")


def _print_feeds_summary(result: dict) -> None:
    report = result["quality_report"]
    print(f"dataset_id        : {result['dataset_id']}")
    for feed in ("mark_price_klines", "index_price_klines", "funding_rate"):
        for symbol, item in report["feeds"][feed]["symbols"].items():
            print(
                f"  {feed}/{symbol}: pages={item['page_count']} rows={item['record_count']} "
                f"first={item['first_timestamp']} last={item['last_timestamp']} "
                f"duplicates={item['duplicates']} complete={str(item['complete']).lower()}")
    for feed in ("book_ticker", "premium_index"):
        count = sum(item["record_count"] for item in report["feeds"][feed]["symbols"].values())
        print(f"  {feed}: snapshots={count} complete={str(report['feeds'][feed]['complete']).lower()}")
    print(f"state             : {report['state']}")
    print(f"manifest_sha256   : {result['manifest_sha256'][:12]}")
    print(f"local_path        : {result['relative_path']}  (local, not versioned)")
    if result.get("idempotent"):
        print("resume             : COMPLETE verified locally; no network requests")


def reject_credential_args(argv: list[str]) -> None:
    lowered = " ".join(argv).lower()
    for token in _CREDENTIAL_TOKENS:
        if token in lowered:
            raise SystemExit("this CLI is public read-only: credentials/keys are not accepted")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="b2data.cli",
                                     description="B2 Binance USDS-M public read-only data acquisition")
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("probe", help="acquire one minimal public probe (server time, exchangeInfo, 5+5 klines)")
    probe.add_argument("--output-root", required=True,
                       help="local approved output root (LOCAL_DATA_AND_ARTIFACT_POLICY.md); not versioned")
    history = sub.add_parser("history", help="acquire/resume the fixed versioned B2.2 historical window")
    history.add_argument("--output-root", required=True,
                         help="local ignored output root; historical parameters cannot be overridden")
    public_feeds = sub.add_parser(
        "feeds", help="acquire/resume the fixed versioned B2.3a public REST feeds")
    public_feeds.add_argument(
        "--output-root", required=True,
        help="local ignored output root; feed parameters cannot be overridden")
    aggtrades = sub.add_parser(
        "aggtrades", help="B2.3b public aggTrades 180d archive (Data Vision): precheck/acquire/verify")
    aggtrades.add_argument("action", choices=("precheck", "acquire", "verify"))
    aggtrades.add_argument(
        "--output-root", required=True,
        help="local ignored aggTrades output root; parameters cannot be overridden")
    aggtrades.add_argument(
        "--b2-output-root", default=None,
        help="local B2 output root providing the verified 1m history authority")
    return parser


def _git_head_sha() -> str:
    import subprocess
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo_root()),
                            text=True, encoding="utf-8", capture_output=True, check=True)
    return result.stdout.strip()


def run_aggtrades(args) -> int:
    import shutil
    config, schema = aggt.load_config_and_schema()
    store = aggt.AggTradesStore(Path(args.output_root), config)
    b2_root = Path(args.b2_output_root) if args.b2_output_root else (
        repo_root() / "data/track_b/b2")
    if args.action == "precheck":
        store.output_root.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(store.output_root).free
        client = aggt.DataVisionClient(
            base_url=config["source"]["base_url"],
            user_agent=config["download"]["user_agent"],
            timeout_s=config["download"]["timeout_seconds"],
            max_retries=config["download"]["max_retries"],
            backoff_base_s=config["download"]["backoff_base_seconds"],
            backoff_cap_s=config["download"]["backoff_cap_seconds"])
        report = aggt.source_precheck(config, client, free)
        print(f"aggtrades precheck: compressed={report['compressed_bytes']} "
              f"required={report['required_bytes']} free={report['free_bytes']} "
              f"sufficient={str(report['sufficient']).lower()} "
              f"deficit={report['deficit_bytes']}")
        return 0 if report["sufficient"] else 1
    if args.action == "acquire":
        store.output_root.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(store.output_root).free
        client = aggt.DataVisionClient(
            base_url=config["source"]["base_url"],
            user_agent=config["download"]["user_agent"],
            timeout_s=config["download"]["timeout_seconds"],
            max_retries=config["download"]["max_retries"],
            backoff_base_s=config["download"]["backoff_base_seconds"],
            backoff_cap_s=config["download"]["backoff_cap_seconds"])
        report = aggt.source_precheck(config, client, free)
        if not report["sufficient"]:
            print(f"aggtrades acquire refused: insufficient disk, deficit={report['deficit_bytes']} bytes",
                  file=sys.stderr)
            return 1
        checksums = aggt.download_all(config, store, client)
        per_symbol, records = aggt.aggregate_from_archives(config, store, checksums)
        reference, history_sha = aggt.load_history_reference(config, b2_output_root=b2_root)
        result = aggt.build_dataset(
            config=config, schema=schema, store=store, per_symbol=per_symbol,
            records=records, reference=reference, checksums=checksums,
            execution_commit_sha=_git_head_sha(), history_manifest_sha256=history_sha)
        print(f"aggtrades dataset_id={result['dataset_id']} "
              f"manifest_sha256={result['manifest_sha256']}")
        return 0
    checksums = aggt.checksums_from_disk(config, store)
    reference, _ = aggt.load_history_reference(config, b2_output_root=b2_root)
    result = aggt.verify_dataset(config=config, schema=schema, store=store,
                                 reference=reference, checksums=checksums)
    print(f"aggtrades verify OK dataset_id={result['dataset_id']} "
          f"manifest_sha256={result['manifest_sha256']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    reject_credential_args(argv)
    args = build_parser().parse_args(argv)
    if args.command == "probe":
        config, _ = load_config_and_schema()
        client = build_client(config)
        result = run_probe(client=client, config=config, output_root=args.output_root)
        _print_summary(result)
        return 0
    if args.command == "history":
        base_config, _ = load_config_and_schema()
        history_config, _ = load_history_config_and_schema()
        try:
            result = run_history(
                config=history_config, output_root=args.output_root,
                client_factory=lambda: build_history_client(base_config, history_config))
        except (artifacts.ArtifactError, hist.HistoryError,
                pub.PublicRequestError, OSError, ValueError) as exc:
            print(f"history acquisition failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        _print_history_summary(result)
        return 0
    if args.command == "feeds":
        try:
            feeds_config, _ = feeds.load_config_and_schema()
            result = feeds.run_public_feeds(
                config=feeds_config, output_root=args.output_root,
                client_factory=lambda: build_feeds_client(feeds_config))
        except (artifacts.ArtifactError, feeds.PublicFeedsError, hist.HistoryError,
                pub.PublicRequestError, OSError, ValueError) as exc:
            print(f"public feeds acquisition failed: {type(exc).__name__}: {exc}",
                  file=sys.stderr)
            return 1
        _print_feeds_summary(result)
        return 0
    if args.command == "aggtrades":
        try:
            return run_aggtrades(args)
        except (aggt.AggTradesError, artifacts.ArtifactError, OSError, ValueError) as exc:
            print(f"aggtrades {args.action} failed: {type(exc).__name__}: {exc}",
                  file=sys.stderr)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
