"""CLI mínima de adquisición pública B2.1.

    python -m b2data.cli probe --output-root <RUTA_LOCAL_APROBADA>

No acepta API key ni secret como argumentos. No incluye trading, bulk download
ni fechas arbitrarias. Obtiene exactamente: server time, exchangeInfo y las
cinco últimas barras 1m cerradas de BTCUSDT y ETHUSDT (diez barras en total).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import artifacts
from . import binance_usdm_public as pub

CONFIG_REL = "configs/track_b/b2_data_v1.0.json"
SCHEMA_REL = "schemas/track_b_b2_data.schema.json"
_CREDENTIAL_TOKENS = ("apikey", "api-key", "api_key", "secret", "token", "signature", "passphrase", "private")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    root = root or repo_root()
    config = json.loads((root / CONFIG_REL).read_text(encoding="utf-8"))
    schema = json.loads((root / SCHEMA_REL).read_text(encoding="utf-8"))
    errors = artifacts.validate_json_schema(config, schema)
    if errors:
        raise SystemExit("B2 config fails schema:\n- " + "\n- ".join(errors))
    return config, schema


def build_client(config: dict, **overrides) -> pub.ReadOnlyPublicClient:
    http = config["http"]
    kwargs = dict(
        base_url=config["base_url"],
        user_agent=config["user_agent"],
        timeout_s=http["timeout_seconds"],
        max_retries=http["max_retries"],
        min_interval_ms=http["min_interval_ms"],
        max_response_bytes=http["max_response_bytes"],
    )
    kwargs.update(overrides)
    return pub.ReadOnlyPublicClient(**kwargs)


def run_probe(*, client: pub.ReadOnlyPublicClient, config: dict, output_root: str) -> dict:
    symbols = config["symbols"]
    interval = config["interval"]
    per_symbol = config["probe_closed_bars_per_symbol"]
    max_total = config["max_probe_total_bars"]

    server_time_resp = client.get_server_time()
    server_time_ms = pub.parse_server_time_ms(server_time_resp.body)

    exchange_resp = client.get_exchange_info()
    exchange_info = json.loads(exchange_resp.body.decode("utf-8"))
    pub.assert_symbols_supported(exchange_info, symbols)

    records = [
        artifacts.ArtifactRecord(
            name="server_time.raw.json", body=server_time_resp.body, endpoint="server_time",
            method="GET", path=server_time_resp.path, params=server_time_resp.params,
            http_status=server_time_resp.status, receipt_time_ms=server_time_resp.receipt_time_ms,
            rate_weight_headers=server_time_resp.rate_weight_headers),
        artifacts.ArtifactRecord(
            name="exchange_info.raw.json", body=exchange_resp.body, endpoint="exchange_info",
            method="GET", path=exchange_resp.path, params=exchange_resp.params,
            http_status=exchange_resp.status, receipt_time_ms=exchange_resp.receipt_time_ms,
            rate_weight_headers=exchange_resp.rate_weight_headers,
            record_count=len(exchange_info.get("symbols", []))),
    ]

    total_bars = 0
    for symbol in symbols:
        resp, bars = client.get_closed_klines(symbol, interval, per_symbol, server_time_ms)
        total_bars += len(bars)
        if total_bars > max_total:
            raise pub.IncoherentPayloadError(f"probe exceeded max_probe_total_bars {max_total}")
        records.append(artifacts.ArtifactRecord(
            name=f"klines/{symbol}_1m.raw.json", body=resp.body, endpoint="klines_1m",
            method="GET", path=resp.path, params=resp.params, http_status=resp.status,
            receipt_time_ms=resp.receipt_time_ms, rate_weight_headers=resp.rate_weight_headers,
            record_count=len(bars), first_open_time_ms=bars[0]["open_time"],
            last_open_time_ms=bars[-1]["open_time"]))

    run_id = artifacts.run_id_from_ms(server_time_resp.receipt_time_ms)
    header = {
        "generated_by": "b2data.cli probe",
        "track": config["track"], "gate": config["gate"], "slice": config["slice"],
        "venue": config["venue"], "public_only": config["public_only"],
        "config_version": config["schema_version"], "symbols": symbols, "interval": interval,
        "probe_closed_bars_per_symbol": per_symbol, "exchange_server_time_ms": server_time_ms,
        "total_bars": total_bars,
    }
    writer = artifacts.ProbeRunWriter(Path(output_root))
    manifest = writer.write(run_id, records, header)
    return {"run_id": run_id, "output_root": output_root, "manifest": manifest,
            "server_time_ms": server_time_ms, "total_bars": total_bars}


def _print_summary(result: dict) -> None:
    manifest = result["manifest"]
    run_id = result["run_id"]
    by_name = {art["name"]: art for art in manifest["artifacts"]}
    print(f"run_id            : {run_id}")
    print(f"symbols           : {', '.join(manifest['symbols'])}")
    print(f"interval          : {manifest['interval']}  closed_only: true")
    print(f"server_time_ms    : {result['server_time_ms']}")
    print(f"total_closed_bars : {result['total_bars']}")
    for symbol in manifest["symbols"]:
        art = by_name.get(f"klines/{symbol}_1m.raw.json")
        if art:
            print(f"  {symbol}: rows={art['record_count']} "
                  f"first_open={art['first_open_time_ms']} ({artifacts.iso_utc(art['first_open_time_ms'])}) "
                  f"last_open={art['last_open_time_ms']} ({artifacts.iso_utc(art['last_open_time_ms'])}) "
                  f"sha256={art['sha256'][:12]}")
    for name in ("server_time.raw.json", "exchange_info.raw.json"):
        art = by_name.get(name)
        if art:
            weight = art.get("rate_weight_headers") or {}
            weight_note = f"  weight={weight}" if weight else ""
            print(f"  {name}: sha256={art['sha256'][:12]}{weight_note}")
    print(f"local_path        : {result['output_root']}/{run_id}  (local, not versioned)")


def reject_credential_args(argv: list[str]) -> None:
    lowered = " ".join(argv).lower()
    for token in _CREDENTIAL_TOKENS:
        if token in lowered:
            raise SystemExit("this CLI is public read-only: credentials/keys are not accepted")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="b2data.cli",
                                     description="B2.1 Binance USDS-M public read-only probe")
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("probe", help="acquire one minimal public probe (server time, exchangeInfo, 5+5 klines)")
    probe.add_argument("--output-root", required=True,
                       help="local approved output root (LOCAL_DATA_AND_ARTIFACT_POLICY.md); not versioned")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    reject_credential_args(argv)
    args = build_parser().parse_args(argv)
    if args.command == "probe":
        config, _ = load_config_and_schema()
        client = build_client(config)
        result = run_probe(client=client, config=config, output_root=args.output_root)
        _print_summary(result)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
