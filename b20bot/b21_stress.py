"""Deterministic resilience stress for the orderless B21 shadow overlay."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from b13bot.journal13 import HashChainJournal

from .b21_shadow import (
    B21ShadowEngine, B21ShadowError, _read_records, _verify_records,
    load_champion, rank_shadow_decision, runtime_root)

LEVEL_EVENTS = {
    "quick": 2_000,
    "medium": 20_000,
    "full": 120_000,
}


def _payload(index: int) -> dict:
    symbols = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT")
    targets = {}
    diagnostics = {}
    for offset, symbol in enumerate(symbols):
        side = 1.0 if (index + offset) % 2 == 0 else -1.0
        targets[symbol] = side * 0.0625
        diagnostics[symbol] = {
            "active": True,
            "z_daymom": side * (1.25 + ((index + offset) % 11) / 10),
            "vol_compressed": (index + offset) % 7 == 0,
        }
    return {
        "slot_ms": index * 900_000,
        "hour_utc_close": index % 24,
        "targets": targets,
        "diagnostics": diagnostics,
    }


def _raises(callable_) -> bool:
    try:
        callable_()
    except B21ShadowError:
        return True
    return False


def run_stress(level: str = "quick") -> dict:
    if level not in LEVEL_EVENTS:
        raise ValueError(f"unknown B21 stress level: {level}")
    events = LEVEL_EVENTS[level]
    champion = load_champion()
    digest = hashlib.sha256()
    maximum_positions = 0
    maximum_symbol_fraction = 0.0
    maximum_open_risk = 0.0
    abstentions = 0
    for index in range(events):
        ranked = rank_shadow_decision(_payload(index), champion)
        digest.update(json.dumps(
            ranked, sort_keys=True, separators=(",", ":")).encode())
        maximum_positions = max(
            maximum_positions, len(ranked["targets"]))
        maximum_symbol_fraction = max(
            maximum_symbol_fraction,
            max((abs(value) for value in ranked["targets"].values()),
                default=0.0))
        maximum_open_risk = max(
            maximum_open_risk, ranked["total_open_risk_fraction"])
        abstentions += int(ranked["abstained"])
    first_digest = digest.hexdigest()
    replay = hashlib.sha256()
    for index in range(events):
        replay.update(json.dumps(
            rank_shadow_decision(_payload(index), champion),
            sort_keys=True, separators=(",", ":")).encode())
    deterministic = replay.hexdigest() == first_digest

    with tempfile.TemporaryDirectory() as temp:
        temp_path = Path(temp)
        source = temp_path / "source.jsonl"
        journal = HashChainJournal(source, fsync=False)
        sample = min(events, 2_000)
        for index in range(sample):
            journal.append("DECISION", _payload(index))
        records = _read_records(source)
        chain = _verify_records(records)
        engine_root = temp_path / "b21"
        first_state = B21ShadowEngine(
            root=engine_root, source_path=source).run(once=True)
        recovered_state = B21ShadowEngine(
            root=engine_root, source_path=source).run(once=True)

        tampered = [dict(item) for item in records]
        tampered[-1] = dict(tampered[-1])
        tampered[-1]["payload"] = {"tampered": True}
        tamper_blocked = _raises(lambda: _verify_records(tampered))

        gapped = [dict(item) for item in records]
        gapped[-1] = dict(gapped[-1])
        gapped[-1]["seq"] += 1
        gap_blocked = _raises(lambda: _verify_records(gapped))

        partial = temp_path / "partial.jsonl"
        partial.write_text(
            source.read_text(encoding="utf-8") + '{"partial":',
            encoding="utf-8")
        partial_ignored = len(_read_records(partial)) == len(records)

    source_text = Path(__file__).with_name("b21_shadow.py").read_text(
        encoding="utf-8")
    prohibited_surfaces_absent = all(
        token not in source_text for token in (
            "Demo" + "Adapter", "B20" + "DemoRest",
            "place_" + "limit_" + "order",
            "place_" + "market_" + "order",
            "/fapi/v1/" + "order"))
    checks = {
        "deterministic_replay": deterministic,
        "maximum_three_positions": maximum_positions <= 3,
        "symbol_fraction_at_most_20pct":
            maximum_symbol_fraction <= 0.2,
        "open_risk_at_most_2_5pct": maximum_open_risk <= 0.025,
        "source_chain_valid": chain["status"] == "PASS",
        "tamper_blocked": tamper_blocked,
        "sequence_gap_blocked": gap_blocked,
        "partial_final_record_ignored": partial_ignored,
        "checkpoint_recovery_exact_once":
            recovered_state["decisions_observed"]
            == first_state["decisions_observed"] == sample,
        "source_cursor_recovered":
            recovered_state["source_seq"] == first_state["source_seq"]
            == sample,
        "prohibited_execution_surfaces_absent":
            prohibited_surfaces_absent,
        "order_transmission_false":
            champion["shadow"]["order_transmission"] is False,
        "authenticated_requests_false":
            champion["shadow"]["authenticated_requests"] is False,
        "profitable_strategy_demonstrated_false":
            champion["profitable_strategy_demonstrated"] is False,
    }
    return {
        "schema": "track-b-b21-shadow-stress-v1",
        "classification": (
            "STRESS_PASS" if all(checks.values()) else "STRESS_FAIL"),
        "level": level,
        "events": events,
        "journal_sample_records": min(events, 2_000),
        "decision_digest_sha256": first_digest,
        "maximum_positions": maximum_positions,
        "maximum_symbol_fraction": maximum_symbol_fraction,
        "maximum_open_risk_fraction": maximum_open_risk,
        "abstentions": abstentions,
        "checks": checks,
        "failed": sorted(
            name for name, passed in checks.items() if not passed),
        "economic_evidence_credit": False,
        "profitable_strategy_demonstrated": False,
    }


def run_and_write(level: str = "quick",
                  path: Path | None = None) -> dict:
    result = run_stress(level)
    target = Path(
        path or runtime_root().parent / "stress" / f"{level}.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(result, indent=1, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")
    os.replace(temporary, target)
    return {
        "classification": result["classification"],
        "level": level,
        "events": result["events"],
        "artifact": str(target),
        "artifact_sha256": hashlib.sha256(
            target.read_bytes()).hexdigest(),
        "failed": result["failed"],
        "economic_evidence_credit": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="b21-stress")
    parser.add_argument(
        "level", choices=tuple(LEVEL_EVENTS), default="quick",
        nargs="?")
    args = parser.parse_args(argv)
    result = run_and_write(args.level)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["classification"] == "STRESS_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
