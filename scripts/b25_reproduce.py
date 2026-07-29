"""Reproduce the frozen B25 TRAIN campaign without touching terminal evidence.

The B25 protocol freeze pins the SHA-256 of every economic source in
``b25engine``.  Any drift in those files makes the campaign refuse to run, so a
reproduction has two obligations: prove which sources drifted, and execute the
campaign against byte-identical frozen code.

This driver copies the package into a scratch workspace, restores each drifted
economic source from the Git object that matches the frozen hash, verifies the
whole inventory, and only then runs the campaign from that workspace.  Because
``REPO_ROOT`` is derived from the package location, every artifact the campaign
writes lands inside the workspace: the versioned freeze, the trial registry and
``B25_TRAIN_RESULT.json`` of the canonical run are never rewritten.

Research only.  No order transmission, no sealed split, no threshold change.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from protocol_identity import compare_identity, content_digest  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
FREEZE_PATH = REPO_ROOT / "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"
CANONICAL_RESULT_PATH = REPO_ROOT / "docs/gates/b25/evidence/B25_TRAIN_RESULT.json"
#: Commit published as CANONICAL_STATISTICAL_RESEARCH_BASELINE for B25.
BASELINE_COMMIT = "d642cb2cffa6dcb1145f1a86255febac7cab083b"
#: Fields that legitimately differ between two runs of the same protocol.
VOLATILE_FIELDS = ("started_utc", "finished_utc", "protocol_freeze_path")


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def git_blob(commit: str, relative: str) -> bytes:
    completed = subprocess.run(
        ["git", "show", f"{commit}:{relative}"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    return completed.stdout


def materialise_frozen_package(
    workspace: Path, frozen_hashes: dict[str, str], *, restore_drift: bool = True
) -> dict:
    """Copy ``b25engine`` into the workspace with frozen economic sources.

    ``restore_drift=False`` keeps whatever ``main`` currently has.  That is the
    treatment arm of an attribution: identical dataset, folds, configuration and
    cost policy, with only the drifted sources left at HEAD.
    """
    package = workspace / "b25engine"
    if package.exists():
        shutil.rmtree(package)
    shutil.copytree(REPO_ROOT / "b25engine", package)

    drift: list[dict] = []
    for name, expected in sorted(frozen_hashes.items()):
        current = sha256_bytes((REPO_ROOT / "b25engine" / name).read_bytes())
        if current == expected:
            continue
        if not restore_drift:
            drift.append(
                {
                    "source": name,
                    "frozen_sha256": expected,
                    "head_sha256": current,
                    "restored_from": None,
                }
            )
            continue
        restored = git_blob(BASELINE_COMMIT, f"b25engine/{name}")
        restored_hash = sha256_bytes(restored)
        if restored_hash != expected:
            raise SystemExit(
                f"frozen blob for {name} not found at {BASELINE_COMMIT}: "
                f"expected {expected}, baseline blob {restored_hash}"
            )
        (package / name).write_bytes(restored)
        drift.append(
            {
                "source": name,
                "frozen_sha256": expected,
                "head_sha256": current,
                "restored_from": BASELINE_COMMIT,
            }
        )

    verified = {
        name: sha256_bytes((package / name).read_bytes())
        for name in frozen_hashes
    }
    mismatched = sorted(
        name for name, value in verified.items() if value != frozen_hashes[name]
    )
    if restore_drift and mismatched:
        raise SystemExit(f"workspace still drifts from the freeze: {mismatched}")
    expected_mismatch = sorted(item["source"] for item in drift)
    if not restore_drift and mismatched != expected_mismatch:
        raise SystemExit(
            f"treatment inventory is not the declared drift: {mismatched} "
            f"vs {expected_mismatch}"
        )
    return {
        "arm": "CONTROL_FROZEN" if restore_drift else "TREATMENT_HEAD",
        "drifted_sources": drift,
        "verified_sources": len(verified),
        "sources_at_head": expected_mismatch if not restore_drift else [],
    }


def load_campaign(workspace: Path):
    """Import the workspace copy of the package, not the repository one."""
    for name in [key for key in sys.modules if key.split(".")[0] == "b25engine"]:
        del sys.modules[name]
    sys.path.insert(0, str(workspace))
    campaign = importlib.import_module("b25engine.campaign")
    protocol = importlib.import_module("b25engine.protocol")
    package_root = Path(campaign.__file__).resolve().parents[1]
    if package_root != workspace:
        raise SystemExit(f"imported b25engine from {package_root}, expected {workspace}")
    return campaign, protocol


def compare(canonical: object, reproduced: object, path: str = "") -> list[dict]:
    """Exact structural comparison, reporting the leaves that differ."""
    if isinstance(canonical, dict) and isinstance(reproduced, dict):
        differences: list[dict] = []
        for key in sorted(set(canonical) | set(reproduced)):
            child = f"{path}.{key}" if path else key
            if child in VOLATILE_FIELDS:
                continue
            if key not in canonical or key not in reproduced:
                differences.append(
                    {
                        "path": child,
                        "canonical": "<missing>" if key not in canonical else "<present>",
                        "reproduced": "<missing>" if key not in reproduced else "<present>",
                    }
                )
                continue
            differences.extend(compare(canonical[key], reproduced[key], child))
        return differences
    if isinstance(canonical, list) and isinstance(reproduced, list):
        if len(canonical) != len(reproduced):
            return [
                {
                    "path": path,
                    "canonical": f"list[{len(canonical)}]",
                    "reproduced": f"list[{len(reproduced)}]",
                }
            ]
        differences = []
        for index, (left, right) in enumerate(zip(canonical, reproduced)):
            differences.extend(compare(left, right, f"{path}[{index}]"))
        return differences
    if canonical == reproduced:
        return []
    delta = None
    if isinstance(canonical, (int, float)) and isinstance(reproduced, (int, float)):
        delta = float(reproduced) - float(canonical)
    return [
        {
            "path": path,
            "canonical": canonical,
            "reproduced": reproduced,
            **({"delta": delta} if delta is not None else {}),
        }
    ]


#: Magnitudes the attribution reports, per replay mode.
ATTRIBUTION_SCALARS = (
    "round_trips",
    "decisions",
    "abstentions",
    "gross_pnl_usdt",
    "fees_usdt",
    "execution_cost_usdt",
    "funding_usdt",
    "total_cost_usdt",
    "net_pnl_usdt",
    "profit_factor",
    "turnover_equity_units",
    "maximum_drawdown_fraction",
    "maximum_drawdown_duration_bars",
    "positive_fold_share",
    "median_fold_net_usdt",
    "hard_cap_exit_share",
    "mean_duration_hours",
)
#: Counter dictionaries compared key by key.
ATTRIBUTION_COUNTERS = ("exit_reasons", "rejected", "net_by_fold", "trades_by_fold")


def _delta(control, treatment) -> dict:
    row = {"control": control, "treatment": treatment}
    if isinstance(control, (int, float)) and isinstance(treatment, (int, float)):
        row["delta"] = float(treatment) - float(control)
    return row


def attribution(control: dict, treatment: dict, candidate: str) -> dict:
    """Delta of one candidate between two arms of the same protocol."""
    result: dict = {"candidate": candidate, "modes": {}}
    for mode in ("isolated", "continuous"):
        left = control["trials"][candidate][mode]
        right = treatment["trials"][candidate][mode]
        block: dict = {
            name: _delta(left.get(name), right.get(name))
            for name in ATTRIBUTION_SCALARS
            if name in left or name in right
        }
        for name in ATTRIBUTION_COUNTERS:
            keys = sorted(set(left.get(name, {})) | set(right.get(name, {})))
            block[name] = {
                key: _delta(left.get(name, {}).get(key, 0), right.get(name, {}).get(key, 0))
                for key in keys
            }
        diagnostics_keys = sorted(
            set(left.get("diagnostics", {})) | set(right.get("diagnostics", {}))
        )
        block["diagnostics"] = {
            key: _delta(
                left.get("diagnostics", {}).get(key),
                right.get("diagnostics", {}).get(key),
            )
            for key in diagnostics_keys
            if left.get("diagnostics", {}).get(key)
            != right.get("diagnostics", {}).get(key)
        }
        result["modes"][mode] = block
    left_audit = control["trials"][candidate]["audit"]
    right_audit = treatment["trials"][candidate]["audit"]
    result["ledger"] = {
        "differences": compare(left_audit, right_audit, "audit"),
        "control_fold_isolation_valid": left_audit.get("fold_isolation_valid"),
        "treatment_fold_isolation_valid": right_audit.get("fold_isolation_valid"),
    }
    result["campaign"] = {
        "classification": _delta(
            control["classification"], treatment["classification"]
        ),
        "selected_candidate": _delta(
            control["selected_candidate"], treatment["selected_candidate"]
        ),
        "baseline_net_usdt": _delta(
            control["baseline_net_usdt"], treatment["baseline_net_usdt"]
        ),
    }
    control_gate = gate_table(control)
    treatment_gate = gate_table(treatment)
    result["gate"] = {
        criterion: _delta(row["observed"], treatment_gate[criterion]["observed"])
        for criterion, row in control_gate.items()
        if criterion in treatment_gate
        and row["observed"] != treatment_gate[criterion]["observed"]
    }
    result["gate_pass_flips"] = {
        criterion: {
            "control": row["passed"],
            "treatment": treatment_gate[criterion]["passed"],
        }
        for criterion, row in control_gate.items()
        if criterion in treatment_gate
        and row["passed"] != treatment_gate[criterion]["passed"]
    }
    result["net_by_candidate"] = {
        key: _delta(
            control["trials"][key]["isolated"]["net_pnl_usdt"],
            treatment["trials"].get(key, {}).get("isolated", {}).get("net_pnl_usdt"),
        )
        for key in sorted(control["trials"])
    }
    return result


def gate_table(payload: dict) -> dict[str, dict]:
    return {
        check["criterion"]: {"observed": check["observed"], "passed": check["passed"]}
        for check in payload["gate"]["checks"]
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="b25_reproduce")
    parser.add_argument("--workspace")
    parser.add_argument("--report", required=True)
    parser.add_argument("--payload", help="full reproduced payload")
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="verify the frozen inventory and the protocol hash, fit nothing",
    )
    parser.add_argument(
        "--treatment",
        action="store_true",
        help="leave drifted economic sources at HEAD (attribution treatment arm)",
    )
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("CONTROL", "TREATMENT"),
        help="compare two payloads instead of running a campaign",
    )
    parser.add_argument(
        "--candidate",
        default="B25-H4-HIERARCHICAL-FULL",
        help="candidate compared by --compare",
    )
    args = parser.parse_args(argv)

    if args.compare:
        control = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        treatment = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        delta = {
            "schema": "b25-attribution-v1",
            "control_payload": args.compare[0],
            "treatment_payload": args.compare[1],
            "control_protocol_sha256": control["protocol_sha256"],
            "treatment_protocol_sha256": treatment["protocol_sha256"],
            "dataset_identical": control["dataset_id"] == treatment["dataset_id"],
            "feature_registry_identical": control["feature_registry_sha256"]
            == treatment["feature_registry_sha256"],
            "attribution": attribution(control, treatment, args.candidate),
        }
        Path(args.report).write_text(
            json.dumps(delta, indent=2, sort_keys=True, default=float) + "\n",
            encoding="utf-8",
        )
        print("attribution written", flush=True)
        return 0

    if not args.workspace or not args.payload:
        parser.error("--workspace and --payload are required unless --compare is used")

    workspace = Path(args.workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    canonical = json.loads(CANONICAL_RESULT_PATH.read_text(encoding="utf-8"))

    terminal_before = {
        str(path.relative_to(REPO_ROOT).as_posix()): sha256_bytes(path.read_bytes())
        for path in (FREEZE_PATH, CANONICAL_RESULT_PATH)
    }
    inventory = materialise_frozen_package(
        workspace, freeze["code_hashes"], restore_drift=not args.treatment
    )
    campaign, protocol = load_campaign(workspace)
    # Held before the redirect below: the integrity check must follow the
    # canonical path, not whatever the campaign was pointed at.
    canonical_external_freeze = protocol.EXTERNAL_FREEZE_PATH
    external_freeze_before = sha256_bytes(canonical_external_freeze.read_bytes())

    # Keep the canonical local run artifacts intact as well.  The freeze digest
    # covers ``created_utc``, so re-freezing always produces a different hash and
    # ``write_protocol_freeze`` would refuse to touch the canonical external
    # freeze; both writers are redirected into the workspace instead.
    campaign.RESULTS_ROOT = workspace / "results"
    protocol.EXTERNAL_FREEZE_PATH = workspace / "external/protocol_freeze.json"

    report: dict = {
        "schema": "b25-reproduction-v1",
        "baseline_commit": BASELINE_COMMIT,
        "frozen_protocol_sha256": freeze["protocol_sha256"],
        "canonical": {
            "classification": canonical["classification"],
            "dataset_id": canonical["dataset_id"],
            "protocol_sha256": canonical["protocol_sha256"],
            "feature_registry_sha256": canonical["feature_registry_sha256"],
            "selected_candidate": canonical["selected_candidate"],
            "gate": gate_table(canonical),
        },
        "code_inventory": inventory,
    }

    if args.preflight_only:
        panel = campaign.load_research_panel(verify_hashes=True)
        features, bundle = campaign.load_or_build_features(panel, use_cache=True)
        registry_hash = campaign.feature_registry_sha256(bundle["registry"])
        folds = campaign.build_folds(panel.opens)
        payload = campaign.protocol_payload(
            panel, registry_hash, campaign.fold_contract(folds, panel.opens)
        )
        report["preflight"] = {
            "dataset_id": panel.dataset_id,
            "split": panel.split,
            "bars": panel.bars,
            "symbols": len(panel.symbols),
            "feature_registry_sha256": registry_hash,
            "feature_registry_matches_canonical": registry_hash
            == canonical["feature_registry_sha256"],
            "protocol_sha256": payload["protocol_sha256"],
            "protocol_matches_freeze": payload["protocol_sha256"]
            == freeze["protocol_sha256"],
            "folds": len(folds),
        }
        freeze_differences = compare(freeze, payload)
        report["preflight"]["freeze_difference_count"] = len(freeze_differences)
        report["preflight"]["freeze_differences"] = freeze_differences[:50]
        # Content identity is the question a reproduction actually asks: the
        # stored digest cannot match because it covers ``created_utc``.
        report["preflight"]["identity"] = compare_identity(freeze, payload)
        Path(args.payload).write_text(
            json.dumps(payload, indent=2, sort_keys=True, default=float) + "\n",
            encoding="utf-8",
        )
        Path(args.report).write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return 0 if report["preflight"]["protocol_matches_freeze"] else 3

    reproduced = campaign.run_train_campaign(use_cache=True, smoke=False)
    serialised = json.dumps(reproduced, indent=2, sort_keys=True, default=float)
    Path(args.payload).write_text(serialised + "\n", encoding="utf-8")
    reproduced = json.loads(serialised)

    differences = compare(canonical, reproduced)
    report["reproduced"] = {
        "classification": reproduced["classification"],
        "dataset_id": reproduced["dataset_id"],
        "protocol_sha256": reproduced["protocol_sha256"],
        "feature_registry_sha256": reproduced["feature_registry_sha256"],
        "selected_candidate": reproduced["selected_candidate"],
        "gate": gate_table(reproduced),
        "payload_sha256": sha256_bytes(serialised.encode("utf-8")),
        "payload_path": str(Path(args.payload).resolve()),
    }
    report["difference_count"] = len(differences)
    report["differences"] = differences[:200]
    report["identity"] = {
        "frozen_freeze_content_sha256": content_digest(freeze),
        "run_protocol_sha256": reproduced["protocol_sha256"],
        "note": (
            "protocol_sha256 covers created_utc; content identity is compared in "
            "the preflight mode of this driver and pinned by "
            "tests/test_frozen_sources.py"
        ),
    }
    report["canonical_external_freeze"] = {
        "path": str(canonical_external_freeze),
        "sha256_before": external_freeze_before,
        "sha256_after": sha256_bytes(canonical_external_freeze.read_bytes()),
    }
    report["canonical_external_freeze"]["unchanged"] = (
        report["canonical_external_freeze"]["sha256_before"]
        == report["canonical_external_freeze"]["sha256_after"]
    )
    report["terminal_evidence"] = {
        "sha256_before": terminal_before,
        "sha256_after": {
            str(path.relative_to(REPO_ROOT).as_posix()): sha256_bytes(path.read_bytes())
            for path in (FREEZE_PATH, CANONICAL_RESULT_PATH)
        },
    }
    report["terminal_evidence"]["unchanged"] = (
        report["terminal_evidence"]["sha256_before"]
        == report["terminal_evidence"]["sha256_after"]
    )
    if args.treatment:
        report["verdict"] = "TREATMENT_MEASURED"
    else:
        report["verdict"] = (
            "B25_REPRODUCED" if not differences else "B25_REPRODUCED_WITH_DIFFERENCES"
        )
    Path(args.report).write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"verdict={report['verdict']} differences={len(differences)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
