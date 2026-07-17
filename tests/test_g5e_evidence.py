"""Subfase de evidencia G5: allowlist, snapshots, claims, cobertura, verdictos.
Suite 100% offline: ninguna prueba toca la red."""
from __future__ import annotations

import ast
import contextlib
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from g5evidence import sources
from g5evidence.coverage import assess_blocks, development_blocks, summarize
from g5evidence.errors import (CalibrationBlocked, EvidenceError, OrphanClaim,
                               SnapshotConflict, SourceNotAllowed)
from g5evidence.feehistory import BASIS_EFFECTIVE, BASIS_OBSERVED, FeeClaim, FeeEvidence
from g5evidence.httpsafe import FetchResult
from g5evidence.registry import EvidenceRegistry
from g5evidence.s3listing import listing_url, parse_listing
from g5evidence.searchlog import SearchLog
from g5evidence.shortfallmeta import (DEVELOPMENT_END_MS, DEVELOPMENT_START_MS,
                                      DatasetAvailability, assert_calibration_allowed,
                                      calibration_determinacy)
from g5evidence.snapshots import EVIDENCE_ROOT_REL, EvidenceStore, slugify
from g5evidence.specshistory import CERTAINTY_OFFICIAL, SpecClaim, SpecsEvidence

DEV = (DEVELOPMENT_START_MS, DEVELOPMENT_END_MS)


class SourceAllowlistTests(unittest.TestCase):
    def test_official_hosts_classified(self):
        self.assertEqual(sources.classify_url(
            "https://www.binance.com/en/support/faq/detail/1"), sources.OFFICIAL)
        self.assertEqual(sources.classify_url(
            "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?prefix=x"),
            sources.OFFICIAL_BUCKET)
        self.assertEqual(sources.classify_url(
            "https://github.com/binance/binance-public-data"), sources.OFFICIAL_GITHUB)

    def test_third_party_rejected_as_evidence(self):
        self.assertEqual(sources.classify_url("https://example.com/x"),
                         sources.THIRD_PARTY)
        with self.assertRaises(SourceNotAllowed):
            sources.require_evidence_grade("https://example.com/x")

    def test_archived_copy_requires_opt_in(self):
        with self.assertRaises(SourceNotAllowed):
            sources.require_evidence_grade("https://web.archive.org/web/x")
        self.assertEqual(sources.require_evidence_grade(
            "https://web.archive.org/web/x", allow_archived=True),
            sources.ARCHIVED_COPY)

    def test_private_endpoint_tokens_blocked(self):
        for url in ("https://www.binance.com/x?listenKey=1",
                    "https://www.binance.com/fapi/v1/order",
                    "https://www.binance.com/fapi/v1/commissionRate"):
            with self.assertRaises(SourceNotAllowed):
                sources.classify_url(url)

    def test_http_and_foreign_bucket_blocked(self):
        with self.assertRaises(SourceNotAllowed):
            sources.classify_url("http://www.binance.com/x")
        with self.assertRaises(SourceNotAllowed):
            sources.classify_url("https://s3-ap-northeast-1.amazonaws.com/otherbucket/x")
        with self.assertRaises(SourceNotAllowed):
            sources.classify_url("https://github.com/thirdparty/repo")


class SnapshotStoreTests(unittest.TestCase):
    def _result(self, body=b"payload", url="https://www.binance.com/en/x"):
        return FetchResult(url=url, final_url=url, status=200,
                           headers={"content-type": "text/plain"}, body=body,
                           source_grade=sources.OFFICIAL)

    def test_snapshot_sealed_hashed_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = EvidenceStore(Path(tmp))
            rec = store.store_fetch(self._result(), blocker_id="G5-BLK-001",
                                    slug="x", retrieved_at_utc="t")
            again = store.store_fetch(self._result(), blocker_id="G5-BLK-001",
                                      slug="x", retrieved_at_utc="t")
            self.assertEqual(rec.sha256, again.sha256)
            self.assertEqual(store.verify_all()["snapshots_verified"], 1)

    def test_tamper_detected_and_conflict_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = EvidenceStore(Path(tmp))
            rec = store.store_fetch(self._result(), blocker_id="G5-BLK-001",
                                    slug="x", retrieved_at_utc="t")
            payload = Path(rec.local_path)
            payload.write_bytes(b"tampered")
            with self.assertRaises((EvidenceError, SnapshotConflict)):
                store.verify_all()

    def test_slug_is_path_safe(self):
        self.assertEqual(slugify("../..\\Evil Name!!"), "evil-name")


