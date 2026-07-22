"""CLI cerrada para B6 paper local v1 (solo replay local determinista).

Subcomando ``run``: ejecuta una corrida paper sobre un CSV local de barras con
estrategia FLAT (predeterminada) o SYNTHETIC_PULSE (requiere
``--allow-synthetic-test-signal``). No conecta a red, exchanges, testnet ni
live; no envía órdenes reales ni usa dinero real.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import config as cfg
from . import scenarios
from .engine import EngineError, PaperEngine
from .replay import ReplayBarSource, ReplayError
from .strategy import ALLOWED_STRATEGIES, FLAT, StrategyError, build_strategy

from b2data import artifacts as art


class CLIError(RuntimeError):
    pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m b6paper.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run")
    run.add_argument("--run-id", required=True)
    run.add_argument("--bars", required=True, help="CSV local de barras (solo TRAIN/fixtures)")
    run.add_argument("--strategy", default=FLAT, choices=list(ALLOWED_STRATEGIES))
    run.add_argument("--allow-synthetic-test-signal", action="store_true")
    run.add_argument("--output-root", default=None)
    run.add_argument("--source-kind", default="PUBLIC_REPLAY_FIXTURE")
    e2e = subparsers.add_parser("e2e")
    e2e.add_argument("--output-root", required=True, help="raíz gitignored para runs de escenarios")
    e2e.add_argument("--evidence-out", default=None, help="ruta donde escribir la evidencia JSON")
    e2e.add_argument("--result-id", default="B6-PAPER-LOCAL-V1-RESULT-2026-07-22")
    e2e.add_argument(
        "--b34-output-root", default=None,
        help="raíz local B34; default data/track_b/b34 del repositorio")
    return parser


def resolve_runs_root(config: dict, output_root: str | None) -> Path:
    if output_root:
        base = Path(output_root)
    else:
        env = os.environ.get(config["artifacts"]["root_env"])
        base = Path(env) if env else cfg.repo_root() / config["artifacts"]["root_relative_default"]
    return base / config["artifacts"]["runs_subdir"]


def cmd_run(args: argparse.Namespace) -> dict:
    config = cfg.load_config()
    strategy = build_strategy(
        args.strategy, allow_synthetic_test_signal=args.allow_synthetic_test_signal)
    source = ReplayBarSource.from_csv(
        Path(args.bars), symbols=config["market"]["symbols"],
        interval_ms=config["market"]["interval_ms"],
        gap_tolerance_intervals=config["risk"]["gap_tolerance_intervals"])
    runs_root = resolve_runs_root(config, args.output_root)
    engine = PaperEngine(config=config, run_id=args.run_id, runs_root=runs_root, strategy=strategy)
    input_reference = {
        "schema": "track-b-b6-paper-input-reference-v1",
        "source_kind": args.source_kind,
        "source_relative": Path(args.bars).name,
        "symbols": config["market"]["symbols"],
        "input_content_sha256": source.content_sha256(),
    }
    result = engine.run(source, input_reference=input_reference)
    return {
        "state": result.state,
        "run_id": result.run_id,
        "order_count": result.summary["order_count"],
        "fill_count": result.summary["fill_count"],
        "duplicate_count": result.summary["duplicate_count"],
        "overnight_positions": result.summary["overnight_positions"],
        "deterministic_content_sha256": result.manifest["deterministic_content_sha256"],
        "economic_strategy_used": result.summary["economic_strategy_used"],
    }


def cmd_e2e(args: argparse.Namespace) -> dict:
    output = scenarios.run_all_scenarios(
        runs_root=Path(args.output_root),
        b34_output_root=Path(args.b34_output_root) if args.b34_output_root else None,
        root=cfg.repo_root())
    evidence = scenarios.build_evidence(output, result_id=args.result_id)
    if args.evidence_out:
        art.atomic_write_bytes(Path(args.evidence_out), art.canonical_json_bytes(evidence))
    return {
        "state": evidence["state"],
        "all_scenarios_pass": evidence["all_scenarios_pass"],
        "scenario_states": {s["scenario"]: s["state"] for s in evidence["scenarios"]},
        "economic_strategy_used": evidence["economic_strategy_used"],
        "economic_evaluation_performed": evidence["economic_evaluation_performed"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            payload = cmd_run(args)
        elif args.command == "e2e":
            payload = cmd_e2e(args)
        else:  # pragma: no cover - argparse ensures a valid subcommand
            raise CLIError(f"unknown command: {args.command}")
    except (cfg.ConfigError, StrategyError, ReplayError, EngineError, CLIError, OSError) as exc:
        print(f"B6 PAPER FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
