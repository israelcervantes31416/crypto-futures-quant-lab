"""Errores tipados G5: todo fallo crítico es fail-closed, nunca warning."""
from __future__ import annotations


class G5Error(RuntimeError):
    """Fallo G5 tipado; nunca se degrada a warning."""


class GateBlockedG5(G5Error):
    """Precondición de gate ausente o violada."""


class PartitionLocked(G5Error):
    """Acceso a una partición no autorizada (validation/test): FAILED_CLOSED."""


class MissingPointInTimeSource(G5Error):
    """Fuente point-in-time exigida por el frozen ausente: bloquea el trial."""

    def __init__(self, code: str, frozen_clause: str, detail: str) -> None:
        super().__init__(f"{code}: {detail} [{frozen_clause}]")
        self.code = code
        self.frozen_clause = frozen_clause
        self.detail = detail


class DataIntegrityError(G5Error):
    """Datos G3 corruptos, incompletos, mezclados o posteriores al cutoff."""


class ProtocolViolation(G5Error):
    """Desviación del protocolo congelado detectada en tiempo de ejecución."""


class TrialBudgetExhausted(G5Error):
    """Intento de reservar o ejecutar más allá de N=1."""
