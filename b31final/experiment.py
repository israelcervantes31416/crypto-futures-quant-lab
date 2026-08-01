"""Three consecutive disjoint blocks: develop freely, select from a bounded set, confirm once.

DEVELOPMENT carries the ablation and the challengers.  SELECTION picks one member of the
predeclared candidate set by adverse-cost net PnL.  CONFIRMATION is opened exactly once,
after the winner is frozen, and nothing about the policy may change afterwards.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contracts import (
    canonical_bytes,
    contract_hash,
    load_contract,
    sha256_bytes,
    source_hash,
)
from .data import load_funding, load_minutes, load_screening, screening_quality
from .economics import block_bootstrap_mean, evaluate, stress
from .execution import CostModel, run_portfolio
from .paths import research_root
from .policy import Candidate, State, build_state, eligible, volatility_percentile

SEED = 3101


def sanitize(value):
    if isinstance(value, dict):
        return {str(k): sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return sanitize(value.tolist())
    return value


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(sanitize(value), indent=2, sort_keys=True, allow_nan=False).encode()
        + b"\n"
    )
    os.replace(temporary, path)


def export_evidence() -> dict:
    """Write the compact in-repository record from the full research result."""
    result = json.loads(
        (research_root() / "final_result.json").read_text(encoding="utf-8")
    )
    analysis_path = research_root() / "cause_analysis.json"
    analysis = (
        json.loads(analysis_path.read_text(encoding="utf-8"))
        if analysis_path.is_file()
        else None
    )
    keep = (
        "closed_trades", "long_count", "short_count", "trading_days", "calendar_months",
        "gross_pnl", "net_pnl", "adverse_net_pnl", "gross_expectancy_bps",
        "net_expectancy_bps", "mean_cost_bps", "p95_cost_bps", "profit_factor",
        "hit_rate", "maximum_drawdown", "expected_shortfall_usdt", "mean_mae_bps",
        "mean_minutes_held", "positive_months", "net_by_month", "net_by_symbol",
        "net_by_side", "net_without_best_month", "net_without_best_symbol",
        "net_without_best_day", "exit_reasons", "risk_of_ruin", "acceptance_checks",
        "eligible", "signals_available", "gross_expectancy_inference",
        "net_expectancy_inference",
    )
    brief = ("closed_trades", "net_pnl", "adverse_net_pnl", "gross_expectancy_bps",
             "mean_cost_bps", "profit_factor", "net_expectancy_inference")
    compact = {
        "schema": "b31-compact-final-result-v1",
        "mission": "B31",
        "created_utc": result["created_utc"],
        "authority": "USER 2026-07-30; Claude Code as chief scientist",
        "contract_sha256": result["contract_sha256"],
        "source_sha256_at_confirmation": result["freeze"]["source_sha256"],
        "result_sha256": result["result_sha256"],
        "freeze_sha256": result["freeze"]["freeze_sha256"],
        "thesis": result["thesis"],
        "data": result["data"],
        "chronology": result["chronology"],
        "cost_model": result["cost_model"],
        "candidate_set": result["candidate_set"],
        "development": {
            k: {b: v.get(b) for b in brief} for k, v in result["development"].items()
        },
        "selection": {
            k: {b: v.get(b) for b in brief} for k, v in result["selection"].items()
        },
        "selected_candidate": result["selected_candidate"],
        "confirmation": {k: result["confirmation"].get(k) for k in keep},
        "confirmation_stress": result["confirmation_stress"],
        "cause_analysis": (
            {
                "variants": analysis["variants"],
                "gross_edge_by_volatility_quartile": analysis[
                    "gross_edge_by_volatility_quartile"
                ],
                "gross_edge_monotone_in_volatility_state": analysis[
                    "gross_edge_monotone_in_volatility_state"
                ],
                "thesis_super_linearity_supported": analysis[
                    "thesis_super_linearity_supported"
                ],
                "mean_mae_bps_unmanaged": analysis["mean_mae_bps_unmanaged"],
                "note": analysis["note"],
            }
            if analysis
            else None
        ),
        "accepted": result["accepted"],
        "shadow_state": "NOT_STARTED_CONFIRMATION_FAILED",
        "demo_state": "BLOCKED_CONFIRMATION_FAILED",
        "profitable_strategy_demonstrated": False,
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "credentials_used": False,
        "sealed_splits_opened": [],
        "b27_prospective_outcomes_used": False,
        "confirmation_single_use_respected": True,
        "code_changed_after_confirmation": {
            "changed": True,
            "what": (
                "a mandatory-daily-flat clamp was corrected and the reporting, status and "
                "cause-analysis modules were added after confirmation was preserved"
            ),
            "confirmation_rerun": False,
        },
        "final_status": result["final_state"],
    }
    compact["compact_sha256"] = sha256_bytes(canonical_bytes(sanitize(compact)))
    atomic_json(
        Path(__file__).resolve().parents[1] / "docs" / "evidence"
        / "B31_FINAL_RESULT.json",
        compact,
    )
    return compact


@dataclass(frozen=True)
class Block:
    name: str
    first: np.datetime64
    last: np.datetime64

    def mask(self, stamps_ms: np.ndarray) -> np.ndarray:
        dates = stamps_ms.astype("datetime64[ms]")
        return (dates >= self.first) & (dates <= self.last)


def blocks_from(contract: dict) -> dict[str, Block]:
    out = {}
    for name in ("development", "selection", "confirmation"):
        row = contract["chronology"][name]
        out[name] = Block(
            name=name,
            first=np.datetime64(row["first"] + "T00:00:00"),
            last=np.datetime64(row["last"] + "T23:59:59"),
        )
    return out


class Engine:
    """Shared machinery; a run is one candidate applied to one block."""

    def __init__(self, *, verify_hashes: bool = False, verbose: bool = True):
        self.contract = load_contract()
        self.verbose = verbose
        self.screening = load_screening(verify_hashes=verify_hashes)
        self.minutes = load_minutes(verify=True)
        self.funding = load_funding(tuple(self.contract["universe"]["symbols"]))
        self.state = build_state(self.screening, self.contract)
        self.blocks = blocks_from(self.contract)
        self.months = self.screening.opens[self.state.at].astype("datetime64[ms]").astype(
            "datetime64[M]"
        )
        # the cost model is calibrated on DEVELOPMENT only: the median volatility that
        # defines "one unit of slippage" must not be learned from selection or confirmation
        development = self.blocks["development"].mask(
            self.screening.opens[self.state.at]
        )
        usable = self.state.tradable & development[:, None]
        median_sigma = float(np.nanmedian(np.where(usable, self.state.sigma_bar, np.nan)))
        self.costs = CostModel.from_contract(self.contract["economics"], median_sigma)
        self._percentiles: dict[str, np.ndarray] = {}
        if verbose:
            print(
                f"screening {self.screening.dataset_id} bars={self.screening.bars} "
                f"decisions={self.state.decisions} symbols={self.state.symbols}",
                flush=True,
            )
            print(
                f"minutes {self.minutes.dataset_id} rows={self.minutes.opens.size} "
                f"median sigma/bar={median_sigma*1e4:.2f} bps",
                flush=True,
            )

    def percentile(self, reference: str) -> np.ndarray:
        if reference not in self._percentiles:
            self._percentiles[reference] = volatility_percentile(
                self.state, self.months, reference
            )
        return self._percentiles[reference]

    def opportunities(self, candidate: Candidate, block: Block) -> list[dict]:
        percentile = self.percentile(candidate.gate_reference)
        allowed = eligible(self.state, percentile, candidate, self.contract)
        inside = block.mask(self.screening.opens[self.state.at])
        allowed = allowed & inside[:, None]
        rows, columns = np.nonzero(allowed)
        order = np.argsort(self.state.decision_close_ms[rows], kind="stable")
        out = []
        for index in order:
            row, column = int(rows[index]), int(columns[index])
            out.append(
                {
                    "symbol": self.state.symbols[column],
                    "side": int(self.state.direction[row, column]),
                    "decision_close_ms": int(self.state.decision_close_ms[row]),
                    "sigma_bar": float(self.state.sigma_bar[row, column]),
                    "percentile": float(percentile[row, column]),
                    "trend": float(self.state.trend[row, column]),
                }
            )
        return out

    def run(self, candidate: Candidate, block: Block, *, label: str | None = None) -> dict:
        economics = self.contract["economics"]
        clock = self.contract["decision_clock"]
        chances = self.opportunities(candidate, block)
        trades = run_portfolio(
            chances,
            self.minutes,
            self.funding,
            self.costs,
            hold_minutes=candidate.hold_minutes,
            hard_stop_bps=candidate.hard_stop_bps,
            latency_minutes=int(clock["latency_minutes"]),
            notional=float(economics["notional_per_trade_usdt"]),
            daily_loss_limit=float(economics["daily_loss_limit_usdt"]),
        )
        report = evaluate(
            trades, self.contract,
            label=label or f"{candidate.identifier}@{block.name}", seed=SEED,
        )
        report["candidate"] = candidate.as_dict()
        report["block"] = block.name
        report["signals_available"] = len(chances)
        report["signal_to_trade_ratio"] = (
            len(trades) / len(chances) if chances else 0.0
        )
        return report


def _row(report: dict) -> dict:
    return {k: v for k, v in report.items() if k != "trades"}


def run_experiment(*, verbose: bool = True, verify_hashes: bool = False) -> dict:
    contract = load_contract()
    engine = Engine(verify_hashes=verify_hashes, verbose=verbose)
    candidates = [Candidate.from_contract(row) for row in contract["candidates"]["set"]]
    development, selection, confirmation = (
        engine.blocks["development"], engine.blocks["selection"],
        engine.blocks["confirmation"],
    )

    # ---------------- DEVELOPMENT: understand, do not choose ----------------
    if verbose:
        print("\n== DEVELOPMENT ==", flush=True)
    development_reports = {}
    for candidate in candidates:
        report = engine.run(candidate, development)
        development_reports[candidate.identifier] = report
        if verbose:
            print(
                f"  {candidate.identifier} trades={report['closed_trades']:4d} "
                f"net={report['net_pnl']:+8.2f} adverse={report['adverse_net_pnl']:+8.2f} "
                f"PF={report['profit_factor']} "
                f"t={report['net_expectancy_inference']['t']:.2f}",
                flush=True,
            )

    # ---------------- SELECTION: one bounded choice ----------------
    if verbose:
        print("\n== SELECTION ==", flush=True)
    selection_reports = {}
    for candidate in candidates:
        report = engine.run(candidate, selection)
        selection_reports[candidate.identifier] = report
        if verbose:
            print(
                f"  {candidate.identifier} trades={report['closed_trades']:4d} "
                f"net={report['net_pnl']:+8.2f} adverse={report['adverse_net_pnl']:+8.2f} "
                f"PF={report['profit_factor']} "
                f"t={report['net_expectancy_inference']['t']:.2f}",
                flush=True,
            )
    ranked = sorted(
        candidates,
        key=lambda c: (
            selection_reports[c.identifier]["adverse_net_pnl"],
            selection_reports[c.identifier]["closed_trades"],
        ),
        reverse=True,
    )
    winner = ranked[0]
    if verbose:
        print(f"  selected {winner.identifier}: {winner.as_dict()}", flush=True)

    # ---------------- FREEZE, then CONFIRMATION exactly once ----------------
    frozen = {
        "schema": "b31-frozen-candidate-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "thesis": contract["thesis"],
        "candidate": winner.as_dict(),
        "universe": contract["universe"]["symbols"],
        "state_specification": contract["state"],
        "decision_clock": contract["decision_clock"],
        "cost_model": engine.costs.as_dict(),
        "economics": contract["economics"],
        "risk": contract["risk"],
        "screening_dataset_id": engine.screening.dataset_id,
        "minute_dataset_id": engine.minutes.dataset_id,
        "minute_panel_sha256": engine.minutes.panel_file_sha256,
        "selection_block": [str(selection.first), str(selection.last)],
        "confirmation_block": [str(confirmation.first), str(confirmation.last)],
        "selected_on": "adverse_cost_net_pnl_over_the_selection_block",
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "credentials_used": False,
    }
    frozen["freeze_sha256"] = sha256_bytes(canonical_bytes(sanitize(frozen)))
    atomic_json(research_root() / "frozen_candidate.json", frozen)
    if verbose:
        print(f"\n== FROZEN {frozen['freeze_sha256'][:16]} ==", flush=True)
        print("== CONFIRMATION (single use) ==", flush=True)

    confirmation_report = engine.run(winner, confirmation, label="confirmation")
    confirmation_stress = stress(confirmation_report["trades"], contract)
    if verbose:
        print(
            f"  trades={confirmation_report['closed_trades']} "
            f"gross={confirmation_report['gross_pnl']:+.2f} "
            f"net={confirmation_report['net_pnl']:+.2f} "
            f"adverse={confirmation_report['adverse_net_pnl']:+.2f} "
            f"PF={confirmation_report['profit_factor']} "
            f"eligible={confirmation_report['eligible']}",
            flush=True,
        )
        failing = [k for k, v in confirmation_report["acceptance_checks"].items() if not v]
        print(f"  failing floors: {failing or '(none)'}", flush=True)

    accepted = bool(confirmation_report["eligible"])
    payload = {
        "schema": "b31-final-synthesis-result-v1",
        "mission": "B31",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "thesis": contract["thesis"],
        "data": {
            "screening": screening_quality(engine.screening, contract),
            "minute_panel": {
                "dataset_id": engine.minutes.dataset_id,
                "panel_file_sha256": engine.minutes.panel_file_sha256,
                "minutes": int(engine.minutes.opens.size),
                "symbols": list(engine.minutes.symbols),
                "first_minute": str(engine.minutes.opens[0].astype("datetime64[ms]")),
                "last_minute": str(engine.minutes.opens[-1].astype("datetime64[ms]")),
            },
            "funding_rows": {k: int(v[0].size) for k, v in engine.funding.items()},
            "external_macro_acquired": contract["data"]["external_macro_acquired"],
            "external_macro_decision": contract["data"]["external_macro_decision"],
        },
        "chronology": {
            name: {"first": str(b.first), "last": str(b.last)}
            for name, b in engine.blocks.items()
        },
        "cost_model": engine.costs.as_dict(),
        "candidate_set": [c.as_dict() for c in candidates],
        "development": {k: _row(v) for k, v in development_reports.items()},
        "selection": {k: _row(v) for k, v in selection_reports.items()},
        "selected_candidate": winner.as_dict(),
        "freeze": frozen,
        "confirmation": _row(confirmation_report),
        "confirmation_stress": confirmation_stress,
        "accepted": accepted,
        "final_state": (
            "B31_FINAL_CANDIDATE_CONFIRMED_SHADOW_BLOCKED"
            if accepted
            else "B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS"
        ),
        "profitable_strategy_demonstrated": False,
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "credentials_used": False,
        "sealed_splits_opened": [],
        "b27_prospective_outcomes_used": False,
    }
    payload = sanitize(payload)
    payload["result_sha256"] = sha256_bytes(canonical_bytes(payload))
    atomic_json(research_root() / "final_result.json", payload)
    atomic_json(
        research_root() / "confirmation_trades.json",
        {
            "candidate": winner.as_dict(),
            "freeze_sha256": frozen["freeze_sha256"],
            "accepted": accepted,
            "trades": confirmation_report["trades"],
        },
    )
    return payload
