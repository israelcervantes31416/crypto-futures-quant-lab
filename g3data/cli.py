"""CLI G3 — operación reproducible de la fundación de datos.

Uso (desde la raíz del repo):
  python -m g3data.cli inventory
  python -m g3data.cli preflight
  python -m g3data.cli fetch-all [--cutoff 2026-07-15T08:00:00Z] [--yes]
  python -m g3data.cli fetch --dataset bars --symbol BTCUSDT --interval 4h --yes
  python -m g3data.cli verify
  python -m g3data.cli lineage
  python -m g3data.cli coverage --run <run_id>
  python -m g3data.cli status --run <run_id>
  python -m g3data.cli reproduce --run <run_id>
  python -m g3data.cli netsmoke --yes   (opt-in, red)

Ningún comando descarga sin `--yes` explícito. Sin secretos. Sin trading.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .canonical import atomic_write_text
from .config import load_config
from .lineage import reconcile
from .pathsafe import relative_posix, resolve_under, safe_join
from .rawstore import RawStore, snapshot_ref_dict
from .runmanifest import RunManifest
from .timeutil import deterministic_cutoff, iso_utc, parse_iso_utc, utc_now_ms

DATASET_CHOICES = ("bars", "funding", "specs", "fees", "l1", "okx-mapping")


def _print(obj) -> None:
    print(json.dumps(obj, indent=1, ensure_ascii=False, default=str))


def _confirm_plan(cfg, cutoff_ms: int, datasets, args) -> bool:
    plan = {
        "active_venue": cfg.active_venue,
        "symbols": list(cfg.symbols),
        "intervals": list(cfg.intervals),
        "datasets": list(datasets),
        "data_cutoff_utc": iso_utc(cutoff_ms),
        "destination": str(cfg.data_root_path),
    }
    _print({"plan": plan})
    if not args.yes:
        print("ABORTADO: añade --yes para ejecutar la descarga (sin --yes no se descarga nada).")
        return False
    return True


def cmd_inventory(args) -> int:
    cfg = load_config(args.config)
    inventory = {
        "authorized_datasets": [
            {"dataset": "bars", "symbols": list(cfg.symbols), "intervals": list(cfg.intervals)},
            {"dataset": "funding_settlement", "symbols": list(cfg.symbols)},
            {"dataset": "instrument_specs+listing_evidence", "symbols": list(cfg.symbols)},
            {"dataset": "fee_page_snapshot", "scope": "venue"},
            {"dataset": "l1_sample+trades_sample", "symbols": list(cfg.symbols),
             "policy": cfg.l1_sample_policy},
            {"dataset": "okx_mapping_evidence(specs+samples)", "scope": "fallback"},
        ],
        "active_venue": cfg.active_venue,
        "prohibited": "señales, backtests, P&L, testnet, endpoints privados, secretos",
    }
    _print(inventory)
    return 0


def cmd_preflight(args) -> int:
    from .acquire import G3Acquisition
    cfg = load_config(args.config)
    acq = G3Acquisition(cfg)
    report = acq.preflight()
    _print(report)
    return 0 if report["ok"] else 1


def _resolve_cutoff(args, cfg) -> int:
    if args.cutoff:
        return parse_iso_utc(args.cutoff)
    return deterministic_cutoff(utc_now_ms(), "4h", cfg.publication_latency_ms)


def cmd_fetch_all(args) -> int:
    from .acquire import G3Acquisition
    cfg = load_config(args.config)
    acq = G3Acquisition(cfg)
    cutoff = _resolve_cutoff(args, cfg)
    if not _confirm_plan(cfg, cutoff, ["bars", "funding", "specs", "fees", "l1", "okx-mapping"], args):
        return 2
    pre = acq.preflight()
    if not pre["ok"]:
        _print({"preflight": pre})
        return 1
    run, run_data = acq.start_run(cutoff)
    bars, funding = {}, {}
    try:
        listing = acq.acquire_binance_specs_and_listing(run)
        fees = acq.acquire_binance_fees(run)
        for symbol in cfg.symbols:
            for interval in cfg.intervals:
                bars[(symbol, interval)] = acq.acquire_binance_klines(run, symbol, interval, cutoff)
            funding[symbol] = acq.acquire_binance_funding(run, symbol, cutoff)
        l1 = acq.acquire_binance_l1_sample(run)
        okx_map = acq.acquire_okx_mapping_evidence(run)
        qc = acq.quality_and_coverage(run, bars, funding, listing, cutoff)
        lineage_report = reconcile(cfg.data_root_path)
        status = "COMPLETED" if qc["ok"] and lineage_report["ok"] else "COMPLETED_WITH_FINDINGS"
        run.finish(status)
        out_dir = cfg.data_root_path / "runs" / run.run_id
        atomic_write_text(out_dir / "quality_coverage_report.json",
                          json.dumps(qc, sort_keys=True, indent=1) + "\n", encoding="ascii")
        atomic_write_text(out_dir / "lineage_report.json",
                          json.dumps(lineage_report, sort_keys=True, indent=1) + "\n", encoding="ascii")
        _print({"run_id": run.run_id, "cutoff": iso_utc(cutoff), "status": status,
                "listing": listing, "fees": fees, "l1": l1, "okx_mapping": okx_map,
                "quality_ok": qc["ok"], "lineage_ok": lineage_report["ok"],
                "logical_summary_hash": run.logical_summary_hash()})
        return 0
    except Exception as exc:
        run.add_warning(f"run-error: {type(exc).__name__}: {exc}")
        run.finish("BLOCKED_INCOMPLETE_ACQUISITION")
        _print({"run_id": run.run_id, "status": "BLOCKED_INCOMPLETE_ACQUISITION",
                "error": f"{type(exc).__name__}: {exc}",
                "resume": f"python -m g3data.cli fetch-all --cutoff {iso_utc(cutoff)} --yes"})
        return 1


def cmd_verify(args) -> int:
    cfg = load_config(args.config)
    store = RawStore(cfg.data_root_path)
    count, errors = store.verify_all()
    _print({"raw_snapshots": count, "errors": errors, "ok": not errors})
    return 0 if not errors else 1


def cmd_lineage(args) -> int:
    cfg = load_config(args.config)
    report = reconcile(cfg.data_root_path)
    _print(report)
    return 0 if report["ok"] else 1


def cmd_status(args) -> int:
    cfg = load_config(args.config)
    manifest = RunManifest(cfg.data_root_path, args.run)
    data = manifest.load()
    _print({"run_id": data["run_id"], "status": data["status"],
            "cutoff": data["data_cutoff_utc_iso"], "snapshots": len(data["snapshots"]),
            "normalized": len(data["normalized_artifacts"]),
            "warnings": data["warnings"],
            "logical_summary_hash": manifest.logical_summary_hash()})
    return 0


def cmd_coverage(args) -> int:
    cfg = load_config(args.config)
    path = safe_join(cfg.data_root_path, "runs", args.run) / "quality_coverage_report.json"
    _print(json.loads(path.read_text(encoding="ascii")))
    return 0


def cmd_reproduce(args) -> int:
    """Verifica que el estado local reproduce el manifest de la corrida (hashes)."""
    cfg = load_config(args.config)
    manifest = RunManifest(cfg.data_root_path, args.run)
    data = manifest.load()
    store = RawStore(cfg.data_root_path)
    errors = []
    by_id = {m["snapshot_id"]: m for m in store.iter_manifests()}
    for snap in data["snapshots"]:
        m = by_id.get(snap["snapshot_id"])
        if m is None:
            errors.append(f"missing snapshot {snap['snapshot_id']}")
        elif m["source_byte_hash"] != snap["source_byte_hash"]:
            errors.append(f"hash drift {snap['snapshot_id']}")
        else:
            errors.extend(store.verify_snapshot(m))
            expected_ref = snapshot_ref_dict(store.ref_from_manifest(m))
            if snap != expected_ref:
                errors.append(f"snapshot reference drift {snap['snapshot_id']}")
            try:
                payload = resolve_under(cfg.data_root_path, snap["payload_path"])
                manifest_path = resolve_under(cfg.data_root_path, snap["manifest_path"])
                sdir = store.snapshot_dir(m["venue"], m["dataset_type"],
                                          m["symbol"], m["snapshot_id"])
                if payload != (sdir / m["payload_name"]).resolve():
                    errors.append(f"payload path drift {snap['snapshot_id']}")
                if manifest_path != (sdir / "snapshot_manifest.json").resolve():
                    errors.append(f"manifest path drift {snap['snapshot_id']}")
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(f"unsafe snapshot reference {snap.get('snapshot_id')}: {exc}")
    from .canonical import sha256_file, normalized_logical_hash, read_jsonl
    for art in data["normalized_artifacts"]:
        try:
            p = resolve_under(cfg.data_root_path, art["path"])
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"unsafe normalized reference: {exc}")
            continue
        if not p.exists():
            errors.append(f"missing normalized {p}")
            continue
        mpath = p.with_suffix(".manifest.json")
        if not mpath.exists():
            errors.append(f"missing normalized manifest {mpath}")
        else:
            ondisk = json.loads(mpath.read_text(encoding="ascii"))
            if ondisk != art:
                errors.append(f"normalized manifest drift {mpath}")
        if sha256_file(p) != art["artifact_byte_hash"]:
            errors.append(f"artifact hash drift {p}")
        if normalized_logical_hash(read_jsonl(p)) != art["normalized_logical_hash"]:
            errors.append(f"logical hash drift {p}")
    _print({"run_id": args.run, "reproducible": not errors, "errors": errors,
            "logical_summary_hash": manifest.logical_summary_hash()})
    return 0 if not errors else 1


def _portable_path(data_root: Path, value: str) -> str:
    candidate = Path(value)
    if candidate.is_absolute():
        return relative_posix(data_root, candidate)
    resolved = resolve_under(data_root, value)
    return relative_posix(data_root, resolved)


def cmd_migrate_manifest_paths(args) -> int:
    """Migra manifests G3 heredados de rutas absolutas a POSIX relativas seguras."""
    if not args.yes:
        print("ABORTADO: la migración local modifica manifests; añade --yes explícito.")
        return 2
    cfg = load_config(args.config)
    targets = sorted((cfg.data_root_path / "normalized").rglob("*.manifest.json"))
    targets += sorted((cfg.data_root_path / "runs").rglob("run_manifest.json"))
    changed = 0
    for path in targets:
        payload = json.loads(path.read_text(encoding="ascii"))
        records = [payload]
        if path.name == "run_manifest.json":
            records.extend(payload.get("snapshots", []))
            records.extend(payload.get("normalized_artifacts", []))
        dirty = False
        for record in records:
            for field in ("path", "payload_path", "manifest_path"):
                if field in record:
                    portable = _portable_path(cfg.data_root_path, record[field])
                    if portable != record[field]:
                        record[field] = portable
                        dirty = True
        if dirty:
            atomic_write_text(path, json.dumps(payload, sort_keys=True, indent=1,
                                               ensure_ascii=True) + "\n", encoding="ascii")
            changed += 1
    _print({"manifests_scanned": len(targets), "manifests_migrated": changed, "ok": True})
    return 0


def cmd_netsmoke(args) -> int:
    """Smoke de red opt-in: 1 request pública mínima por venue, read-only."""
    if not args.yes:
        print("ABORTADO: netsmoke usa red; añade --yes explícito.")
        return 2
    from .httpclient import ReadOnlyHttpClient
    from .venues.binance import BinanceUsdmAdapter
    from .venues.okx import OkxSwapAdapter
    http = ReadOnlyHttpClient()
    b = BinanceUsdmAdapter(http)
    resp, _ = b.fetch_book_ticker("BTCUSDT")
    o = OkxSwapAdapter(http)
    resp2, _ = o.fetch_instruments("BTC-USDT-SWAP")
    _print({"binance_status": resp.status, "okx_status": resp2.status, "ok": True})
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="g3data", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=None,
                        help="ruta a configs/g3/g3_acquisition_config.json")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inventory").set_defaults(func=cmd_inventory)
    sub.add_parser("preflight").set_defaults(func=cmd_preflight)
    p = sub.add_parser("fetch-all")
    p.add_argument("--cutoff", help="ISO UTC; por defecto: último cierre 4h finalizado")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_fetch_all)
    sub.add_parser("verify").set_defaults(func=cmd_verify)
    sub.add_parser("lineage").set_defaults(func=cmd_lineage)
    p = sub.add_parser("status"); p.add_argument("--run", required=True); p.set_defaults(func=cmd_status)
    p = sub.add_parser("coverage"); p.add_argument("--run", required=True); p.set_defaults(func=cmd_coverage)
    p = sub.add_parser("reproduce"); p.add_argument("--run", required=True); p.set_defaults(func=cmd_reproduce)
    p = sub.add_parser("migrate-manifest-paths"); p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_migrate_manifest_paths)
    p = sub.add_parser("netsmoke"); p.add_argument("--yes", action="store_true"); p.set_defaults(func=cmd_netsmoke)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