class SearchLogTests(unittest.TestCase):
    def test_chain_appends_and_detects_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = SearchLog(Path(tmp) / "log.json")
            log.append(query="q1", domain="binance.com", date_utc="d",
                       routes_inspected=["/a"], result="NEGATIVO")
            log.append(query="q2", domain="binance.com", date_utc="d",
                       routes_inspected=["/b"], result="POSITIVO")
            self.assertEqual(log.verify(), 2)
            raw = log.path.read_text(encoding="ascii").replace("q1", "qX")
            log.path.write_text(raw, encoding="ascii")
            with self.assertRaises(EvidenceError):
                log.verify()


class FeeEvidenceTests(unittest.TestCase):
    def _claim(self, rate, basis=BASIS_OBSERVED, vf=None, vt=None,
               cid="c1", snaps=("s1",)):
        return FeeClaim(claim_id=cid, taker_rate=Decimal(rate), basis=basis,
                        valid_from_ms=vf, valid_to_ms=vt, observed_at_utc="t",
                        snapshot_ids=tuple(snaps), detail="")

    def test_orphan_claim_rejected(self):
        with self.assertRaises(OrphanClaim):
            FeeEvidence((self._claim("0.0004", snaps=("missing",)),), set())

    def test_conservative_backfill_is_max_documented(self):
        fees = FeeEvidence((self._claim("0.0004", cid="a"),
                            self._claim("0.0005", cid="b", snaps=("s2",))),
                           {"s1", "s2"})
        self.assertEqual(fees.conservative_backfill_rate(), Decimal("0.0005"))

    def test_no_documentation_fails_closed(self):
        fees = FeeEvidence((), set())
        with self.assertRaises(EvidenceError):
            fees.conservative_backfill_rate()

    def test_observed_snapshots_do_not_certify_intervals(self):
        fees = FeeEvidence((self._claim("0.0004"),), {"s1"})
        self.assertEqual(fees.verified_interval_coverage(*DEV), Decimal(0))
        self.assertIsNone(fees.point_in_time_rate(DEV[0] + 1))

    def test_effective_interval_certifies_point_in_time(self):
        claim = self._claim("0.0004", basis=BASIS_EFFECTIVE,
                            vf=DEV[0], vt=DEV[0] + 10 * 86_400_000)
        fees = FeeEvidence((claim,), {"s1"})
        rate = fees.point_in_time_rate(DEV[0] + 1)
        self.assertEqual(rate[0], Decimal("0.0004"))
        self.assertGreater(fees.verified_interval_coverage(*DEV), 0)


class SpecsEvidenceTests(unittest.TestCase):
    def _claim(self, field, value, vf, vt, cid, symbol="BTCUSDT"):
        return SpecClaim(claim_id=cid, symbol=symbol, field=field, value=value,
                         certainty=CERTAINTY_OFFICIAL, valid_from_ms=vf,
                         valid_to_ms=vt, observed_at_utc="t",
                         snapshot_ids=("s1",), detail="")

    def _full(self, symbol="BTCUSDT"):
        claims = []
        for i, field in enumerate(("tick_size", "step_size", "min_qty",
                                   "min_notional")):
            claims.append(self._claim(field, "1", DEV[0], None, f"c{i}", symbol))
        return claims

    def test_joint_coverage_and_gap_detection(self):
        specs = SpecsEvidence(tuple(self._full()), {"s1"})
        self.assertEqual(specs.joint_coverage("BTCUSDT", *DEV), Decimal(1))
        partial = SpecsEvidence(tuple(self._full()[:3]), {"s1"})
        self.assertEqual(partial.joint_coverage("BTCUSDT", *DEV), Decimal(0))
        gaps = partial.gaps("BTCUSDT", *DEV)
        self.assertEqual(gaps[0]["missing_fields"], ["min_notional"])

    def test_overlapping_intervals_rejected(self):
        overlapping = (self._claim("tick_size", "1", DEV[0], None, "a"),
                       self._claim("tick_size", "2", DEV[0] + 10, None, "b"))
        specs = SpecsEvidence(overlapping, {"s1"})
        with self.assertRaises(EvidenceError):
            specs.official_intervals("BTCUSDT", "tick_size")

    def test_orphan_spec_claim_rejected(self):
        with self.assertRaises(OrphanClaim):
            SpecsEvidence((self._claim("tick_size", "1", DEV[0], None, "a"),),
                          set())


