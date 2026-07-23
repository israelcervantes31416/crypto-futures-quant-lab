"""Run the B9 TRAIN campaign end-to-end and persist results (data/ is gitignored).

    python -m b9alpha.cli --run-date 2026-07-22

Loads the verified TRAIN dataset once, builds causal features/targets/regimes,
runs the bounded trial campaign, evaluates the gate and writes the full result +
immutable trial registry under data/track_b/b9/campaign/. No VALIDATION/TEST/OOS,
no orders, no real money.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from b9alpha import campaign as camp
from b9alpha import dataset as ds
from b9alpha import features as ft
from b9alpha import models as md
from b9alpha import target as tg


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b9alpha.cli")
    parser.add_argument("--run-date", default="2026-07-22")
    parser.add_argument("--output-root", default=None)
    args = parser.parse_args(argv)

    base = ds.repo_root()
    config = ds.load_config(base)
    print("B9 loading verified TRAIN dataset ...", flush=True)
    bundle = ds.load_train(config, root=base)
    manifest = ds.derived_manifest(bundle)
    print(f"derived_dataset_id={manifest['derived_dataset_id']}", flush=True)

    feats = ft.build_features(bundle)
    targets = {s: tg.build_targets(bundle["data"][s], config) for s in bundle["data"]}
    regimes = {s: md.detect_regime(feats[s]) for s in bundle["data"]}
    for s in bundle["data"]:
        dist = tg.class_distribution(targets[s]["label"], targets[s]["eligible"])
        print(f"{s} label dist long/short/flat = {dist['long']}/{dist['short']}/{dist['flat']} "
              f"(eligible={dist['eligible']}, barrier={targets[s]['cost_barrier']*1e4:.1f}bps)", flush=True)

    print("B9 running bounded TRAIN campaign ...", flush=True)
    result = camp.run_campaign(bundle, feats, targets, regimes, run_date=args.run_date)

    out_root = Path(args.output_root) if args.output_root else (base / "data/track_b/b9/campaign")
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / f"derived_dataset_manifest_{args.run_date}.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    (out_root / f"campaign_result_{args.run_date}.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8")
    (out_root / f"trial_registry_{args.run_date}.json").write_text(
        json.dumps(result["trials"], indent=2, default=str), encoding="utf-8")

    print("=" * 68, flush=True)
    print(f"B9 STATE: {result['state']}", flush=True)
    print(f"trials: {result['n_trials']} {result['n_trials_by_family']}  PBO={result['pbo']}", flush=True)
    passers = [e for e in result["evaluated"] if e["gate_passes"]]
    print(f"gate passers: {len(passers)}", flush=True)
    if result["selected_candidate"]:
        print(f"SELECTED: {result['selected_candidate']['trial_id']}", flush=True)
    print(f"artifacts: {out_root}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
