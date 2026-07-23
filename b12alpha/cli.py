"""CLI B12: registro previo y ejecución secuencial de experimentos TRAIN.

Fases:
- ``register-stage1``: registra los 12 experimentos de falsificación (PLANNED).
- ``run``: ejecuta los experimentos PLANNED aún sin COMPLETE, en orden.
- ``benchmarks``: ejecuta los benchmarks congelados.

La etapa 2 se registra vía ``--specs <archivo.json>`` (lista de specs) y
después se ejecuta con ``run``; cada spec queda congelado en el registry antes
de su ejecución. Verifica identidad del dataset y no-modificación de B10.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from b12alpha import config as cfg

REPO = Path(__file__).resolve().parents[1]


def _b10_hashes(b10_root: Path) -> dict:
    out = {}
    for rel in ("dataset/manifest.json", "campaign/trial_registry.jsonl"):
        p = b10_root / rel
        if p.is_file():
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b12alpha.cli")
    parser.add_argument("--phase", choices=["register-stage1", "register", "run", "benchmarks"],
                        required=True)
    parser.add_argument("--specs", default=None, help="JSON con lista de specs (register)")
    parser.add_argument("--run-date", default="2026-07-23")
    args = parser.parse_args(argv)

    bundle_cfg = cfg.load_all()
    b12, runtime = bundle_cfg["b12"], bundle_cfg["runtime"]
    b10_root = bundle_cfg["b10_root"]
    print(f"identidad dataset verificada: {bundle_cfg['identity']}", flush=True)

    from b12alpha import campaign as camp

    registry = camp.B12Registry(camp.REGISTRY_PATH, b12)

    if args.phase == "register-stage1":
        for spec in camp.stage1_specs():
            print(f"PLANNED {registry.register(spec, args.run_date)}", flush=True)
        print(f"registro previo etapa 1: {len(registry._planned())} experimentos", flush=True)
        return 0

    if args.phase == "register":
        specs = json.loads(Path(args.specs).read_text(encoding="utf-8"))
        for spec in specs:
            print(f"PLANNED {registry.register(spec, args.run_date)}", flush=True)
        return 0

    before = _b10_hashes(b10_root)
    from b10alpha import dataset as ds
    from b10alpha import features as ft
    from b12alpha import signals as sg
    print("cargando panel TRAIN B10 (hashes verificados, sellados intactos)...", flush=True)
    bundle = ds.load_train_panel()
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    print("features B10 listas; construyendo señales B12...", flush=True)
    sig = sg.build_signals(mats, F, active)

    out_root = cfg.b12_output_root(b10_root)
    if args.phase == "benchmarks":
        bench = camp.run_benchmarks(sig, mats, active, runtime, b12)
        out = out_root / "campaign" / "benchmarks.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(bench, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"benchmarks: {out}", flush=True)
        return 0

    pending = []
    complete_ids = {r["experiment_id"] for r in registry.records
                    if r.get("phase") == "COMPLETE"}
    for rec in registry.records:
        if rec.get("phase") == "PLANNED" and rec["experiment_id"] not in complete_ids:
            pending.append(rec["spec"])
    print(f"experimentos pendientes: {len(pending)}", flush=True)
    results = camp.run_experiments(pending, sig, mats, active, runtime, b12, registry,
                                   run_date=args.run_date,
                                   output_dir=out_root / "campaign")
    after = _b10_hashes(b10_root)
    if before != after:
        raise RuntimeError(f"artefactos B10 modificados durante la campaña: {before} != {after}")
    print(f"b10_artifacts_unmodified=True; ejecutados ahora: {len(results)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
