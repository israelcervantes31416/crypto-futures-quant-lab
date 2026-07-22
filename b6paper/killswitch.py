"""Kill switch paper local.

- Activación manual mediante un archivo local configurable (flag).
- Activación automática por pérdida diaria, drawdown, reconciliación fallida o
  corrupción de journal/checkpoint.
- Bloquea nuevas entradas; permite reducir riesgo (cerrar exposición).
- Estado persistente (se escribe el flag) y sin reactivación automática
  silenciosa: una vez activo, permanece activo hasta acto externo explícito.
"""
from __future__ import annotations

from pathlib import Path

from b2data import artifacts as art

ALLOWED_REASONS = (
    "MANUAL_FILE", "DAILY_LOSS_LIMIT", "DRAWDOWN_LIMIT", "RECONCILIATION_FAIL",
    "JOURNAL_CORRUPTION", "CHECKPOINT_CORRUPTION",
)


class KillSwitch:
    def __init__(self, flag_path: Path) -> None:
        self.flag_path = Path(flag_path)
        self._active = False
        self._reason: str | None = None

    def restore(self, *, active: bool, reason: str | None) -> None:
        """Restaura estado persistido (recuperación); nunca desactiva por sí solo."""
        if active:
            self._active = True
            self._reason = reason

    def refresh_manual(self) -> bool:
        """Detecta activación manual por presencia del archivo flag."""
        if self.flag_path.exists() and not self._active:
            self._active = True
            self._reason = "MANUAL_FILE"
        return self._active

    def activate(self, reason: str) -> bool:
        """Activa (idempotente). Devuelve True si esta llamada cambió el estado."""
        if reason not in ALLOWED_REASONS:
            raise ValueError(f"unknown kill switch reason: {reason}")
        if self._active:
            return False
        self._active = True
        self._reason = reason
        self._persist(reason)
        return True

    def _persist(self, reason: str) -> None:
        if not self.flag_path.exists():
            art.atomic_write_bytes(
                self.flag_path,
                art.canonical_json_bytes({"active": True, "reason": reason}))

    @property
    def active(self) -> bool:
        return self._active

    @property
    def reason(self) -> str | None:
        return self._reason

    def state(self) -> dict:
        return {"active": self._active, "reason": self._reason}
