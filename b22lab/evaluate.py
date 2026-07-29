"""B22 — orquestación de la evaluación walk-forward de un candidato.

Cada fold se evalúa con un modelo ajustado **solo** con datos anteriores a su
purga, y los resultados se cosen después. Esto es lo que distingue una
evaluación causal de una que se calibra una vez con todo y luego finge caminar
hacia delante.
"""
from __future__ import annotations

import numpy as np

from .backtest import BacktestConfig, BacktestResult, run_backtest
from .candidates import ForecastPolicy, block_features
from .costs import CostModel
from .data import forward_return
from .forecast import fit_forecast, information_coefficient, stack_features
from .metrics import compute_metrics, fold_metrics, monthly_net


def fit_fold_models(panel, features, spec, fold, *, eligibility,
                    ridge_lambda: float = 10.0) -> dict:
    """Ajusta un modelo por horizonte con datos previos a la purga del fold."""
    close = panel.field("close")
    names = block_features(spec.feature_blocks)
    models = {}
    for hours in spec.horizons_hours:
        bars = hours * 4
        target = forward_return(close, bars_ahead=bars)
        # La calibracion termina en calibration_end; la purga del protocolo ya
        # garantiza que ninguna etiqueta de ahi alcance la evaluacion.
        models[bars] = fit_forecast(
            features, target, names=names,
            calibration_slice=slice(0, fold.calibration_end),
            horizon_bars=bars, ridge_lambda=ridge_lambda,
            eligibility=eligibility)
    return models


def evaluate_candidate(panel, features, spec, folds, *,
                       costs: CostModel | None = None,
                       config: BacktestConfig | None = None,
                       excluded_symbols: tuple = (),
                       policy_kwargs: dict | None = None) -> dict:
    """Evalúa un candidato fold a fold y devuelve métricas y diagnóstico."""
    costs = costs or CostModel()
    config = config or BacktestConfig()
    policy_kwargs = dict(policy_kwargs or {})
    eligibility = panel.universe_mask() & np.isfinite(panel.field("close"))
    close = panel.field("close")

    trades = []
    curve_segments = []
    bar_segments = []
    decisions = abstentions = 0
    rejected: dict[str, int] = {}
    oof_ic: dict[int, list] = {}
    equity = config.initial_equity

    for fold in folds:
        models = fit_fold_models(
            panel, features, spec, fold, eligibility=eligibility)
        policy = ForecastPolicy(spec, models=models, costs=costs,
                                **policy_kwargs)
        fold_config = BacktestConfig(**{
            **config.__dict__, "initial_equity": equity})
        result = run_backtest(
            panel, features, policy, config=fold_config, costs=costs,
            first_bar=fold.evaluation_start, last_bar=fold.evaluation_end,
            excluded_symbols=excluded_symbols)
        trades.extend(result.trades)
        curve_segments.append(result.equity_curve)
        bar_segments.append(result.bar_index)
        decisions += result.decisions
        abstentions += result.abstentions
        for key, value in result.rejected.items():
            rejected[key] = rejected.get(key, 0) + value
        if result.equity_curve.size:
            equity = float(result.equity_curve[-1])

        # IC fuera de fold, para saber si la ventaja vino de predecir o de
        # gestionar la posicion.
        window = slice(fold.evaluation_start, fold.evaluation_end)
        matrix = stack_features(features, policy.names, window)
        valid = np.isfinite(matrix).all(axis=1)
        for horizon_bars, model in models.items():
            realised = forward_return(
                close, bars_ahead=horizon_bars)[window].reshape(-1)
            prediction = model.predict(matrix)
            mask = (
                valid & np.isfinite(realised)
                & eligibility[window].reshape(-1))
            if mask.sum() > 100:
                oof_ic.setdefault(horizon_bars, []).append(
                    information_coefficient(prediction[mask], realised[mask]))

    stitched = BacktestResult(
        trades=trades,
        equity_curve=(
            np.concatenate(curve_segments) if curve_segments
            else np.asarray([], dtype=np.float64)),
        bar_index=(
            np.concatenate(bar_segments) if bar_segments
            else np.asarray([], dtype=np.int64)),
        decisions=decisions, abstentions=abstentions, rejected=rejected)
    metrics = compute_metrics(
        stitched, panel, initial_equity=config.initial_equity)
    metrics.update(fold_metrics(
        stitched, panel, folds, initial_equity=config.initial_equity))
    metrics["monthly_net"] = monthly_net(stitched, panel)
    metrics["out_of_fold_ic"] = {
        int(k): float(np.mean(v)) for k, v in oof_ic.items()}
    metrics["out_of_fold_ic_per_fold"] = {
        int(k): [float(x) for x in v] for k, v in oof_ic.items()}
    gross = sum(t.gross_usdt for t in trades)
    notional = sum(abs(t.quantity * t.entry_price) for t in trades)
    metrics["gross_usdt"] = float(gross)
    metrics["gross_bps_per_round_trip"] = (
        float(gross / notional * 10_000.0) if notional > 0 else 0.0)
    metrics["cost_bps_per_round_trip"] = (
        float((metrics["fees_usdt"] + metrics["slippage_usdt"]
               + metrics["funding_usdt"]) / notional * 10_000.0)
        if notional > 0 else 0.0)
    return {"candidate_id": spec.candidate_id, "metrics": metrics,
            "result": stitched}
