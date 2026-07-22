"""Portfolio y posición paper (Decimal exacto; sin afirmación económica).

- Exposiciones permitidas {-1, 0, 1}; una posición por símbolo.
- Sin piramidación, sin reversal directo: el cambio de signo exige pasar por flat.
- Contabilidad mark-to-market normalizada por barra, con equity inicial 1. El
  campo histórico ``realized_pnl`` acumula retornos netos operativos marcados al
  cierre; no representa un ledger de P&L realizado/no-realizado de exchange.
- Contabilidad por barra idéntica en forma al backtester B34 (gross por barra,
  fee y slippage por turnover en el fill), usada SOLO como control operativo de
  riesgo, no como evidencia de rentabilidad.
"""
from __future__ import annotations

from decimal import Decimal

from .events import decimal_text, to_decimal, validate_exposure


class PortfolioError(RuntimeError):
    pass


class Portfolio:
    def __init__(self, *, symbols: list[str], fee_per_side: str,
                 slippage_bps_per_side: dict[str, int], initial_equity: str = "1") -> None:
        self.symbols = list(symbols)
        self.fee_per_side = to_decimal(fee_per_side, "fee_per_side", nonnegative=True)
        self.slippage_rate = {
            symbol: Decimal(int(slippage_bps_per_side[symbol])) / Decimal("10000")
            for symbol in self.symbols
        }
        self.positions: dict[str, int] = {symbol: 0 for symbol in self.symbols}
        self.last_fill_bar_open_ms: dict[str, int | None] = {s: None for s in self.symbols}
        self.equity = to_decimal(initial_equity, "initial_equity", positive=True)
        self.realized_pnl = Decimal("0")
        self.high_water_mark = self.equity
        self.current_utc_day: int | None = None
        self.daily_start_equity = self.equity

    # -- transición de posición ------------------------------------------------
    def can_transition(self, from_exposure: int, to_exposure: int) -> tuple[bool, str]:
        validate_exposure(from_exposure)
        validate_exposure(to_exposure)
        if abs(to_exposure) > 1:
            return False, "PYRAMIDING_BLOCKED"
        if (from_exposure == 1 and to_exposure == -1) or (from_exposure == -1 and to_exposure == 1):
            return False, "DIRECT_REVERSAL_BLOCKED"
        return True, "OK"

    def side_for(self, from_exposure: int, to_exposure: int) -> str:
        return "BUY" if to_exposure > from_exposure else "SELL"

    # -- contabilidad ----------------------------------------------------------
    def fill_costs(self, symbol: str, from_exposure: int, to_exposure: int) -> tuple[Decimal, Decimal, Decimal]:
        turnover = Decimal(abs(to_exposure - from_exposure))
        fee_cost = turnover * self.fee_per_side
        slippage_cost = turnover * self.slippage_rate[symbol]
        return turnover, fee_cost, slippage_cost

    def register_fill(self, symbol: str, to_exposure: int, fill_bar_open_ms: int) -> None:
        self.positions[symbol] = validate_exposure(to_exposure)
        self.last_fill_bar_open_ms[symbol] = fill_bar_open_ms

    def roll_day(self, utc_day: int) -> None:
        if self.current_utc_day != utc_day:
            self.current_utc_day = utc_day
            self.daily_start_equity = self.equity

    def account_bar(self, *, symbol: str, executed_exposure: int, mark_open: str,
                    mark_close: str, fee_cost: Decimal, slippage_cost: Decimal) -> Decimal:
        open_price = to_decimal(mark_open, "mark_open", positive=True)
        close_price = to_decimal(mark_close, "mark_close", positive=True)
        gross = Decimal(executed_exposure) * (close_price / open_price - Decimal("1"))
        net = gross - fee_cost - slippage_cost
        if not net.is_finite():
            raise PortfolioError("non-finite net return")
        self.equity *= (Decimal("1") + net)
        if not self.equity.is_finite() or self.equity <= 0:
            raise PortfolioError("equity is non-finite or non-positive")
        self.realized_pnl += net
        if self.equity > self.high_water_mark:
            self.high_water_mark = self.equity
        return net

    # -- lecturas para riesgo --------------------------------------------------
    def gross_exposure(self) -> int:
        return sum(abs(exposure) for exposure in self.positions.values())

    def open_symbol_count(self) -> int:
        return sum(1 for exposure in self.positions.values() if exposure != 0)

    def drawdown_fraction(self) -> Decimal:
        if self.high_water_mark <= 0:
            return Decimal("0")
        return (self.high_water_mark - self.equity) / self.high_water_mark

    def daily_loss_fraction(self) -> Decimal:
        if self.daily_start_equity <= 0:
            return Decimal("0")
        loss = (self.daily_start_equity - self.equity) / self.daily_start_equity
        return loss if loss > 0 else Decimal("0")

    def snapshot(self) -> dict:
        return {
            "positions": dict(self.positions),
            "equity": decimal_text(self.equity),
            "realized_pnl": decimal_text(self.realized_pnl),
            "high_water_mark": decimal_text(self.high_water_mark),
            "daily_start_equity": decimal_text(self.daily_start_equity),
            "current_utc_day": self.current_utc_day,
            "drawdown_fraction": decimal_text(self.drawdown_fraction()),
            "daily_loss_fraction": decimal_text(self.daily_loss_fraction()),
        }
