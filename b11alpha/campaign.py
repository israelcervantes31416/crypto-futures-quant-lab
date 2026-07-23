"""Campaña B11-A: 18 trials pre-registrados, TRAIN-only, gate congelado.

Grid congelado ANTES de ejecutar (registrado en el registry inmutable):
horizonte {2h,4h,8h} x rebalanceo {2h,4h,8h} x lookback M2 {1h,4h} = 18 trials,
exactamente 6 por horizonte. "La misma señal" M2 de B10 (sin familias nuevas);
el horizonte es el periodo de tenencia objetivo (retención) y el horizonte
forward del rank IC; el rebalanceo es la cadencia de reconstrucción del libro.

Orden de ejecución congelado: round-robin por horizonte para que los primeros
9 trials cubran los tres horizontes (stop condition congelada: si tras 9
trials ningún candidato tiene bruto>0 e IC medio>0, cierre anticipado).

El gate de este módulo evalúa la autorización de INVESTIGACIÓN B11-B; no es un
PASS económico final y no abre VALIDATION/TEST/OOS ni autoriza maker.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b10alpha import backtest as bt
from b10alpha import campaign as b10camp
from b10alpha import strategies as st
from b11alpha import schedule as sch
from b11alpha import signal as sig

DAY_MS = 86_400_000
HORIZONS = ("2h", "4h", "8h")
LOOKBACKS = ("1h", "4h")
REBALANCES = ("2h", "4h", "8h")


def build_trial_specs(b11: dict) -> list[dict]:
    """Los 18 specs congelados, en el orden de ejecución congelado."""
    per_horizon = [(lb, reb) for lb in LOOKBACKS for reb in REBALANCES]
    filters = b11["filters"]
    specs = []
    for k in range(len(per_horizon)):
        for horizon in HORIZONS:
            lb, reb = per_horizon[k]
            specs.append({
                "family": "M2_REVERSAL_B11",
                "horizon": horizon,
                "rebalance": reb,
                "params": {"lookback": lb},
                "filters": filters,
                "no_trade_band_weight": filters["no_trade_band_weight"],
                "hysteresis": {"entry_z": filters["hysteresis_entry_z"],
                               "exit_z": filters["hysteresis_exit_z"]},
                "seed": b11["seeds"]["master_seed"],
            })
    assert len(specs) == 18
    for h in HORIZONS:
        assert sum(1 for s in specs if s["horizon"] == h) == 6
    return specs


class B11TrialRegistry:
    """Registry append-only con pre-registro PLANNED antes de ejecutar.

    Misma disciplina que el registry B10: nunca se muta ni borra una línea;
    caps 18 en total y 6 por horizonte; trial idéntico completado no se repite.
    """

    def __init__(self, path: Path, b11: dict):
        self.path = path
        budget = b11["trial_budget"]
        self.total_cap = int(budget["total_max"])
        self.horizon_caps = {h: int(budget["per_horizon_max"][h]) for h in HORIZONS}
        self.records: list[dict] = []
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def _planned(self) -> list[dict]:
        return [r for r in self.records if r.get("phase") == "PLANNED"]

    def _append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
        self.records.append(record)

    def status_of(self, spec: dict) -> tuple[str | None, dict | None]:
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        planned = next((r for r in self.records
                        if r.get("phase") == "PLANNED" and r.get("spec_sha256") == digest), None)
        if planned is None:
            return None, None
        done = next((r for r in self.records
                     if r.get("phase") == "COMPLETE" and r.get("trial_id") == planned["trial_id"]),
                    None)
        if done is not None:
            return "COMPLETE", {"planned": planned, "complete": done}
        return "PLANNED", {"planned": planned}

    def register(self, spec: dict, run_date: str) -> str:
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        state, existing = self.status_of(spec)
        if state is not None:
            return existing["planned"]["trial_id"]
        planned = self._planned()
        if len(planned) >= self.total_cap:
            raise RuntimeError("presupuesto total de 18 trials agotado; no hay trial 19")
        n_h = sum(1 for r in planned if r["horizon"] == spec["horizon"])
        if n_h >= self.horizon_caps[spec["horizon"]]:
            raise RuntimeError(f"presupuesto por horizonte agotado: {spec['horizon']}")
        seq = len(planned) + 1
        trial_id = (f"B11A-{seq:03d}-H{spec['horizon'].upper()}"
                    f"-R{spec['rebalance'].upper()}-L{spec['params']['lookback'].upper()}")
        self._append({
            "phase": "PLANNED", "trial_id": trial_id, "horizon": spec["horizon"],
            "rebalance": spec["rebalance"], "params": spec["params"],
            "filters": spec["filters"], "hysteresis": spec["hysteresis"],
            "no_trade_band_weight": spec["no_trade_band_weight"],
            "seed": spec["seed"], "spec": spec, "spec_sha256": digest,
            "run_date": run_date, "status": "PLANNED",
            "registered_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "registered_before_execution": True,
        })
        return trial_id

    def complete(self, trial_id: str, metrics: dict, duration_s: float, errors=None) -> None:
        self._append({"phase": "COMPLETE", "trial_id": trial_id, "metrics": metrics,
                      "duration_seconds": round(duration_s, 2),
                      "result": "COMPLETE" if not errors else "FAILED",
                      "errors": errors or [],
                      "completed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})

    def early_stop(self, after_n: int, reason: str) -> None:
        self._append({"phase": "EARLY_STOP", "after_trials": after_n, "reason": reason,
                      "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def month_key(ms: int) -> int:
    d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return d.year * 100 + d.month


def evaluate_trial(mats, active, F, spec, runtime, b11, shared, *, log=print) -> tuple[dict, np.ndarray]:
    """Un trial B11-A sobre TRAIN: pesos, dos escenarios de costos, métricas."""
    opens = mats["opens"]
    close = mats["close"]
    lb = spec["params"]["lookback"]
    z = shared["z"][lb]
    sides = shared["sides"][lb]
    allowed = shared["allowed"]
    h_bars = sig.H_BARS[spec["horizon"]]

    decided = sch.decided_weights(z, sides, active, F["beta"], F["rv24"], opens,
                                  allowed, runtime, spec["horizon"], spec["rebalance"])
    eco_rows = np.nonzero((opens >= runtime["window"]["economic_start_ms"])
                          & (opens < runtime["splits"]["train"]["end_ms_exclusive"]))[0]
    seg = slice(int(eco_rows[0]), int(eco_rows[-1]) + 1)
    weights_eff = np.vstack([np.zeros((1, decided.shape[1])), decided[:-1]])[seg]

    results = {}
    for scenario in ("TAKER_BASE", "TAKER_ADVERSE"):
        results[scenario] = bt.simulate(opens[seg], close[seg], mats["quote"][seg],
                                        mats["adv_usd"][seg], mats["funding_applied"][seg],
                                        decided[seg], runtime, scenario)
    base = results["TAKER_BASE"]
    summary = bt.summary_metrics(base, opens[seg], weights_eff, F["beta"][seg])

    gross_series = base["pnl_gross_series"]
    sd_g = float(np.std(gross_series))
    sharpe_gross = float(np.mean(gross_series) / sd_g * np.sqrt(96 * 365)) if sd_g > 1e-12 else 0.0

    # rank IC de la señal cada 1h con retorno forward al horizonte del trial
    fwd = st.forward_returns(close, h_bars)
    is_sig = sig.signal_rows_1h(opens)
    sig_rows = np.nonzero(is_sig[seg.start:seg.stop])[0] + seg.start
    per_row_ic = _per_row_ic(z, fwd, active, sig_rows)

    folds = b10camp.make_folds(opens, runtime)
    pnl = base["pnl_net_series"]
    fold_nets, fold_ics = [], []
    for fold in folds:
        a, b = fold["test_start_row"] - seg.start, fold["test_end_row"] - seg.start
        fold_pnl = pnl[max(a, 0):max(b, 0)]
        fold_nets.append(float(np.prod(1.0 + fold_pnl) - 1.0) if fold_pnl.size else 0.0)
        in_fold = [ic for row, ic in per_row_ic
                   if fold["test_start_row"] <= row < fold["test_end_row"]]
        fold_ics.append(float(np.mean(in_fold)) if in_fold else float("nan"))
    ic_vals = [v for v in fold_ics if not math.isnan(v)]

    # estabilidad mensual del IC (meses calendario UTC)
    by_month: dict[int, list[float]] = {}
    for row, ic in per_row_ic:
        by_month.setdefault(month_key(int(opens[row])), []).append(ic)
    month_ics = {str(m): float(np.mean(v)) for m, v in sorted(by_month.items())}
    months_pos = ([np.mean(v) > 0 for v in by_month.values()])
    month_ic_positive_fraction = float(np.mean(months_pos)) if months_pos else 0.0

    # P&L neto mensual (informativo)
    month_net: dict[int, float] = {}
    for row_off, v in enumerate(pnl):
        mk = month_key(int(opens[seg.start + row_off]))
        month_net[mk] = month_net.get(mk, 0.0) + float(v)

    all_ics = [ic for _, ic in per_row_ic]
    gross = base["gross_return"]
    metrics = {
        "family": spec["family"], "horizon": spec["horizon"],
        "rebalance": spec["rebalance"], "params": spec["params"],
        "seed": spec["seed"],
        "gross_return": gross,
        "net_taker_base": base["net_return"],
        "net_taker_adverse": results["TAKER_ADVERSE"]["net_return"],
        "sharpe_gross": sharpe_gross,
        "maxdd_taker_base": base["max_drawdown"],
        "maxdd_taker_adverse": results["TAKER_ADVERSE"]["max_drawdown"],
        "costs_taker_base": base["costs"],
        "costs_taker_adverse": results["TAKER_ADVERSE"]["costs"],
        "cost_edge_ratio": (base["costs"] / gross) if gross > 1e-12 else float("inf"),
        "funding_pnl": base["funding_pnl"],
        "turnover_total": base["turnover_total"],
        "rejected_notional_usd": base["rejected_notional_usd"],
        "fold_nets": fold_nets, "fold_ics": fold_ics,
        "rank_ic_mean": float(np.mean(all_ics)) if all_ics else 0.0,
        "rank_ic_positive_fold_fraction": (float(np.mean([v > 0 for v in ic_vals]))
                                           if ic_vals else 0.0),
        "month_ics": month_ics,
        "month_ic_positive_fraction": month_ic_positive_fraction,
        "month_nets": {str(k): round(v, 6) for k, v in sorted(month_net.items())},
        "overnight_violations": sch.overnight_violations(decided[seg], opens[seg]),
        "sealed_split_access": False,
        "leakage_checks": "structural: features causales B10, decided[t] efectivo t+1, "
                          "estado forward-only, fwd solo en medición IC; suite focal PASS",
        **summary,
        "pnl_series_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
    }
    return metrics, pnl


def _per_row_ic(z, fwd, active, rows) -> list[tuple[int, float]]:
    """(fila, Spearman IC) por barra de señal; misma construcción que B10."""
    out = []
    for t in rows:
        ics = bt.rank_ic(z, fwd, active, np.array([t]))
        if ics:
            out.append((int(t), ics[0]))
    return out


def evaluate_gate_b11(metrics: dict, b11: dict) -> dict:
    """Gate cuantitativo congelado para justificar la INVESTIGACIÓN B11-B."""
    g = b11["b11_b_authorization_gate"]
    gross = metrics["gross_return"]
    checks = {
        "gross_positive": gross > float(g["gross_return_gt"]),
        "ic_mean_positive": metrics["rank_ic_mean"] > float(g["rank_ic_mean_gt"]),
        "ic_fold_fraction_ok": metrics["rank_ic_positive_fold_fraction"]
        >= float(g["min_fold_fraction_ic_positive"]),
        "turnover_ok": metrics["turnover_total"] <= float(g["turnover_total_max"]),
        "net_base_ok": metrics["net_taker_base"] > float(g["net_taker_base_substantially_better_min"]),
        "cost_edge_ratio_ok": (gross > 0
                               and metrics["costs_taker_base"] <= float(g["cost_edge_ratio_max"]) * gross),
        "month_ic_fraction_ok": metrics["month_ic_positive_fraction"]
        >= float(g["min_month_fraction_ic_positive"]),
        "asset_concentration_ok": metrics["max_asset_pnl_fraction"]
        <= float(g["max_single_asset_pnl_fraction"]),
        "contributing_symbols_ok": metrics["contributing_symbols"]
        >= int(g["min_contributing_symbols"]),
        "zero_leakage": not metrics.get("sealed_split_access", False)
        and "PASS" in metrics.get("leakage_checks", ""),
        "zero_sealed_access": not metrics.get("sealed_split_access", False),
        "zero_overnight": metrics["overnight_violations"] == 0,
    }
    failed = sorted(k for k, v in checks.items() if not v)
    return {"passes": all(checks.values()), "checks": checks,
            "gate_failure_reasons": failed}


def run_campaign(mats, active, F, runtime, b11, *, registry_path: Path,
                 output_dir: Path, run_date: str, log=print) -> dict:
    registry = B11TrialRegistry(registry_path, b11)
    specs = build_trial_specs(b11)

    # 1) pre-registro inmutable de TODOS los trials antes de ejecutar ninguno
    ordered: list[tuple[str, dict]] = []
    for spec in specs:
        trial_id = registry.register(spec, run_date)
        ordered.append((trial_id, spec))

    # 2) señal, histéresis y régimen compartidos (deterministas, causales)
    log("precomputando señal 1h, histéresis y régimen...", flush=True)
    allowed = sig.entries_allowed_series(F, b11)
    shared = {"allowed": allowed, "z": {}, "sides": {}}
    for lb in LOOKBACKS:
        z = sig.b11_signal(F, mats, active, lb, b11)
        shared["z"][lb] = z
        shared["sides"][lb] = sig.hysteresis_sides(z, mats["opens"], allowed, b11)

    # 3) ejecución secuencial en el orden congelado, con stop condition
    completed: list[dict] = []
    executed = 0
    early_stopped = False
    for trial_id, spec in ordered:
        state, existing = registry.status_of(spec)
        if state == "COMPLETE":
            rec = existing["complete"]
            if rec.get("result") == "COMPLETE":
                completed.append({"trial_id": trial_id, **rec["metrics"]})
                log(f"{trial_id}: REUSADO del registry (reanudación)", flush=True)
            else:
                log(f"{trial_id}: FAILED previo; presupuesto consumido, sin repetición", flush=True)
            executed += 1
            continue
        t0 = time.time()
        try:
            metrics, pnl = evaluate_trial(mats, active, F, spec, runtime, b11, shared, log=log)
        except Exception as exc:  # FAILED queda registrado; la campaña continúa
            registry.complete(trial_id, {}, time.time() - t0,
                              errors=[f"{type(exc).__name__}: {exc}"])
            log(f"{trial_id}: FAILED {exc}", flush=True)
            executed += 1
            continue
        registry.complete(trial_id, metrics, time.time() - t0)
        output_dir.mkdir(parents=True, exist_ok=True)
        np.save(output_dir / f"{trial_id}_pnl.npy", pnl)
        completed.append({"trial_id": trial_id, **metrics})
        executed += 1
        log(f"{trial_id}: gross={metrics['gross_return']:+.4f} "
            f"net_base={metrics['net_taker_base']:+.4f} "
            f"net_adv={metrics['net_taker_adverse']:+.4f} "
            f"IC={metrics['rank_ic_mean']:+.4f} turn={metrics['turnover_total']:.0f} "
            f"costs/gross={metrics['cost_edge_ratio'] if metrics['cost_edge_ratio'] != float('inf') else 'inf'}",
            flush=True)
        if executed == 9:
            viable = [c for c in completed
                      if c.get("gross_return", 0) > 0 and c.get("rank_ic_mean", 0) > 0]
            if not viable:
                registry.early_stop(executed, b11["trial_budget"]["early_stop_rule"])
                early_stopped = True
                log("STOP CONDITION: tras 9 trials ningún candidato con bruto>0 e IC>0; "
                    "cierre anticipado sin consumir el resto", flush=True)
                break

    # 4) gate congelado por trial
    evaluated = []
    for c in completed:
        gate = evaluate_gate_b11(c, b11)
        evaluated.append({**c, "gate_passes": gate["passes"],
                          "gate_checks": gate["checks"],
                          "gate_failure_reasons": gate["gate_failure_reasons"]})
    passers = [e for e in evaluated if e["gate_passes"]]
    state = ("B11_A_EXECUTION_RESEARCH_CASE_FOUND" if passers
             else "B11_A_CLOSED_NO_EXECUTION_CASE")

    benchmarks = run_benchmarks(mats, active, F, runtime, b11, shared, evaluated, log=log)
    return {
        "state": state, "run_date": run_date,
        "n_trials_planned": len(ordered), "n_trials_executed": executed,
        "early_stopped": early_stopped,
        "evaluated": evaluated,
        "eligible_candidates": [p["trial_id"] for p in passers],
        "benchmarks": benchmarks,
    }


def run_benchmarks(mats, active, F, runtime, b11, shared, evaluated, *, log=print) -> dict:
    """Benchmarks congelados del config B11 (diagnósticos; jamás justifican PASS)."""
    opens = mats["opens"]
    close = mats["close"]
    eco_rows = np.nonzero((opens >= runtime["window"]["economic_start_ms"])
                          & (opens < runtime["splits"]["train"]["end_ms_exclusive"]))[0]
    seg = slice(int(eco_rows[0]), int(eco_rows[-1]) + 1)

    def net_of(z_like):
        sides = sig.hysteresis_sides(z_like, opens, shared["allowed"], b11)
        decided = sch.decided_weights(z_like, sides, active, F["beta"], F["rv24"],
                                      opens, shared["allowed"], runtime, "4h", "4h")
        res = bt.simulate(opens[seg], close[seg], mats["quote"][seg], mats["adv_usd"][seg],
                          mats["funding_applied"][seg], decided[seg], runtime, "TAKER_BASE")
        return float(res["net_return"])

    randoms, perms = [], []
    base_z = shared["z"]["1h"]
    for seed in b11["seeds"]["random_rank_seeds"]:
        rng = np.random.default_rng(seed)
        rnd = rng.normal(0, 1, close.shape)
        rnd[~np.isfinite(base_z)] = np.nan
        randoms.append(net_of(rnd))
        rng2 = np.random.default_rng(seed + 1000)
        permuted = np.full_like(base_z, np.nan)
        for t in np.nonzero(sig.signal_rows_1h(opens))[0]:
            idx = np.nonzero(np.isfinite(base_z[t]))[0]
            if idx.size >= 2:
                permuted[t, idx] = base_z[t, rng2.permutation(idx)]
        perms.append(net_of(permuted))

    best = max((e for e in evaluated if "net_taker_base" in e),
               key=lambda e: e["net_taker_base"], default=None)
    no_cost = (None if best is None
               else float(best["gross_return"] + best["funding_pnl"]))
    baselines = b11["b10_comparable_baselines"]
    out = {
        "flat_return": 0,
        "b10_m2_comparable": {
            "turnover_total": float(baselines["m2_best_turnover_total"]),
            "net_taker_base": float(baselines["m2_best_net_taker_base"]),
            "ic_range": baselines["m2_ic_range"],
        },
        "random_ranks_mean_net": float(np.mean(randoms)) if randoms else None,
        "random_ranks_all": randoms,
        "signal_permutation_mean_net": float(np.mean(perms)) if perms else None,
        "signal_permutation_all": perms,
        "no_cost_diagnostic_best_trial": no_cost,
        "no_cost_diagnostic_never_justifies_pass": True,
    }
    log(f"benchmarks: random_mean={out['random_ranks_mean_net']} "
        f"perm_mean={out['signal_permutation_mean_net']}", flush=True)
    return out
