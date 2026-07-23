"""CLI B10: construir dataset y ejecutar la campaña TRAIN (una sola vez)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from b10alpha import dataset as ds
from b10alpha import download as dl
from b10alpha import features as ft


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b10alpha.cli")
    parser.add_argument("--phase", choices=["build-dataset", "campaign"], required=True)
    parser.add_argument("--run-date", default="2026-07-23")
    args = parser.parse_args(argv)
    if args.phase == "build-dataset":
        manifest = ds.build_dataset()
        print(json.dumps({k: manifest[k] for k in ("dataset_id", "state")}, indent=1))
        return 0

    from b10alpha import campaign as camp
    config = dl.load_config()
    root = dl.data_root(config)
    print("B10 cargando panel TRAIN (hashes verificados)...", flush=True)
    bundle = ds.load_train_panel()
    print(f"dataset_id={bundle['dataset_id']} symbols={len(bundle['symbols'])} bars={bundle['opens'].size}", flush=True)
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    print(f"universo activo medio por barra: {active.sum(axis=1).mean():.2f}", flush=True)
    F = ft.compute_features(bundle, mats, active)
    print("features listas; ejecutando campaña...", flush=True)
    result = camp.run_campaign(bundle, mats, active, F, config,
                               registry_path=root / "campaign" / "trial_registry.jsonl",
                               run_date=args.run_date)
    out = root / "campaign" / f"campaign_result_{args.run_date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    print("=" * 68, flush=True)
    print(f"B10 STATE: {result['state']}  trials={result['n_trials']}  PBO={result['pbo']}", flush=True)
    if result["selected_candidate"]:
        print(f"SELECTED: {result['selected_candidate']}", flush=True)
    print(f"artefactos: {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
