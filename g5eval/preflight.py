"""Preflight G5: verificación fail-closed previa a freeze/reserva/ejecución.

Produce un veredicto READY o BLOCKED con evidencia machine-readable. El
veredicto BLOCKED impide (por código, no por convención) el pretrial freeze,
la reserva del selection_trial y toda ejecución económica. Ningún check puede
degradarse a warning.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from g4sim.types import logical_hash

from . import protocol
from .band import CostCalibrationSet, FeeCalibration, Provenance, ShortfallCalibration
from .errors import GateBlockedG5


@dataclass(frozen=True)
class Check:
    check_id: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class Blocker:
    code: str
    title: str
    frozen_clause: str
    evidence: str
    unblock_requirement: str


@dataclass
class PreflightReport:
    verdict: str = "BLOCKED"
    checks: list[Check] = field(default_factory=list)
    blockers: list[Blocker] = field(default_factory=list)
    environment: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        body = {
            "schema_version": "g5.preflight_report.v1",
            "verdict": self.verdict,
            "environment": self.environment,
            "checks": [check.__dict__ for check in self.checks],
            "blockers": [blocker.__dict__ for blocker in self.blockers],
        }
        body["report_hash"] = logical_hash(body)
        return body


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_cost_calibrations(config: dict) -> tuple[CostCalibrationSet, list[Blocker]]:
    """Construye el CostCalibrationSet desde la config; entradas nulas o sin
    provenance verificable producen blockers (nunca defaults inventados)."""
    blockers: list[Blocker] = []
    fees: dict[str, FeeCalibration] = {}
    shortfalls: dict[str, ShortfallCalibration] = {}
    calibrations = config.get("cost_calibrations", {})
    for symbol in config.get("universe", []):
        fee_entry = (calibrations.get("fee_taker") or {}).get(symbol)
        if fee_entry is None:
            blockers.append(Blocker(
                code="G5-BLK-001",
                title="tarifa taker sin documentación oficial verificable",
                frozen_clause=("frozen §12: «prioridad absoluta a taker oficial "
                               "vigente al fill… Ausencia total de documentación "
                               "oficial verificable invalida el resultado neto»; "
                               "G2_DECISION_PACKET: «nunca se sustituye por cero "
                               "ni por cifras del material local»"),
                evidence=(f"cost_calibrations.fee_taker.{symbol} = null; el único "
                          "snapshot G3 de la página de tarifas fue HTTP 202 con "
                          "cuerpo vacío (G3_ACQUISITION_CONTRACT §5: «no "
                          "constituye evidencia histórica de tarifa»)"),
                unblock_requirement=("acto humano: adquisición autorizada de un "
                                     "snapshot oficial verificable de tarifas del "
                                     "venue (URL+as-of+hash) y/o ADR que "
                                     "materialice CONSERVATIVE_FEE_BACKFILL con "
                                     "provenance real"),
            ))
        else:
            fees[symbol] = FeeCalibration(
                taker_rate=Decimal(fee_entry["taker_rate"]),
                provenance=Provenance(**fee_entry["provenance"]),
                point_in_time=bool(fee_entry["point_in_time"]),
                label=fee_entry.get("label"),
            )
        sf_entry = (calibrations.get("shortfall_one_way_development") or {}).get(symbol)
        if sf_entry is None:
            blockers.append(Blocker(
                code="G5-BLK-002",
                title="shortfall sin calibración development",
                frozen_clause=("frozen §12: «implementation shortfall one-way… "
                               "calibrado en development con muestra pública "
                               "L1/trades por símbolo, bucket UTC 4h y "
                               "participación»; §12: «Fuera de bucket/sin muestra: "
                               "capacidad y P&L neto inválidos»; §4: bloque no "
                               "evaluable sin provenance de b(i,t_k)"),
                evidence=(f"cost_calibrations.shortfall_one_way_development."
                          f"{symbol} = null; la muestra L1/trades de G3 fue "
                          "capturada el 2026-07-15 (periodo test) y el cierre G3 "
                          "registra que «no calibra costos»; no existe fuente "
                          "oficial gratuita de L1 histórico adquirida"),
                unblock_requirement=("acto humano: adquisición autorizada de "
                                     "microestructura histórica del periodo "
                                     "development (p. ej. archivos oficiales "
                                     "bookTicker) o preinscripción v2/ADR que "
                                     "cambie la fuente de calibración (cambio "
                                     "material)"),
            ))
        else:
            shortfalls[symbol] = ShortfallCalibration(
                symbol=symbol,
                p50=Decimal(sf_entry["p50"]), p90=Decimal(sf_entry["p90"]),
                worst=Decimal(sf_entry["worst"]),
                sample_window_start_ms=int(sf_entry["sample_window_start_ms"]),
                sample_window_end_ms=int(sf_entry["sample_window_end_ms"]),
                buckets_covered=tuple(sf_entry["buckets_covered"]),
                provenance=Provenance(**sf_entry["provenance"]),
            )
    return CostCalibrationSet(fees=fees, shortfalls=shortfalls), blockers


class Preflight:
    """Verificador de readiness; `root` permite fixtures sintéticos en tests."""

    def __init__(self, root: Path, *, config_path: Path | None = None,
                 data_root: Path | None = None) -> None:
        self.root = root
        self.config_path = config_path or root / "configs/g5/g5_evaluation_config.json"
        self.data_root = data_root or root / "data"

    def run(self) -> PreflightReport:
        report = PreflightReport()
        report.environment = {
            "python": sys.version.split()[0],
            "platform": platform.system(),
            "implementation": platform.python_implementation(),
        }
        config = None
        try:
            config = _load_json(self.config_path)
            report.checks.append(Check("config-load", True, str(self.config_path.name)))
        except (OSError, json.JSONDecodeError) as exc:
            report.checks.append(Check("config-load", False, f"config invalid: {exc}"))
            report.verdict = "BLOCKED"
            return report

        self._check_frozen(report, config)
        self._check_gates(report)
        self._check_g3_dataset(report, config)
        self._check_partitions_lockable(report)
        self._check_registry_budget(report)
        self._check_cost_sources(report, config)

        failed = [c for c in report.checks if not c.ok]
        report.verdict = "READY" if not failed and not report.blockers else "BLOCKED"
        return report

    # --- checks -----------------------------------------------------------

    def _check_frozen(self, report: PreflightReport, config: dict) -> None:
        frozen = self.root / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"
        ok = frozen.is_file() and _sha256(frozen) == protocol.FROZEN_G2_SHA
        report.checks.append(Check("frozen-g2-hash", ok,
                                   protocol.FROZEN_G2_SHA if ok else "hash mismatch"))
        ok_cfg = config.get("frozen_g2_sha256") == protocol.FROZEN_G2_SHA
        report.checks.append(Check("config-pins-frozen", ok_cfg, ""))

    def _check_gates(self, report: PreflightReport) -> None:
        try:
            g3 = _load_json(self.root / "docs/gates/g3/G3_STATUS.json")
            g4 = _load_json(self.root / "docs/gates/g4/G4_STATUS.json")
            g5 = _load_json(self.root / "docs/gates/g5/G5_STATUS.json")
        except (OSError, json.JSONDecodeError) as exc:
            report.checks.append(Check("gate-status-files", False, str(exc)))
            return
        report.checks.append(Check(
            "g3-closed", g3.get("status") == "G3_CLOSED_G4_BLOCKED"
            and g3.get("g3_closed") is True, str(g3.get("status"))))
        report.checks.append(Check(
            "g4-closed", g4.get("status") == "G4_CLOSED_G5_BLOCKED"
            and g4.get("g4_closed") is True, str(g4.get("status"))))
        profile = self.root / str(g4.get("profile_path", ""))
        report.checks.append(Check(
            "g4-profile-hash", profile.is_file()
            and _sha256(profile) == g4.get("profile_sha256"), ""))
        authorization = self.root / str(g5.get("authorized_by", ""))
        ok_auth = (g5.get("g5_authorized") is True
                   and g5.get("authorization_authority") == "USER"
                   and authorization.is_file()
                   and "**Autoridad:** | USER" in authorization.read_text(encoding="utf-8"))
        report.checks.append(Check("g5-user-authorization", ok_auth, ""))
        for flag, expected in (("validation_open", False), ("test_final_locked", True),
                               ("g6_authorized", False), ("testnet_authorized", False),
                               ("live_authorized", False),
                               ("real_money_authorized", False)):
            report.checks.append(Check(
                f"g5-invariant-{flag}", g5.get(flag) is expected, str(g5.get(flag))))
        if g5.get("next_allowed_gate") is not None:
            report.checks.append(Check("g5-invariant-next_allowed_gate", False,
                                       str(g5.get("next_allowed_gate"))))

    def _check_g3_dataset(self, report: PreflightReport, config: dict) -> None:
        identity = config.get("g3_identity", {})
        run_id = identity.get("run_id", "")
        run_path = self.data_root / "runs" / run_id / "run_manifest.json"
        if not run_path.is_file():
            report.checks.append(Check("g3-run-manifest", False,
                                       f"missing: {run_path}"))
            return
        try:
            from g3data.runmanifest import RunManifest
            manifest = RunManifest(self.data_root, run_id)
            data = manifest.load()
            summary = manifest.logical_summary_hash()
        except Exception as exc:   # noqa: BLE001 - fail closed con causa
            report.checks.append(Check("g3-run-manifest", False, repr(exc)))
            return
        report.checks.append(Check("g3-run-manifest", True, run_id))
        report.checks.append(Check(
            "g3-run-completed", data.get("status") == "COMPLETED",
            str(data.get("status"))))
        report.checks.append(Check(
            "g3-logical-summary-hash",
            summary == identity.get("logical_summary_hash"), summary))
        report.checks.append(Check(
            "g3-cutoff", data.get("data_cutoff_utc") == identity.get("data_cutoff_ms"),
            str(data.get("data_cutoff_utc"))))
        report.checks.append(Check(
            "g3-active-venue", data.get("active_venue") == protocol.VENUE,
            str(data.get("active_venue"))))
        report.checks.append(Check(
            "g3-snapshot-count",
            len(data.get("snapshots", [])) == identity.get("raw_snapshot_count"),
            str(len(data.get("snapshots", [])))))
        report.checks.append(Check(
            "g3-normalized-count",
            len(data.get("normalized_artifacts", [])) == identity.get(
                "normalized_artifact_count"),
            str(len(data.get("normalized_artifacts", [])))))
        quarantine = self.data_root / "quarantine"
        occupied = quarantine.exists() and any(quarantine.rglob("*"))
        report.checks.append(Check("g3-quarantine-empty", not occupied, ""))
        expected = config.get("expected_artifacts", {})
        for key, pin in sorted(expected.items()):
            parts = key.split(".")
            dataset, symbol = parts[0], parts[1]
            leaf = parts[2] if dataset == "bars" else "na"
            path = (self.data_root / "normalized" / protocol.VENUE / dataset
                    / symbol / f"{symbol}.{leaf}.{dataset}.manifest.json")
            if not path.is_file():
                report.checks.append(Check(f"artifact-{key}", False, "missing"))
                continue
            manifest_data = _load_json(path)
            ok = (manifest_data.get("normalized_logical_hash")
                  == pin.get("normalized_logical_hash")
                  and manifest_data.get("record_count") == pin.get("record_count"))
            report.checks.append(Check(f"artifact-{key}", ok, ""))

    def _check_partitions_lockable(self, report: PreflightReport) -> None:
        allowed = set(protocol.G5_ALLOWED_PARTITIONS)
        locked = set(protocol.G5_LOCKED_PARTITIONS)
        ok = not (allowed & locked) and locked == {"validation", "test"}
        report.checks.append(Check("partition-lock-config", ok,
                                   f"allowed={sorted(allowed)} locked={sorted(locked)}"))

    def _check_registry_budget(self, report: PreflightReport) -> None:
        from .registry import G5TrialRegistry
        registry_path = self.root / "artifacts/g5/registry/g5_trials.jsonl"
        registry = G5TrialRegistry(registry_path)
        try:
            state = registry.selection_trial_state()
        except Exception as exc:   # noqa: BLE001 - fail closed con causa
            report.checks.append(Check("registry-verify", False, repr(exc)))
            return
        report.checks.append(Check("registry-verify", True, ""))
        report.checks.append(Check(
            "selection-trial-not-reserved", not state["reserved"],
            f"budget_remaining={state['budget_remaining']}"))

    def _check_cost_sources(self, report: PreflightReport, config: dict) -> None:
        calibrations, blockers = load_cost_calibrations(config)
        report.blockers.extend(blockers)
        report.checks.append(Check(
            "cost-fee-point-in-time", not any(b.code == "G5-BLK-001" for b in blockers),
            ""))
        report.checks.append(Check(
            "cost-shortfall-development",
            not any(b.code == "G5-BLK-002" for b in blockers), ""))
        self._check_specs_point_in_time(report, config)

    def _check_specs_point_in_time(self, report: PreflightReport, config: dict) -> None:
        """Specs tick/step/minNotional conocidos point-in-time (frozen §12: la
        ausencia invalida fill). Criterio conservador fail-closed: TODOS los
        símbolos deben tener su spec disponible antes del cutoff; se evalúa el
        MÁXIMO available_time observado entre símbolos."""
        cutoff_ms = int(config.get("g3_identity", {}).get("data_cutoff_ms", 0))
        latest_available: int | None = None
        for symbol in config.get("universe", []):
            path = (self.data_root / "normalized" / protocol.VENUE
                    / "instrument_specs" / symbol
                    / f"{symbol}.na.instrument_specs.jsonl")
            if not path.is_file():
                latest_available = None
                break
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                available = int(record.get("available_time", 2**62))
                if latest_available is None or available > latest_available:
                    latest_available = available
        usable = latest_available is not None and latest_available <= cutoff_ms
        report.checks.append(Check("cost-specs-point-in-time", usable,
                                   f"latest_spec_available={latest_available}"))
        if not usable:
            report.blockers.append(Blocker(
                code="G5-BLK-003",
                title="filtros de contrato sin snapshot point-in-time",
                frozen_clause=("frozen §12: «Filtros de contrato (tick, step, "
                               "mínimo nocional): snapshot oficial vigente; "
                               "ausencia/conflicto invalida fill»; §5: inclusión "
                               "exige «spec activo conocido»; DATA_CONTRACT: las "
                               "specs no se aplican retroactivamente"),
                evidence=("el único snapshot de specs fue observado el "
                          "2026-07-15T16:12:54.467Z, posterior al cutoff "
                          "2026-07-15T16:00:00Z: available_time > decision_time "
                          "para TODAS las decisiones del periodo evaluable; el "
                          "historial oficial de filtros no existe (limitación "
                          "registrada en el cierre G3) y el mandato prohíbe "
                          "inventar specs históricas"),
                unblock_requirement=("acto humano: evidencia oficial point-in-time "
                                     "de filtros históricos si existiera, o "
                                     "preinscripción v2/ADR que ratifique un "
                                     "tratamiento etiquetado (cambio material)"),
            ))


def gate_execution(report: PreflightReport) -> None:
    """Barrera dura: cualquier uso económico exige veredicto READY."""
    if report.verdict != "READY":
        codes = ", ".join(sorted({b.code for b in report.blockers})) or "checks failed"
        raise GateBlockedG5(
            f"preflight verdict {report.verdict}: freeze/reserva/ejecución "
            f"bloqueados fail-closed ({codes}); N=1 permanece intacto")
