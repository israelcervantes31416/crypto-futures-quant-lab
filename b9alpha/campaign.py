"""B9 TRAIN campaign: immutable trial registry, PBO (CSCV), Deflated Sharpe, gate.

The research budget is capped at 48 trials (M1<=8, M2<=24, CRG-CAE<=16). Every
trial is registered with full provenance and is never overwritten or reused. A
candidate can only reach B9_TRAIN_PASS_SHADOW_ONLY if it meets every gate
criterion simultaneously (STRESS can never rescue). The expected outcome, given
the stringency and prior campaigns, is a disciplined close — no result is forced.
"""
from __future__ import annotations

import hashlib
import itertools
import math

import numpy as np

from b2data import artifacts as b2art
from b9alpha import validation as val

EULER = 0.5772156649015329


# --------------------------------------------------------------------------- #
# Normal CDF / inverse (no scipy)
# --------------------------------------------------------------------------- #
def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _inv_norm(p: float) -> float:
    # Acklam's rational approximation
    p = min(max(p, 1e-12), 1 - 1e-12)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def deflated_sharpe_probability(returns: np.ndarray, n_trials: int,
                                trial_sharpes: list[float]) -> dict:
    """DSR probability that the observed per-bar Sharpe exceeds the deflated benchmark."""
    r = returns[returns != 0.0]
    t = int(r.size)
    if t < 8:
        return {"dsr_probability": 0.0, "observed_sharpe": 0.0, "sr0": 0.0, "T": t}
    mu = float(np.mean(r)); sd = float(np.std(r))
    if sd <= 1e-12:
        return {"dsr_probability": 0.0, "observed_sharpe": 0.0, "sr0": 0.0, "T": t}
    sr = mu / sd
    m = (r - mu) / sd
    skew = float(np.mean(m ** 3))
    kurt = float(np.mean(m ** 4))
    var_sr = float(np.var(trial_sharpes)) if len(trial_sharpes) > 1 else (1.0 / t)
    if var_sr <= 0:
        var_sr = 1.0 / t
    n = max(n_trials, 1)
    sr0 = math.sqrt(var_sr) * ((1 - EULER) * _inv_norm(1 - 1.0 / n)
                               + EULER * _inv_norm(1 - 1.0 / (n * math.e)))
    denom = math.sqrt(max(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr, 1e-9))
    dsr = _norm_cdf((sr - sr0) * math.sqrt(t - 1) / denom)
    return {"dsr_probability": float(dsr), "observed_sharpe": sr, "sr0": float(sr0), "T": t}


