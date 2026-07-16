"""Pretrial freeze (mandato G5): hashes congelados antes de tocar datos reales.

El freeze solo puede crearse con un preflight READY; con veredicto BLOCKED la
maquinaria falla cerrada y N=1 permanece intacto. El archivo no incluye su
propio hash (el hash del freeze vive fuera, en el registry y los reportes).
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

from g4sim.types import canonical_json_bytes, logical_hash

from . import protocol
from .errors import G5Error
from .preflight import PreflightReport, gate_execution


def source_tree_hash(root: Path) -> str:
    """SHA-256 del árbol tracked: hash de (ruta, sha256(bytes)) ordenado.

    Usa `git ls-files -z` (separado por NUL, sin C-quoting) para que las rutas
    no ASCII se procesen tal cual.
    """
    listing = subprocess.run(["git", "ls-files", "-z"], capture_output=True,
                             cwd=root, check=True)
    names = [chunk.decode("utf-8") for chunk in listing.stdout.split(b"\x00") if chunk]
    hasher = hashlib.sha256()
    for rel in sorted(names):
        path = root / rel
        if not path.is_file():
            raise G5Error(f"tracked file missing from working tree: {rel}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        hasher.update(f"{rel}\x00{digest}\n".encode("utf-8"))
    return hasher.hexdigest()


def environment_hash() -> str:
    return logical_hash({
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.system(),
        "decimal_context": "default-34-localcontext",
    })


def config_hash(config_path: Path) -> str:
    return hashlib.sha256(config_path.read_bytes()).hexdigest()


def build_freeze_payload(*, root: Path, report: PreflightReport,
                         branch: str, code_commit: str,
                         split_manifest_hash: str, g5_config_hash: str,
                         g4_profile_hash: str, g3_logical_hash: str,
                         data_manifest_hash: str, timestamp_utc: str) -> dict:
    gate_execution(report)   # BLOCKED => GateBlockedG5; nunca se congela a ciegas
    return {
        "schema_version": "g5.pretrial_freeze.v1",
        "authority": "USER",
        "branch": branch,
        "code_commit": code_commit,
        "created_at_utc": timestamp_utc,
        "hashes": {
            "frozen_g2_sha256": protocol.FROZEN_G2_SHA,
            "protocol_hash": protocol.protocol_hash(),
            "source_tree_hash": source_tree_hash(root),
            "environment_hash": environment_hash(),
            "g5_config_hash": g5_config_hash,
            "g4_profile_hash": g4_profile_hash,
            "g3_logical_summary_hash": g3_logical_hash,
            "split_manifest_hash": split_manifest_hash,
            "data_manifest_hash": data_manifest_hash,
        },
        "allowed_partition": "development",
        "locked_partitions": list(protocol.G5_LOCKED_PARTITIONS),
        "trial_budget": protocol.SELECTION_TRIAL_BUDGET,
        "trial_category": "selection_trial",
        "seeds": {
            "bootstrap": protocol.bootstrap_seed(),
            "control": {symbol: protocol.control_seed(symbol)
                        for symbol in protocol.UNIVERSE},
            "generator": protocol.BOOTSTRAP_GENERATOR,
        },
        "expected_artifacts": [
            "authorization snapshot", "config snapshot", "environment snapshot",
            "protocol snapshot", "split manifest", "access log",
            "trial registry records", "event log", "strategy intents",
            "benchmark intents", "orders", "fills", "positions", "ledger",
            "fees", "funding", "risk decisions", "reconciliation report",
            "metrics", "bootstrap", "classification", "result summary",
            "artifact manifest", "hashes",
        ],
        "prohibitions": [
            "no modificar codigo economico tras el freeze",
            "no modificar parametros ni datos", "no modificar tests de comportamiento",
            "no modificar el motor G4", "no cambiar el commit evaluado",
            "no segundo selection_trial", "no abrir validation ni test final",
        ],
        "readiness_checks": [check.__dict__ for check in report.checks],
        "preflight_verdict": report.verdict,
    }


def write_freeze(root: Path, payload: dict, *, date_utc: str) -> Path:
    target = root / f"docs/gates/g5/pretrial/G5_PRETRIAL_FREEZE_{date_utc}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise G5Error("pretrial freeze already exists; it must never be rewritten")
    target.write_bytes(canonical_json_bytes(payload))
    return target
