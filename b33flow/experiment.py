"""DEVELOPMENT screening, SELECTION and the single-use CONFIRMATION.

Chronological separation is absolute.  DEVELOPMENT chooses the family, the sign
and the finalists; SELECTION judges them against the immutable floor with exact
replay, null controls and ablations; CONFIRMATION opens once, for one frozen
candidate, and only if the floor was cleared in full.
"""
from __future__ import annotations

import gc
import json
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .contracts import (
    canonical_json_bytes,
    contract_hash,
    load_contract,
    mission_hash,
    sha256_file,
    source_hash,
)
from .costs import CostScenario
from .economics import compute_metrics, confirmation_checks, selection_checks
from .engine import FAMILY_B, FAMILY_C, FAMILY_OHLCV, PolicyParams
from .features import FeatureSet, build_features
from .grid import full_grid
from .mechanism import split_mask
from .panel import load_cached
from .paths import research_root
from .replay import run_replay
from .screen import ScreenInput, TrialAccumulator, screen_symbol

SEED = 330033
DEV_SURVIVOR_MIN_CAMPAIGNS = 60
DEV_SURVIVOR_MIN_PROFIT_FACTOR = 1.15
DEV_SURVIVOR_MIN_SYMBOLS = 3
MAX_EXACT_REPLAY = 50
MAX_FINALISTS = 12


def _bounds_ms(contract: dict, split: str) -> tuple[int, int]:
    spec = contract["splits"][split]
    first = int(
        datetime.fromisoformat(spec["first"]).replace(tzinfo=timezone.utc).timestamp()
        * 1000
    )
    last = int(
        datetime.fromisoformat(spec["last_exclusive"])
        .replace(tzinfo=timezone.utc)
        .timestamp()
        * 1000
    )
    return first, last


def _compact_features(fs: FeatureSet) -> FeatureSet:
    """Cast derived columns to float32; prices stay double precision."""
    columns = {name: values.astype(np.float32) for name, values in fs.columns.items()}
    return FeatureSet(
        symbol=fs.symbol,
        grid=fs.grid,
        close=fs.close,
        open_=fs.open_,
        high=fs.high,
        low=fs.low,
        mark=fs.mark,
        quote_volume=fs.quote_volume,
        columns=columns,
        funding_time=fs.funding_time,
        funding_rate=fs.funding_rate,
        tradable=fs.tradable,
    )


def _slice_features(fs: FeatureSet, lo: int, hi: int) -> FeatureSet:
    """Copy the split window out of the full panel.

    A numpy slice is a view, so returning views would keep every symbol's full
    four-hundred-thousand-bar arrays alive for the whole run — three times the
    memory the split actually needs, on a machine that does not have it.
    """
    return FeatureSet(
        symbol=fs.symbol,
        grid=fs.grid[lo:hi].copy(),
        close=fs.close[lo:hi].copy(),
        open_=fs.open_[lo:hi].copy(),
        high=fs.high[lo:hi].copy(),
        low=fs.low[lo:hi].copy(),
        mark=fs.mark[lo:hi].copy(),
        quote_volume=fs.quote_volume[lo:hi].copy(),
        columns={name: values[lo:hi].copy() for name, values in fs.columns.items()},
        funding_time=fs.funding_time.copy(),
        funding_rate=fs.funding_rate.copy(),
        tradable=fs.tradable[lo:hi].copy(),
    )


def load_split_features(contract: dict, split: str) -> dict[str, FeatureSet]:
    """Features restricted to one split window, computed on the full history."""
    first, last = _bounds_ms(contract, split)
    out: dict[str, FeatureSet] = {}
    for symbol in contract["universe"]["symbols"]:
        panel = load_cached(symbol, contract)
        fs = _compact_features(build_features(panel, contract))
        lo = int(np.searchsorted(fs.grid, first, side="left"))
        hi = int(np.searchsorted(fs.grid, last, side="left"))
        out[symbol] = _slice_features(fs, lo, hi)
        del panel, fs
        gc.collect()
    return out


def _params_key(params: PolicyParams) -> dict:
    return {k: v for k, v in asdict(params).items()}


