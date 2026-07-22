"""Carga y verificación del config congelado B6 paper local v1.

Reutiliza el validador de JSON Schema mínimo y fail-closed y los helpers de
hashing canónico de ``b2data.artifacts`` (neutrales al track). Verifica el
SHA-256 canónico del config y expone accesos tipados y el helper de forced-flat.
"""
from __future__ import annotations

import json
from pathlib import Path

from b2data import artifacts as art

CONFIG_RELATIVE = "configs/track_b/b6_paper_v1.0.json"
SCHEMA_RELATIVE = "schemas/track_b_b6_paper.schema.json"
FROZEN_CONFIG_SHA256 = "2327463141349ac8f0e3538858a9e7d4d15b8f02f6621bb07486b9988e36b3c8"

DAY_MS = 86_400_000
FORCED_FLAT_BAR_OPEN_OFFSET_MS = (23 * 60 + 45) * 60_000  # 23:45 UTC == 85_500_000


class ConfigError(RuntimeError):
    """Config o schema B6 inconsistente (fail-closed)."""


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _load_json(path: Path, label: str) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(document, dict):
        raise ConfigError(f"invalid {label}: expected a JSON object")
    return document


def canonical_config_sha256(config: dict) -> str:
    return art.sha256_bytes(art.canonical_json_bytes(config))


def load_config(root: Path | None = None) -> dict:
    """Carga el config congelado, valida contra el schema y verifica su hash."""
    base = (root or repo_root()).resolve()
    config = _load_json(base / CONFIG_RELATIVE, "b6 paper config")
    schema = _load_json(base / SCHEMA_RELATIVE, "b6 paper schema")

    schema_errors = art.validate_json_schema(config, schema)
    if schema_errors:
        raise ConfigError(f"b6 paper config fails schema: {schema_errors[:5]}")

    digest = canonical_config_sha256(config)
    if digest != FROZEN_CONFIG_SHA256:
        raise ConfigError(
            f"b6 paper config SHA-256 drift: {digest} != {FROZEN_CONFIG_SHA256}")

    _assert_paper_safety(config)
    return config


def _assert_paper_safety(config: dict) -> None:
    system = config["paper_system"]
    forbidden_true = (
        "network_allowed", "testnet_allowed", "live_allowed", "real_orders_allowed",
        "real_money_allowed", "economic_strategy_allowed", "economic_evaluation_allowed",
        "validation_consumption_allowed", "test_consumption_allowed",
        "oos_consumption_allowed", "profitability_claim_allowed",
        "exchange_adapters_allowed", "authenticated_endpoints_allowed",
    )
    for flag in forbidden_true:
        if system.get(flag) is not False:
            raise ConfigError(f"paper safety flag must be false: {flag}")
    if system.get("mode") != "PAPER_LOCAL" or system.get("paper_system_id") != "B6-PAPER-LOCAL-V1":
        raise ConfigError("paper system identity is not the frozen B6 paper-local v1")


def is_forced_flat_bar(bar_open_ms: int) -> bool:
    """Barra de forced-flat canónica: apertura 23:45 UTC (mismo criterio que B34)."""
    return bar_open_ms % DAY_MS == FORCED_FLAT_BAR_OPEN_OFFSET_MS


def utc_day(bar_open_ms: int) -> int:
    return bar_open_ms // DAY_MS
