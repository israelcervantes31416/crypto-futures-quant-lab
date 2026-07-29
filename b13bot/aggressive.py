"""Evaluación pre-registrada de las cuatro variantes B13A.

Reutiliza exclusivamente las familias, features, universo point-in-time y
motor de costos B13/B10. Todo el panel está etiquetado
KNOWN_HISTORICAL_DEVELOPMENT; no produce ni reclama evidencia OOS.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b11alpha.attribution import engine_held, seg_returns
from b12alpha import campaign as camp
from b12alpha import strategies as st

from . import development as dev
from .engine import build_leg_signals
from .runner13 import REPO

PREREG_PATH = REPO / "configs/track_b/b13a_variants_preregistered_v1.0.json"
RESULT_PATH = REPO / "docs/gates/b13a/evidence/B13A_VARIANT_EVALUATION_2026-07-24.json"
DAY_MS = 86_400_000


class B13AEvaluationError(RuntimeError):
    pass


def load_preregistration() -> tuple[dict, str]:
    document = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    variants = document.get("variants", [])
    ids = [v.get("variant_id") for v in variants]
    expected = [
        "A_BASELINE_12S", "B_LOWER_THRESHOLD",
        "C_MULTI_WINDOW", "D_RANKED_ENSEMBLE",
    ]
    if ids != expected or len(set(ids)) != 4:
        raise B13AEvaluationError("deben existir exactamente cuatro variantes")
    if document.get("data_label") != "KNOWN_HISTORICAL_DEVELOPMENT":
        raise B13AEvaluationError("etiqueta histórica inválida")
    digest = hashlib.sha256(b2art.canonical_json_bytes(document)).hexdigest()
    return document, digest


def _base_vcb_spec(v: dict) -> dict:
    p = v["vol_compression_breakout"]
    return {
        "family": "VOL_COMPRESSION_BREAKOUT",
        "params": {
            "side_mode": "sym",
            "compression_factor": float(p["compression_factor"]),
            "weight": float(p.get("weight", 0.125)),
            "hours": list(p["hours_utc"]),
        },
    }


def _day_spec(v: dict, hour: int) -> dict:
    p = v["day_tsmom"]
    return {
        "family": "DAY_TSMOM",
        "params": {
            "hour": int(hour), "side_mode": "sym",
            "z_entry": float(p["z_entry"]),
            "weight": float(p.get("weight", 0.125)),
        },
    }


def _standard_ensemble(v: dict, ctx: dict) -> np.ndarray:
    day = v["day_tsmom"]
    hours = list(day["hours_utc"])
    day_scale_total = float(day.get("scale_total", day.get("scale", 0.5)))
    decided = np.zeros_like(ctx["mats"]["close"])
    for hour in hours:
        decided += (day_scale_total / len(hours)) * st.build_experiment_decided(
            _day_spec(v, hour), ctx["sig"], ctx["mats"], ctx["active"])
    vcb = v["vol_compression_breakout"]
    decided += float(vcb["scale"]) * st.build_experiment_decided(
        _base_vcb_spec(v), ctx["sig"], ctx["mats"], ctx["active"])
    return decided


def _ranked_ensemble(v: dict, ctx: dict) -> np.ndarray:
    mats = ctx["mats"]
    active = ctx["active"]
    sig = build_leg_signals(mats)
    day = v["day_tsmom"]
    vcb = v["vol_compression_breakout"]
    combined: dict[int, list] = {}
    for hour in day["hours_utc"]:
        entries = st.day_tsmom_entries(
            sig, active, hour=int(hour), z_entry=float(day["z_entry"]),
            side_mode="sym")
        for row, candidates in entries.items():
            combined.setdefault(row, []).extend(candidates)
    entries = st.breakout_entries(
        sig, mats, active, side_mode="sym", require_compression=True,
        compression_factor=float(vcb["compression_factor"]),
        hours=tuple(vcb["hours_utc"]))
    for row, candidates in entries.items():
        combined.setdefault(row, []).extend(candidates)
    ranking = v["ranking"]
    return st.assemble_decided(
        combined, mats["opens"], mats["opens"].size,
        mats["close"].shape[1], weight=float(ranking["weight"]),
        max_per_side=int(ranking["max_per_side"]),
        max_gross=float(ranking["max_gross"]))


def build_decided(v: dict, ctx: dict) -> np.ndarray:
    if v["kind"] == "B13_RANKED_ENSEMBLE":
        return _ranked_ensemble(v, ctx)
    return _standard_ensemble(v, ctx)


def _runtime_cost_x15(runtime: dict) -> dict:
    out = copy.deepcopy(runtime)
    costs = out["costs"]
    costs["taker_fee_per_side"] = float(costs["taker_fee_per_side"]) * 1.5
    for scenario in costs["scenarios"].values():
        scenario["spread_mult"] = float(scenario["spread_mult"]) * 1.5
        scenario["slippage_mult"] = float(scenario["slippage_mult"]) * 1.5
    return out


def _segment(ctx: dict) -> slice:
    opens = ctx["mats"]["opens"]
    rows = np.nonzero((opens >= dev.TRAIN_START_MS) & (opens < dev.END_MS))[0]
    return slice(int(rows[0]), int(rows[-1]) + 1)


def _daily_metrics(pnl: np.ndarray, opens: np.ndarray) -> dict:
    by_day: dict[int, float] = {}
    for value, stamp in zip(pnl, opens):
        day = int(stamp // DAY_MS)
        by_day[day] = by_day.get(day, 0.0) + float(value)
    values = np.array(list(by_day.values()), dtype=float)
    tail_n = max(1, int(math.ceil(values.size * 0.05)))
    expected_shortfall = float(np.mean(np.sort(values)[:tail_n]))
    log_growth = float(np.sum(np.log1p(np.clip(pnl, -0.999999, None))))
    annualized = log_growth / max(values.size, 1) * 365.0
    return {
        "expected_shortfall_5pct_daily": expected_shortfall,
        "expected_log_growth_annualized": annualized,
        "calendar_days": len(by_day),
    }


def _evaluate(decided: np.ndarray, ctx: dict, bundle: dict,
              runtime: dict | None = None) -> tuple[dict, np.ndarray]:
    runtime = runtime or bundle["runtime"]
    seg = _segment(ctx)
    metrics, pnl = camp.evaluate_experiment(
        decided, ctx["mats"], runtime, dev._blocks(seg), seg)
    held = engine_held(
        decided[seg], ctx["mats"]["quote"][seg],
        ctx["mats"]["opens"][seg], runtime, day_flat=True)
    returns = seg_returns(ctx["mats"]["close"][seg])
    per_symbol = np.sum(held * returns, axis=0)
    metrics["symbols_positive_contribution"] = int(np.sum(per_symbol > 1e-9))
    metrics["dominant_symbol"] = bundle["symbols"][
        int(np.argmax(np.abs(per_symbol)))]
    metrics.update(_daily_metrics(pnl, ctx["mats"]["opens"][seg]))
    metrics["round_trips_per_day"] = (
        float(metrics["n_trades"]) / max(metrics["calendar_days"], 1))
    metrics["gross_per_unit_turnover_bps"] = (
        float(metrics["gross_per_unit_turnover"]) * 10_000.0)
    metrics["months_positive"] = sum(
        1 for value in metrics["months_net"].values() if value > 0)
    metrics["months_total"] = len(metrics["months_net"])
    metrics["positive_blocks_fraction"] = float(
        np.mean([x > 0 for x in metrics["fold_nets"]]))
    return metrics, pnl


def _compact(metrics: dict) -> dict:
    keys = (
        "gross_return", "net_taker_base", "net_taker_adverse",
        "expected_log_growth_annualized", "sharpe_net_base",
        "maxdd_taker_base", "maxdd_taker_adverse",
        "expected_shortfall_5pct_daily", "turnover_total",
        "gross_per_unit_turnover_bps", "n_trades", "round_trips_per_day",
        "long_gross", "short_gross", "symbols_positive_contribution",
        "months_positive", "months_total", "max_asset_pnl_fraction",
        "positive_blocks_fraction", "dominant_symbol",
        "overnight_violations", "calendar_days",
    )
    return {k: metrics[k] for k in keys}


def _eligibility(metrics: dict, robust: dict, rule: dict) -> dict:
    checks = {
        "net_base_positive": metrics["net_taker_base"]
        > float(rule["must_have_net_base_gt"]),
        "net_adverse_positive": metrics["net_taker_adverse"]
        > float(rule["must_have_net_adverse_gt"]),
        "costs_x1_5_positive": robust["costs_x1.5"]["net_taker_base"]
        > float(rule["must_have_costs_x1.5_net_base_gt"]),
        "long_positive": metrics["long_gross"]
        > float(rule["must_have_long_gross_gt"]),
        "short_positive": metrics["short_gross"]
        > float(rule["must_have_short_gross_gt"]),
        "drawdown_ok": metrics["maxdd_taker_base"]
        <= float(rule["maxdd_taker_base_max"]),
        "concentration_ok": metrics["max_asset_pnl_fraction"]
        <= float(rule["max_asset_pnl_fraction_max"]),
        "edge_ok": metrics["gross_per_unit_turnover_bps"]
        >= float(rule["gross_per_unit_turnover_min_bps"]),
        "zero_overnight": metrics["overnight_violations"] == 0,
    }
    return {"eligible": all(checks.values()), "checks": checks,
            "failed": sorted(k for k, value in checks.items() if not value)}


def evaluate_all(*, log=print) -> dict:
    prereg, prereg_sha = load_preregistration()
    bundle = dev.load_known_history()
    ctx = dev.build_context(bundle)
    variants = []
    for variant in prereg["variants"]:
        decided = build_decided(variant, ctx)
        metrics, pnl = _evaluate(decided, ctx, bundle)
        cost_metrics, _ = _evaluate(
            decided, ctx, bundle, _runtime_cost_x15(bundle["runtime"]))
        dominant = metrics["dominant_symbol"]
        drop = decided.copy()
        drop[:, bundle["symbols"].index(dominant)] = 0.0
        drop_metrics, _ = _evaluate(drop, ctx, bundle)
        perturb = {}
        for label, multiplier in (("sizing_x0.95", 0.95),
                                  ("sizing_x1.05", 1.05)):
            pert_metrics, _ = _evaluate(decided * multiplier, ctx, bundle)
            perturb[label] = {
                "net_taker_base": pert_metrics["net_taker_base"],
                "net_taker_adverse": pert_metrics["net_taker_adverse"],
                "maxdd_taker_base": pert_metrics["maxdd_taker_base"],
            }
        robust = {
            "costs_x1.5": {
                "net_taker_base": cost_metrics["net_taker_base"],
                "net_taker_adverse": cost_metrics["net_taker_adverse"],
            },
            "exclude_dominant_symbol": {
                "symbol": dominant,
                "net_taker_base": drop_metrics["net_taker_base"],
                "net_taker_adverse": drop_metrics["net_taker_adverse"],
            },
            **perturb,
        }
        eligibility = _eligibility(
            metrics, robust, prereg["selection_rule"])
        record = {
            "variant_id": variant["variant_id"],
            "definition_sha256": hashlib.sha256(
                b2art.canonical_json_bytes(variant)).hexdigest(),
            "metrics": _compact(metrics),
            "robustness": robust,
            "eligibility": eligibility,
            "pnl_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
        }
        variants.append(record)
        log(
            f"{variant['variant_id']}: netB={metrics['net_taker_base']:+.4f} "
            f"netA={metrics['net_taker_adverse']:+.4f} "
            f"rt/d={metrics['round_trips_per_day']:.2f} "
            f"edge={metrics['gross_per_unit_turnover_bps']:.1f}bps "
            f"eligible={eligibility['eligible']}",
            flush=True)
    eligible = [r for r in variants if r["eligibility"]["eligible"]]
    eligible.sort(key=lambda r: (
        abs(r["metrics"]["round_trips_per_day"] - 20.0),
        -r["metrics"]["net_taker_adverse"],
        -r["metrics"]["net_taker_base"],
        r["variant_id"],
    ))
    selected = eligible[0]["variant_id"] if eligible else None
    result = {
        "schema": "track-b-b13a-variant-evaluation-v1",
        "system_id": prereg["system_id"],
        "classification": (
            "B13A_VARIANT_SELECTED" if selected
            else "B13A_NO_VIABLE_AGGRESSIVE_VARIANT"),
        "data_label": "KNOWN_HISTORICAL_DEVELOPMENT",
        "oos_claim": False,
        "preregistration_sha256": prereg_sha,
        "dataset_id": bundle["dataset_id"],
        "window": prereg["historical_window"],
        "variants_evaluated": 4,
        "selected_variant_id": selected,
        "frequency_target_round_trips_per_day":
        prereg["evaluation"]["frequency_target_round_trips_per_day"],
        "variants": variants,
        "profitable_strategy_demonstrated": False,
    }
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(
        json.dumps(result, indent=1, sort_keys=True, default=str) + "\n",
        encoding="utf-8", newline="\n")
    return result


def main(argv=None) -> int:
    result = evaluate_all()
    print(json.dumps({
        "classification": result["classification"],
        "selected_variant_id": result["selected_variant_id"],
        "variants_evaluated": result["variants_evaluated"],
    }, indent=1))
    print(f"evidencia: {RESULT_PATH}")
    return 0 if result["selected_variant_id"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
