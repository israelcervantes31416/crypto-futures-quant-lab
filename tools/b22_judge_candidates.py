"""B22 — juzga un candidato contra los criterios CONGELADOS del protocolo.

Se ejecuta un candidato por invocación y el resultado se acumula en un JSON,
porque la batería completa de escenarios adversos no cabe en una sola llamada.
Los criterios no se tocan: se leen de ``b22lab.protocol`` y se aplican tal cual.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from b22lab.backtest import BacktestConfig
from b22lab.candidates import CANDIDATE_REGISTRY
from b22lab.costs import CostModel
from b22lab.data import load_train_panel
from b22lab.evaluate import evaluate_candidate
from b22lab.features import build_features
from b22lab.protocol import PROMOTION_CRITERIA, build_folds

#: Benchmark del incumbent en el mismo protocolo, medido antes de los candidatos.
INCUMBENT_NET = -331.2435
INCUMBENT_CALMAR = -1.1436


def judge(metrics: dict, scenarios: dict) -> dict:
    """Aplica los criterios congelados. Ninguno se negocia aquí."""
    criteria = PROMOTION_CRITERIA
    checks = {
        "expectancy_positive": metrics["expectancy_usdt"] > 0,
        "profit_factor_minimum": metrics["profit_factor"] > 1.0,
        "positive_at_base_and_x1_5": (
            scenarios["costs_x1.0"] > 0 and scenarios["costs_x1.5"] > 0),
        "no_collapse_at_x2": scenarios["costs_x2.0"] >= 0,
        "drawdown_ceiling": (
            metrics["maximum_drawdown_fraction"]
            <= criteria["drawdown_ceiling"]["maximum_drawdown_fraction"]),
        "fold_consistency": (
            metrics["fold_positive_share"]
            >= criteria["fold_consistency"]["minimum_positive_fold_share"]),
        "symbol_independence": (
            metrics["symbol_concentration_hhi"]
            <= criteria["symbol_independence"][
                "maximum_symbol_concentration_hhi"]
            and scenarios["best_symbol_excluded"] > 0),
        "month_independence": scenarios["best_month_excluded"] > 0,
        "sufficient_activity": (
            metrics["round_trips"]
            >= criteria["sufficient_activity"]["minimum_round_trips"]),
        "not_overtrading": (
            metrics["round_trips"]
            <= criteria["not_overtrading"]["maximum_round_trips"]),
        "direction_balance": (
            metrics["long_net_pnl_usdt"] > 0
            and metrics["short_net_pnl_usdt"] > 0),
        # El incumbent es negativo, asi que "mejora material" se reduce a ser
        # positivo: superar una perdida no es una ventaja.
        "material_improvement": metrics["net_pnl_usdt"] > 0,
        # Criterio propio de esta arquitectura: si el pronostico no informa, el
        # P&L no viene de la hipotesis registrada.
        "forecast_is_informative": all(
            value > 0 for value in metrics["out_of_fold_ic"].values()),
    }
    return checks


def main(argv=None) -> int:
    argv = list(argv or sys.argv[1:])
    index = int(argv[0])
    output = Path(argv[1])
    spec = CANDIDATE_REGISTRY[index]
    panel = load_train_panel()
    features, _ = build_features(panel)
    folds = build_folds(
        first_evaluable_index=panel.evaluation_index, total_bars=panel.bars)

    base = evaluate_candidate(panel, features, spec, folds, costs=CostModel())
    metrics = base["metrics"]
    monthly = metrics["monthly_net"]
    by_symbol = metrics["net_by_symbol"]
    best_month = max(monthly, key=monthly.get) if monthly else None
    best_symbol = max(by_symbol, key=by_symbol.get) if by_symbol else None

    scenarios = {"costs_x1.0": metrics["net_pnl_usdt"]}
    for multiplier in (1.5, 2.0, 3.0):
        scenarios[f"costs_x{multiplier}"] = evaluate_candidate(
            panel, features, spec, folds,
            costs=CostModel().stressed(multiplier))["metrics"]["net_pnl_usdt"]
    scenarios["adverse_slippage"] = evaluate_candidate(
        panel, features, spec, folds,
        costs=CostModel().adverse())["metrics"]["net_pnl_usdt"]
    scenarios["delayed_entry_one_bar"] = evaluate_candidate(
        panel, features, spec, folds, costs=CostModel(),
        config=BacktestConfig(entry_delay_bars=1))["metrics"]["net_pnl_usdt"]
    scenarios["partial_fill_half"] = evaluate_candidate(
        panel, features, spec, folds, costs=CostModel(),
        config=BacktestConfig(fill_fraction=0.5))["metrics"]["net_pnl_usdt"]
    scenarios["best_symbol_excluded"] = evaluate_candidate(
        panel, features, spec, folds, costs=CostModel(),
        excluded_symbols=(best_symbol,) if best_symbol else ()
    )["metrics"]["net_pnl_usdt"]
    scenarios["best_month_excluded"] = (
        metrics["net_pnl_usdt"] - monthly.get(best_month, 0.0)
        if best_month else metrics["net_pnl_usdt"])

    checks = judge(metrics, scenarios)
    slim = {
        key: value for key, value in metrics.items()
        if key not in ("net_by_symbol",)}
    slim["net_by_symbol"] = by_symbol
    record = {
        "metrics": slim,
        "adverse_scenarios": scenarios,
        "frozen_criteria": checks,
        "criteria_failed": sorted(k for k, v in checks.items() if not v),
        "verdict": "PASS" if all(checks.values()) else "REJECTED",
        "best_symbol": best_symbol,
        "best_month": best_month,
    }
    existing = (
        json.loads(output.read_text(encoding="utf-8"))
        if output.is_file() else {})
    existing[spec.candidate_id] = record
    output.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    print(f"{spec.candidate_id}: {record['verdict']} | falla: "
          f"{', '.join(record['criteria_failed']) or 'nada'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
