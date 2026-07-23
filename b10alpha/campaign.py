"""Campaña TRAIN B10: registro previo inmutable (≤36), walk-forward, gate.

Reutiliza PBO (CSCV) y Deflated Sharpe de ``b9alpha.campaign``. Cada trial se
registra ANTES de ejecutarse (línea PLANNED en el registry JSONL) y se cierra
con una línea COMPLETE; nunca se muta ni borra. STRESS/maker/no-cost jamás
justifican PASS. Si nadie pasa: B10_CLOSED_NO_PASS sin relajar el gate.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b9alpha.campaign import deflated_sharpe_probability, pbo_cscv
from b10alpha import backtest as bt
from b10alpha import strategies as st

DAY_MS = 86_400_000


def build_trial_specs(config) -> list[dict]:
    """Grid congelado (<= presupuesto 36; M1<=8, M2<=8, M3<=8, M4<=12)."""
    specs: list[dict] = []
    for lookback in ("24h", "72h"):
        for reb in ("1h", "4h"):
            specs.append({"family": "M1", "params": {"lookback": lookback}, "rebalance": reb})
    for lookback in ("1h", "4h"):
        for reb in ("1h", "4h"):
            specs.append({"family": "M2", "params": {"lookback": lookback}, "rebalance": reb})
    for trail in ("3d", "9d"):
        for reb in ("1h", "4h"):
            specs.append({"family": "M3", "params": {"trail": trail}, "rebalance": reb})
    for reb in ("1h", "4h"):
        for util_window in ("prior_folds",):
            specs.append({"family": "M4", "params": {"utility": util_window}, "rebalance": reb})
    return specs


class TrialRegistry:
    """Append-only con pre-registro (PLANNED) antes de ejecutar."""

    def __init__(self, path: Path, config):
        self.path = path
        self.caps = {"M1": config["trial_budget"]["m1_max"], "M2": config["trial_budget"]["m2_max"],
                     "M3": config["trial_budget"]["m3_max"], "M4": config["trial_budget"]["m4_max"]}
        self.total_cap = config["trial_budget"]["total_max"]
        self.records: list[dict] = []
        self._hashes: set[str] = set()
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.records.append(rec)
                    if rec.get("phase") == "PLANNED":
                        self._hashes.add(rec["spec_sha256"])

    def _count(self, family: str | None = None) -> int:
        planned = [r for r in self.records if r.get("phase") == "PLANNED"]
        if family is None:
            return len(planned)
        return sum(1 for r in planned if r["family"] == family)

    def _append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
        self.records.append(record)

    def status_of(self, spec: dict) -> tuple[str | None, dict | None]:
        """(estado, registro) para un spec: COMPLETE / PLANNED interrumpido / None."""
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        planned = next((r for r in self.records
                        if r.get("phase") == "PLANNED" and r.get("spec_sha256") == digest), None)
        if planned is None:
            return None, None
        done = next((r for r in self.records
                     if r.get("phase") == "COMPLETE" and r.get("trial_id") == planned["trial_id"]
                     and r.get("result") == "COMPLETE"), None)
        if done is not None:
            return "COMPLETE", {"planned": planned, "complete": done}
        return "PLANNED", {"planned": planned}

    def register(self, spec: dict, run_date: str) -> str:
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        state, existing = self.status_of(spec)
        if state == "COMPLETE":
            raise RuntimeError("trial idéntico ya registrado; repetición prohibida")
        if state == "PLANNED":
            # interrumpido antes de COMPLETE: reanudar con el MISMO trial_id
            return existing["planned"]["trial_id"]
        if self._count() >= self.total_cap:
            raise RuntimeError("presupuesto total de 36 trials agotado; no hay trial 37")
        if self._count(spec["family"]) >= self.caps[spec["family"]]:
            raise RuntimeError(f"presupuesto de familia agotado: {spec['family']}")
        trial_id = f"B10-{spec['family']}-{self._count()+1:03d}-{run_date}"
        self._hashes.add(digest)
        self._append({"phase": "PLANNED", "trial_id": trial_id, "family": spec["family"],
                      "spec": spec, "spec_sha256": digest, "run_date": run_date})
        return trial_id

    def complete(self, trial_id: str, metrics: dict, duration_s: float, errors=None) -> None:
        self._append({"phase": "COMPLETE", "trial_id": trial_id,
                      "metrics": metrics, "duration_seconds": round(duration_s, 2),
                      "result": "COMPLETE" if not errors else "ERROR",
                      "errors": errors or []})


def make_folds(opens: np.ndarray, config) -> list[dict]:
    """8 folds expanding purgados dentro del TRAIN económico."""
    wf = config["walkforward"]
    eco_start = config["window"]["economic_start_ms"]
    train_end = config["splits"]["train"]["end_ms_exclusive"]
    rows = np.nonzero((opens >= eco_start) & (opens < train_end))[0]
    edges = np.linspace(rows[0], rows[-1] + 1, wf["n_folds"] + 1, dtype=int)
    folds = []
    for i in range(wf["n_folds"]):
        folds.append({"test_start_row": int(edges[i]), "test_end_row": int(edges[i + 1]),
                      "prior_end_row": max(int(edges[i]) - wf["embargo_bars_15m"] - wf["purge_bars_15m"], 0)})
    return folds


def _family_scores_all(F, active, spec_params_by_family):
    return {
        "M1": st.m1_scores(F, active, spec_params_by_family.get("M1", {})),
        "M2": st.m2_scores(F, active, spec_params_by_family.get("M2", {})),
        "M3": st.m3_scores(F, active, spec_params_by_family.get("M3", {})),
    }


def evaluate_trial(bundle, mats, active, F, spec, config, *, log=print) -> dict:
    opens = mats["opens"]
    close = mats["close"]
    folds = make_folds(opens, config)
    reb = spec["rebalance"]
    horizon = st.REBALANCE_MS[reb] // st.M15_MS

    if spec["family"] == "M1":
        scores = st.m1_scores(F, active, spec["params"])
    elif spec["family"] == "M2":
        scores = st.m2_scores(F, active, spec["params"])
    elif spec["family"] == "M3":
        scores = st.m3_scores(F, active, spec["params"])
    else:
        base = _family_scores_all(F, active, {})
        # utilidad por familia SOLO de folds previos (walk-forward, sin futuro)
        scores = np.full_like(close, np.nan)
        prior_util = {"M1": 0.0, "M2": 0.0, "M3": 0.0}
        for k, fold in enumerate(folds):
            seg = slice(fold["test_start_row"], fold["test_end_row"])
            m4 = st.m4_scores(F, active, spec["params"], base, prior_util)
            scores[seg] = m4[seg]
            # actualizar utilidades con el desempeño del fold k (para folds siguientes)
            for fam, sc in base.items():
                decided = st.weights_schedule(sc, active, F["beta"], F["rv24"], opens, config, reb)
                res = bt.simulate(opens[seg], close[seg], mats["quote"][seg],
                                  mats["adv_usd"][seg], mats["funding_applied"][seg],
                                  decided[seg], config, "TAKER_BASE")
                prior_util[fam] = 0.5 * prior_util[fam] + 0.5 * res["net_return"]

    decided = st.weights_schedule(scores, active, F["beta"], F["rv24"], opens, config, reb)
    eco_rows = np.nonzero((opens >= config["window"]["economic_start_ms"])
                          & (opens < config["splits"]["train"]["end_ms_exclusive"]))[0]
    seg = slice(int(eco_rows[0]), int(eco_rows[-1]) + 1)
    weights_eff = np.vstack([np.zeros((1, decided.shape[1])), decided[:-1]])[seg]

    results = {}
    for scenario in ("TAKER_BASE", "TAKER_ADVERSE"):
        results[scenario] = bt.simulate(opens[seg], close[seg], mats["quote"][seg],
                                        mats["adv_usd"][seg], mats["funding_applied"][seg],
                                        decided[seg], config, scenario)
    base_res = results["TAKER_BASE"]
    summary = bt.summary_metrics(base_res, opens[seg], weights_eff, F["beta"][seg])

    # métricas por fold + IC
    reb_ms = st.REBALANCE_MS[reb]
    is_reb = ((opens + st.M15_MS) % reb_ms) == 0
    fwd = st.forward_returns(close, horizon)
    fold_nets, fold_ics = [], []
    pnl = base_res["pnl_net_series"]
    off = seg.start
    for fold in folds:
        a, b = fold["test_start_row"] - off, fold["test_end_row"] - off
        fold_pnl = pnl[max(a, 0):max(b, 0)]
        fold_nets.append(float(np.prod(1.0 + fold_pnl) - 1.0) if fold_pnl.size else 0.0)
        rows = np.nonzero(is_reb[fold["test_start_row"]:fold["test_end_row"]])[0] + fold["test_start_row"]
        ics = bt.rank_ic(scores, fwd, active, rows)
        fold_ics.append(float(np.mean(ics)) if ics else float("nan"))
    ic_vals = [v for v in fold_ics if not math.isnan(v)]

    metrics = {
        "family": spec["family"], "rebalance": reb, "params": spec["params"],
        "gross_return": base_res["gross_return"],
        "net_taker_base": base_res["net_return"],
        "net_taker_adverse": results["TAKER_ADVERSE"]["net_return"],
        "maxdd_taker_base": base_res["max_drawdown"],
        "maxdd_taker_adverse": results["TAKER_ADVERSE"]["max_drawdown"],
        "costs_taker_base": base_res["costs"],
        "funding_pnl": base_res["funding_pnl"],
        "turnover_total": base_res["turnover_total"],
        "rejected_notional_usd": base_res["rejected_notional_usd"],
        "fold_nets": fold_nets, "fold_ics": fold_ics,
        "rank_ic_mean": float(np.mean(ic_vals)) if ic_vals else 0.0,
        "rank_ic_positive_fold_fraction": (float(np.mean([v > 0 for v in ic_vals]))
                                           if ic_vals else 0.0),
        **summary,
        "pnl_series_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
    }
    return metrics, pnl


def evaluate_gate(metrics: dict, pbo: float, dsr_prob: float, config) -> dict:
    g = config["gate"]
    fold_nets = metrics["fold_nets"]
    frac_pos = float(np.mean([x > 0 for x in fold_nets])) if fold_nets else 0.0
    gross = metrics["gross_return"]
    checks = {
        "gross_positive": gross > float(g["gross_return_gt"]),
        "net_base_positive": metrics["net_taker_base"] > float(g["net_taker_base_gt"]),
        "net_adverse_positive": metrics["net_taker_adverse"] > float(g["net_taker_adverse_gt"]),
        "sharpe_ok": metrics["sharpe"] >= float(g["sharpe_net_taker_base_min"]),
        "dsr_ok": dsr_prob >= float(g["dsr_probability_min"]),
        "pbo_ok": (not math.isnan(pbo)) and pbo <= float(g["pbo_max"]),
        "fold_fraction_ok": frac_pos >= float(g["min_fold_fraction_net_positive"]),
        "ic_mean_positive": metrics["rank_ic_mean"] > float(g["rank_ic_mean_gt"]),
        "ic_fold_fraction_ok": metrics["rank_ic_positive_fold_fraction"] >= float(g["rank_ic_positive_fold_fraction_min"]),
        "maxdd_base_ok": metrics["maxdd_taker_base"] < float(g["maxdd_taker_base_lt"]),
        "maxdd_adverse_ok": metrics["maxdd_taker_adverse"] < float(g["maxdd_taker_adverse_lt"]),
        "cost_fraction_ok": (abs(metrics["costs_taker_base"]) < float(g["cost_fraction_of_gross_max"]) * abs(gross)) if gross > 0 else False,
        "beta_ok": metrics["avg_abs_beta"] <= float(g["max_abs_portfolio_beta"]),
        "net_exposure_ok": metrics["avg_abs_net_exposure"] <= float(g["max_avg_abs_net_exposure"]),
        "day_concentration_ok": metrics["max_day_pnl_fraction"] <= float(g["max_single_day_pnl_fraction"]),
        "month_concentration_ok": metrics["max_month_pnl_fraction"] <= float(g["max_single_month_pnl_fraction"]),
        "asset_concentration_ok": metrics["max_asset_pnl_fraction"] <= float(g["max_single_asset_pnl_fraction"]),
        "active_days_ok": metrics["active_days"] >= int(g["min_active_days_train"]),
        "contributing_symbols_ok": metrics["contributing_symbols"] >= int(g["min_contributing_symbols"]),
    }
    return {"passes": all(checks.values()), "checks": checks,
            "fold_fraction_net_positive": frac_pos}


def run_benchmarks(bundle, mats, active, F, config, *, log=print) -> dict:
    """Benchmarks congelados (diagnósticos; jamás justifican PASS)."""
    opens = mats["opens"]
    close = mats["close"]
    eco_rows = np.nonzero((opens >= config["window"]["economic_start_ms"])
                          & (opens < config["splits"]["train"]["end_ms_exclusive"]))[0]
    seg = slice(int(eco_rows[0]), int(eco_rows[-1]) + 1)

    def net_of(decided):
        res = bt.simulate(opens[seg], close[seg], mats["quote"][seg], mats["adv_usd"][seg],
                          mats["funding_applied"][seg], decided[seg], config, "TAKER_BASE")
        return res["net_return"]

    # market factor: long equal-weight del universo activo, gross 1.0, forced-flat diario
    n, S = close.shape
    ew = np.zeros((n, S))
    counts = active.sum(axis=1)
    rows = counts >= config["portfolio"]["min_long_positions"] + config["portfolio"]["min_short_positions"]
    for t in np.nonzero(rows)[0]:
        ew[t, active[t]] = 1.0 / counts[t]
    day = opens // DAY_MS
    for t in range(n - 2):
        if day[t + 1] != day[min(t + 2, n - 1)]:
            ew[t] = 0.0
    market_net = net_of(ew)

    # random ranks con seeds congelados (misma construcción de cartera)
    randoms = []
    for seed in config["seeds"]["random_rank_seeds"]:
        rng = np.random.default_rng(seed)
        rnd_scores = rng.normal(0, 1, close.shape)
        decided = st.weights_schedule(rnd_scores, active, F["beta"], F["rv24"],
                                      opens, config, "4h")
        randoms.append(net_of(decided))
    result = {"flat_return": 0, "market_factor_net": float(market_net),
              "random_ranks_mean_net": float(np.mean(randoms)),
              "random_ranks_all": [float(x) for x in randoms],
              "no_cost_diagnostic_never_justifies_pass": True}
    log(f"benchmarks: market_net={market_net:+.4f} random_mean={np.mean(randoms):+.4f}", flush=True)
    return result


def run_campaign(bundle, mats, active, F, config, *, registry_path: Path,
                 run_date: str, log=print) -> dict:
    registry = TrialRegistry(registry_path, config)
    specs = build_trial_specs(config)
    trial_pnls: dict[str, np.ndarray] = {}
    completed: list[dict] = []
    for spec in specs:
        state, existing = registry.status_of(spec)
        if state == "COMPLETE":
            # reanudación: reutilizar métricas registradas; replay determinista
            # SOLO para recuperar la serie pnl si el npy no fue persistido
            trial_id = existing["planned"]["trial_id"]
            metrics = existing["complete"]["metrics"]
            pnl_path = registry_path.parent / f"{trial_id}_pnl.npy"
            if pnl_path.is_file():
                pnl = np.load(pnl_path)
            else:
                _, pnl = evaluate_trial(bundle, mats, active, F, spec, config, log=log)
                np.save(pnl_path, pnl)
            trial_pnls[trial_id] = pnl
            completed.append({"trial_id": trial_id, **metrics})
            log(f"{trial_id}: REUSADO del registry (reanudación)", flush=True)
            continue
        trial_id = registry.register(spec, run_date)      # registro ANTES de ejecutar
        t0 = time.time()
        try:
            metrics, pnl = evaluate_trial(bundle, mats, active, F, spec, config, log=log)
        except Exception as exc:
            registry.complete(trial_id, {}, time.time() - t0, errors=[f"{type(exc).__name__}: {exc}"])
            log(f"{trial_id}: ERROR {exc}", flush=True)
            continue
        registry.complete(trial_id, metrics, time.time() - t0)
        np.save(registry_path.parent / f"{trial_id}_pnl.npy", pnl)
        trial_pnls[trial_id] = pnl
        completed.append({"trial_id": trial_id, **metrics})
        log(f"{trial_id}: net_base={metrics['net_taker_base']:+.4f} "
            f"net_adv={metrics['net_taker_adverse']:+.4f} sharpe={metrics['sharpe']:+.2f} "
            f"dd={metrics['maxdd_taker_base']:.4f} IC={metrics['rank_ic_mean']:+.4f} "
            f"turn={metrics['turnover_total']:.0f}", flush=True)

    fold_matrix = np.array([t["fold_nets"] for t in completed]) if completed else np.empty((0, 0))
    pbo = pbo_cscv(fold_matrix) if fold_matrix.size and fold_matrix.shape[0] >= 2 else float("nan")
    sharpes = [t["sharpe"] for t in completed]
    evaluated = []
    for t in completed:
        dsr = deflated_sharpe_probability(trial_pnls[t["trial_id"]], len(specs), sharpes)
        gate = evaluate_gate(t, pbo, dsr["dsr_probability"], config)
        evaluated.append({**t, "dsr_probability": dsr["dsr_probability"],
                          "gate_passes": gate["passes"], "gate_checks": gate["checks"]})
    passers = [e for e in evaluated if e["gate_passes"]]
    selected = max(passers, key=lambda e: e["net_taker_adverse"]) if passers else None
    state = "B10_TRAIN_PASS_SHADOW_ONLY" if selected else "B10_CLOSED_NO_PASS"
    benchmarks = run_benchmarks(bundle, mats, active, F, config, log=log)
    return {"state": state, "run_date": run_date, "n_trials": sum(1 for r in registry.records if r.get("phase") == "PLANNED"),
            "pbo": pbo, "evaluated": evaluated, "benchmarks": benchmarks,
            "selected_candidate": None if selected is None else {
                "trial_id": selected["trial_id"], "family": selected["family"],
                "net_taker_base": selected["net_taker_base"],
                "net_taker_adverse": selected["net_taker_adverse"],
                "sharpe": selected["sharpe"], "dsr_probability": selected["dsr_probability"]}}
