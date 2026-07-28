"""Fail-closed shadow and Demo boundaries for any future B24 promotion."""
from __future__ import annotations

DEMO_HOST = "https://demo-fapi.binance.com"
MAINNET_HOST = "https://fapi.binance.com"


class B24SafetyError(RuntimeError):
    pass


def assert_demo_host(host: str) -> str:
    normalized = host.rstrip("/")
    if normalized != DEMO_HOST:
        raise B24SafetyError(
            f"B24 authenticated host must be exact Demo host, got {normalized}"
        )
    if normalized == MAINNET_HOST:
        raise B24SafetyError("mainnet host is forbidden")
    return normalized


class ShadowNoOrderBroker:
    """A shadow broker with no transmission implementation by construction."""

    order_transmission = False
    credentials_allowed = False

    def submit_order(self, *args, **kwargs):
        raise B24SafetyError("shadow order transmission is structurally forbidden")

    def cancel_order(self, *args, **kwargs):
        raise B24SafetyError("shadow order transmission is structurally forbidden")