def pbo_cscv(fold_matrix: np.ndarray) -> float:
    """Probability of Backtest Overfitting via combinatorially-symmetric CV.

    fold_matrix: (n_trials, n_folds) per-fold net returns. Returns PBO in [0,1].
    """
    n_trials, s = fold_matrix.shape
    if n_trials < 2 or s < 4 or s % 2 != 0:
        return float("nan")
    groups = list(range(s))
    combos = list(itertools.combinations(groups, s // 2))
    logits = []
    for is_cols in combos:
        oos_cols = [g for g in groups if g not in is_cols]
        is_perf = fold_matrix[:, list(is_cols)].mean(axis=1)
        oos_perf = fold_matrix[:, oos_cols].mean(axis=1)
        best = int(np.argmax(is_perf))
        # relative OOS rank of the IS-best trial (1=worst .. n=best)
        order = np.argsort(oos_perf)
        rank = int(np.nonzero(order == best)[0][0]) + 1
        omega = rank / (n_trials + 1)
        omega = min(max(omega, 1e-6), 1 - 1e-6)
        logits.append(math.log(omega / (1 - omega)))
    return float(np.mean([lg <= 0 for lg in logits]))


class TrialRegistry:
    """Append-only, immutable trial registry with full provenance."""

    def __init__(self, config: dict, run_date: str):
        self.config = config
        self.run_date = run_date
        self.trials: list[dict] = []
        self._ids: set[str] = set()
        budget = config["trial_budget"]
        self.caps = {"M1": budget["m1_max"], "M2": budget["m2_max"], "CRG-CAE": budget["crg_cae_max"]}
        self.total_cap = budget["total_max"]

    def _family_count(self, family: str) -> int:
        return sum(1 for t in self.trials if t["family"] == family)

    def spec_hash(self, spec: dict) -> str:
        return hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()

    def register(self, spec: dict, metrics: dict, duration_s: float,
                 errors=None) -> dict:
        family = spec["family"]
        if len(self.trials) >= self.total_cap:
            raise RuntimeError("trial budget total cap reached (48); no trial 49+")
        if self._family_count(family) >= self.caps[family]:
            raise RuntimeError(f"family cap reached for {family}")
        digest = self.spec_hash(spec)
        if digest in self._ids:
            raise RuntimeError("identical trial spec already registered; no repeats")
        trial_id = f"B9-{family}-{len(self.trials)+1:03d}-{self.run_date}"
        self._ids.add(digest)
        record = {
            "trial_id": trial_id,
            "timestamp": self.run_date,
            "family": family,
            "spec": spec,
            "spec_sha256": digest,
            "seed": spec.get("seed"),
            "folds": self.config["walkforward"]["n_folds"],
            "embargo_bars": self.config["walkforward"]["embargo_bars"],
            "drop_groups": spec.get("drop_groups", []),
            "uncertainty_max": spec.get("uncertainty_max"),
            "metrics": _public_metrics(metrics),
            "duration_seconds": round(duration_s, 3),
            "result": "COMPLETE" if not errors else "ERROR",
            "errors": errors or [],
        }
        self.trials.append(record)
        return record


def _public_metrics(m: dict) -> dict:
    keep = ("gross_return", "fees", "slippage", "net_base", "net_adverse", "net_stress",
            "maxdd_base", "maxdd_adverse", "turnover", "entries", "active_days",
            "max_day_pnl_fraction", "max_month_pnl_fraction", "fold_nets", "sharpe_base",
            "cost_fraction_of_gross", "per_symbol_net_base")
    return {k: m[k] for k in keep if k in m}


def evaluate_gate(metrics: dict, pbo: float, dsr_prob: float, config: dict) -> dict:
    g = config["gate"]
    fold_nets = metrics["fold_nets"]
    frac_pos = (sum(1 for x in fold_nets if x > 0) / len(fold_nets)) if fold_nets else 0.0
    checks = {
        "gross_positive": metrics["gross_return"] > 0.0,
        "net_base_positive": metrics["net_base"] > 0.0,
        "net_adverse_positive": metrics["net_adverse"] > 0.0,
        "dsr_ok": dsr_prob >= float(g["dsr_probability_min"]),
        "pbo_ok": (not math.isnan(pbo)) and pbo <= float(g["pbo_max"]),
        "fold_fraction_ok": frac_pos >= float(g["min_fold_fraction_net_positive"]),
        "active_days_ok": metrics["active_days"] >= int(g["min_active_utc_days"]),
        "maxdd_ok": metrics["maxdd_base"] < float(g["max_drawdown_base_strictly_less_than"]),
        "cost_fraction_ok": metrics["cost_fraction_of_gross"] < float(g["cost_fraction_of_gross_max"]),
        "day_concentration_ok": metrics["max_day_pnl_fraction"] <= float(g["max_single_day_pnl_fraction"]),
        "month_concentration_ok": metrics["max_month_pnl_fraction"] <= float(g["max_single_month_pnl_fraction"]),
    }
    return {"passes": all(checks.values()), "checks": checks,
            "fold_fraction_net_positive": frac_pos, "pbo": pbo, "dsr_probability": dsr_prob}


def build_trial_specs(config: dict) -> list[dict]:
    """Bounded, distinct trial grid (<= budget). Uses fewer than the 48 cap."""
    groups = config["features"]["groups"]
    specs: list[dict] = []
    # M1: uncertainty sweep + two ablations
    for u in ("0.55", "0.65"):
        specs.append({"family": "M1", "seed": 0, "uncertainty_max": u, "drop_groups": []})
    specs.append({"family": "M1", "seed": 0, "uncertainty_max": "0.6", "drop_groups": ["F_structure"]})
    specs.append({"family": "M1", "seed": 0, "uncertainty_max": "0.6", "drop_groups": ["C_volume_flow"]})
    # M2: seeds x uncertainty x ablations
    for seed in (1, 2, 3):
        for u in ("0.55", "0.65"):
            specs.append({"family": "M2", "seed": seed, "uncertainty_max": u, "drop_groups": []})
    specs.append({"family": "M2", "seed": 1, "uncertainty_max": "0.6", "drop_groups": ["D_funding_basis"]})
    specs.append({"family": "M2", "seed": 2, "uncertainty_max": "0.6", "drop_groups": ["F_structure"]})
    # M3 CRG-CAE: seeds x uncertainty
    for seed in (1, 2):
        for u in ("0.55", "0.65"):
            specs.append({"family": "CRG-CAE", "seed": seed, "uncertainty_max": u, "drop_groups": []})
    specs.append({"family": "CRG-CAE", "seed": 1, "uncertainty_max": "0.6", "drop_groups": ["E_classic"]})
    return specs


def run_campaign(bundle: dict, feats: dict, targets: dict, regimes: dict, *,
                 run_date: str, log=print) -> dict:
    """Execute the bounded TRAIN campaign and evaluate the B9 gate. No forcing."""
    import time
    config = bundle["config"]
    specs = build_trial_specs(config)
    registry = TrialRegistry(config, run_date)
    trial_returns: dict[str, np.ndarray] = {}
    for spec in specs:
        t = time.time()
        errors = None
        try:
            m = val.evaluate_trial(
                bundle, feats, targets, regimes, family=spec["family"],
                seed=spec["seed"], drop_groups=spec["drop_groups"],
                uncertainty_max=float(spec["uncertainty_max"]))
        except Exception as exc:  # a failed trial is registered, never hidden
            rec = registry.register(spec, {"fold_nets": [], "sharpe_base": 0.0}, time.time() - t,
                                    errors=[f"{type(exc).__name__}: {exc}"])
            log(f"{rec['trial_id']}: ERROR {exc}")
            continue
        rec = registry.register(spec, m, time.time() - t, errors=errors)
        trial_returns[rec["trial_id"]] = m["r_base"]
        log(f"{rec['trial_id']}: net_base={m['net_base']:+.5f} net_adv={m['net_adverse']:+.5f} "
            f"maxdd={m['maxdd_base']:.4f} entries={m['entries']} days={m['active_days']} "
            f"folds+={sum(x > 0 for x in m['fold_nets'])}/{len(m['fold_nets'])} sharpe={m['sharpe_base']:.2f}")

    ok = [t for t in registry.trials if t["result"] == "COMPLETE"]
    fold_matrix = np.array([t["metrics"]["fold_nets"] for t in ok]) if ok else np.empty((0, 0))
    pbo = pbo_cscv(fold_matrix) if fold_matrix.size and fold_matrix.shape[0] >= 2 else float("nan")
    trial_sharpes = [t["metrics"]["sharpe_base"] for t in ok]

    evaluated = []
    for t in ok:
        r = trial_returns.get(t["trial_id"])
        dsr = deflated_sharpe_probability(r, len(specs), trial_sharpes) if r is not None else {"dsr_probability": 0.0}
        gate = evaluate_gate(t["metrics"], pbo, dsr["dsr_probability"], config)
        evaluated.append({"trial_id": t["trial_id"], "family": t["family"],
                          "metrics": t["metrics"], "dsr": dsr, "gate": gate})

    passers = [e for e in evaluated if e["gate"]["passes"]]
    selected = None
    if passers:
        # at most one; prefer the most cost-robust (highest ADVERSE net)
        selected = max(passers, key=lambda e: e["metrics"]["net_adverse"])
    state = "B9_TRAIN_PASS_SHADOW_ONLY" if selected else "B9_CLOSED_NO_PASS"
    return {
        "state": state,
        "run_date": run_date,
        "n_trials": len(registry.trials),
        "n_trials_by_family": {f: sum(1 for t in registry.trials if t["family"] == f)
                               for f in ("M1", "M2", "CRG-CAE")},
        "pbo": pbo,
        "trials": registry.trials,
        "evaluated": [{"trial_id": e["trial_id"], "family": e["family"],
                       "dsr_probability": e["dsr"]["dsr_probability"],
                       "gate_passes": e["gate"]["passes"],
                       "gate_checks": e["gate"]["checks"],
                       "fold_fraction_net_positive": e["gate"]["fold_fraction_net_positive"]}
                      for e in evaluated],
        "selected_candidate": None if not selected else {
            "trial_id": selected["trial_id"], "family": selected["family"],
            "metrics": selected["metrics"], "dsr_probability": selected["dsr"]["dsr_probability"],
        },
    }