class ShortfallDeterminacyTests(unittest.TestCase):
    def test_calibration_is_blocked_fail_closed(self):
        determinacy = calibration_determinacy()
        self.assertTrue(determinacy["undetermined"])
        self.assertEqual(determinacy["conclusion"],
                         "REQUIRES_HUMAN_PROTOCOL_DECISION")
        with self.assertRaises(CalibrationBlocked):
            assert_calibration_allowed()

    def test_availability_coverage_fraction(self):
        item = DatasetAvailability(
            dataset="bookTicker", symbol="BTCUSDT", cadence="daily",
            granularity="L1", fields=("f",), first_available_date="2023-05-16",
            first_available_ms=1_684_195_200_000, typical_size_bytes=1,
            snapshot_ids=("s1",), limitations="")
        fraction = item.development_coverage()
        self.assertGreater(fraction, Decimal("0.17"))
        self.assertLess(fraction, Decimal("0.18"))


class CoverageAndVerdictTests(unittest.TestCase):
    def test_development_has_45_complete_blocks(self):
        self.assertEqual(len(development_blocks()), 45)

    def test_synthetic_full_coverage_meets_minimum(self):
        claims = []
        for symbol in ("BTCUSDT", "ETHUSDT"):
            for i, field in enumerate(("tick_size", "step_size", "min_qty",
                                       "min_notional")):
                claims.append(SpecClaim(
                    claim_id=f"{symbol}{i}", symbol=symbol, field=field,
                    value="1", certainty=CERTAINTY_OFFICIAL,
                    valid_from_ms=DEV[0], valid_to_ms=None,
                    observed_at_utc="t", snapshot_ids=("s1",), detail=""))
        specs = SpecsEvidence(tuple(claims), {"s1"})
        fees = FeeEvidence((FeeClaim(
            claim_id="f", taker_rate=Decimal("0.0005"), basis=BASIS_OBSERVED,
            valid_from_ms=None, valid_to_ms=None, observed_at_utc="t",
            snapshot_ids=("s1",), detail=""),), {"s1"})
        summary = summarize(assess_blocks(specs=specs, fees=fees,
                                          symbols=("BTCUSDT", "ETHUSDT")))
        self.assertTrue(summary["meets_minimum"])
        self.assertEqual(summary["metadata_evaluable_blocks"], 45)

    def test_real_registry_verdicts_reproduce_deterministically(self):
        if not (ROOT / EVIDENCE_ROOT_REL).exists():
            self.skipTest("evidencia local no presente en esta maquina")
        from g5evidence.verdicts import evaluate
        store = EvidenceStore(ROOT / EVIDENCE_ROOT_REL)
        first = evaluate(ROOT, store)
        second = evaluate(ROOT, store)
        self.assertEqual(first["verdict_hash"], second["verdict_hash"])
        self.assertEqual(first["overall_verdict"],
                         "G5_EVIDENCE_PARTIALLY_RESOLVED_HUMAN_DECISION_REQUIRED")
        by_id = {b["blocker_id"]: b for b in first["blockers"]}
        self.assertEqual(by_id["G5-BLK-001"]["verdict"], "RESOLVED_WITHIN_FROZEN_V1")
        self.assertEqual(by_id["G5-BLK-001"]["conservative_fee_backfill_rate"],
                         "0.0005")
        self.assertEqual(by_id["G5-BLK-002"]["verdict"],
                         "REQUIRES_HUMAN_PROTOCOL_DECISION")
        self.assertEqual(by_id["G5-BLK-003"]["verdict"], "PARTIALLY_RESOLVED")
        self.assertEqual(
            by_id["G5-BLK-003"]["block_evaluability"]["metadata_evaluable_blocks"], 0)
        self.assertFalse(first["trial_reserved"])
        self.assertEqual(first["trial_budget_remaining"], 1)
        recorded = json.loads((ROOT / "docs/evidence/g5_point_in_time/"
                               "G5_EVIDENCE_RESEARCH_STATUS.json")
                              .read_text(encoding="ascii"))
        self.assertEqual(recorded["verdicts"]["verdict_hash"],
                         first["verdict_hash"])

    def test_registry_binds_without_orphans(self):
        if not (ROOT / EVIDENCE_ROOT_REL).exists():
            self.skipTest("evidencia local no presente")
        registry = EvidenceRegistry.load(ROOT)
        store = EvidenceStore(ROOT / EVIDENCE_ROOT_REL)
        known = {r["snapshot_id"] for r in store.iter_manifests()}
        registry.bind(known)   # no debe lanzar


