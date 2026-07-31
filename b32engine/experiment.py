"""Bounded, logged DEVELOPMENT search and fail-closed SELECTION gate."""
from __future__ import annotations

import itertools
import json
import math
import os
from pathlib import Path
import statistics

import numpy as np

from .contracts import canonical_bytes, contract_hash, load_contract, source_hash
from .data import load_research_market, slice_market
from .economics import (
    approximate_metrics,
    scenario_from_contract,
    selection_checks,
    simulate_exact,
)
from .features import FeatureCache
from .paths import research_root
from .policy import Candidate, positions_for


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(
            _finite(value), indent=2, sort_keys=True, allow_nan=False
        ).encode("utf-8")
        + b"\n"
    )
    os.replace(temporary, path)


def _atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    _finite(row), sort_keys=True, allow_nan=False
                )
                + "\n"
            )
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _finite(value):
    if isinstance(value, dict):
        return {str(k): _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if isinstance(value, np.generic):
        return _finite(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _candidate_id(family: str, ordinal: int) -> str:
    return f"B32-{family}-{ordinal:04d}"


def _research_tradable(market, contract: dict) -> np.ndarray:
    allowed = set(contract["universe"]["confirmation_symbols"])
    keep = np.asarray([symbol in allowed for symbol in market.symbols], dtype=bool)
    return market.tradable & keep[None, :]


def generate_candidates(contract: dict) -> list[Candidate]:
    search = contract["development_search"]
    a = search["family_a"]
    grid_a = [
        {
            "lookback_days": lookback,
            "volatility_days": volatility,
            "entry_strength": strength,
            "rebalance_hours": rebalance,
            "universe_size": universe,
            "positions": positions,
        }
        for lookback, volatility, strength, rebalance, universe, positions in itertools.product(
            a["trend_lookback_days"],
            a["volatility_lookback_days"],
            a["entry_strength"],
            a["rebalance_hours"],
            a["universe_size"],
            a["positions"],
        )
    ]
    rng = np.random.default_rng(320032)
    rng.shuffle(grid_a)
    grid_a = grid_a[:1000]
    b = search["family_b"]
    grid_b = [
        {
            "momentum_days": momentum,
            "rebalance_hours": rebalance,
            "universe_size": universe,
            "pairs": pairs,
        }
        for momentum, rebalance, universe, pairs in itertools.product(
            b["momentum_lookback_days"],
            b["rebalance_hours"],
            b["universe_size"],
            b["pairs"],
        )
    ]
    c = search["family_c"]
    grid_c = [
        {
            "pair": pair,
            "lookback_days": lookback,
            "entry_z": entry,
            "mode": mode,
            "rebalance_hours": rebalance,
        }
        for pair, lookback, entry, mode, rebalance in itertools.product(
            c["pairs"],
            c["lookback_days"],
            c["entry_z"],
            c["mode"],
            c["rebalance_hours"],
        )
    ]
    candidates: list[Candidate] = []
    for family, grid in (
        ("A_TREND", grid_a),
        ("B_CROSS_SECTIONAL", grid_b),
        ("C_RELATIVE_VALUE", grid_c),
    ):
        for row in grid:
            candidates.append(
                Candidate(_candidate_id(family, len(candidates) + 1), family, row)
            )
    if len(candidates) > search["maximum_trials"]:
        raise RuntimeError("generated search exceeds the preregistered maximum")
    return candidates


def _stage_target(target: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = target[mask].copy()
    out[0] = 0.0
    return out


def _compact(metrics: dict) -> dict:
    names = (
        "gross_pnl",
        "fees",
        "spread_slippage_impact",
        "funding",
        "net_pnl",
        "profit_factor",
        "net_expectancy",
        "maximum_drawdown",
        "expected_shortfall_daily",
        "turnover",
        "active_intervals",
        "active_months",
        "positive_months",
        "positive_quarters",
        "positive_years",
        "net_without_best_month",
        "net_without_best_symbol",
    )
    return {name: metrics[name] for name in names}


def _development_pass(metrics: dict) -> bool:
    return bool(
        metrics["net_pnl"] > 0
        and metrics["profit_factor"] > 1
        and metrics["net_expectancy"] > 0
        and metrics["positive_years"] >= 2
        and metrics["net_without_best_month"] > 0
        and metrics["net_without_best_symbol"] > 0
    )


def _robust_score(metrics: dict) -> float:
    return float(
        min(
            metrics["net_pnl"],
            metrics["net_without_best_month"],
            metrics["net_without_best_symbol"],
        )
    )


def run_development(*, verify_hashes: bool = True) -> dict:
    contract = load_contract()
    market = load_research_market(latency_bars=2, verify_hashes=verify_hashes)
    chronology = contract["chronology"]["development"]
    mask = market.stage_mask(chronology["first"], chronology["last_exclusive"])
    stage = slice_market(market, mask)
    cache = FeatureCache(market.close, market.quote_volume)
    tradable = _research_tradable(market, contract)
    adverse = scenario_from_contract(contract, "adverse_cost")
    capital = float(contract["economics"]["starting_capital_usdt"])
    candidates = generate_candidates(contract)
    registry: list[dict] = []
    survivors: dict[str, list[tuple[float, Candidate, dict]]] = {}
    for number, candidate in enumerate(candidates, 1):
        target = positions_for(candidate, cache, market.symbols, tradable)
        stage_target = _stage_target(target, mask)
        metrics = approximate_metrics(stage, stage_target, adverse, capital)
        passed = _development_pass(metrics)
        score = _robust_score(metrics)
        registry.append(
            {
                "trial": number,
                "candidate_id": candidate.candidate_id,
                "family": candidate.family,
                "hypothesis": contract["scientific_opinion"]["thesis"],
                "features": sorted(candidate.parameters),
                "parameters": candidate.parameters,
                "horizon": "dynamic_signal_persistence",
                "symbols": "point_in_time_liquid_futures",
                "data": market.dataset_id,
                "seed": 320032,
                "stage": "DEVELOPMENT",
                "cost_scenario": adverse.name,
                "metrics": _compact(metrics),
                "robust_score": score,
                "decision": "SURVIVES_DEVELOPMENT"
                if passed
                else "REJECT_DEVELOPMENT",
            }
        )
        if passed:
            survivors.setdefault(candidate.family, []).append(
                (score, candidate, metrics)
            )
        if number % 100 == 0 or number == len(candidates):
            print(
                f"development {number}/{len(candidates)} "
                f"survivors={sum(len(v) for v in survivors.values())}",
                flush=True,
            )
    finalist_count = int(
        contract["development_search"]["selection_finalists_per_family"]
    )
    finalists = []
    for family, rows in survivors.items():
        for score, candidate, metrics in sorted(
            rows, key=lambda row: row[0], reverse=True
        )[:finalist_count]:
            finalists.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "family": family,
                    "parameters": candidate.parameters,
                    "robust_score": score,
                    "development": _compact(metrics),
                }
            )
    root = research_root()
    _atomic_jsonl(root / "development_trial_registry.jsonl", registry)
    summary = {
        "schema": "b32-development-summary-v1",
        "mission": "B32",
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "dataset": {
            "dataset_id": market.dataset_id,
            "manifest_sha256": market.manifest_sha256,
            "split": "WARMUP+TRAIN_ONLY",
            "sealed_splits_opened": [],
            "first": chronology["first"],
            "last_exclusive": chronology["last_exclusive"],
            "resolution": "4h decisions from 15m bars",
        },
        "trials": len(registry),
        "survivors": sum(len(v) for v in survivors.values()),
        "survivors_by_family": {
            family: len(rows) for family, rows in survivors.items()
        },
        "finalists": finalists,
        "trial_registry": str(root / "development_trial_registry.jsonl"),
    }
    _atomic_json(root / "development_summary.json", summary)
    return summary


def _candidate_from(row: dict) -> Candidate:
    return Candidate(row["candidate_id"], row["family"], row["parameters"])


def _randomized_cycle_direction(target: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = target.copy()
    for column in range(out.shape[1]):
        current_sign = 0.0
        multiplier = 1.0
        for row in range(out.shape[0]):
            sign = np.sign(out[row, column])
            if sign != 0 and sign != current_sign:
                multiplier = float(rng.choice((-1.0, 1.0)))
            if sign != 0:
                out[row, column] *= multiplier
            current_sign = sign
    return out


def _null_controls(
    market,
    target: np.ndarray,
    scenario,
    capital: float,
    candidate_id: str,
) -> list[dict]:
    rng = np.random.default_rng(320033)
    controls = {
        "INVERTED_SIGNAL": -target,
        "SHIFTED_24H": np.vstack([np.zeros((6, target.shape[1])), target[:-6]]),
        "RANDOM_DIRECTION_SAME_CYCLES": _randomized_cycle_direction(target, 320034),
    }
    shifted = np.zeros_like(target)
    for column in range(target.shape[1]):
        lag = int(rng.integers(6, min(180, target.shape[0] // 2)))
        shifted[lag:, column] = target[:-lag, column]
    controls["RANDOM_ENTRY_SAME_SHAPE"] = shifted
    rows = []
    for name, value in controls.items():
        metrics = approximate_metrics(market, value, scenario, capital)
        rows.append({"name": name, "metrics": _compact(metrics)})
    return rows


def _risk_of_ruin(metrics: dict, capital: float, seed: int = 320035) -> dict:
    daily = np.asarray(list(metrics["daily"].values()), dtype=np.float64)
    if daily.size == 0:
        return {"probability_below_floor": 1.0, "replicates": 0}
    rng = np.random.default_rng(seed)
    replicates = 4000
    below = 0
    max_drawdowns = []
    for _ in range(replicates):
        sample = rng.choice(daily, size=daily.size, replace=True)
        equity = capital + np.cumsum(sample)
        peak = np.maximum.accumulate(np.concatenate([[capital], equity]))
        drawdown = peak[1:] - equity
        max_drawdowns.append(float(np.max(drawdown)))
        below += int(float(np.min(equity)) < capital * 0.5)
    return {
        "probability_below_floor": below / replicates,
        "replicates": replicates,
        "median_maximum_drawdown": float(np.median(max_drawdowns)),
        "p95_maximum_drawdown": float(np.quantile(max_drawdowns, 0.95)),
    }


def _deflated_sharpe(metrics: dict, trials: int) -> dict:
    daily = np.asarray(list(metrics["daily"].values()), dtype=np.float64)
    if daily.size < 20 or float(np.std(daily, ddof=1)) == 0.0:
        return {"interpretable": False, "reason": "insufficient daily variation"}
    mean = float(np.mean(daily))
    std = float(np.std(daily, ddof=1))
    sr = mean / std
    centered = (daily - mean) / std
    skew = float(np.mean(centered**3))
    kurtosis = float(np.mean(centered**4))
    variance_sr = max(1e-12, 1.0 / (daily.size - 1))
    normal = statistics.NormalDist()
    gamma = 0.5772156649015329
    n = max(2, trials)
    expected_max = math.sqrt(variance_sr) * (
        (1.0 - gamma) * normal.inv_cdf(1.0 - 1.0 / n)
        + gamma * normal.inv_cdf(1.0 - 1.0 / (n * math.e))
    )
    denominator = math.sqrt(
        max(
            1e-12,
            1.0 - skew * sr + ((kurtosis - 1.0) / 4.0) * sr * sr,
        )
    )
    z = (sr - expected_max) * math.sqrt(daily.size - 1) / denominator
    return {
        "interpretable": True,
        "daily_sharpe": sr * math.sqrt(365.0),
        "nonannualized_sharpe": sr,
        "expected_max_nonannualized_sharpe_under_trials": expected_max,
        "deflated_sharpe_probability": normal.cdf(z),
        "trials": trials,
        "days": int(daily.size),
    }


def _reality_check(metrics: dict, seed: int = 320036) -> dict:
    daily = np.asarray(list(metrics["daily"].values()), dtype=np.float64)
    if daily.size < 20:
        return {"interpretable": False, "reason": "fewer than 20 days"}
    centered = daily - np.mean(daily)
    rng = np.random.default_rng(seed)
    block = 7
    replicates = 4000
    observed = float(np.mean(daily))
    means = []
    for _ in range(replicates):
        pieces = []
        while sum(len(piece) for piece in pieces) < daily.size:
            start = int(rng.integers(0, max(1, daily.size - block + 1)))
            pieces.append(centered[start : start + block])
        sample = np.concatenate(pieces)[: daily.size]
        means.append(float(np.mean(sample)))
    return {
        "interpretable": True,
        "method": "centered_seven_day_block_bootstrap",
        "observed_mean_daily_pnl": observed,
        "one_sided_p_value": float(np.mean(np.asarray(means) >= observed)),
        "replicates": replicates,
    }


def run_selection(*, verify_hashes: bool = True) -> dict:
    contract = load_contract()
    root = research_root()
    development_path = root / "development_summary.json"
    if not development_path.is_file():
        raise RuntimeError("run DEVELOPMENT first")
    development = json.loads(development_path.read_text(encoding="utf-8"))
    if development["contract_sha256"] != contract_hash():
        raise RuntimeError("contract changed after DEVELOPMENT")
    finalists = development["finalists"]
    chronology = contract["chronology"]["selection"]
    markets = {
        "BASE_COST": load_research_market(
            latency_bars=1, verify_hashes=verify_hashes
        ),
        "ADVERSE_COST": load_research_market(
            latency_bars=2, verify_hashes=verify_hashes
        ),
        "SEVERE_COST": load_research_market(
            latency_bars=4, verify_hashes=verify_hashes
        ),
    }
    masks = {
        name: market.stage_mask(chronology["first"], chronology["last_exclusive"])
        for name, market in markets.items()
    }
    stages = {
        name: slice_market(market, masks[name])
        for name, market in markets.items()
    }
    reference = markets["ADVERSE_COST"]
    scenarios = {
        "BASE_COST": scenario_from_contract(contract, "base_cost"),
        "ADVERSE_COST": scenario_from_contract(contract, "adverse_cost"),
        "SEVERE_COST": scenario_from_contract(contract, "severe_cost"),
    }
    capital = float(contract["economics"]["starting_capital_usdt"])
    selection_rows = []
    trial_count = int(development["trials"])
    for row in finalists:
        candidate = _candidate_from(row)
        results = {}
        simulations = {}
        adverse_target = None
        for name in ("BASE_COST", "ADVERSE_COST", "SEVERE_COST"):
            local_market = markets[name]
            local_cache = FeatureCache(
                local_market.close, local_market.quote_volume
            )
            local_tradable = _research_tradable(local_market, contract)
            local_full_target = positions_for(
                candidate,
                local_cache,
                local_market.symbols,
                local_tradable,
            )
            target = _stage_target(local_full_target, masks[name])
            if name == "ADVERSE_COST":
                adverse_target = target
            simulation = simulate_exact(
                stages[name], target, scenarios[name], contract, candidate.candidate_id
            )
            simulation.metrics["risk_of_ruin_detail"] = _risk_of_ruin(
                simulation.metrics, capital
            )
            simulation.metrics["risk_of_ruin"] = simulation.metrics[
                "risk_of_ruin_detail"
            ]["probability_below_floor"]
            results[name] = simulation.metrics
            simulations[name] = simulation
        checks = selection_checks(
            results["ADVERSE_COST"], contract["selection_floor"], capital
        )
        passed = all(checks.values())
        nulls = _null_controls(
            stages["ADVERSE_COST"],
            adverse_target,
            scenarios["ADVERSE_COST"],
            capital,
            candidate.candidate_id,
        )
        inference = {
            "deflated_sharpe": _deflated_sharpe(
                results["ADVERSE_COST"], trial_count
            ),
            "reality_check": _reality_check(results["ADVERSE_COST"]),
            "null_controls": nulls,
        }
        selection_rows.append(
            {
                "candidate_id": candidate.candidate_id,
                "family": candidate.family,
                "parameters": candidate.parameters,
                "metrics": results,
                "checks": checks,
                "all_selection_floors_pass": passed,
                "inference": inference,
            }
        )
        prefix = root / "selection_ledgers" / candidate.candidate_id
        _atomic_jsonl(
            prefix.with_name(prefix.name + "_events.jsonl"),
            simulations["ADVERSE_COST"].event_ledger,
        )
        _atomic_jsonl(
            prefix.with_name(prefix.name + "_trades.jsonl"),
            simulations["ADVERSE_COST"].cycle_ledger,
        )
    eligible = [row for row in selection_rows if row["all_selection_floors_pass"]]
    eligible.sort(
        key=lambda row: row["metrics"]["ADVERSE_COST"]["net_pnl"], reverse=True
    )
    champion = eligible[0] if eligible else None
    result = {
        "schema": "b32-selection-result-v1",
        "mission": "B32",
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "dataset": {
            "dataset_id": reference.dataset_id,
            "manifest_sha256": reference.manifest_sha256,
            "split": "WARMUP+TRAIN_ONLY",
            "sealed_splits_opened": [],
            "first": chronology["first"],
            "last_exclusive": chronology["last_exclusive"],
        },
        "finalists_tested": len(selection_rows),
        "results": selection_rows,
        "eligible_count": len(eligible),
        "selection_floor_passed": champion is not None,
        "champion": (
            {
                "candidate_id": champion["candidate_id"],
                "family": champion["family"],
                "parameters": champion["parameters"],
            }
            if champion
            else None
        ),
        "confirmation_opened": False,
    }
    _atomic_json(root / "selection_result.json", result)
    if champion:
        freeze = {
            "schema": "b32-candidate-freeze-v1",
            "mission": "B32",
            "candidate": result["champion"],
            "contract_sha256": contract_hash(),
            "source_sha256": source_hash(),
            "selection_result_sha256": __import__("hashlib").sha256(
                canonical_bytes(result)
            ).hexdigest(),
            "features_frozen": True,
            "universe_frozen": contract["universe"]["confirmation_symbols"],
            "execution_frozen": contract["decision_policy"],
            "costs_frozen": contract["economics"],
            "acceptance_frozen": contract["confirmation_floor"],
            "confirmation_single_use": True,
            "confirmation_opened": False,
        }
        _atomic_json(root / "candidate_freeze.json", freeze)
    return result
