"""Fase 11 — Binance Demo preparado SIN transmisión de órdenes (dry-run).

Verifica, sin enviar ninguna orden:
- config B8 congelado válido (allowlist de hosts, mainnet autenticado bloqueado);
- presencia (no contenido) de credenciales Demo en la ruta externa;
- exchangeInfo Demo y filtros LOT_SIZE/MIN_NOTIONAL para el universo activo;
- construcción de intents del candidato con clientOrderId determinista y
  cantidades ajustadas a filtros;
- bloqueo de mainnet autenticado y de un segundo canary (marca exact-once B8).

La ejecución Demo real requerirá acto USER posterior si el shadow pasa.
"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

import hashlib

from b8realtime import config as b8cfg
from b8realtime.demo_auth import EnvFileCredentialProvider

from .runner13 import load_candidate


def b13_client_order_id(run_id: str, symbol: str, phase: str) -> str:
    """clientOrderId determinista para el pool B13 (mismo patrón que B8)."""
    if phase not in {"open", "close", "forced"}:
        raise ValueError("fase de orden inválida")
    digest = hashlib.sha256(f"{run_id}|{symbol}|{phase}".encode("utf-8")).hexdigest()[:20]
    value = f"b13-{phase[:2]}-{digest}"
    if len(value) > 36:
        raise ValueError("clientOrderId excede el límite del exchange")
    return value


def _filters(symbol_info: dict) -> dict:
    out = {}
    for f in symbol_info.get("filters", []):
        out[f.get("filterType")] = f
    return out


def quantize_qty(qty: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return qty
    return (qty / step).to_integral_value(rounding=ROUND_DOWN) * step


def build_dry_intents(candidate: dict, exchange_info: dict, prices: dict,
                      *, equity_usdt: Decimal = Decimal("100")) -> list[dict]:
    """Intents hipotéticos por símbolo activo con la exposición MÍNIMA viable."""
    weight = Decimal(str(candidate["strategy"]["assembly"]
                         ["effective_position_weight"]))
    info_by_symbol = {s["symbol"]: s for s in exchange_info.get("symbols", [])}
    intents = []
    for symbol in candidate["universe"]["initial_active"]:
        info = info_by_symbol.get(symbol)
        if info is None:
            intents.append({"symbol": symbol, "status": "NOT_IN_DEMO_EXCHANGE_INFO"})
            continue
        filters = _filters(info)
        step = Decimal(filters.get("LOT_SIZE", {}).get("stepSize", "0"))
        min_qty = Decimal(filters.get("LOT_SIZE", {}).get("minQty", "0"))
        min_notional = Decimal(filters.get("MIN_NOTIONAL", {}).get("notional", "0"))
        price = Decimal(str(prices.get(symbol, "0")))
        if price <= 0:
            intents.append({"symbol": symbol, "status": "NO_PRICE"})
            continue
        target_notional = max(min_notional, equity_usdt * weight)
        qty = quantize_qty(target_notional / price, step)
        while qty * price < min_notional:
            qty += step
        viable = qty >= min_qty and qty * price >= min_notional
        intents.append({
            "symbol": symbol, "status": "VIABLE" if viable else "BELOW_FILTERS",
            "step_size": str(step), "min_qty": str(min_qty),
            "min_notional": str(min_notional), "price": str(price),
            "dry_qty": str(qty), "dry_notional": str(qty * price),
            "client_order_id": b13_client_order_id("b13-dryrun", symbol, "open"),
            "reduce_only_close_id": b13_client_order_id("b13-dryrun", symbol,
                                                        "close"),
            "order_transmitted": False,
        })
    return intents


def _default_public_transport(method: str, url: str, headers: dict, body,
                              timeout: float):
    """GET público con allowlist B8; incapaz de firmar; rechaza /order."""
    import json as _json
    from urllib.request import Request, urlopen
    if method != "GET" or "/order" in url:
        raise DemoDryRunRefused(f"petición no permitida en dry-run: {method} {url}")
    b8cfg.assert_endpoint(url, authenticated=False)
    request = Request(url, method="GET", headers={"User-Agent": "b13-dryrun/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return _json.loads(response.read().decode("utf-8"))


class DemoDryRunRefused(RuntimeError):
    pass


def demo_dry_run(*, transport=None, log=print) -> dict:
    if transport is None:
        transport = _default_public_transport
    candidate, config_sha = load_candidate()
    result: dict = {"schema": "track-b-b13-demo-dryrun-v1",
                    "candidate_config_sha256": config_sha,
                    "orders_transmitted": 0}

    # 1) config B8 congelado y allowlist
    try:
        b8cfg.load_config()
        result["b8_frozen_config"] = "VALID"
    except Exception as exc:
        result["b8_frozen_config"] = f"INVALID: {type(exc).__name__}"

    # 2) mainnet autenticado bloqueado (verificación negativa, sin red)
    try:
        b8cfg.assert_endpoint("https://fapi.binance.com/fapi/v1/order",
                              authenticated=True)
        result["mainnet_auth_block"] = "FAIL_NOT_BLOCKED"
    except b8cfg.EndpointViolation:
        result["mainnet_auth_block"] = "BLOCKED_OK"

    # 3) segundo canary bloqueado: la evidencia canónica registra el consumo
    #    exact-once (attempts_started=1, rerun_allowed=false); B13 no ejecuta
    #    canaries y este dry-run no construye peticiones de orden.
    evidence = b8cfg.repo_root() / "docs/gates/b8/evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json"
    result["canary_consumption_evidence_present"] = evidence.is_file()
    result["second_canary_allowed"] = False

    # 4) credenciales Demo: sólo presencia, jamás contenido
    provider = EnvFileCredentialProvider()
    result["demo_credentials_present"] = bool(provider.available())

    # 5) exchangeInfo Demo (endpoint Demo público allowlisted) + intents dry
    if transport is not None:
        try:
            info = transport("GET", b8cfg.DEMO_REST + "/fapi/v1/exchangeInfo",
                             {}, None, 10.0)
            prices = transport("GET", b8cfg.DEMO_REST + "/fapi/v1/ticker/price",
                               {}, None, 10.0)
            price_map = {p["symbol"]: p["price"] for p in prices} \
                if isinstance(prices, list) else {}
            intents = build_dry_intents(candidate, info, price_map)
            result["dry_intents"] = intents
            result["viable_symbols"] = sum(1 for i in intents
                                           if i["status"] == "VIABLE")
        except Exception as exc:
            result["dry_intents_error"] = f"{type(exc).__name__}"
    else:
        result["dry_intents"] = "SKIPPED_NO_TRANSPORT"

    result["classification"] = (
        "DEMO_TECHNICALLY_PREPARED_NO_ORDERS"
        if result.get("b8_frozen_config") == "VALID"
        and result.get("mainnet_auth_block") == "BLOCKED_OK"
        else "DEMO_PREPARATION_INCOMPLETE")
    log(json.dumps({k: v for k, v in result.items() if k != "dry_intents"},
                   indent=1, sort_keys=True, default=str), flush=True)
    return result
