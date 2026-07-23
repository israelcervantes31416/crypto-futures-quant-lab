"""Campaña B12: registry inmutable por etapas, métricas económicas y gates.

Etapa 1 (falsificación, ≤18) y etapa 2 (profundización, ≤12); total ≤30; cada
experimento se registra ANTES de ejecutarse; sin experimento 31; los fallidos
se reportan íntegros. La regla de promoción y el gate finalista están
congelados en el config y NO se debilitan tras observar resultados.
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
from b9alpha.campaign import deflated_sharpe_probability, pbo_cscv
from b10alpha import backtest as bt
from b10alpha import campaign as b10camp
from b11alpha.attribution import engine_held, seg_returns
from b12alpha import strategies as st

DAY_MS = 86_400_000
REGISTRY_PATH = Path(__file__).resolve().parents[1] / \
    "docs/gates/b12/evidence/B12_EXPERIMENT_REGISTRY.jsonl"


def month_key(ms: int) -> int:
    d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return d.year * 100 + d.month


def stage1_specs() -> list[dict]:
    """Los 12 experimentos de falsificación congelados (≤18 permitidos)."""
    e = []

    def add(family, tag, params, hypothesis):
        e.append({"family": family, "tag": tag, "params": params,
                  "stage": 1, "hypothesis": hypothesis})

    add("DAY_TSMOM", "SYM-H12", {"hour": 12, "z_entry": 1.0, "side_mode": "sym"},
        "continuación del movimiento del día a partir del mediodía UTC (ambos lados)")
    add("DAY_TSMOM", "SHORT-H12", {"hour": 12, "z_entry": 1.0, "side_mode": "short"},
        "continuación bajista intradía (cascadas): solo cortos desde mediodía")
    add("DAY_TSMOM", "LONG-H12", {"hour": 12, "z_entry": 1.0, "side_mode": "long"},
        "continuación alcista intradía: solo largos desde mediodía")
    add("DAY_TSMOM", "SYM-H08", {"hour": 8, "z_entry": 1.0, "side_mode": "sym"},
        "continuación temprana (tras el funding 08:00) con tenencia larga")
    add("DAY_TSMOM", "SYM-H16", {"hour": 16, "z_entry": 1.0, "side_mode": "sym"},
        "continuación tardía con tenencia corta hacia el cierre")
    add("RESIDUAL_DAY_TSMOM", "SYM-H12", {"hour": 12, "z_entry": 1.0, "side_mode": "sym"},
        "continuación idiosincrática (residual vs mercado) desde mediodía")
    add("BREAKOUT_RANGE", "LONG", {"side_mode": "long"},
        "ruptura alcista del rango trailing 24h con tenencia hasta el cierre")
    add("BREAKOUT_RANGE", "SHORT", {"side_mode": "short"},
        "ruptura bajista del rango trailing 24h (cascadas de liquidación)")
    add("VOL_COMPRESSION_BREAKOUT", "SYM", {"side_mode": "sym"},
        "ruptura tras compresión de volatilidad (rv24 < 0.6x media 30d)")
    add("FUNDING_EVENT_CARRY", "EVENT-2H", {"mode": "event", "threshold": 0.0005,
                                            "top_k": 2, "hold_bars": 8},
        "captura del evento de funding 08/16 UTC contra el lado que paga")
    add("FUNDING_EVENT_CARRY", "HOLD-DAY", {"mode": "hold_day", "top_k": 2},
        "carry intradía completo contra funding trailing 3d extremo")
    add("REVERSAL_OFFSPRING_SHORT_ONLY", "DISP-2H", {"top_k": 2, "hold_bars": 8},
        "corto de ganadores 2h extremos con dispersión caliente (hallazgo B11)")
    assert len(e) == 12
    return e


class B12Registry:
    """Append-only con pre-registro PLANNED; caps 18/12/30 por etapa/total."""

    def __init__(self, path: Path, b12: dict):
        self.path = path
        budget = b12["experiment_budget"]
        self.total_cap = int(budget["total_max"])
        self.stage_caps = {1: int(budget["stage1_falsification_max"]),
                           2: int(budget["stage2_deepening_max"])}
        self.records: list[dict] = []
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def _planned(self, stage=None):
        out = [r for r in self.records if r.get("phase") == "PLANNED"]
        if stage is not None:
            out = [r for r in out if r.get("stage") == stage]
        return out

    def _append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
        self.records.append(record)

    def status_of(self, spec: dict):
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        planned = next((r for r in self.records if r.get("phase") == "PLANNED"
                        and r.get("spec_sha256") == digest), None)
        if planned is None:
            return None, None
        done = next((r for r in self.records if r.get("phase") == "COMPLETE"
                     and r.get("experiment_id") == planned["experiment_id"]), None)
        if done is not None:
            return "COMPLETE", {"planned": planned, "complete": done}
        return "PLANNED", {"planned": planned}

    def register(self, spec: dict, run_date: str) -> str:
        digest = hashlib.sha256(b2art.canonical_json_bytes(spec)).hexdigest()
        state, existing = self.status_of(spec)
        if state is not None:
            return existing["planned"]["experiment_id"]
        if len(self._planned()) >= self.total_cap:
            raise RuntimeError("presupuesto total de 30 experimentos agotado; no hay experimento 31")
        stage = int(spec["stage"])
        if len(self._planned(stage)) >= self.stage_caps[stage]:
            raise RuntimeError(f"presupuesto de etapa {stage} agotado")
        seq = len(self._planned()) + 1
        exp_id = f"B12-E{seq:02d}-{spec['family']}-{spec['tag']}"
        self._append({"phase": "PLANNED", "experiment_id": exp_id,
                      "family": spec["family"], "tag": spec["tag"],
                      "stage": stage, "hypothesis": spec["hypothesis"],
                      "spec": spec, "spec_sha256": digest, "run_date": run_date,
                      "seed": 20260725,
                      "registered_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "registered_before_execution": True})
        return exp_id

    def complete(self, exp_id: str, metrics: dict, duration_s: float, errors=None) -> None:
        self._append({"phase": "COMPLETE", "experiment_id": exp_id, "metrics": metrics,
                      "duration_seconds": round(duration_s, 2),
                      "result": "COMPLETE" if not errors else "FAILED",
                      "errors": errors or [],
                      "completed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})

    def note(self, kind: str, payload: dict) -> None:
        self._append({"phase": kind, **payload,
                      "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def eco_segment(opens: np.ndarray, runtime) -> slice:
    rows = np.nonzero((opens >= runtime["window"]["economic_start_ms"])
                      & (opens < runtime["splits"]["train"]["end_ms_exclusive"]))[0]
    return slice(int(rows[0]), int(rows[-1]) + 1)


def evaluate_experiment(decided, mats, runtime, folds, seg) -> tuple[dict, np.ndarray]:
    opens = mats["opens"]
    results = {}
    for scenario in ("TAKER_BASE", "TAKER_ADVERSE"):
        results[scenario] = bt.simulate(opens[seg], mats["close"][seg], mats["quote"][seg],
                                        mats["adv_usd"][seg], mats["funding_applied"][seg],
                                        decided[seg], runtime, scenario)
    base = results["TAKER_BASE"]
    pnl = base["pnl_net_series"]
    sd = float(np.std(pnl))
    sharpe = float(np.mean(pnl) / sd * np.sqrt(96 * 365)) if sd > 1e-12 else 0.0
    gross_series = base["pnl_gross_series"]

    held = engine_held(decided[seg], mats["quote"][seg], opens[seg], runtime, day_flat=True)
    r_seg = seg_returns(mats["close"][seg])
    long_gross = float(np.sum(np.where(held > 0, held, 0.0) * r_seg))
    short_gross = float(np.sum(np.where(held < 0, held, 0.0) * r_seg))
    per_symbol = np.sum(held * r_seg, axis=0)
    sym_abs = np.abs(per_symbol)
    contributing = int(np.sum(sym_abs > 1e-6))
    max_sym_share = float(sym_abs.max() / sym_abs.sum()) if sym_abs.sum() > 0 else 0.0

    seg_opens = opens[seg]
    months_net: dict[int, float] = {}
    days_net: dict[int, float] = {}
    for t in range(pnl.size):
        mk = month_key(int(seg_opens[t]))
        months_net[mk] = months_net.get(mk, 0.0) + float(pnl[t])
        dk = int(seg_opens[t] // DAY_MS)
        days_net[dk] = days_net.get(dk, 0.0) + float(pnl[t])
    total_abs_m = sum(abs(v) for v in months_net.values()) or 1.0
    total_abs_d = sum(abs(v) for v in days_net.values()) or 1.0
    month_pos_frac = float(np.mean([v > 0 for v in months_net.values()])) if months_net else 0.0
    max_month_share = max((abs(v) for v in months_net.values()), default=0.0) / total_abs_m
    max_day_share = max((abs(v) for v in days_net.values()), default=0.0) / total_abs_d

    fold_nets, fold_gross = [], []
    for fold in folds:
        a, b = fold["test_start_row"] - seg.start, fold["test_end_row"] - seg.start
        fp = pnl[max(a, 0):max(b, 0)]
        fg = gross_series[max(a, 0):max(b, 0)]
        fold_nets.append(float(np.prod(1.0 + fp) - 1.0) if fp.size else 0.0)
        fold_gross.append(float(np.sum(fg)))

    gross = base["gross_return"]
    turnover = base["turnover_total"]
    active_days = int(np.sum([abs(v) > 1e-12 for v in days_net.values()]))
    # trades por segmentación de tenencia (lado constante)
    n_trades = _count_trades(held)
    metrics = {
        "gross_return": gross,
        "net_taker_base": base["net_return"],
        "net_taker_adverse": results["TAKER_ADVERSE"]["net_return"],
        "sharpe_net_base": sharpe,
        "maxdd_taker_base": base["max_drawdown"],
        "maxdd_taker_adverse": results["TAKER_ADVERSE"]["max_drawdown"],
        "costs_taker_base": base["costs"],
        "costs_taker_adverse": results["TAKER_ADVERSE"]["costs"],
        "funding_pnl": base["funding_pnl"],
        "turnover_total": turnover,
        "gross_per_unit_turnover": (gross / turnover) if turnover > 0 else 0.0,
        "n_trades": n_trades,
        "gross_per_trade": (gross / n_trades) if n_trades else 0.0,
        "long_gross": long_gross, "short_gross": short_gross,
        "contributing_symbols": contributing,
        "max_asset_pnl_fraction": max_sym_share,
        "max_month_pnl_fraction": float(max_month_share),
        "max_day_pnl_fraction": float(max_day_share),
        "month_net_positive_fraction": month_pos_frac,
        "months_net": {str(k): round(v, 6) for k, v in sorted(months_net.items())},
        "fold_nets": fold_nets, "fold_gross": fold_gross,
        "fold_net_positive_fraction": (float(np.mean([x > 0 for x in fold_nets]))
                                       if fold_nets else 0.0),
        "fold_gross_positive_fraction": (float(np.mean([x > 0 for x in fold_gross]))
                                         if fold_gross else 0.0),
        "active_days": active_days,
        "overnight_violations": _overnight_violations(decided[seg], seg_opens),
        "sealed_split_access": False,
        "pnl_series_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
    }
    return metrics, pnl


def _count_trades(held: np.ndarray) -> int:
    n, S = held.shape
    count = 0
    for s in range(S):
        side = np.sign(held[:, s])
        prev = 0
        for t in range(n):
            if side[t] != 0 and side[t] != prev:
                count += 1
            prev = side[t]
    return count


def _overnight_violations(decided_seg: np.ndarray, opens_seg: np.ndarray) -> int:
    day = opens_seg // DAY_MS
    n = decided_seg.shape[0]
    count = 0
    for t in range(n - 2):
        if day[t + 2] != day[t + 1]:
            if np.abs(decided_seg[t]).sum() > 1e-12:
                count += 1
    return count


def stage1_promotes(metrics: dict) -> tuple[bool, list[str]]:
    """Regla de promoción congelada (config.experiment_budget)."""
    reasons = []
    if not metrics["gross_return"] > 0:
        reasons.append("gross<=0")
    if not metrics["gross_per_unit_turnover"] >= 0.0003:
        reasons.append("gross/turnover<3bps")
    if not metrics["max_asset_pnl_fraction"] <= 0.60:
        reasons.append("concentracion_simbolo>0.60")
    if not metrics["fold_gross_positive_fraction"] >= 0.5:
        reasons.append("folds_bruto_positivos<4/8")
    return (len(reasons) == 0, reasons)


def finalist_gate(metrics: dict, b12: dict, *, dsr_prob: float | None = None,
                  pbo: float | None = None) -> dict:
    g = b12["finalist_gate"]
    gross = metrics["gross_return"]
    adverse = metrics["net_taker_adverse"]
    adverse_ok = adverse > 0 or (
        adverse > float(g["net_taker_adverse_floor"])
        and gross >= float(g["adverse_fallback_gross_over_costs_adverse_min"])
        * metrics["costs_taker_adverse"])
    checks = {
        "gross_positive": gross > float(g["gross_return_gt"]),
        "net_base_ok": metrics["net_taker_base"] >= float(g["net_taker_base_min"]),
        "net_adverse_ok": bool(adverse_ok),
        "sharpe_ok": metrics["sharpe_net_base"] >= float(g["sharpe_net_base_min"]),
        "maxdd_base_ok": metrics["maxdd_taker_base"] < float(g["maxdd_taker_base_lt"]),
        "maxdd_adverse_ok": metrics["maxdd_taker_adverse"] < float(g["maxdd_taker_adverse_lt"]),
        "fold_fraction_ok": metrics["fold_net_positive_fraction"]
        >= float(g["min_fold_fraction_net_positive"]),
        "month_fraction_ok": metrics["month_net_positive_fraction"]
        >= float(g["min_month_fraction_net_positive"]),
        "symbols_ok": metrics["contributing_symbols"] >= int(g["min_contributing_symbols"]),
        "asset_concentration_ok": metrics["max_asset_pnl_fraction"]
        <= float(g["max_single_asset_pnl_fraction"]),
        "month_concentration_ok": metrics["max_month_pnl_fraction"]
        <= float(g["max_single_month_pnl_fraction"]),
        "day_concentration_ok": metrics["max_day_pnl_fraction"]
        <= float(g["max_single_day_pnl_fraction"]),
        "edge_per_turnover_ok": metrics["gross_per_unit_turnover"]
        >= float(g["gross_per_unit_turnover_min"]),
        "zero_overnight": metrics["overnight_violations"] == 0,
        "zero_sealed": not metrics["sealed_split_access"],
    }
    if dsr_prob is not None:
        checks["dsr_ok"] = dsr_prob >= float(g["dsr_probability_min"])
    if pbo is not None and not math.isnan(pbo):
        checks["pbo_ok"] = pbo <= float(g["pbo_max"])
    failed = sorted(k for k, v in checks.items() if not v)
    return {"passes": all(checks.values()), "checks": checks, "failed": failed}


def run_experiments(specs: list[dict], sig, mats, active, runtime, b12,
                    registry: B12Registry, *, run_date: str,
                    output_dir: Path | None = None, log=print) -> list[dict]:
    """Registra (si hace falta) y ejecuta secuencialmente los specs dados."""
    opens = mats["opens"]
    seg = eco_segment(opens, runtime)
    folds = b10camp.make_folds(opens, runtime)
    out = []
    for spec in specs:
        exp_id = registry.register(spec, run_date)
        state, existing = registry.status_of(spec)
        if state == "COMPLETE":
            rec = existing["complete"]
            if rec.get("result") == "COMPLETE":
                out.append({"experiment_id": exp_id, "stage": spec["stage"],
                            "family": spec["family"], "tag": spec["tag"],
                            "hypothesis": spec["hypothesis"], **rec["metrics"]})
                log(f"{exp_id}: REUSADO del registry", flush=True)
            continue
        t0 = time.time()
        try:
            decided = st.build_experiment_decided(spec, sig, mats, active)
            metrics, pnl = evaluate_experiment(decided, mats, runtime, folds, seg)
        except Exception as exc:
            registry.complete(exp_id, {}, time.time() - t0,
                              errors=[f"{type(exc).__name__}: {exc}"])
            log(f"{exp_id}: FAILED {exc}", flush=True)
            continue
        registry.complete(exp_id, metrics, time.time() - t0)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            np.save(output_dir / f"{exp_id}_pnl.npy", pnl)
        out.append({"experiment_id": exp_id, "stage": spec["stage"],
                    "family": spec["family"], "tag": spec["tag"],
                    "hypothesis": spec["hypothesis"], **metrics})
        log(f"{exp_id}: gross={metrics['gross_return']:+.4f} "
            f"netB={metrics['net_taker_base']:+.4f} netA={metrics['net_taker_adverse']:+.4f} "
            f"turn={metrics['turnover_total']:.0f} "
            f"e/t={metrics['gross_per_unit_turnover'] * 1e4:+.2f}bps "
            f"folds+={metrics['fold_gross_positive_fraction']:.2f} "
            f"L={metrics['long_gross']:+.3f} S={metrics['short_gross']:+.3f}", flush=True)
    return out


def run_benchmarks(sig, mats, active, runtime, b12, *, log=print) -> dict:
    """Benchmarks congelados: FLAT y días de entrada aleatorios con seeds."""
    opens = mats["opens"]
    seg = eco_segment(opens, runtime)
    n, S = mats["close"].shape
    randoms = []
    rows = np.nonzero(sig["on_hour"] & (sig["hour"] == 12))[0]
    for seed in b12["seeds"]["benchmark_seeds"]:
        rng = np.random.default_rng(seed)
        entries: dict[int, list] = {}
        for t in rows:
            cand = np.nonzero(active[t])[0]
            if cand.size < 2:
                continue
            picks = rng.choice(cand, size=min(4, cand.size), replace=False)
            entries[int(t)] = [(1.0, int(s), 1 if rng.random() < 0.5 else -1, None)
                               for s in picks]
        decided = st.assemble_decided(entries, opens, n, S)
        res = bt.simulate(opens[seg], mats["close"][seg], mats["quote"][seg],
                          mats["adv_usd"][seg], mats["funding_applied"][seg],
                          decided[seg], runtime, "TAKER_BASE")
        randoms.append(float(res["net_return"]))
    refs = b12["b10_b11_frozen_references"]
    out = {"flat_return": 0,
           "random_entry_days_net_base_mean": float(np.mean(randoms)),
           "random_entry_days_all": randoms,
           "b10_best_gross": float(refs["b10_best_gross"]),
           "b11_raw_capture_gross": float(refs["b11_raw_capture_gross"])}
    log(f"benchmarks: random_mean={out['random_entry_days_net_base_mean']:+.4f}", flush=True)
    return out
