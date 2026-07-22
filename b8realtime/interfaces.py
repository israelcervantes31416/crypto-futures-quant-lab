"""Interfaces mínimas del runtime B8, desacopladas de transporte concreto."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class MarketDataSource(Protocol):
    def connect(self) -> None: ...
    def receive(self): ...
    def close(self) -> None: ...


@runtime_checkable
class AccountStateSource(Protocol):
    def account_state(self) -> dict: ...
    def positions(self, symbol: str | None = None) -> list[dict]: ...
    def open_orders(self, symbol: str | None = None) -> list[dict]: ...


@runtime_checkable
class OrderExecutionAdapter(Protocol):
    def submit(self, order): ...
    def cancel(self, symbol: str, client_order_id: str): ...


@runtime_checkable
class PositionReconciler(Protocol):
    def reconcile(self, *args, **kwargs): ...


@runtime_checkable
class CredentialProvider(Protocol):
    def load(self): ...


@runtime_checkable
class RuntimeSupervisor(Protocol):
    @property
    def state(self) -> str: ...
    def halt(self, reason: str) -> None: ...