class S3ListingTests(unittest.TestCase):
    XML = (b'<?xml version="1.0"?><ListBucketResult '
           b'xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
           b'<Prefix>data/x/</Prefix><IsTruncated>false</IsTruncated>'
           b'<Contents><Key>data/x/a.zip</Key><Size>10</Size></Contents>'
           b'<CommonPrefixes><Prefix>data/x/sub/</Prefix></CommonPrefixes>'
           b'</ListBucketResult>')

    def test_parse_listing_oracle(self):
        listing = parse_listing(self.XML)
        self.assertEqual(listing.keys, (("data/x/a.zip", 10),))
        self.assertEqual(listing.common_prefixes, ("data/x/sub/",))
        self.assertIn("prefix=data/x/", listing_url("data/x/"))


class CliAndGuardTests(unittest.TestCase):
    def test_prohibited_commands_absent(self):
        from g5evidence.cli import ALLOWED_COMMANDS
        prohibited = {"run-strategy", "run-selection-trial", "reserve-trial",
                      "evaluate-market", "optimize", "tune", "open-validation",
                      "open-test", "connect-testnet", "send-order", "live"}
        self.assertFalse(set(ALLOWED_COMMANDS) & prohibited)

    def test_calibrate_command_fails_closed(self):
        from g5evidence.cli import main
        with contextlib.redirect_stdout(io.StringIO()) as buffer:
            code = main(["calibrate-shortfall-development"])
        self.assertEqual(code, 4)
        self.assertIn("CALIBRATION_BLOCKED", buffer.getvalue())

    def test_acquire_requires_explicit_yes(self):
        from g5evidence.cli import main
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["acquire-fee-evidence"]), 4)
            self.assertEqual(main(["acquire-shortfall-development"]), 4)

    def test_only_httpsafe_touches_network_modules(self):
        # urllib.parse (urlsplit/quote) es parsing puro; la RED (urllib.request,
        # socket, http.client...) queda confinada a httpsafe.py.
        for src in sorted((ROOT / "g5evidence").glob("*.py")):
            tree = ast.parse(src.read_text(encoding="utf-8"))
            modules = {a.name for n in ast.walk(tree)
                       if isinstance(n, ast.Import) for a in n.names}
            modules |= {n.module for n in ast.walk(tree)
                        if isinstance(n, ast.ImportFrom) and n.module}
            with self.subTest(module=src.name):
                if src.name == "httpsafe.py":
                    continue
                network = {m for m in modules
                           if m.split(".")[0] in {"socket", "requests", "ssl",
                                                  "http"}
                           or m.startswith(("urllib.request", "urllib.error"))}
                self.assertFalse(network, network)

    def test_no_trial_registry_and_g5_state_preserved(self):
        self.assertFalse((ROOT / "artifacts/g5/registry/g5_trials.jsonl").exists())
        status = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json")
                            .read_text(encoding="utf-8"))
        self.assertIn(status["status"], {
            "G5_V2_1_CORRECTED_AFTER_ROUND3_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_CORRECTED_AFTER_ROUND4_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FOURTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FIFTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_FIFTH_AUDIT_PASSED_N1_INTACT_TRIAL_NOT_AUTHORIZED_G6_BLOCKED",
            "G5_PRETRIAL_FROZEN_G6_BLOCKED",
            "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED",
        })
        closed = (status["status"] ==
                  "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED")
        self.assertEqual(status["selection_trial_reserved"], closed)
        self.assertEqual(status["selection_trial_budget_remaining"],
                         0 if closed else 1)
        self.assertTrue(status["test_final_locked"])
        self.assertFalse(status["g6_authorized"])

    def test_no_economic_metric_functions_in_g5evidence(self):
        import re
        pattern = re.compile(
            r"def\s+\w*(pnl|sharpe|drawdown|signal|r90|backtest)\w*\s*\(",
            re.IGNORECASE)
        for src in sorted((ROOT / "g5evidence").glob("*.py")):
            self.assertIsNone(pattern.search(src.read_text(encoding="utf-8")),
                              src.name)


if __name__ == "__main__":
    unittest.main()
