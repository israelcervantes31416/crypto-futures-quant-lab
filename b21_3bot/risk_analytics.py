"""Causal rolling portfolio analytics and stop-consistent B21.3 sizing."""
from __future__ import annotations

import math
import statistics

import numpy as np


class RiskAnalyticsError(RuntimeError):
    pass


def _returns(rows, window=672) -> np.ndarray:
    closes = np.asarray(
        [float(row.close) for row in list(rows)[-(window + 1):]],
        dtype=float)
    if closes.size < 97 or np.any(closes <= 0):
        return np.asarray([], dtype=float)
    values = np.diff(np.log(closes))
    return values[np.isfinite(values)]


def _beta(asset: np.ndarray, factor: np.ndarray) -> float:
    count = min(asset.size, factor.size)
    if count < 96:
        return 0.0
    left = asset[-count:]
    right = factor[-count:]
    variance = float(np.var(right))
    if variance <= 1e-15:
        return 0.0
    return float(np.cov(left, right, ddof=0)[0, 1] / variance)


class PortfolioRiskAnalytics:
    def __init__(self, *, confidence=0.975, window=672) -> None:
        self.confidence = float(confidence)
        self.window = int(window)

    def evaluate(self, histories: dict, weights: dict[str, float],
                 *, candidate_symbol: str,
                 candidate_weight: float) -> dict:
        all_weights = dict(weights)
        all_weights[candidate_symbol] = float(candidate_weight)
        returns = {
            symbol: _returns(rows, self.window)
            for symbol, rows in histories.items()
            if symbol in set(all_weights) | {"BTCUSDT", "ETHUSDT"}
        }
        candidate = returns.get(candidate_symbol, np.asarray([]))
        btc = returns.get("BTCUSDT", np.asarray([]))
        eth = returns.get("ETHUSDT", np.asarray([]))
        beta_btc = _beta(candidate, btc)
        beta_eth = _beta(candidate, eth)
        available = [
            (symbol, returns.get(symbol, np.asarray([])), weight)
            for symbol, weight in all_weights.items()
            if returns.get(symbol, np.asarray([])).size >= 96
        ]
        count = min(
            (series.size for _, series, _ in available), default=0)
        if count < 96:
            raise RiskAnalyticsError("insufficient causal risk history")
        portfolio = np.zeros(count, dtype=float)
        for _, series, weight in available:
            portfolio += float(weight) * series[-count:]
        losses = -portfolio
        cutoff = float(np.quantile(losses, self.confidence))
        tail = losses[losses >= cutoff]
        expected_shortfall = (
            max(0.0, float(np.mean(tail))) if tail.size else 0.0)
        symbols = [symbol for symbol, _, _ in available]
        matrix = np.column_stack([
            series[-count:] for _, series, _ in available])
        correlation = np.corrcoef(matrix, rowvar=False)
        index = symbols.index(candidate_symbol)
        cluster = {
            symbols[column] for column in range(len(symbols))
            if (
                column == index
                or (
                    np.isfinite(correlation[index, column])
                    and abs(correlation[index, column]) >= 0.70
                )
            )
        }
        cluster_exposure = sum(
            abs(float(all_weights[symbol])) for symbol in cluster)
        existing_cluster_exposure = sum(
            abs(float(weights[symbol]))
            for symbol in cluster if symbol in weights)
        long_exposure = sum(
            max(0.0, float(value)) for value in all_weights.values())
        short_exposure = sum(
            min(0.0, float(value)) for value in all_weights.values())
        volatility = float(np.std(candidate[-min(96, candidate.size):]))
        return {
            "beta_btc": beta_btc,
            "beta_eth": beta_eth,
            "maximum_absolute_factor_beta": max(
                abs(beta_btc), abs(beta_eth)),
            "expected_shortfall_fraction": expected_shortfall,
            "candidate_volatility_15m": volatility,
            "cluster_symbols": sorted(cluster),
            "correlated_factor_fraction": cluster_exposure,
            "correlated_existing_fraction": existing_cluster_exposure,
            "long_exposure_fraction": long_exposure,
            "short_exposure_fraction": short_exposure,
            "window_bars": count,
            "causal": True,
        }

    @staticmethod
    def size(*, equity: float, price: float,
             risk_fraction: float, volatility_15m: float,
             maximum_notional_fraction: float,
             quote_volume_15m: float,
             liquidity_participation_cap=0.001) -> dict:
        equity = float(equity)
        price = float(price)
        if equity <= 0 or price <= 0:
            raise RiskAnalyticsError("invalid sizing equity or price")
        daily_volatility = max(
            0.0, float(volatility_15m)) * math.sqrt(96)
        stop_fraction = min(
            0.10, max(0.02, 2.0 * daily_volatility))
        risk_usdt = equity * float(risk_fraction)
        risk_notional = risk_usdt / stop_fraction
        exposure_cap = equity * float(maximum_notional_fraction)
        liquidity_cap = max(
            0.0, float(quote_volume_15m)) * float(
                liquidity_participation_cap)
        notional = min(risk_notional, exposure_cap, liquidity_cap)
        if notional <= 0:
            raise RiskAnalyticsError("sizing liquidity cap is zero")
        quantity = notional / price
        actual_risk = notional * stop_fraction
        return {
            "quantity": quantity,
            "notional": notional,
            "stop_fraction": stop_fraction,
            "risk_usdt": actual_risk,
            "risk_fraction": actual_risk / equity,
            "risk_budget_usdt": risk_usdt,
            "limited_by": sorted({
                name for name, value in {
                    "RISK": risk_notional,
                    "EXPOSURE": exposure_cap,
                    "LIQUIDITY": liquidity_cap,
                }.items()
                if abs(value - notional) <= 1e-9
            }),
            "consistent": actual_risk <= risk_usdt + 1e-9,
        }
