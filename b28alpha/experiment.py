"""One-shot historical B28 economic comparison."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from b25engine.folds import build_folds, fold_contract

from .contracts import (
    B28_RESEARCH_ROOT,
    FAMILY_SPECS,
    contract_payload,
)
from .data import load_development_data
from .economics import evaluate_family
from .features import build_features
from .models import predict_all

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = (
    "b28alpha/contracts.py",
    "b28alpha/data.py",
    "b28alpha/mathutils.py",
    "b28alpha/features.py",
    "b28alpha/models.py",
    "b28alpha/economics.py",
    "b28alpha/experiment.py",
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _source_hash() -> str:
    digest = hashlib.sha256()
    for relative in SOURCE_FILES:
        digest.update(relative.encode("utf-8"))
        digest.update((REPO_ROOT / relative).read_bytes())
    return digest.hexdigest()


def _git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        text=True,
    ).strip()


def _write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(
            payload, indent=2, sort_keys=True, allow_nan=False
        ).encode("utf-8")
        + b"\n"
    )
    os.replace(temporary, path)


def run_discovery(*, persist: bool = True) -> dict:
    started = time.perf_counter()
    data = load_development_data(verify_hashes=True)
    features = build_features(data)
    folds = build_folds(data.opens)
    predictions = predict_all(features, folds)
    comparison = []
    for family in ("H", "S", "L"):
        family_started = time.perf_counter()
        row = evaluate_family(features, predictions[family], folds)
        row["candidate_id"] = FAMILY_SPECS[family]["candidate_id"]
        row["model"] = FAMILY_SPECS[family]["model"]
        row["mechanism"] = FAMILY_SPECS[family]["mechanism"]
        row["model_diagnostics"] = predictions[family].diagnostics
        row["runtime_seconds"] = time.perf_counter() - family_started
        row["data_requirements"] = (
            "confirmed public 15m OHLCV/aggressor flow/mark/index/premium/"
            "funding plus public OI metrics where available"
        )
        comparison.append(row)
    eligible = [
        row for row in comparison if row["eligible_for_shadow"]
    ]
    eligible.sort(
        key=lambda row: (
            row["adverse_cost_net_pnl"],
            row["net_pnl"],
            row["return_to_drawdown"] or float("-inf"),
        ),
        reverse=True,
    )
    selected = eligible[0]["family"] if eligible else None
    final_status = (
        "B28_CANDIDATE_POSITIVE_SHADOW_BLOCKED"
        if selected is not None
        else "B28_ECONOMIC_NO_PASS"
    )
    result = {
        "schema": "b28-historical-economic-comparison-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "mission": "B28",
        "authority": "USER 2026-07-29 plus Codex correction",
        "git_head_at_run": _git_head(),
        "source_sha256": _source_hash(),
        "dataset": {
            "dataset_id": data.dataset_id,
            "manifest_sha256": data.manifest_sha256,
            "split": data.split,
            "symbols": list(data.symbols),
            "bars": data.bars,
            "start_ms": int(data.opens[0]),
            "end_exclusive_ms": int(data.opens[-1] + 900_000),
            "provenance": data.provenance,
        },
        "contract": contract_payload(),
        "folds": fold_contract(folds, data.opens),
        "families_attempted": ["H", "S", "L"],
        "economic_comparison": comparison,
        "selected_family": selected,
        "historical_candidate_hash": None,
        "final_status": final_status,
        "runtime_seconds": time.perf_counter() - started,
        "b27_prospective_outcomes_used": False,
        "sealed_splits_opened": [],
        "mainnet_authenticated": False,
        "orders_transmitted": False,
        "real_money": False,
    }
    if selected is not None:
        selected_row = next(
            row for row in comparison if row["family"] == selected
        )
        frozen = {
            "schema": "b28-frozen-candidate-v1",
            "family": selected,
            "candidate_id": selected_row["candidate_id"],
            "model": selected_row["model"],
            "source_sha256": result["source_sha256"],
            "dataset_id": data.dataset_id,
            "contract": result["contract"],
            "historical_metrics": {
                key: selected_row[key]
                for key in (
                    "closed_trades",
                    "gross_pnl",
                    "net_pnl",
                    "adverse_cost_net_pnl",
                    "profit_factor",
                    "maximum_drawdown",
                    "positive_periods",
                    "net_pnl_without_best_symbol",
                )
            },
        }
        candidate_hash = hashlib.sha256(
            _canonical_bytes(frozen)
        ).hexdigest()
        frozen["candidate_hash"] = candidate_hash
        result["historical_candidate_hash"] = candidate_hash
        result["frozen_candidate"] = frozen
    if persist:
        B28_RESEARCH_ROOT.mkdir(parents=True, exist_ok=True)
        _write_atomic(B28_RESEARCH_ROOT / "historical_result.json", result)
        registry_path = B28_RESEARCH_ROOT / "trial_registry.jsonl"
        with registry_path.open("a", encoding="utf-8", newline="\n") as handle:
            for row in comparison:
                registry_row = {
                    "created_utc": result["created_utc"],
                    "source_sha256": result["source_sha256"],
                    "dataset_id": data.dataset_id,
                    "family": row["family"],
                    "candidate_id": row["candidate_id"],
                    "gross_pnl": row["gross_pnl"],
                    "net_pnl": row["net_pnl"],
                    "adverse_cost_net_pnl": row[
                        "adverse_cost_net_pnl"
                    ],
                    "eligible_for_shadow": row[
                        "eligible_for_shadow"
                    ],
                    "economic_candidate": True,
                }
                handle.write(
                    json.dumps(registry_row, sort_keys=True) + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())
    return result
