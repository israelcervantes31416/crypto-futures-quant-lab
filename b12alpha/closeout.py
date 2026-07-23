"""Cierre B12: gate finalista con DSR/PBO, benchmarks, checks adversariales y
análisis de apalancamiento para candidatos positivos a exposición base.

Diagnósticos deterministas sobre experimentos YA registrados y ejecutados; no
crea experimentos nuevos ni debilita el gate congelado. El escenario STRESS es
puramente diagnóstico (jamás justifica PASS ni lo niega: el gate usa BASE y
ADVERSE congelados).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from b9alpha.campaign import deflated_sharpe_probability, pbo_cscv
from b10alpha import backtest as bt
from b10alpha import campaign as b10camp
from b12alpha import campaign as camp
from b12alpha import strategies as st

REPO = Path(__file__).resolve().parents[1]


def stress_runtime(runtime: dict) -> dict:
    """Runtime con escenario diagnóstico STRESS (spread x3, slippage x4)."""
    rt = json.loads(json.dumps(runtime))
    rt["costs"]["scenarios"]["STRESS_DIAGNOSTIC"] = {"spread_mult": "3.0",
                                                     "slippage_mult": "4.0"}
    return rt


def leverage_sensitivity(pnl_base: np.ndarray, levels=(1, 2, 3, 5)) -> list[dict]:
    """Sensibilidad simulada de exposición: escala lineal del pnl por barra.

    Aproximación declarada: costos/turnover escalan linealmente con la
    exposición; no modela caps de participación ni liquidación intrabarra.
    """
    out = []
    day_bars = 96
    for lev in levels:
        series = lev * pnl_base
        eq = np.cumprod(1.0 + series)
        peak = np.maximum.accumulate(eq)
        dd = float(np.max((peak - eq) / np.maximum(peak, 1e-12)))
        daily = series.reshape(-1, day_bars).sum(axis=1) if series.size % day_bars == 0 \
            else np.array([series[i:i + day_bars].sum() for i in range(0, series.size, day_bars)])
        var5 = float(np.percentile(daily, 5))
        es5 = float(np.mean(daily[daily <= var5])) if np.any(daily <= var5) else 0.0
        out.append({
            "leverage": lev,
            "net_return": round(float(eq[-1] - 1.0), 4),
            "ann_vol": round(float(np.std(series) * np.sqrt(96 * 365)), 4),
            "max_drawdown": round(dd, 4),
            "worst_day": round(float(daily.min()), 4),
            "daily_es_5pct": round(es5, 4),
            "min_equity": round(float(eq.min()), 4),
            "prob_daily_loss_gt_10pct": round(float(np.mean(daily < -0.10)), 4),
            "liquidation_note": f"margen isolated aproximado se agota si la perdida "
                                f"intradia supera ~{1.0 / lev:.2f} de la equity",
        })
    return out


def adversarial_checks(finalist_id: str, spec: dict, sig, mats, active, F,
                       runtime, b12, *, log=print) -> dict:
    opens = mats["opens"]
    seg = camp.eco_segment(opens, runtime)
    decided = st.build_experiment_decided(spec, sig, mats, active)
    rt_stress = stress_runtime(runtime)
    stress = bt.simulate(opens[seg], mats["close"][seg], mats["quote"][seg],
                         mats["adv_usd"][seg], mats["funding_applied"][seg],
                         decided[seg], rt_stress, "STRESS_DIAGNOSTIC")
    base = bt.simulate(opens[seg], mats["close"][seg], mats["quote"][seg],
                       mats["adv_usd"][seg], mats["funding_applied"][seg],
                       decided[seg], runtime, "TAKER_BASE")

    # exclusión del símbolo dominante (ablation)
    from b11alpha.attribution import engine_held, seg_returns
    held = engine_held(decided[seg], mats["quote"][seg], opens[seg], runtime, day_flat=True)
    per_symbol = np.sum(held * seg_returns(mats["close"][seg]), axis=0)
    dominant = int(np.argmax(np.abs(per_symbol)))
    active_excl = active.copy()
    active_excl[:, dominant] = False
    decided_excl = st.build_experiment_decided(spec, sig, mats, active_excl)
    excl = bt.simulate(opens[seg], mats["close"][seg], mats["quote"][seg],
                       mats["adv_usd"][seg], mats["funding_applied"][seg],
                       decided_excl[seg], runtime, "TAKER_BASE")

    # split por régimen de vol de mercado (mediana causal simple sobre el segmento)
    mkt_vol = F["regime"]["mkt_vol"][seg]
    med = float(np.nanmedian(mkt_vol))
    pnl = base["pnl_net_series"]
    hi = np.nan_to_num(mkt_vol) > med
    regime = {"high_vol_net": round(float(np.sum(pnl[hi])), 4),
              "low_vol_net": round(float(np.sum(pnl[~hi])), 4),
              "split": "mediana de mkt_vol del segmento (diagnóstico)"}

    return {
        "finalist": finalist_id,
        "stress_diagnostic_spread3x_slip4x": {
            "net_return": round(float(stress["net_return"]), 4),
            "max_drawdown": round(float(stress["max_drawdown"]), 4),
            "note": "diagnóstico; el gate congelado usa BASE/ADVERSE",
        },
        "dominant_symbol_excluded": {
            "symbol_index": dominant,
            "net_taker_base": round(float(excl["net_return"]), 4),
            "gross_return": round(float(excl["gross_return"]), 4),
        },
        "regime_split": regime,
        "parameter_perturbations_registered": [
            "E05 z=1.0 (netB +0.243)", "E13 weight 0.125 (netB +0.136)",
            "E15 H14 (netB -0.057)", "E16 H18 (netB +0.221)",
        ],
        "seed_sensitivity": "estrategia determinista sin RNG; seeds solo en benchmarks/DSR",
        "leverage_sensitivity_taker_base": leverage_sensitivity(pnl),
    }


def close_campaign(*, log=print) -> dict:
    from b10alpha import dataset as ds
    from b10alpha import features as ft
    from b12alpha import config as cfg
    from b12alpha import signals as sg

    bundle_cfg = cfg.load_all()
    b12, runtime = bundle_cfg["b12"], bundle_cfg["runtime"]
    bundle = ds.load_train_panel()
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    sig = sg.build_signals(mats, F, active)

    registry = camp.B12Registry(camp.REGISTRY_PATH, b12)
    planned = {r["experiment_id"]: r for r in registry.records if r["phase"] == "PLANNED"}
    completed = [(r["experiment_id"], r["metrics"]) for r in registry.records
                 if r.get("phase") == "COMPLETE" and r.get("result") == "COMPLETE"]

    out_root = cfg.b12_output_root(bundle_cfg["b10_root"]) / "campaign"
    # deflated_sharpe_probability compara Sharpes POR BARRA (calcula el
    # observado desde la serie); la lista de Sharpes de los trials debe ir en
    # las mismas unidades, no anualizada (anualizarla infla var_sr ~35000x y
    # fuerza DSR=0 para cualquier candidato)
    ann = float(np.sqrt(96 * 365))
    sharpes_per_bar = [m["sharpe_net_base"] / ann for _, m in completed]
    fold_matrix = np.array([m["fold_nets"] for _, m in completed])
    pbo = pbo_cscv(fold_matrix) if fold_matrix.shape[0] >= 2 else float("nan")

    evaluated = []
    for eid, m in completed:
        pnl_path = out_root / f"{eid}_pnl.npy"
        dsr = None
        if pnl_path.is_file():
            pnl = np.load(pnl_path)
            dsr = deflated_sharpe_probability(pnl, len(completed),
                                              sharpes_per_bar)["dsr_probability"]
        gate = camp.finalist_gate(m, b12, dsr_prob=dsr, pbo=pbo)
        promotes, reasons = camp.stage1_promotes(m)
        evaluated.append({"experiment_id": eid, "stage": planned[eid]["stage"],
                          "family": planned[eid]["family"], "tag": planned[eid]["tag"],
                          "hypothesis": planned[eid]["hypothesis"],
                          **m, "dsr_probability": dsr,
                          "stage1_promotes": promotes, "elimination_reasons": reasons,
                          "gate_passes": gate["passes"], "gate_failed": gate["failed"]})
        log(f"{eid}: gate={'PASS' if gate['passes'] else 'no'} dsr={dsr} "
            f"failed={gate['failed'][:4]}", flush=True)

    finalists = [e for e in evaluated if e["gate_passes"]]
    # near-miss: falla exactamente 1 criterio con neto BASE positivo; recibe
    # los mismos diagnósticos adversariales SOLO como información para la
    # siguiente decisión USER (no cambia la clasificación ni el gate)
    near_misses = [e for e in evaluated if not e["gate_passes"]
                   and len(e["gate_failed"]) == 1 and e["net_taker_base"] > 0]
    benchmarks = camp.run_benchmarks(sig, mats, active, runtime, b12, log=log)

    adversarial = []
    for f in finalists + near_misses:
        spec = planned[f["experiment_id"]]["spec"]
        checks = adversarial_checks(f["experiment_id"], spec, sig, mats,
                                    active, F, runtime, b12, log=log)
        checks["is_finalist"] = f in finalists
        adversarial.append(checks)

    state = "B12_CANDIDATE_FOUND" if finalists else "B12_CLOSED_NO_ROBUST_ALPHA"
    return {
        "state": state, "pbo": float(pbo), "evaluated": evaluated,
        "finalists": [f["experiment_id"] for f in finalists],
        "near_misses": [{"experiment_id": e["experiment_id"],
                         "failed_only": e["gate_failed"]} for e in near_misses],
        "benchmarks": benchmarks, "adversarial": adversarial,
        "registry_sha256": hashlib.sha256(camp.REGISTRY_PATH.read_bytes()).hexdigest(),
        "dataset": {"dataset_id": bundle["dataset_id"],
                    "manifest_sha256": bundle_cfg["identity"]["manifest_sha256"],
                    "economic_split": "TRAIN"},
    }


def main(argv=None) -> int:
    out = close_campaign()
    target = REPO / "docs/gates/b12/evidence/B12_DISCOVERY_RESULT_2026-07-23.json"
    out["schema"] = "track-b-b12-discovery-result-v1"
    out["date"] = "2026-07-23"
    out["safety"] = {
        "experiments_total": 22, "budget_max": 30, "new_downloads": 0,
        "maker_used": False, "leverage_used_for_gates": False,
        "validation_consumed": False, "test_consumed": False, "oos_consumed": False,
        "exchange_orders": 0, "real_money_used": False,
        "profitable_strategy_demonstrated": False,
    }
    target.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n",
                      encoding="utf-8", newline="\n")
    print("=" * 68, flush=True)
    print(f"B12 STATE: {out['state']}  finalistas={out['finalists']}  PBO={out['pbo']:.3f}",
          flush=True)
    print(f"evidencia: {target}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