def _safe(identity: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in identity)[:120]


LEDGER_COLUMNS = (
    "symbol",
    "side",
    "open_ms",
    "close_ms",
    "open_index",
    "close_index",
    "entry_price",
    "entry_quote",
    "units",
    "gross_quote",
    "fees_quote",
    "spread_slippage_quote",
    "funding_quote",
    "net_quote",
    "max_adverse_quote",
    "max_favourable_quote",
    "entry_capacity_quote",
    "partial_fills",
    "cancelled_quote",
    "exit_reason",
)


def write_ledger(campaigns, path: Path) -> str:
    """Emit the campaign ledger before any summary is trusted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [",".join(LEDGER_COLUMNS)]
    for campaign in campaigns:
        row = asdict(campaign)
        lines.append(
            ",".join(
                (
                    f"{row[name]:.10g}" if isinstance(row[name], float) else str(row[name])
                )
                for name in LEDGER_COLUMNS
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return sha256_file(path)


def run_development(max_trials: int | None = None) -> dict:
    contract = load_contract()
    scenario = CostScenario.from_contract(contract, "adverse")
    grid = full_grid()
    if max_trials:
        grid = grid[:max_trials]
    limit = contract["limits"]["max_screening_trials"]
    if len(grid) > limit:
        raise RuntimeError(f"grid of {len(grid)} exceeds the preregistered {limit}")
    first, last = _bounds_ms(contract, "development")
    midpoint = (first + last) // 2
    unit_quote = min(
        0.10 * contract["risk"]["reference_capital"],
        contract["risk"]["per_symbol_exposure_cap"] * contract["risk"]["reference_capital"],
    )
    accumulators = {p.identity(): TrialAccumulator(unit_quote, midpoint) for p in grid}

    for symbol in contract["universe"]["symbols"]:
        panel = load_cached(symbol, contract)
        fs = _compact_features(build_features(panel, contract))
        mask = split_mask(fs.grid, contract, "development") & fs.tradable
        data = ScreenInput.build(fs, mask)
        for params in grid:
            accumulators[params.identity()].add(
                screen_symbol(data, fs, params, scenario)
            )
        del panel, fs, data, mask
        gc.collect()
        print(f"  screened {symbol}", flush=True)

    registry: list[dict] = []
    survivors: list[tuple[PolicyParams, dict]] = []
    for params in grid:
        summary = accumulators[params.identity()].summary()
        reasons: list[str] = []
        if summary.get("campaigns", 0) < DEV_SURVIVOR_MIN_CAMPAIGNS:
            reasons.append("insufficient_campaigns")
        if summary.get("net_quote", 0.0) <= 0:
            reasons.append("non_positive_net")
        if summary.get("profit_factor", 0.0) < DEV_SURVIVOR_MIN_PROFIT_FACTOR:
            reasons.append("profit_factor_below_floor")
        if summary.get("first_half_net", 0.0) <= 0 or summary.get("second_half_net", 0.0) <= 0:
            reasons.append("chronological_instability")
        if summary.get("net_without_best_symbol", 0.0) <= 0:
            reasons.append("single_symbol_dependence")
        if summary.get("symbols_traded", 0) < DEV_SURVIVOR_MIN_SYMBOLS:
            reasons.append("insufficient_breadth")
        registry.append(
            {
                "identity": params.identity(),
                "family": params.family,
                "params": _params_key(params),
                "screen": {
                    k: v for k, v in summary.items() if k != "per_symbol_net"
                },
                "per_symbol_net": summary.get("per_symbol_net", {}),
                "survived": not reasons,
                "discard_reasons": reasons,
            }
        )
        if not reasons:
            survivors.append((params, summary))

    survivors.sort(
        key=lambda item: (
            item[1]["net_without_best_symbol"],
            item[1]["profit_factor"],
        ),
        reverse=True,
    )
    shortlist = survivors[:MAX_EXACT_REPLAY]

    exact: list[dict] = []
    if shortlist:
        features = load_split_features(contract, "development")
        masks = {s: np.ones(fs.grid.size, dtype=bool) for s, fs in features.items()}
        for params, _ in shortlist:
            result = run_replay(features, params, scenario, contract, masks)
            metrics = compute_metrics(result, trials=len(grid), seed=SEED)
            exact.append(
                {
                    "identity": params.identity(),
                    "family": params.family,
                    "params": _params_key(params),
                    "metrics": _compact_metrics(metrics),
                }
            )
            print(
                f"  exact {params.family} net={metrics['net_quote']:.1f} "
                f"pf={metrics['profit_factor']:.3f} n={metrics['campaigns']}",
                flush=True,
            )
        del features, masks
        gc.collect()

    exact.sort(key=lambda row: row["metrics"]["net_quote"], reverse=True)
    finalists = [row for row in exact if row["metrics"]["net_quote"] > 0][:MAX_FINALISTS]

    root = research_root()
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "b33-development-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "contract_sha256": contract_hash(),
        "mission_sha256": mission_hash(),
        "source_sha256": source_hash(),
        "split": contract["splits"]["development"],
        "scenario": scenario.name,
        "trials": len(grid),
        "survivors": len(survivors),
        "survivors_by_family": _count_by_family(registry),
        "exact_replay_candidates": len(exact),
        "finalists": finalists,
        "seed": SEED,
    }
    (root / "development_result.json").write_bytes(canonical_json_bytes(payload))
    (root / "trial_registry.json").write_bytes(
        canonical_json_bytes(
            {
                "schema": "b33-trial-registry-v1",
                "created_utc": payload["created_utc"],
                "effective_tests": len(grid),
                "trials": registry,
            }
        )
    )
    (root / "development_exact_replay.json").write_bytes(
        canonical_json_bytes({"schema": "b33-development-exact-v1", "rows": exact})
    )
    return {
        "trials": len(grid),
        "survivors": len(survivors),
        "survivors_by_family": payload["survivors_by_family"],
        "exact_replay_candidates": len(exact),
        "finalists": len(finalists),
        "top": [
            {
                "family": row["family"],
                "net_quote": round(row["metrics"]["net_quote"], 2),
                "profit_factor": round(row["metrics"]["profit_factor"], 3),
                "campaigns": row["metrics"]["campaigns"],
                "identity": row["identity"],
            }
            for row in exact[:12]
        ],
    }


def _count_by_family(registry: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in registry:
        if row["survived"]:
            out[row["family"]] = out.get(row["family"], 0) + 1
    return out


_HEAVY = {"daily", "net_by_month", "net_by_quarter", "risk_of_ruin_detail"}


def _compact_metrics(metrics: dict) -> dict:
    out = {k: v for k, v in metrics.items() if k not in _HEAVY}
    out["risk_of_ruin_detail"] = {
        k: v for k, v in metrics["risk_of_ruin_detail"].items() if k != "replicates"
    }
    out["net_by_quarter"] = metrics.get("net_by_quarter", {})
    out["net_by_month"] = metrics.get("net_by_month", {})
    return out


CONTROL_SIGMAS = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)


def _ohlcv_control(
    params: PolicyParams, features: dict[str, FeatureSet], target_entries: int
) -> PolicyParams:
    """A price-only policy matched to the candidate's entry frequency.

    The control keeps the candidate's side, lookback, exits and holding cap, and
    differs only in never reading open interest, positioning, funding or premium.
    Its threshold is calibrated so the two policies trade about as often — an
    unmatched control would confound information with turnover.  Calibration
    touches the control alone; the candidate is not retuned.
    """
    from .engine import build_signals as _signals

    base = replace(
        params,
        family=FAMILY_OHLCV,
        entry_state="NEW_LONGS" if params.side > 0 else "NEW_SHORTS",
        d_oi_threshold=0.0,
        trigger_feature="",
        trigger_threshold=0.0,
        flow_feature="",
        flow_threshold=0.0,
        crowding_filter="none",
        crowding_threshold=0.0,
        funding_filter="none",
        funding_threshold=0.0,
    )
    best = base
    best_gap = None
    for sigma in CONTROL_SIGMAS:
        candidate = replace(base, move_threshold_sigma=sigma)
        count = sum(int(_signals(fs, candidate).entry.sum()) for fs in features.values())
        gap = abs(count - target_entries)
        if best_gap is None or gap < best_gap:
            best, best_gap = candidate, gap
    return best


def _ablation_variants(
    params: PolicyParams, features: dict[str, FeatureSet], target_entries: int
) -> dict[str, PolicyParams | None]:
    """Policies with each new information source removed, one at a time."""
    variants: dict[str, PolicyParams | None] = {
        "ohlcv_only_control": _ohlcv_control(params, features, target_entries)
    }
    if params.family == FAMILY_B:
        variants["no_open_interest"] = variants["ohlcv_only_control"]
    if params.family == FAMILY_C:
        if params.trigger_feature.startswith("funding"):
            variants["no_funding"] = variants["ohlcv_only_control"]
        if params.trigger_feature == "premium_z":
            variants["no_premium"] = variants["ohlcv_only_control"]
    if params.crowding_filter != "none":
        variants["no_positioning_ratios"] = replace(
            params, crowding_filter="none", crowding_threshold=0.0
        )
    if params.funding_filter != "none":
        variants["no_funding"] = replace(
            params, funding_filter="none", funding_threshold=0.0
        )
    return variants


def _null_controls(
    features: dict[str, FeatureSet],
    params: PolicyParams,
    scenario: CostScenario,
    contract: dict,
    masks: dict[str, np.ndarray],
    baseline_counts: dict[str, int],
) -> list[dict]:
    from .engine import build_signals

    rng = np.random.default_rng(SEED)
    rows: list[dict] = []

    def _measure(name: str, override: dict[str, np.ndarray] | None, mutated: PolicyParams) -> None:
        result = run_replay(
            features, mutated, scenario, contract, masks, signal_override=override
        )
        metrics = compute_metrics(result, trials=1, seed=SEED)
        rows.append(
            {
                "control": name,
                "net_quote": metrics["net_quote"],
                "profit_factor": metrics["profit_factor"],
                "campaigns": metrics["campaigns"],
            }
        )

    shift_bars = 7 * 288
    shifted = {}
    for symbol, fs in features.items():
        entry = build_signals(fs, params).entry
        rolled = np.zeros_like(entry)
        if shift_bars < entry.size:
            rolled[shift_bars:] = entry[:-shift_bars]
        shifted[symbol] = rolled
    _measure("shifted_timestamps", shifted, params)

    permuted = {}
    for symbol, fs in features.items():
        entry = build_signals(fs, params).entry
        block = 30 * 288
        out = np.zeros_like(entry)
        for start in range(0, entry.size, block):
            chunk = entry[start : start + block]
            out[start : start + chunk.size] = rng.permutation(chunk)
        permuted[symbol] = out
    _measure("block_permuted_events", permuted, params)

    random_entry = {}
    for symbol, fs in features.items():
        count = baseline_counts.get(symbol, 0)
        out = np.zeros(fs.grid.size, dtype=bool)
        if count:
            picks = rng.choice(fs.grid.size, size=min(count, fs.grid.size), replace=False)
            out[picks] = True
        random_entry[symbol] = out
    _measure("random_entry_matched_frequency", random_entry, params)

    placebo = {}
    for symbol, fs in features.items():
        entry = build_signals(fs, params).entry
        hours = ((fs.grid // 3_600_000) % 24).astype(np.int64)
        out = np.zeros_like(entry)
        for hour in range(24):
            slot = np.flatnonzero(hours == hour)
            wanted = int(entry[slot].sum())
            if wanted and slot.size:
                picks = rng.choice(slot, size=min(wanted, slot.size), replace=False)
                out[picks] = True
        placebo[symbol] = out
    _measure("placebo_events_matched_hour", placebo, params)

    _measure("inverted_signal", None, replace(params, side=-params.side))
    return rows


def run_selection() -> dict:
    contract = load_contract()
    root = research_root()
    development = json.loads(
        (root / "development_result.json").read_text(encoding="utf-8")
    )
    finalists = development["finalists"]
    if not finalists:
        payload = {
            "schema": "b33-selection-v1",
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "eligible_count": 0,
            "confirmation_opened": False,
            "reason": "DEVELOPMENT produced no finalist with positive exact-replay net PnL",
            "finalists": [],
        }
        (root / "selection_result.json").write_bytes(canonical_json_bytes(payload))
        return {"eligible_count": 0, "reason": payload["reason"]}
    if len(finalists) > contract["limits"]["max_selection_finalists"]:
        raise RuntimeError("finalist count exceeds the preregistered limit")

    features = load_split_features(contract, "selection")
    masks = {s: np.ones(fs.grid.size, dtype=bool) for s, fs in features.items()}
    scenarios = {
        name: CostScenario.from_contract(contract, name.lower())
        for name in ("BASE", "ADVERSE", "PERTURBED", "SEVERE")
    }
    trials = development["trials"]
    rows: list[dict] = []
    eligible: list[dict] = []

    for finalist in finalists:
        params = PolicyParams(**finalist["params"])
        results = {}
        ledgers = {}
        for name, scenario in scenarios.items():
            result = run_replay(features, params, scenario, contract, masks)
            results[name] = compute_metrics(result, trials=trials, seed=SEED)
            if name == "ADVERSE":
                ledger_path = (
                    root / "ledgers" / f"selection_{_safe(finalist['identity'])}.csv"
                )
                ledgers[name] = {
                    "path": str(ledger_path),
                    "sha256": write_ledger(result.campaigns, ledger_path),
                    "rows": len(result.campaigns),
                }
        adverse = results["ADVERSE"]
        checks = selection_checks(
            adverse, contract["selection_floor"], contract["risk"]["reference_capital"]
        )
        adverse_scenario = scenarios["ADVERSE"]
        from .engine import build_signals as _signals

        counts = {
            symbol: int(_signals(fs, params).entry.sum())
            for symbol, fs in features.items()
        }
        nulls = _null_controls(
            features, params, adverse_scenario, contract, masks, counts
        )
        ablations = []
        for name, variant in _ablation_variants(
            params, features, sum(counts.values())
        ).items():
            if variant is None:
                ablations.append({"ablation": name, "evaluable": False})
                continue
            result = run_replay(features, variant, adverse_scenario, contract, masks)
            metrics = compute_metrics(result, trials=trials, seed=SEED)
            ablations.append(
                {
                    "ablation": name,
                    "evaluable": True,
                    "net_quote": metrics["net_quote"],
                    "profit_factor": metrics["profit_factor"],
                    "campaigns": metrics["campaigns"],
                    "incremental_net_quote": adverse["net_quote"] - metrics["net_quote"],
                }
            )
        best_null = max((row["net_quote"] for row in nulls), default=float("-inf"))
        beats_nulls = adverse["net_quote"] > best_null
        incremental_ok = all(
            row.get("incremental_net_quote", 1.0) > 0
            for row in ablations
            if row.get("evaluable")
        ) if ablations else False
        checks["beats_null_controls"] = beats_nulls
        checks["new_information_is_incremental"] = incremental_ok
        checks["survives_small_cost_perturbation"] = (
            results["PERTURBED"]["net_quote"]
            > contract["selection_floor"]["perturbed_cost_net_pnl_min_exclusive"]
        )
        passed = all(checks.values())
        row = {
            "identity": finalist["identity"],
            "family": finalist["family"],
            "params": finalist["params"],
            "base": _compact_metrics(results["BASE"]),
            "adverse": _compact_metrics(adverse),
            "perturbed": _compact_metrics(results["PERTURBED"]),
            "severe": _compact_metrics(results["SEVERE"]),
            "checks": checks,
            "failed": sorted(k for k, v in checks.items() if not v),
            "null_controls": nulls,
            "ablations": ablations,
            "ledger": ledgers.get("ADVERSE"),
            "eligible": passed,
        }
        rows.append(row)
        if passed:
            eligible.append(row)
        print(
            f"  selection {finalist['family']} net={adverse['net_quote']:.1f} "
            f"failed={row['failed']}",
            flush=True,
        )

    payload = {
        "schema": "b33-selection-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "split": contract["splits"]["selection"],
        "eligible_count": len(eligible),
        "confirmation_opened": False,
        "finalists": rows,
    }
    (root / "selection_result.json").write_bytes(canonical_json_bytes(payload))
    return {
        "eligible_count": len(eligible),
        "finalists": [
            {
                "family": row["family"],
                "adverse_net": round(row["adverse"]["net_quote"], 2),
                "profit_factor": round(row["adverse"]["profit_factor"], 3),
                "campaigns": row["adverse"]["campaigns"],
                "failed": row["failed"],
            }
            for row in rows
        ],
    }


def run_confirmation() -> dict:
    contract = load_contract()
    root = research_root()
    selection = json.loads((root / "selection_result.json").read_text(encoding="utf-8"))
    eligible = [row for row in selection["finalists"] if row["eligible"]]
    marker = root / "confirmation_opened.json"
    if not eligible:
        return {
            "confirmation_opened": False,
            "reason": "no candidate cleared the immutable selection floor",
        }
    if marker.exists():
        raise RuntimeError("CONFIRMATION is single use and has already been opened")
    champion = max(eligible, key=lambda row: row["adverse"]["net_quote"])
    params = PolicyParams(**champion["params"])
    features = load_split_features(contract, "confirmation")
    masks = {s: np.ones(fs.grid.size, dtype=bool) for s, fs in features.items()}
    scenario = CostScenario.from_contract(contract, "adverse")
    result = run_replay(features, params, scenario, contract, masks)
    metrics = compute_metrics(result, trials=1, seed=SEED)
    checks = confirmation_checks(metrics, contract["confirmation_floor"])
    ledger_path = root / "ledgers" / "confirmation_champion.csv"
    ledger = {
        "path": str(ledger_path),
        "sha256": write_ledger(result.campaigns, ledger_path),
        "rows": len(result.campaigns),
    }
    payload = {
        "schema": "b33-confirmation-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "champion_identity": champion["identity"],
        "params": champion["params"],
        "split": contract["splits"]["confirmation"],
        "metrics": _compact_metrics(metrics),
        "checks": checks,
        "ledger": ledger,
        "passed": all(checks.values()),
    }
    (root / "confirmation_result.json").write_bytes(canonical_json_bytes(payload))
    marker.write_bytes(
        canonical_json_bytes(
            {"opened_utc": payload["created_utc"], "champion": champion["identity"]}
        )
    )
    return {
        "confirmation_opened": True,
        "champion": champion["identity"],
        "passed": payload["passed"],
        "net_quote": metrics["net_quote"],
        "profit_factor": metrics["profit_factor"],
    }


def run_leverage_profiles() -> dict:
    """Commercial envelopes, permitted only after CONFIRMATION passes."""
    from .leverage import evaluate_all

    contract = load_contract()
    root = research_root()
    path = root / "confirmation_result.json"
    if not path.exists():
        return {
            "evaluated": False,
            "reason": "CONFIRMATION was never opened; leverage cannot be evaluated",
        }
    confirmation = json.loads(path.read_text(encoding="utf-8"))
    if not confirmation.get("passed"):
        return {
            "evaluated": False,
            "reason": "CONFIRMATION did not pass; leverage cannot rescue a failed alpha",
        }
    params = PolicyParams(**confirmation["params"])
    features = load_split_features(contract, "confirmation")
    masks = {s: np.ones(fs.grid.size, dtype=bool) for s, fs in features.items()}
    scenario = CostScenario.from_contract(contract, "adverse")
    result = run_replay(features, params, scenario, contract, masks)
    profiles = evaluate_all(result.campaigns, contract, params.catastrophic_stop_fraction)
    payload = {
        "schema": "b33-leverage-profiles-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "champion_identity": confirmation["champion_identity"],
        "alpha_unchanged": True,
        "profiles": profiles,
    }
    (root / "leverage_profiles.json").write_bytes(canonical_json_bytes(payload))
    return {"evaluated": True, "profiles": profiles}
