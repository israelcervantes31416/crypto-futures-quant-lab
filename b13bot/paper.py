"""Ejecución simulada B13 con paridad exacta al modelo de costos B10.

Refleja bar a bar la lógica de b10alpha.backtest.simulate: fee taker por lado,
spread por ADV, impacto sqrt(participación), cap de participación con fill
parcial y rechazo, funding sobre posición mantenida, forced-flat al inicio de
cada día UTC. Dos escenarios en paralelo (TAKER_BASE y TAKER_ADVERSE) sobre la
misma secuencia de targets. Nunca asume fills perfectos ni maker.
"""
from __future__ import annotations

import numpy as np

from b10alpha.backtest import spread_bps_per_side

DAY_MS = 86_400_000
SCENARIOS = ("TAKER_BASE", "TAKER_ADVERSE")


def simulate_step(held: np.ndarray, target: np.ndarray, *, prev_close: np.ndarray,
                  close: np.ndarray, quote: np.ndarray, adv_usd: np.ndarray,
                  funding: np.ndarray, costs_cfg: dict, scenario: str) -> dict:
    """Un paso del simulador B10 (idéntico al bucle offline para una barra)."""
    fee = float(costs_cfg["taker_fee_per_side"])
    equity_notional = float(costs_cfg["equity_notional_usdt"])
    max_part = float(costs_cfg["max_participation_of_bar_quote_volume"])
    scen = costs_cfg["scenarios"][scenario]
    spread_mult = float(scen["spread_mult"])
    slip_mult = float(scen["slippage_mult"])
    impact_coeff = float(costs_cfg["impact_coeff_base_bps"])

    S = held.size
    adv_row = np.where(np.isfinite(adv_usd), adv_usd, 1e6).reshape(1, S)
    spread_side = spread_bps_per_side(adv_row)[0]

    delta = target - held
    step_cost = 0.0
    rejected_notional = 0.0
    partial = 0
    for s in np.nonzero(np.abs(delta) > 1e-12)[0]:
        trade_notional = abs(delta[s]) * equity_notional
        bar_q = quote[s] if np.isfinite(quote[s]) and quote[s] > 0 else 0.0
        if bar_q <= 0:
            if abs(target[s]) < abs(held[s]):
                participation = max_part
            else:
                rejected_notional += trade_notional
                delta[s] = 0.0
                continue
        else:
            participation = trade_notional / bar_q
            if participation > max_part:
                scale = max_part / participation
                delta[s] *= scale
                rejected_notional += trade_notional * (1 - scale)
                participation = max_part
                partial += 1
        slip_bps = impact_coeff * np.sqrt(max(participation, 0.0)) * slip_mult
        side_bps = fee * 1e4 + spread_side[s] * spread_mult + slip_bps
        step_cost += abs(delta[s]) * side_bps / 1e4

    new_held = held + delta
    r = np.zeros(S)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = close / prev_close
    ok = np.isfinite(ratio)
    r[ok] = ratio[ok] - 1.0
    gross = float(np.dot(new_held, r))
    fund = float(-np.dot(new_held, np.where(np.isfinite(funding), funding, 0.0)))
    net = gross - step_cost + fund
    return {"held": new_held, "delta": delta, "gross": gross, "cost": step_cost,
            "funding": fund, "net": net, "turnover": float(np.sum(np.abs(delta))),
            "rejected_notional": rejected_notional, "partial_fills": partial,
            "per_symbol_gross": new_held * r}


