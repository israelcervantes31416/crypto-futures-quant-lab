"""Validación única E14 (mandato USER 2026-07-23): apertura exact-once de
VALIDATION exclusivamente para `B12-E14-DAY_TSMOM-SYM-H16-Z125`.

Disciplina:
- El candidato se extrae del registry versionado y se verifica contra los
  const del config congelado (identidad por SHA-256); cualquier discrepancia
  detiene la apertura.
- El marker de consumo es un JSONL append-only versionado: la línea OPENED se
  escribe ANTES de leer el primer byte de VALIDATION; la línea COMPLETED
  sella el resultado. Una segunda ejecución económica queda estructuralmente
  rechazada; solo se permite reanudar una apertura interrumpida con el MISMO
  hash de configuración.
- Solo se construyen rutas ``sealed/VALIDATION_{symbol}.npz`` (verificadas
  por hash contra el manifest); TEST jamás se toca y el loader lo rechaza.
- Los bares TRAIN (split ya consumido) se usan únicamente como warmup causal
  de features trailing; el segmento económico es exclusivamente VALIDATION.
- Cero tuning, cero variantes, exposición base 1x, TAKER_BASE/ADVERSE.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b10alpha import backtest as bt
from b10alpha import dataset as ds
from b10alpha import download as dl
from b10alpha import features as ft
from b11alpha.attribution import engine_held, seg_returns
from b12alpha import campaign as camp
from b12alpha import signals as sg
from b12alpha import strategies as st

REPO = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO / "configs/track_b/b12_e14_validation_v1.0.json"
SCHEMA_PATH = REPO / "schemas/track_b_b12_e14_validation.schema.json"
MARKER_PATH = REPO / "docs/gates/b12/evidence/B12_E14_VALIDATION_CONSUMPTION.jsonl"
SNAPSHOT_PATH = REPO / "docs/gates/b12/evidence/B12_E14_VALIDATION_PREOPEN_SNAPSHOT.json"
RESULT_PATH = REPO / "docs/gates/b12/evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json"


class E14ValidationError(RuntimeError):
    pass


class SecondRunRefusedError(E14ValidationError):
    """El presupuesto VALIDATION de E14 ya fue consumido; no hay segunda corrida."""


def load_validation_config() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise E14ValidationError(f"config/schema mismatch: {errors[:3]}")
    return config


def config_sha256() -> str:
    return hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest()


def extract_e14_from_registry() -> dict:
    planned = complete = None
    for line in camp.REGISTRY_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("experiment_id") == "B12-E14-DAY_TSMOM-SYM-H16-Z125":
            if rec["phase"] == "PLANNED":
                planned = rec
            elif rec["phase"] == "COMPLETE" and rec.get("result") == "COMPLETE":
                complete = rec
    if planned is None or complete is None:
        raise E14ValidationError("E14 ausente del registry B12")
    return {"spec": planned["spec"], "spec_sha256": planned["spec_sha256"],
            "train_metrics": complete["metrics"]}


def verify_candidate_identity(vcfg: dict) -> dict:
    """El E14 reconstruido del registry debe coincidir con los const congelados."""
    reg = extract_e14_from_registry()
    digest = hashlib.sha256(b2art.canonical_json_bytes(reg["spec"])).hexdigest()
    cand = vcfg["candidate"]
    problems = []
    if digest != reg["spec_sha256"]:
        problems.append("spec del registry no reproduce su propio hash")
    if digest != cand["spec_sha256"]:
        problems.append(f"spec_sha256 config {cand['spec_sha256']} != registry {digest}")
    if reg["spec"]["params"] != cand["params"]:
        problems.append(f"params {reg['spec']['params']} != {cand['params']}")
    if reg["spec"]["family"] != cand["family"]:
        problems.append("familia distinta")
    tm = reg["train_metrics"]
    if tm["pnl_series_sha256"] != cand["train_reference"]["pnl_series_sha256"]:
        problems.append("pnl_series_sha256 TRAIN de referencia no coincide")
    if problems:
        raise E14ValidationError("identidad E14 no verificada: " + "; ".join(problems))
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


def open_validation_exact_once(vcfg: dict, git_commit: str) -> dict:
    """Escribe la línea OPENED antes de leer VALIDATION; rechaza segunda corrida."""
    records = marker_records()
    cfg_hash = config_sha256()
    completed = [r for r in records if r.get("phase") == "COMPLETED"]
    opened = [r for r in records if r.get("phase") == "OPENED"]
    if completed:
        raise SecondRunRefusedError(
            "VALIDATION de E14 ya consumida y sellada con resultado; rerun_allowed=false")
    if opened:
        prior = opened[0]
        if prior["config_sha256"] != cfg_hash:
            raise SecondRunRefusedError(
                "apertura previa con configuracion distinta; no se permite reanudar")
        return prior                       # reanudación de apertura interrumpida
    record = {
        "phase": "OPENED", "candidate": vcfg["candidate"]["experiment_id"],
        "spec_sha256": vcfg["candidate"]["spec_sha256"],
        "config_sha256": cfg_hash, "attempts_started": 1, "rerun_allowed": False,
        "economic_split": "VALIDATION", "test_opened": False, "oos_opened": False,
        "git_commit": git_commit,
        "opened_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _append_marker(record)
    return record


def seal_validation_result(result_sha256: str, classification: str) -> None:
    _append_marker({
        "phase": "COMPLETED", "result_sha256": result_sha256,
        "classification": classification, "rerun_allowed": False,
        "test_opened": False, "oos_opened": False,
        "completed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })


def preopen_snapshot(vcfg: dict, b10_root: Path, git_commit: str) -> dict:
    """Snapshot de metadata (sin leer barras selladas) persistido antes de abrir."""
    manifest_path = b10_root / "dataset" / "manifest.json"
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest != vcfg["data"]["manifest_sha256"]:
        raise E14ValidationError(f"manifest hash mismatch: {digest}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = []
    for a in manifest["artifacts"]:
        if a["split"] in ("validation", "test"):
            p = b10_root / a["relative_path"]
            stat = p.stat()
            entries.append({"relative_path": a["relative_path"], "split": a["split"],
                            "declared_sha256": a["sha256"], "declared_bytes": a["bytes"],
                            "physical_bytes": stat.st_size,
                            "size_matches": stat.st_size == a["bytes"]})
    snap = {
        "schema": "track-b-b12-e14-validation-preopen-snapshot-v1",
        "dataset_id": manifest["dataset_id"], "manifest_sha256": digest,
        "state": manifest["state"], "sealed_splits": manifest["sealed_splits"],
        "validation_files": sum(1 for e in entries if e["split"] == "validation"),
        "test_files": sum(1 for e in entries if e["split"] == "test"),
        "all_sizes_match": all(e["size_matches"] for e in entries),
        "artifacts": entries,
        "git_commit": git_commit,
        "snapshot_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "validation_bars_read_during_snapshot": False,
    }
    if not snap["all_sizes_match"]:
        raise E14ValidationError("tamaños físicos de sellados no coinciden con el manifest")
    if not SNAPSHOT_PATH.is_file():
        SNAPSHOT_PATH.write_text(json.dumps(snap, indent=1, ensure_ascii=False) + "\n",
                                 encoding="utf-8", newline="\n")
    return snap


def load_validation_split(b10_root: Path, manifest: dict, symbols: list[str]) -> dict:
    """Carga SOLO sealed/VALIDATION_{sym}.npz, con hash verificado. TEST prohibido."""
    by_symbol = {}
    art_by_path = {a["relative_path"]: a for a in manifest["artifacts"]}
    for symbol in symbols:
        rel = f"dataset/sealed/VALIDATION_{symbol}.npz"
        if "TEST" in rel.upper().replace("VALIDATION", ""):
            raise E14ValidationError(f"ruta TEST prohibida: {rel}")
        entry = art_by_path.get(rel)
        if entry is None or entry["split"] != "validation":
            raise E14ValidationError(f"artefacto VALIDATION ausente del manifest: {rel}")
        path = b10_root / rel
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise E14ValidationError(f"hash mismatch en {rel}: {digest}")
        with np.load(path) as z:
            by_symbol[symbol] = {k: z[k] for k in z.files}
    return by_symbol


def load_combined_bundle(vcfg: dict) -> dict:
    """TRAIN (warmup causal, split ya consumido) + VALIDATION (económico)."""
    train = ds.load_train_panel()
    b10 = dl.load_config()
    b10_root = dl.data_root(b10)
    manifest = train["manifest"]
    val = load_validation_split(b10_root, manifest, train["symbols"])
    v_end = vcfg["data"]["validation_end_ms_exclusive"]
    v_start = vcfg["data"]["validation_start_ms"]
    opens_val = val[train["symbols"][0]]["opens"]
    if int(opens_val[0]) != int(train["opens"][-1]) + 900_000:
        raise E14ValidationError("grid TRAIN→VALIDATION no contiguo")
    if int(opens_val[0]) != v_start or int(opens_val[-1]) >= v_end:
        raise E14ValidationError("ventana VALIDATION fuera del freeze")
    panel = {}
    for s in train["symbols"]:
        merged = {}
        for k, arr in train["panel"][s].items():
            merged[k] = np.concatenate([arr, val[s][k]])
        panel[s] = merged
    opens = np.concatenate([train["opens"], opens_val])
    universe = {int(k): v for k, v in manifest["lineage"]["universe_monthly"].items()
                if int(k) < v_end}
    return {"config": train["config"], "manifest": manifest,
            "symbols": train["symbols"], "opens": opens, "panel": panel,
            "universe": universe, "dataset_id": train["dataset_id"]}


def validation_blocks(opens: np.ndarray, vcfg: dict) -> tuple[slice, list[dict]]:
    v_start = vcfg["data"]["validation_start_ms"]
    v_end = vcfg["data"]["validation_end_ms_exclusive"]
    rows = np.nonzero((opens >= v_start) & (opens < v_end))[0]
    seg = slice(int(rows[0]), int(rows[-1]) + 1)
    n_blocks = int(vcfg["execution"]["temporal_blocks"])
    edges = np.linspace(seg.start, seg.stop, n_blocks + 1, dtype=int)
    blocks = [{"test_start_row": int(edges[i]), "test_end_row": int(edges[i + 1])}
              for i in range(n_blocks)]
    return seg, blocks


def validation_gate(metrics: dict, vcfg: dict, *, reconciliation_ok: bool,
                    config_identity_ok: bool) -> dict:
    g = vcfg["validation_gate"]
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
        "zero_leakage": not metrics.get("sealed_split_access_beyond_validation", False),
        "reconciliation_ok": bool(reconciliation_ok),
        "config_identity_ok": bool(config_identity_ok),
        "zero_test_oos_access": True,
    }
    failed = sorted(k for k, v in checks.items() if not v)
    return {"passes": all(checks.values()), "checks": checks, "failed": failed}


def run_single_validation(*, git_commit: str, log=print) -> dict:
    vcfg = load_validation_config()
    reg = verify_candidate_identity(vcfg)
    b10 = dl.load_config()
    b10_root = dl.data_root(b10)
    snap = preopen_snapshot(vcfg, b10_root, git_commit)
    log(f"snapshot pre-apertura OK: {snap['validation_files']}+{snap['test_files']} "
        f"sellados, tamaños íntegros", flush=True)

    marker = open_validation_exact_once(vcfg, git_commit)
    log(f"VALIDATION ABIERTA exact-once: attempts_started={marker['attempts_started']} "
        f"rerun_allowed={marker['rerun_allowed']}", flush=True)

    bundle = load_combined_bundle(vcfg)
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    sig = sg.build_signals(mats, F, active)
    log(f"panel combinado: {mats['opens'].size} barras "
        f"({bundle['opens'].size - 10944} train-warmup aprox)", flush=True)

    runtime = json.loads(json.dumps(b10))
    decided = st.build_experiment_decided(reg["spec"], sig, mats, active)
    seg, blocks = validation_blocks(mats["opens"], vcfg)
    metrics, pnl = camp.evaluate_experiment(decided, mats, runtime, blocks, seg)

    # conciliación exacta y extras obligatorios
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
    day_pnl = pnl.reshape(-1, 96).sum(axis=1) if pnl.size % 96 == 0 else \
        np.array([pnl[i:i + 96].sum() for i in range(0, pnl.size, 96)])
    var5 = float(np.percentile(day_pnl, 5))
    metrics["worst_day"] = round(float(day_pnl.min()), 6)
    metrics["daily_es_5pct"] = round(float(np.mean(day_pnl[day_pnl <= var5])), 6) \
        if np.any(day_pnl <= var5) else 0.0
    tr_ret = _trade_returns(held, r_seg)
    metrics["hit_rate"] = round(float(np.mean(tr_ret > 0)), 4) if tr_ret.size else 0.0

    gate = validation_gate(metrics, vcfg, reconciliation_ok=recon_ok,
                           config_identity_ok=True)
    classification = ("B12_E14_VALIDATION_PASS" if gate["passes"]
                      else "B12_E14_VALIDATION_FAIL")

    tm = reg["train_metrics"]
    degradation = {
        "net_base_ratio_val_over_train": round(metrics["net_taker_base"]
                                               / tm["net_taker_base"], 4),
        "sharpe_ratio_val_over_train": round(metrics["sharpe_net_base"]
                                             / tm["sharpe_net_base"], 4),
        "maxdd_diff_val_minus_train": round(metrics["maxdd_taker_base"]
                                            - tm["maxdd_taker_base"], 4),
        "edge_per_turnover_diff": round(metrics["gross_per_unit_turnover"]
                                        - tm["gross_per_unit_turnover"], 6),
        "note": "diagnóstico no vinculante; no altera PASS/FAIL",
    }

    result = {
        "schema": "track-b-b12-e14-validation-result-v1",
        "system_id": "B12-E14-VALIDATION-V1", "date": "2026-07-23",
        "classification": classification,
        "candidate": vcfg["candidate"]["experiment_id"],
        "spec": reg["spec"], "spec_sha256": vcfg["candidate"]["spec_sha256"],
        "config_sha256": config_sha256(), "git_commit": git_commit,
        "dataset": {"dataset_id": bundle["dataset_id"],
                    "manifest_sha256": vcfg["data"]["manifest_sha256"],
                    "economic_split": "VALIDATION",
                    "validation_window_ms": [vcfg["data"]["validation_start_ms"],
                                             vcfg["data"]["validation_end_ms_exclusive"]],
                    "validation_bars": int(seg.stop - seg.start),
                    "train_used_as_causal_warmup_only": True},
        "exact_once": {"attempts_started": 1, "rerun_allowed": False,
                       "validation_consumed": True, "test_opened": False,
                       "oos_opened": False},
        "metrics": {k: v for k, v in metrics.items() if k != "fold_gross"},
        "reconciliation": {"gross_engine_vs_reconstruction_exact": recon_ok},
        "gate": gate,
        "train_reference": tm,
        "degradation_vs_train": degradation,
        "safety": {"maker_used": False, "leverage_used": False, "tuning": False,
                   "variants_evaluated": 0, "downloads": 0, "exchange_orders": 0,
                   "real_money_used": False,
                   "profitable_strategy_demonstrated": False},
    }
    RESULT_PATH.write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str)
                           + "\n", encoding="utf-8", newline="\n")
    result_sha = hashlib.sha256(RESULT_PATH.read_bytes()).hexdigest()
    seal_validation_result(result_sha, classification)
    log("=" * 68, flush=True)
    log(f"B12 E14 VALIDATION: {classification}", flush=True)
    log(f"gross={metrics['gross_return']:+.4f} netB={metrics['net_taker_base']:+.4f} "
        f"netA={metrics['net_taker_adverse']:+.4f} sharpe={metrics['sharpe_net_base']:+.2f} "
        f"dd={metrics['maxdd_taker_base']:.4f} turn={metrics['turnover_total']:.0f} "
        f"trades={metrics['n_trades']}", flush=True)
    log(f"gate failed: {gate['failed']}", flush=True)
    log(f"evidencia: {RESULT_PATH}", flush=True)
    return result


def _trade_returns(held: np.ndarray, r_seg: np.ndarray) -> np.ndarray:
    n, S = held.shape
    rets = []
    for s in range(S):
        side = np.sign(held[:, s])
        t = 0
        while t < n:
            if side[t] == 0:
                t += 1
                continue
            sgn = side[t]
            acc = 0.0
            while t < n and side[t] == sgn:
                acc += held[t, s] * r_seg[t, s]
                t += 1
            rets.append(acc)
    return np.array(rets) if rets else np.array([])


def main(argv=None) -> int:
    import subprocess
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                            text=True, cwd=REPO).stdout.strip()
    run_single_validation(git_commit=commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
