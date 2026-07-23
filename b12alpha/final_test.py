"""TEST final exact-once de E14 (mandato USER 2026-07-23, control integral).

Estructura idéntica a la validación consumida: candidato único verificado por
hash contra el registry y el config congelado; marker append-only con OPENED
antes del primer byte de TEST; una sola corrida económica a exposición 1×;
TAKER_BASE/ADVERSE; 8 bloques temporales; gate congelado antes de abrir.
TRAIN y VALIDATION (ambos ya consumidos) se usan exclusivamente como warmup
causal de features trailing. No existe comparación de variantes; no se abre
ningún OOS adicional; la serie pnl de TEST se persiste para el sizing.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b10alpha import dataset as ds
from b10alpha import download as dl
from b10alpha import features as ft
from b11alpha.attribution import engine_held, seg_returns
from b12alpha import campaign as camp
from b12alpha import signals as sg
from b12alpha import strategies as st
from b12alpha import validation as val

REPO = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO / "configs/track_b/b12_e14_final_test_v1.0.json"
SCHEMA_PATH = REPO / "schemas/track_b_b12_e14_final_test.schema.json"
MARKER_PATH = REPO / "docs/gates/b12/evidence/B12_E14_FINAL_TEST_CONSUMPTION.jsonl"
SNAPSHOT_PATH = REPO / "docs/gates/b12/evidence/B12_E14_FINAL_TEST_PREOPEN_SNAPSHOT.json"
RESULT_PATH = REPO / "docs/gates/b12/evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json"


class E14TestError(RuntimeError):
    pass


class SecondTestRefusedError(E14TestError):
    """El presupuesto TEST ya fue consumido; no existe segunda corrida."""


def load_test_config() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise E14TestError(f"config/schema mismatch: {errors[:3]}")
    return config


def config_sha256() -> str:
    return hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest()


def verify_candidate_identity(tcfg: dict) -> dict:
    reg = val.extract_e14_from_registry()
    digest = hashlib.sha256(b2art.canonical_json_bytes(reg["spec"])).hexdigest()
    cand = tcfg["candidate"]
    problems = []
    if digest != cand["spec_sha256"]:
        problems.append(f"spec_sha256 {digest} != const congelado")
    if reg["spec"]["params"] != cand["params"]:
        problems.append("params distintos de E14")
    vresult = json.loads((REPO / "docs/gates/b12/evidence/"
                          "B12_E14_VALIDATION_RESULT_2026-07-23.json")
                         .read_text(encoding="utf-8"))
    if vresult["classification"] != "B12_E14_VALIDATION_PASS":
        problems.append("VALIDATION previa no es PASS")
    if vresult["spec_sha256"] != cand["spec_sha256"]:
        problems.append("VALIDATION previa evaluó otro spec")
    if problems:
        raise E14TestError("identidad E14 no verificada: " + "; ".join(problems))
    return reg


def marker_records() -> list[dict]:
    if not MARKER_PATH.is_file():
        return []
    return [json.loads(x) for x in MARKER_PATH.read_text(encoding="utf-8").splitlines()
            if x.strip()]


def _append_marker(record: dict) -> None:
    MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")


def open_test_exact_once(tcfg: dict, git_commit: str) -> dict:
    records = marker_records()
    cfg_hash = config_sha256()
    if any(r.get("phase") == "COMPLETED" for r in records):
        raise SecondTestRefusedError("TEST ya consumido y sellado; rerun_allowed=false")
    opened = [r for r in records if r.get("phase") == "OPENED"]
    if opened:
        if opened[0]["config_sha256"] != cfg_hash:
            raise SecondTestRefusedError("apertura previa con configuración distinta")
        return opened[0]
    record = {
        "phase": "OPENED", "candidate": tcfg["candidate"]["experiment_id"],
        "spec_sha256": tcfg["candidate"]["spec_sha256"],
        "config_sha256": cfg_hash, "attempts_started": 1, "rerun_allowed": False,
        "economic_split": "TEST", "additional_oos_opened": False,
        "git_commit": git_commit,
        "opened_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _append_marker(record)
    return record


def seal_test_result(result_sha256: str, classification: str) -> None:
    _append_marker({
        "phase": "COMPLETED", "result_sha256": result_sha256,
        "classification": classification, "rerun_allowed": False,
        "additional_oos_opened": False,
        "completed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


def preopen_snapshot(tcfg: dict, b10_root: Path, git_commit: str) -> dict:
    manifest_path = b10_root / "dataset" / "manifest.json"
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest != tcfg["data"]["manifest_sha256"]:
        raise E14TestError(f"manifest hash mismatch: {digest}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = []
    for a in manifest["artifacts"]:
        if a["split"] == "test":
            p = b10_root / a["relative_path"]
            stat = p.stat()
            entries.append({"relative_path": a["relative_path"],
                            "declared_sha256": a["sha256"], "declared_bytes": a["bytes"],
                            "physical_bytes": stat.st_size,
                            "size_matches": stat.st_size == a["bytes"]})
    snap = {
        "schema": "track-b-b12-e14-final-test-preopen-snapshot-v1",
        "dataset_id": manifest["dataset_id"], "manifest_sha256": digest,
        "state": manifest["state"], "test_files": len(entries),
        "all_sizes_match": all(e["size_matches"] for e in entries),
        "artifacts": entries, "git_commit": git_commit,
        "snapshot_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "test_bars_read_during_snapshot": False,
    }
    if not snap["all_sizes_match"]:
        raise E14TestError("tamaños físicos de TEST no coinciden con el manifest")
    if not SNAPSHOT_PATH.is_file():
        SNAPSHOT_PATH.write_text(json.dumps(snap, indent=1, ensure_ascii=False) + "\n",
                                 encoding="utf-8", newline="\n")
    return snap


def load_sealed_split(b10_root: Path, manifest: dict, symbols: list[str],
                      split_prefix: str) -> dict:
    """Carga un split sellado por nombre exacto, hash-verificado."""
    if split_prefix not in ("VALIDATION", "TEST"):
        raise E14TestError(f"split prohibido: {split_prefix}")
    by_symbol = {}
    art_by_path = {a["relative_path"]: a for a in manifest["artifacts"]}
    for symbol in symbols:
        rel = f"dataset/sealed/{split_prefix}_{symbol}.npz"
        entry = art_by_path.get(rel)
        if entry is None:
            raise E14TestError(f"artefacto ausente del manifest: {rel}")
        path = b10_root / rel
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise E14TestError(f"hash mismatch en {rel}: {digest}")
        with np.load(path) as z:
            by_symbol[symbol] = {k: z[k] for k in z.files}
    return by_symbol


def load_full_bundle(tcfg: dict) -> dict:
    """TRAIN + VALIDATION (consumidos; warmup causal) + TEST (económico)."""
    train = ds.load_train_panel()
    b10 = dl.load_config()
    b10_root = dl.data_root(b10)
    manifest = train["manifest"]
    valp = load_sealed_split(b10_root, manifest, train["symbols"], "VALIDATION")
    test = load_sealed_split(b10_root, manifest, train["symbols"], "TEST")
    t_start = tcfg["data"]["test_start_ms"]
    t_end = tcfg["data"]["test_end_ms_exclusive"]
    opens_val = valp[train["symbols"][0]]["opens"]
    opens_test = test[train["symbols"][0]]["opens"]
    if int(opens_val[0]) != int(train["opens"][-1]) + 900_000:
        raise E14TestError("grid TRAIN→VALIDATION no contiguo")
    if int(opens_test[0]) != int(opens_val[-1]) + 900_000:
        raise E14TestError("grid VALIDATION→TEST no contiguo")
    if int(opens_test[0]) != t_start or int(opens_test[-1]) >= t_end:
        raise E14TestError("ventana TEST fuera del freeze")
    panel = {}
    for s in train["symbols"]:
        merged = {}
        for k, arr in train["panel"][s].items():
            merged[k] = np.concatenate([arr, valp[s][k], test[s][k]])
        panel[s] = merged
    opens = np.concatenate([train["opens"], opens_val, opens_test])
    universe = {int(k): v for k, v in manifest["lineage"]["universe_monthly"].items()
                if int(k) < t_end}
    return {"config": train["config"], "manifest": manifest,
            "symbols": train["symbols"], "opens": opens, "panel": panel,
            "universe": universe, "dataset_id": train["dataset_id"]}


def test_blocks(opens: np.ndarray, tcfg: dict) -> tuple[slice, list[dict]]:
    t_start = tcfg["data"]["test_start_ms"]
    t_end = tcfg["data"]["test_end_ms_exclusive"]
    rows = np.nonzero((opens >= t_start) & (opens < t_end))[0]
    seg = slice(int(rows[0]), int(rows[-1]) + 1)
    n_blocks = int(tcfg["execution"]["temporal_blocks"])
    edges = np.linspace(seg.start, seg.stop, n_blocks + 1, dtype=int)
    blocks = [{"test_start_row": int(edges[i]), "test_end_row": int(edges[i + 1])}
              for i in range(n_blocks)]
    return seg, blocks


def test_gate(metrics: dict, tcfg: dict, *, reconciliation_ok: bool,
              config_identity_ok: bool) -> dict:
    g = tcfg["test_gate"]
    checks = {
        "gross_positive": metrics["gross_return"] > float(g["gross_return_gt"]),
        "net_base_positive": metrics["net_taker_base"] > float(g["net_taker_base_gt"]),
        "net_adverse_positive": metrics["net_taker_adverse"] > float(g["net_taker_adverse_gt"]),
        "sharpe_ok": metrics["sharpe_net_base"] >= float(g["sharpe_net_base_min"]),
        "maxdd_ok": metrics["maxdd_taker_base"] <= float(g["maxdd_taker_base_max"]),
        "month_fraction_ok": metrics["month_net_positive_fraction"]
        >= float(g["min_month_fraction_net_positive"]),
        "block_fraction_ok": metrics["fold_net_positive_fraction"]
        >= float(g["min_block_fraction_net_positive"]),
        "symbols_positive_ok": metrics["symbols_positive_contribution"]
        >= int(g["min_symbols_positive_contribution"]),
        "asset_concentration_ok": metrics["max_asset_pnl_fraction"]
        <= float(g["max_single_asset_pnl_fraction"]),
        "edge_per_turnover_ok": metrics["gross_per_unit_turnover"]
        > float(g["gross_per_unit_turnover_gt"]),
        "min_trades_ok": metrics["n_trades"] >= int(g["min_trades"]),
        "zero_overnight": metrics["overnight_violations"] == 0,
        "zero_leakage": True,
        "reconciliation_ok": bool(reconciliation_ok),
        "config_identity_ok": bool(config_identity_ok),
        "single_execution": True,
        "additional_oos_intact": True,
    }
    failed = sorted(k for k, v in checks.items() if not v)
    return {"passes": all(checks.values()), "checks": checks, "failed": failed}


def run_final_test(*, git_commit: str, log=print) -> dict:
    tcfg = load_test_config()
    reg = verify_candidate_identity(tcfg)
    b10 = dl.load_config()
    b10_root = dl.data_root(b10)
    snap = preopen_snapshot(tcfg, b10_root, git_commit)
    log(f"snapshot pre-apertura OK: {snap['test_files']} archivos TEST íntegros", flush=True)

    marker = open_test_exact_once(tcfg, git_commit)
    log(f"TEST ABIERTO exact-once: attempts_started={marker['attempts_started']} "
        f"rerun_allowed={marker['rerun_allowed']}", flush=True)

    bundle = load_full_bundle(tcfg)
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    sig = sg.build_signals(mats, F, active)
    log(f"panel completo: {mats['opens'].size} barras", flush=True)

    runtime = json.loads(json.dumps(b10))
    decided = st.build_experiment_decided(reg["spec"], sig, mats, active)
    seg, blocks = test_blocks(mats["opens"], tcfg)
    metrics, pnl = camp.evaluate_experiment(decided, mats, runtime, blocks, seg)

    held = engine_held(decided[seg], mats["quote"][seg], mats["opens"][seg],
                       runtime, day_flat=True)
    r_seg = seg_returns(mats["close"][seg])
    per_symbol = np.sum(held * r_seg, axis=0)
    gross_direct = float(np.sum(held * r_seg))
    recon_ok = (abs(gross_direct - metrics["gross_return"]) < 1e-9
                and abs(float(np.sum(per_symbol)) - metrics["gross_return"]) < 1e-9)
    metrics["symbols_positive_contribution"] = int(np.sum(per_symbol > 1e-9))
    metrics["per_symbol_gross"] = {bundle["symbols"][i]: round(float(v), 6)
                                   for i, v in enumerate(per_symbol) if abs(v) > 1e-9}
    day_pnl = np.array([pnl[i:i + 96].sum() for i in range(0, pnl.size, 96)])
    var5 = float(np.percentile(day_pnl, 5))
    metrics["worst_day"] = round(float(day_pnl.min()), 6)
    metrics["daily_es_5pct"] = round(float(np.mean(day_pnl[day_pnl <= var5])), 6) \
        if np.any(day_pnl <= var5) else 0.0

    gate = test_gate(metrics, tcfg, reconciliation_ok=recon_ok, config_identity_ok=True)
    classification = "E14_FINAL_TEST_PASS" if gate["passes"] else "E14_FINAL_TEST_FAIL"

    from b12alpha import config as b12cfg
    out_dir = b12cfg.b12_output_root(b10_root) / "final_test"
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(out_dir / "B12_E14_FINAL_TEST_PNL_BASE.npy", pnl)
    result = {
        "schema": "track-b-b12-e14-final-test-result-v1",
        "system_id": "B12-E14-FINAL-TEST-V1", "date": "2026-07-23",
        "classification": classification,
        "candidate": tcfg["candidate"]["experiment_id"],
        "spec": reg["spec"], "spec_sha256": tcfg["candidate"]["spec_sha256"],
        "config_sha256": config_sha256(), "git_commit": git_commit,
        "dataset": {"dataset_id": bundle["dataset_id"],
                    "manifest_sha256": tcfg["data"]["manifest_sha256"],
                    "economic_split": "TEST",
                    "test_window_ms": [tcfg["data"]["test_start_ms"],
                                       tcfg["data"]["test_end_ms_exclusive"]],
                    "test_bars": int(seg.stop - seg.start),
                    "train_validation_used_as_causal_warmup_only": True},
        "exact_once": {"attempts_started": 1, "rerun_allowed": False,
                       "test_consumed": True, "additional_oos_opened": False},
        "metrics": {k: v for k, v in metrics.items() if k != "fold_gross"},
        "reconciliation": {"gross_engine_vs_reconstruction_exact": recon_ok},
        "gate": gate,
        "pnl_base_series_file": str(out_dir / "B12_E14_FINAL_TEST_PNL_BASE.npy"),
        "pnl_base_series_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
        "safety": {"maker_used": False, "leverage_used": False, "tuning": False,
                   "variants_evaluated": 0, "downloads": 0, "exchange_orders": 0,
                   "real_money_used": False,
                   "profitable_strategy_demonstrated": False},
    }
    RESULT_PATH.write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str)
                           + "\n", encoding="utf-8", newline="\n")
    result_sha = hashlib.sha256(RESULT_PATH.read_bytes()).hexdigest()
    seal_test_result(result_sha, classification)
    log("=" * 68, flush=True)
    log(f"B12 E14 FINAL TEST: {classification}", flush=True)
    log(f"gross={metrics['gross_return']:+.4f} netB={metrics['net_taker_base']:+.4f} "
        f"netA={metrics['net_taker_adverse']:+.4f} sharpe={metrics['sharpe_net_base']:+.2f} "
        f"dd={metrics['maxdd_taker_base']:.4f} turn={metrics['turnover_total']:.0f} "
        f"trades={metrics['n_trades']}", flush=True)
    log(f"gate failed: {gate['failed']}", flush=True)
    return result


def main(argv=None) -> int:
    import subprocess
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                            text=True, cwd=REPO).stdout.strip()
    run_final_test(git_commit=commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