class PaperState:
    """Estado de la simulación paper por escenario (reconstruible por journal)."""

    def __init__(self, symbols: list[str], costs_cfg: dict) -> None:
        self.symbols = list(symbols)
        self.costs_cfg = costs_cfg
        S = len(symbols)
        self.held = {sc: np.zeros(S) for sc in SCENARIOS}
        self.equity = {sc: 1.0 for sc in SCENARIOS}
        self.peak_equity = {sc: 1.0 for sc in SCENARIOS}
        self.day_net = {sc: 0.0 for sc in SCENARIOS}
        self.gross_cum = 0.0
        self.cost_cum = {sc: 0.0 for sc in SCENARIOS}
        self.funding_cum = 0.0
        self.turnover_cum = 0.0
        self.per_symbol_gross = np.zeros(S)
        self.trades = 0
        self.last_day: int | None = None
        self.last_bar_open_ms: int | None = None
        self.prev_close = np.full(S, np.nan)

    def resize(self, symbols: list[str]) -> None:
        """Cambio de universo (solo con posiciones flat)."""
        for sc in SCENARIOS:
            if np.any(np.abs(self.held[sc]) > 1e-12):
                raise RuntimeError("resize de universo con posiciones abiertas")
        old = {s: self.per_symbol_gross[i] for i, s in enumerate(self.symbols)}
        self.symbols = list(symbols)
        S = len(symbols)
        self.held = {sc: np.zeros(S) for sc in SCENARIOS}
        self.per_symbol_gross = np.array([old.get(s, 0.0) for s in symbols])
        self.prev_close = np.full(S, np.nan)

    def process_bar(self, *, bar_open_ms: int, target: np.ndarray,
                    close: np.ndarray, quote: np.ndarray, adv_usd: np.ndarray,
                    funding: np.ndarray) -> dict:
        """Ejecuta la barra: target = decided de la barra anterior.

        Regla de contabilidad B10: el fill se contabiliza en la barra t y la
        posición gana close[t-1]->close[t]. El primer bar de un día UTC fuerza
        target=0 (el cierre ya se decidió en la fila flat del día previo).
        """
        if self.last_bar_open_ms is not None and bar_open_ms <= self.last_bar_open_ms:
            raise RuntimeError("barra duplicada o regresiva en paper")
        day = bar_open_ms // DAY_MS
        effective_target = target.copy()
        if self.last_day is not None and day != self.last_day:
            effective_target = np.zeros_like(target)
            for sc in SCENARIOS:
                self.day_net[sc] = 0.0
        results = {}
        entered = 0
        for sc in SCENARIOS:
            out = simulate_step(self.held[sc], effective_target,
                                prev_close=self.prev_close, close=close,
                                quote=quote, adv_usd=adv_usd, funding=funding,
                                costs_cfg=self.costs_cfg, scenario=sc)
            if sc == "TAKER_BASE":
                self.gross_cum += out["gross"]
                self.funding_cum += out["funding"]
                self.turnover_cum += out["turnover"]
                self.per_symbol_gross += out["per_symbol_gross"]
                prev_held = self.held[sc]
                entered = int(np.sum((np.abs(out["held"]) > 1e-12)
                                     & (np.abs(prev_held) <= 1e-12)))
            self.held[sc] = out["held"]
            self.cost_cum[sc] += out["cost"]
            self.day_net[sc] += out["net"]
            self.equity[sc] *= (1.0 + out["net"])
            self.peak_equity[sc] = max(self.peak_equity[sc], self.equity[sc])
            results[sc] = {k: out[k] for k in ("gross", "cost", "funding", "net",
                                               "turnover", "rejected_notional",
                                               "partial_fills")}
        self.trades += entered
        ok = np.isfinite(close)
        self.prev_close[ok] = close[ok]
        self.last_day = day
        self.last_bar_open_ms = bar_open_ms
        return results

    def drawdown(self, scenario: str = "TAKER_BASE") -> float:
        peak = self.peak_equity[scenario]
        return 0.0 if peak <= 0 else (peak - self.equity[scenario]) / peak

    def overnight_positions(self) -> int:
        """Posiciones al cierre del día (debe ser 0 tras la última barra)."""
        return int(np.sum(np.abs(self.held["TAKER_BASE"]) > 1e-12))

    def snapshot(self) -> dict:
        return {
            "symbols": self.symbols,
            "held": {sc: self.held[sc].tolist() for sc in SCENARIOS},
            "equity": dict(self.equity),
            "peak_equity": dict(self.peak_equity),
            "day_net": dict(self.day_net),
            "gross_cum": self.gross_cum,
            "cost_cum": dict(self.cost_cum),
            "funding_cum": self.funding_cum,
            "turnover_cum": self.turnover_cum,
            "per_symbol_gross": self.per_symbol_gross.tolist(),
            "trades": self.trades,
            "last_day": self.last_day,
            "last_bar_open_ms": self.last_bar_open_ms,
            "prev_close": self.prev_close.tolist(),
        }

    @classmethod
    def restore(cls, snapshot: dict, costs_cfg: dict) -> "PaperState":
        state = cls(snapshot["symbols"], costs_cfg)
        for sc in SCENARIOS:
            state.held[sc] = np.array(snapshot["held"][sc], dtype=float)
            state.equity[sc] = float(snapshot["equity"][sc])
            state.peak_equity[sc] = float(snapshot["peak_equity"][sc])
            state.day_net[sc] = float(snapshot["day_net"][sc])
            state.cost_cum[sc] = float(snapshot["cost_cum"][sc])
        state.gross_cum = float(snapshot["gross_cum"])
        state.funding_cum = float(snapshot["funding_cum"])
        state.turnover_cum = float(snapshot["turnover_cum"])
        state.per_symbol_gross = np.array(snapshot["per_symbol_gross"], dtype=float)
        state.trades = int(snapshot["trades"])
        state.last_day = snapshot["last_day"]
        state.last_bar_open_ms = snapshot["last_bar_open_ms"]
        state.prev_close = np.array(snapshot["prev_close"], dtype=float)
        return state
