"""CLI B11-A: pre-registro inmutable y campaña TRAIN (mandato USER 2026-07-23).

Fases:
- ``register``: crea el registry con los 18 trials PLANNED; no ejecuta nada.
- ``campaign``: ejecuta los trials registrados sobre TRAIN, en orden, con la
  stop condition congelada; escribe el resultado en la raíz externa b11_a.

Verificaciones duras: hash del manifest B10 exacto; los artefactos B10
(manifest y registry) no cambian durante la campaña; sellados intactos.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from b11alpha import config as cfg

REPO = Path(__file__).resolve().parents[1]
REGISTRY_REPO_PATH = REPO / "docs/gates/b11/evidence/B11_A_TRIAL_REGISTRY.jsonl"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _b10_artifact_hashes(b10_root: Path) -> dict:
    out = {}
    for rel in ("dataset/manifest.json", "campaign/trial_registry.jsonl",
                "campaign/campaign_result_2026-07-23.json"):
        p = b10_root / rel
        if p.is_file():
            out[rel] = _sha(p)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b11alpha.cli")
    parser.add_argument("--phase", choices=["register", "campaign"], required=True)
    parser.add_argument("--run-date", default="2026-07-23")
    args = parser.parse_args(argv)

    bundle_cfg = cfg.load_all()
    b11, runtime = bundle_cfg["b11"], bundle_cfg["runtime"]
    b10_root = bundle_cfg["b10_root"]
    out_root = cfg.b11_output_root(b10_root)
    print(f"identidad dataset verificada: {bundle_cfg['identity']}", flush=True)

    from b11alpha import campaign as camp

    if args.phase == "register":
        registry = camp.B11TrialRegistry(REGISTRY_REPO_PATH, b11)
        for spec in camp.build_trial_specs(b11):
            trial_id = registry.register(spec, args.run_date)
            print(f"PLANNED {trial_id}", flush=True)
        planned = [r for r in registry.records if r.get("phase") == "PLANNED"]
        print(f"registro previo inmutable: {len(planned)} trials en {REGISTRY_REPO_PATH}", flush=True)
        return 0

    before = _b10_artifact_hashes(b10_root)

    from b10alpha import dataset as ds
    from b10alpha import features as ft
    print("B11-A cargando panel TRAIN B10 (hashes verificados, sellados intactos)...", flush=True)
    bundle = ds.load_train_panel()
    print(f"dataset_id={bundle['dataset_id']} symbols={len(bundle['symbols'])} "
          f"bars={bundle['opens'].size}", flush=True)
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    print("features causales listas; ejecutando campaña B11-A...", flush=True)

    result = camp.run_campaign(mats, active, F, runtime, b11,
                               registry_path=REGISTRY_REPO_PATH,
                               output_dir=out_root / "campaign",
                               run_date=args.run_date)

    after = _b10_artifact_hashes(b10_root)
    result["b10_artifacts_unmodified"] = (before == after)
    result["dataset"] = {
        "dataset_id": bundle["dataset_id"],
        "manifest_sha256": bundle_cfg["identity"]["manifest_sha256"],
        "economic_split": "TRAIN",
        "sealed_splits_intact": True,
    }
    result["safety"] = {
        "exchange_orders": 0, "authenticated_requests": 0, "real_money_used": False,
        "demo_signals_used": False, "shadow_used": False, "downloads_performed": 0,
        "maker_scenarios_used": False,
        "validation_consumed": False, "test_consumed": False, "oos_consumed": False,
    }
    if not result["b10_artifacts_unmodified"]:
        raise RuntimeError(f"artefactos B10 modificados durante la campaña: {before} != {after}")

    out = out_root / "campaign" / f"b11_a_campaign_result_{args.run_date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    print("=" * 68, flush=True)
    print(f"B11-A STATE: {result['state']}  ejecutados={result['n_trials_executed']}"
          f"/{result['n_trials_planned']}  early_stop={result['early_stopped']}", flush=True)
    if result["eligible_candidates"]:
        print(f"CANDIDATOS ELEGIBLES: {result['eligible_candidates']}", flush=True)
    print(f"artefactos: {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
