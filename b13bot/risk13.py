"""Riesgo y kill switch B13: límites congelados del candidato, fail-closed."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np


class RiskViolation(RuntimeError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class KillSwitch13:
    def __init__(self, flag_path: Path) -> None:
        self.flag_path = Path(flag_path)
        self.flag_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def active(self) -> bool:
        return self.flag_path.is_file()

    def reason(self) -> str | None:
        if not self.active:
            return None
        return self.flag_path.read_text(encoding="utf-8").strip() or "UNSPECIFIED"

    def activate(self, reason: str) -> None:
        if not self.active:
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.flag_path.write_text(f"{reason} @ {stamp}\n", encoding="utf-8")

    def clear_with_operator_ack(self, ack: str) -> None:
        """Sólo un operador humano limpia el kill switch (ack explícito)."""
        if ack != "OPERATOR_ACK_CLEAR":
            raise RiskViolation("KILL_SWITCH_CLEAR_REFUSED", "ack inválido")
        if self.active:
            self.flag_path.unlink()


class RiskEngine13:
    """Evalúa los límites congelados ANTES de aceptar targets y tras cada barra."""

    def __init__(self, limits: dict, kill_switch: KillSwitch13) -> None:
        self.limits = limits
        self.kill = kill_switch
        self.day_turnover = 0.0
        self.current_day: int | None = None
        self.losing_days_streak = 0
        self.alerts: list[dict] = []

    def snapshot(self) -> dict:
        return {"day_turnover": self.day_turnover, "current_day": self.current_day,
                "losing_days_streak": self.losing_days_streak,
                "alerts": list(self.alerts)}

    def restore(self, snapshot: dict) -> None:
        self.day_turnover = float(snapshot.get("day_turnover", 0.0))
        self.current_day = snapshot.get("current_day")
        self.losing_days_streak = int(snapshot.get("losing_days_streak", 0))
        self.alerts = list(snapshot.get("alerts", []))

    def new_day(self, day: int, prev_day_net: float | None) -> None:
        if self.current_day is not None and prev_day_net is not None:
            if prev_day_net < 0:
                self.losing_days_streak += 1
            else:
                self.losing_days_streak = 0
            if self.losing_days_streak >= int(self.limits["consecutive_losing_days_alert"]):
                self.alerts.append({"code": "CONSECUTIVE_LOSING_DAYS",
                                    "streak": self.losing_days_streak, "day": day})
        self.current_day = day
        self.day_turnover = 0.0

    def check_targets(self, targets: np.ndarray) -> None:
        """Límites estructurales del candidato (gross, por símbolo)."""
        gross = float(np.sum(np.abs(targets)))
        if gross > float(self.limits["max_gross_exposure"]) + 1e-9:
            raise RiskViolation("MAX_GROSS_EXPOSURE", f"gross={gross:.4f}")
        w = float(np.max(np.abs(targets))) if targets.size else 0.0
        if w > float(self.limits["max_symbol_weight"]) + 1e-9:
            raise RiskViolation("MAX_SYMBOL_WEIGHT", f"w={w:.4f}")

    def after_bar(self, *, day_net: float, drawdown: float, turnover: float,
                  stale_seconds: float) -> None:
        self.day_turnover += turnover
        if day_net <= -float(self.limits["daily_loss_kill_fraction"]):
            self.kill.activate(f"DAILY_LOSS_LIMIT day_net={day_net:.4f}")
            raise RiskViolation("DAILY_LOSS_LIMIT", f"{day_net:.4f}")
        if drawdown >= float(self.limits["shadow_drawdown_kill_fraction"]):
            self.kill.activate(f"SHADOW_DRAWDOWN_LIMIT dd={drawdown:.4f}")
            raise RiskViolation("SHADOW_DRAWDOWN_LIMIT", f"{drawdown:.4f}")
        if self.day_turnover > float(self.limits["max_turnover_per_day"]) + 1e-9:
            self.kill.activate(f"TURNOVER_LIMIT day={self.day_turnover:.2f}")
            raise RiskViolation("TURNOVER_LIMIT", f"{self.day_turnover:.2f}")
        if stale_seconds > float(self.limits["stale_data_kill_seconds"]):
            self.kill.activate(f"STALE_DATA {stale_seconds:.0f}s")
            raise RiskViolation("STALE_DATA", f"{stale_seconds:.0f}s")

    def assert_not_killed(self) -> None:
        if self.kill.active:
            raise RiskViolation("KILL_SWITCH_ACTIVE", self.kill.reason() or "")
