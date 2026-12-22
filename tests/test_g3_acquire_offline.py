"""Integración offline end-to-end: adquisición completa contra HTTP simulado.

Cubre: corrida completa, cutoff determinista, idempotencia/resume, reproducción
por manifest, aislamiento de venues y bloqueo honesto ante fallo de fuente.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


import json
import tempfile
import unittest
import urllib.error
import urllib.parse
from types import SimpleNamespace
from datetime import datetime, timezone
from pathlib import Path

from g3data.acquire import G3Acquisition
from g3data.canonical import sha256_bytes
from g3data.config import G3Config
from g3data.httpclient import ReadOnlyHttpClient
from g3data.lineage import reconcile
from g3data.runmanifest import RunManifest
from g3data.timeutil import HOUR_MS, parse_iso_utc
import g3_fixtures as fx

GENESIS = parse_iso_utc("2025-11-05T00:00:00Z")   # "listing" sintético
CUTOFF = parse_iso_utc("2026-01-10T04:00:00Z")
NOW = parse_iso_utc("2026-01-10T05:00:00Z")
STEP = 4 * HOUR_MS


def _bars_between(start: int, end: int) -> list[list[str]]:
    start = max(start, GENESIS)
    out = []
    t = start if start % STEP == 0 else (start // STEP + 1) * STEP
    while t + STEP <= end:
        out.append(fx.native_kline_row(t))
        t += STEP
    return out


def _daily_between(start: int, end: int) -> list[list[str]]:
    day = 24 * HOUR_MS
    start = max(start, GENESIS)
    out = []
    t = start if start % day == 0 else (start // day + 1) * day
    while t + day <= end:
        out.append(fx.native_kline_row(t, interval_ms_=day))
        t += day
    return out


def _month_bounds(month: str) -> tuple[int, int]:
    y, m = int(month[:4]), int(month[5:7])
    start = int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    end = int(datetime(ny, nm, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return start, end


class FakeVenueOpener:
    """Sirve respuestas oficiales sintéticas para Binance/OKX (sin red)."""

    def __init__(self):
        self.calls: list[str] = []
        self.fail_funding = False

    def __call__(self, req, timeout):
        url = req.full_url
        self.calls.append(url)
        body = self._route(url)
        return _Resp(body)

    def _route(self, url: str) -> bytes:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        path = parsed.path
        if "data.binance.vision" in parsed.netloc:
            month = url.rsplit("-", 2)[-2] + "-" + url.rsplit("-", 2)[-1].split(".")[0]
            interval = "4h" if "/4h/" in url else "1d"
            mstart, mend = _month_bounds(month)
            if mend <= GENESIS:
                raise urllib.error.HTTPError(url, 404, "no archive", None, None)
            rows = (_bars_between(mstart, mend) if interval == "4h"
                    else _daily_between(mstart, mend))
            payload = fx.monthly_zip_payload("SYM", interval, rows)
            if url.endswith(".CHECKSUM"):
                return f"{sha256_bytes(payload)}  file.zip\n".encode("ascii")
            return payload
        if path == "/fapi/v1/klines":
            interval = qs["interval"][0]
            start, end = int(qs["startTime"][0]), int(qs["endTime"][0]) + 1
            rows = (_bars_between(start, end) if interval == "4h"
                    else _daily_between(start, end))
            return json.dumps(rows).encode("ascii")
        if path == "/fapi/v1/fundingRate":
            if self.fail_funding:
                raise urllib.error.HTTPError(url, 500, "boom", None, None)
            start = max(int(qs["startTime"][0]), GENESIS)
            end = int(qs["endTime"][0]) + 1
            out = []
            t = start if start % (8 * HOUR_MS) == 0 else (start // (8 * HOUR_MS) + 1) * (8 * HOUR_MS)
            while t < end and len(out) < 1000:
                out.append({"symbol": qs["symbol"][0], "fundingTime": t,
                            "fundingRate": "0.00010000", "markPrice": "100.00"})
                t += 8 * HOUR_MS
            return json.dumps(out).encode("ascii")
        if path == "/fapi/v1/exchangeInfo":
            return fx.exchange_info_payload(["BTCUSDT", "ETHUSDT"], onboard=GENESIS)
        if path == "/fapi/v1/ticker/bookTicker":
            return json.dumps({"symbol": qs["symbol"][0], "bidPrice": "99.9",
                               "bidQty": "5", "askPrice": "100.1", "askQty": "7",
                               "time": NOW}).encode("ascii")
        if path == "/fapi/v1/aggTrades":
            return json.dumps([{"a": i, "p": "100.0", "q": "1", "T": NOW - 1000 + i,
                                "m": bool(i % 2)} for i in range(int(qs["limit"][0]))]).encode("ascii")
        if "binance.com" in parsed.netloc:
            return b"<html>USD-M Futures fee schedule: Taker 0.0500% / Maker 0.0200% (VIP0)</html>"
        if path == "/api/v5/public/instruments":
            return json.dumps({"code": "0", "data": [{
                "instId": qs["instId"][0], "instType": "SWAP", "state": "live",
                "settleCcy": "USDT", "tickSz": "0.1", "lotSz": "0.01", "minSz": "0.01",
                "ctVal": "0.01", "listTime": str(GENESIS)}]}).encode("ascii")
        if path == "/api/v5/market/candles":
            rows = [[str(CUTOFF - (i + 1) * STEP), "100", "110", "90", "105", "10",
                     "1000", "1000", "1"] for i in range(int(qs["limit"][0]))]
            return json.dumps({"code": "0", "data": rows}).encode("ascii")
        if path == "/api/v5/public/funding-rate-history":
            rows = [{"instId": qs["instId"][0], "fundingRate": "0.0001",
                     "fundingTime": str(CUTOFF - (i + 1) * 8 * HOUR_MS)}
                    for i in range(int(qs["limit"][0]))]
            return json.dumps({"code": "0", "data": rows}).encode("ascii")
        raise urllib.error.HTTPError(url, 404, f"unrouted {url}", None, None)


class _Resp:
    def __init__(self, body: bytes):
        self.body, self.status = body, 200
        self.headers = {"Content-Length": str(len(body))}
    def read(self, n): return self.body[:n]
    def getcode(self): return self.status
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _make_acq(tmp: Path, opener) -> G3Acquisition:
    cfg = G3Config(active_venue="binance_usdm", symbols=("BTCUSDT", "ETHUSDT"),
                   intervals=("4h", "1d"), data_root=str(tmp / "data"),
                   publication_latency_ms=120_000, http_min_interval_ms=0,
                   http_timeout_s=5, http_max_retries=3,
                   max_response_bytes=64 * 1024 * 1024,
                   l1_sample_policy={"book_ticker_samples": 3, "agg_trades_limit": 10},
                   config_path="fixture://config", config_hash="cfg-fixture-hash")
    clock = lambda: datetime.fromtimestamp(NOW / 1000, tz=timezone.utc)
    http = ReadOnlyHttpClient(min_interval_ms=0, timeout_s=5, max_retries=3,
                              opener=opener, sleep=lambda s: None,
                              now_ms=lambda: NOW)
    acq = G3Acquisition(cfg, http=http, clock=clock)
    acq._data_root_ignored = lambda: True  # git no aplica en tmp
    return acq


def _full_run(acq: G3Acquisition):
    run, _ = acq.start_run(CUTOFF)
    listing = acq.acquire_binance_specs_and_listing(run)
    acq.acquire_binance_fees(run)
    bars, fund = {}, {}
    for symbol in acq.cfg.symbols:
        for interval in acq.cfg.intervals:
            bars[(symbol, interval)] = acq.acquire_binance_klines(run, symbol, interval, CUTOFF)
        fund[symbol] = acq.acquire_binance_funding(run, symbol, CUTOFF)
    acq.acquire_binance_l1_sample(run)
    acq.acquire_okx_mapping_evidence(run)
    qc = acq.quality_and_coverage(run, bars, fund, listing, CUTOFF)
    run.finish("COMPLETED" if qc["ok"] else "COMPLETED_WITH_FINDINGS")
    return run, bars, fund, qc


class AcquireOfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_full_acquisition_quality_and_lineage(self):
        acq = _make_acq(self.tmp, FakeVenueOpener())
        run, bars, fund, qc = _full_run(acq)
        self.assertTrue(qc["ok"], qc)
        # sin barras parciales: la última termina exactamente en el cutoff
        b4 = bars[("BTCUSDT", "4h")]
        self.assertEqual(b4[-1]["interval_end"], CUTOFF)
        self.assertEqual(b4[0]["interval_start"], GENESIS)  # GENESIS está 4h-alineado
        # funding hasta el último settlement <= cutoff
        self.assertLessEqual(fund["BTCUSDT"][-1]["funding_time"], CUTOFF)
        lineage = reconcile(acq.cfg.data_root_path)
        self.assertTrue(lineage["ok"], lineage["errors"])
        # aislamiento: los artefactos okx y binance jamás comparten dataset
        for art in run.load()["normalized_artifacts"]:
            self.assertIn(art["venue"], ("binance_usdm", "okx_swap"))

    def test_rerun_same_cutoff_is_idempotent(self):
        opener = FakeVenueOpener()
        acq = _make_acq(self.tmp, opener)
        run1, *_ = _full_run(acq)
        h1 = run1.logical_summary_hash()
        snaps1 = len(acq.store.iter_manifests())
        run2, *_ = _full_run(_make_acq(self.tmp, opener))
        h2 = run2.logical_summary_hash()
        self.assertEqual(h1, h2)  # mismo cutoff => mismo conjunto lógico
        # los snapshots deterministas (zips mensuales) se reutilizan, no se duplican
        monthly_after = [m for m in acq.store.iter_manifests("binance_usdm")
                         if m["dataset_type"] == "klines_4h" and m["discriminator"].startswith("month-")]
        monthly_run1 = [s for s in RunManifest(acq.cfg.data_root_path, run1.run_id).load()["snapshots"]
                        if s["dataset_type"] == "klines_4h" and "month-" in s["snapshot_id"]]
        self.assertEqual(len(monthly_after), len(monthly_run1))

    def test_reproduce_from_manifest(self):
        acq = _make_acq(self.tmp, FakeVenueOpener())
        run, *_ = _full_run(acq)
        data = run.load()
        by_id = {m["snapshot_id"]: m for m in acq.store.iter_manifests()}
        for snap in data["snapshots"]:
            self.assertIn(snap["snapshot_id"], by_id)
            self.assertEqual(by_id[snap["snapshot_id"]]["source_byte_hash"],
                             snap["source_byte_hash"])

    def test_source_failure_blocks_honestly(self):
        opener = FakeVenueOpener()
        opener.fail_funding = True
        acq = _make_acq(self.tmp, opener)
        run, _ = acq.start_run(CUTOFF)
        with self.assertRaises(Exception):
            acq.acquire_binance_funding(run, "BTCUSDT", CUTOFF)
        run.finish("BLOCKED_INCOMPLETE_ACQUISITION")
        self.assertEqual(run.load()["status"], "BLOCKED_INCOMPLETE_ACQUISITION")
        # el resto del catálogo raw sigue verificable
        _, errors = acq.store.verify_all()
        self.assertEqual(errors, [])

    def test_checksum_mismatch_detected(self):
        class BadChecksumOpener(FakeVenueOpener):
            def _route(self, url):
                body = super()._route(url)
                if url.endswith(".CHECKSUM"):
                    return b"0" * 64 + b"  file.zip\n"
                return body
        acq = _make_acq(self.tmp, BadChecksumOpener())
        run, _ = acq.start_run(CUTOFF)
        with self.assertRaises(Exception) as ctx:
            acq.acquire_binance_klines(run, "BTCUSDT", "4h", CUTOFF)
        self.assertIn("CHECKSUM", str(ctx.exception))

    def test_future_cutoff_rejected_before_network(self):
        opener = FakeVenueOpener()
        acq = _make_acq(self.tmp, opener)
        with self.assertRaisesRegex(ValueError, "exceeds last available close"):
            acq.start_run(CUTOFF + 2 * 24 * HOUR_MS)
        self.assertEqual(opener.calls, [])

    def test_unmaterialized_okx_full_fallback_is_blocked_not_mixed(self):
        acq = _make_acq(self.tmp, FakeVenueOpener())
        object.__setattr__(acq.cfg, "active_venue", "okx_swap")
        report = acq.preflight()
        self.assertFalse(report["ok"])
        self.assertFalse(report["active_venue_supported"])
        self.assertIn("no puede sustituirse silenciosamente", report["blocking_reason"])

    def test_empty_fee_response_is_not_presented_as_evidence(self):
        acq = _make_acq(self.tmp, FakeVenueOpener())
        run, _ = acq.start_run(CUTOFF)
        acq.binance.fetch_fee_page = lambda: SimpleNamespace(
            status=202, body=b"", retrieved_at_ms=NOW,
            url="https://www.binance.com/en/support/faq/detail/360033544231")
        result = acq.acquire_binance_fees(run)
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(acq.store.iter_manifests(), [])
        self.assertTrue(any("fee-page-unusable-response" in w for w in run.load()["warnings"]))


if __name__ == "__main__":
    unittest.main()
