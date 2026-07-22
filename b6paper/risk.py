"""RiskEngine paper local: controles operativos congelados (no económicos).

Reglas paper congeladas (del config B6): límites de posición, símbolos abiertos,
exposición bruta, órdenes por símbolo/día y totales por día, pérdida diaria y
drawdown máximos, forced-flat y rechazo de datos stale/duplicados/out-of-order.

Ante breach: bloquear NUEVAS entradas y registrar reason_code; activar el kill
switch cuando corresponda; SIEMPRE permitir reducir exposición (cerrar); nunca
aumentar riesgo con kill switch activo. Los thresholds son controles operativos,
no parámetros económicos ni de selección de estrategia.
"""
from __future__ import annotations

from decimal import Decimal


class RiskEngine:
    def __init__(self, rules: dict, *, symbols: list[str], portfolio, kill_switch) -> None:
        self.rules = rules
        self.symbols = list(symbols)
        self.portfolio = portfolio
        self.kill_switch = kill_switch
        self.max_abs_position = int(rules["max_abs_position_per_symbol"])
        self.max_open_symbols = int(rules["max_open_symbols"])
        self.max_gross_exposure = int(rules["max_gross_exposure"])
        self.max_orders_per_symbol = int(rules["max_orders_per_symbol_per_day"])
        self.max_total_orders = int(rules["max_total_orders_per_day"])
        self.max_daily_loss = Decimal(str(rules["max_daily_realized_loss_fraction"]))
        self.max_drawdown = Decimal(str(rules["max_drawdown_fraction"]))
        self.stale_after_intervals = int(rules["stale_after_intervals"])
        self.current_day: int | None = None
        self.entries_today_total = 0
        self.entries_today_by_symbol = {symbol: 0 for symbol in self.symbols}

    def restore_counters(self, *, current_day, total, by_symbol) -> None:
        self.current_day = current_day
        self.entries_today_total = int(total)
        self.entries_today_by_symbol = {s: int(by_symbol.get(s, 0)) for s in self.symbols}

    def roll_day(self, utc_day: int) -> None:
        if self.current_day != utc_day:
            self.current_day = utc_day
            self.entries_today_total = 0
            self.entries_today_by_symbol = {symbol: 0 for symbol in self.symbols}

    @staticmethod
    def is_entry(from_exposure: int, to_exposure: int) -> bool:
        return abs(to_exposure) > abs(from_exposure)

    def is_stale(self, gap_intervals: int) -> bool:
        return gap_intervals > self.stale_after_intervals

    def check_breaches(self) -> list[str]:
        """Evalúa pérdida diaria y drawdown; activa kill switch si hay breach."""
        activated: list[str] = []
        if self.portfolio.daily_loss_fraction() >= self.max_daily_loss:
            if self.kill_switch.activate("DAILY_LOSS_LIMIT"):
                activated.append("DAILY_LOSS_LIMIT")
        if self.portfolio.drawdown_fraction() >= self.max_drawdown:
            if self.kill_switch.activate("DRAWDOWN_LIMIT"):
                activated.append("DRAWDOWN_LIMIT")
        return activated

    def authorize(self, intent) -> tuple[bool, str]:
        # Reducir riesgo (cerrar) siempre se permite, incluso con kill switch activo.
        if not self.is_entry(intent.from_exposure, intent.to_exposure):
            return True, "OK"
        if self.kill_switch.active:
            return False, "KILL_SWITCH_ACTIVE"
        if self.portfolio.daily_loss_fraction() >= self.max_daily_loss:
            return False, "DAILY_LOSS_LIMIT"
        if self.portfolio.drawdown_fraction() >= self.max_drawdown:
            return False, "DRAWDOWN_LIMIT"
        if abs(intent.to_exposure) > self.max_abs_position:
            return False, "MAX_ABS_POSITION"
        if self.entries_today_by_symbol.get(intent.symbol, 0) >= self.max_orders_per_symbol:
            return False, "MAX_ORDERS_PER_SYMBOL_PER_DAY"
        if self.entries_today_total >= self.max_total_orders:
            return False, "MAX_TOTAL_ORDERS_PER_DAY"
        projected = dict(self.portfolio.positions)
        projected[intent.symbol] = intent.to_exposure
        gross = sum(abs(value) for value in projected.values())
        open_symbols = sum(1 for value in projected.values() if value != 0)
        if gross > self.max_gross_exposure:
            return False, "MAX_GROSS_EXPOSURE"
        if open_symbols > self.max_open_symbols:
            return False, "MAX_OPEN_SYMBOLS"
        return True, "OK"

    def record_accepted(self, symbol: str, from_exposure: int, to_exposure: int) -> None:
        if self.is_entry(from_exposure, to_exposure):
            self.entries_today_total += 1
            self.entries_today_by_symbol[symbol] = (
                self.entries_today_by_symbol.get(symbol, 0) + 1)

    def counters(self) -> dict:
        return {
            "current_utc_day": self.current_day,
            "entries_today_total": self.entries_today_total,
            "entries_today_by_symbol": dict(sorted(self.entries_today_by_symbol.items())),
        }
