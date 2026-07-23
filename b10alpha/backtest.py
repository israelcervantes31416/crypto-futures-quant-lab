"""Motor de simulación B10: t+1, costos TAKER, funding, forced-flat diario.

La decisión tomada al cierre de la barra t produce pesos efectivos desde la
barra t+1. Los costos se cargan sobre |Δw| con fee taker + spread proxy por
liquidez + slippage por participación (cap 1% del quote volume de la barra);
fills imposibles se rechazan escalando el trade. Funding sobre posición
mantenida en el evento. Sin fills perfectos, sin overnight.
"""
from __future__ import annotations

import numpy as np

DAY_MS = 86_400_000
M15_MS = 900_000


def spread_bps_per_side(adv_usd: np.ndarray) -> np.ndarray:
    adv_m = np.maximum(adv_usd / 1e6, 1e-3)
    return np.clip(0.5 + 8.0 / np.sqrt(adv_m), 0.5, 4.0)


def simulate(opens: np.ndarray, close: np.ndarray, quote: np.ndarray,
             adv_usd: np.ndarray, funding: np.ndarray,
             weights_decided: np.ndarray, config, scenario: str) -> dict:
    """weights_decided[t] = pesos decididos al cierre de la barra t (efectivos t+1)."""
    c = config["costs"]
    fee = float(c["taker_fee_per_side"])
    equity_notional = float(c["equity_notional_usdt"])
    max_part = float(c["max_participation_of_bar_quote_volume"])
    scen = c["scenarios"][scenario]
    spread_mult = float(scen["spread_mult"])
    slip_mult = float(scen["slippage_mult"])
    impact_coeff = float(c["impact_coeff_base_bps"])

    n, S = weights_decided.shape
    r = np.zeros((n, S))
    with np.errstate(invalid="ignore", divide="ignore"):
        r[1:] = close[1:] / close[:-1] - 1.0
    r = np.where(np.isfinite(r), r, 0.0)

    held = np.zeros(S)
    equity = 1.0
    day_of = (opens // DAY_MS)
    eq_curve = np.empty(n)
    pnl_gross = np.zeros(n)
    pnl_net = np.zeros(n)
    cost_paid = np.zeros(n)
    fund_pnl = np.zeros(n)
    turnover = np.zeros(n)
    per_symbol_pnl = np.zeros(S)
    rejected_notional = 0.0
    spread_side = spread_bps_per_side(np.where(np.isfinite(adv_usd), adv_usd, 1e6))

    for t in range(n):
        # forced-flat: la última barra del día ejecuta el cierre (target 0 en t)
        target = weights_decided[t - 1] if t > 0 else np.zeros(S)
        if t > 0 and day_of[t] != day_of[t - 1]:
            target = np.zeros(S)  # nueva jornada arranca flat (cerró al fin del día previo)
        delta = target - held
        step_cost = 0.0
        for s in np.nonzero(np.abs(delta) > 1e-12)[0]:
            trade_notional = abs(delta[s]) * equity_notional
            bar_q = quote[t, s] if np.isfinite(quote[t, s]) and quote[t, s] > 0 else 0.0
            if bar_q <= 0:
                # sin liquidez en la barra: sólo se permite reducir; el resto se rechaza
                if abs(target[s]) < abs(held[s]):
                    pass  # cierre permitido a costo adverso máximo
                else:
                    rejected_notional += trade_notional
                    delta[s] = 0.0
                    continue
                participation = max_part
            else:
                participation = trade_notional / bar_q
                if participation > max_part:
                    scale = max_part / participation
                    delta[s] *= scale
                    rejected_notional += trade_notional * (1 - scale)
                    participation = max_part
            slip_bps = impact_coeff * np.sqrt(max(participation, 0.0)) * slip_mult
            side_bps = fee * 1e4 + spread_side[t, s] * spread_mult + slip_bps
            step_cost += abs(delta[s]) * side_bps / 1e4
        held = held + delta
        gross_t = float(np.dot(held, r[t]))
        fund_t = float(-np.dot(held, np.where(np.isfinite(funding[t]), funding[t], 0.0)))
        net_t = gross_t - step_cost + fund_t
        pnl_gross[t] = gross_t
        cost_paid[t] = step_cost
        fund_pnl[t] = fund_t
        pnl_net[t] = net_t
        turnover[t] = float(np.sum(np.abs(delta)))
        per_symbol_pnl += held * r[t]
        equity *= (1.0 + net_t)
        eq_curve[t] = equity

    peak = np.maximum.accumulate(eq_curve)
    with np.errstate(invalid="ignore", divide="ignore"):
        dd = (peak - eq_curve) / np.maximum(peak, 1e-12)
    return {
        "equity_curve": eq_curve, "net_return": float(eq_curve[-1] - 1.0),
        "gross_return": float(np.sum(pnl_gross)), "costs": float(np.sum(cost_paid)),
        "funding_pnl": float(np.sum(fund_pnl)), "max_drawdown": float(np.max(dd)),
        "turnover_total": float(np.sum(turnover)), "pnl_net_series": pnl_net,
        "pnl_gross_series": pnl_gross, "per_symbol_pnl": per_symbol_pnl,
        "rejected_notional_usd": rejected_notional,
    }


def summary_metrics(result: dict, opens: np.ndarray, weights_effective: np.ndarray,
                    beta: np.ndarray) -> dict:
    pnl = result["pnl_net_series"]
    active_bars = pnl[np.abs(pnl) > 0]
    sd = float(np.std(pnl))
    sharpe = float(np.mean(pnl) / sd * np.sqrt(96 * 365)) if sd > 1e-12 else 0.0
    downside = pnl[pnl < 0]
    dsd = float(np.std(downside)) if downside.size > 1 else 0.0
    sortino = float(np.mean(pnl) / dsd * np.sqrt(96 * 365)) if dsd > 1e-12 else 0.0
    days = opens // DAY_MS
    day_pnl: dict[int, float] = {}
    for d, v in zip(days, pnl):
        day_pnl[int(d)] = day_pnl.get(int(d), 0.0) + float(v)
    month_pnl: dict[int, float] = {}
    for d, v in day_pnl.items():
        month_pnl[d // 30] = month_pnl.get(d // 30, 0.0) + v
    total_abs = sum(abs(v) for v in day_pnl.values()) or 1.0
    day_frac = max((abs(v) for v in day_pnl.values()), default=0.0) / total_abs
    month_frac = max((abs(v) for v in month_pnl.values()), default=0.0) / total_abs
    sym_abs = np.abs(result["per_symbol_pnl"])
    sym_frac = float(sym_abs.max() / sym_abs.sum()) if sym_abs.sum() > 0 else 0.0
    gross_exp = np.sum(np.abs(weights_effective), axis=1)
    net_exp = np.sum(weights_effective, axis=1)
    b = np.where(np.isfinite(beta), beta, 0.0)
    port_beta = np.sum(weights_effective * b, axis=1)
    active_days = len({int(d) for d, v in zip(days, np.sum(np.abs(weights_effective), axis=1)) if v > 0})
    contributing = int(np.sum(sym_abs > 1e-6))
    return {
        "sharpe": sharpe, "sortino": sortino,
        "calmar": (result["net_return"] / result["max_drawdown"]) if result["max_drawdown"] > 1e-9 else 0.0,
        "max_day_pnl_fraction": day_frac, "max_month_pnl_fraction": month_frac,
        "max_asset_pnl_fraction": sym_frac,
        "avg_gross_exposure": float(np.mean(gross_exp)),
        "avg_abs_net_exposure": float(np.mean(np.abs(net_exp))),
        "avg_abs_beta": float(np.mean(np.abs(port_beta))),
        "active_days": active_days, "contributing_symbols": contributing,
        "hit_rate": float(np.mean(active_bars > 0)) if active_bars.size else 0.0,
        "profit_factor": (float(np.sum(active_bars[active_bars > 0]) /
                                max(-np.sum(active_bars[active_bars < 0]), 1e-12))
                          if active_bars.size else 0.0),
    }


def rank_ic(scores: np.ndarray, fwd_returns: np.ndarray, active: np.ndarray,
            rebalance_rows: np.ndarray) -> list[float]:
    """Spearman IC por rebalanceo entre score y retorno forward (mismo universo)."""
    out = []
    for t in rebalance_rows:
        mask = active[t] & np.isfinite(scores[t]) & np.isfinite(fwd_returns[t])
        k = int(mask.sum())
        if k < 5:
            continue
        a = np.argsort(np.argsort(scores[t, mask])).astype(np.float64)
        b = np.argsort(np.argsort(fwd_returns[t, mask])).astype(np.float64)
        va = a - a.mean()
        vb = b - b.mean()
        denom = np.sqrt(np.sum(va ** 2) * np.sum(vb ** 2))
        if denom > 1e-12:
            out.append(float(np.sum(va * vb) / denom))
    return out
