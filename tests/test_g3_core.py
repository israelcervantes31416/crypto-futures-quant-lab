"""Unitarias del núcleo G3: tiempo, canónico, schemas, rutas seguras, http."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


import io
import unittest
import urllib.error

from g3data import canonical, pathsafe, schemas, timeutil
from g3data.httpclient import (ForbiddenRequestError, ReadOnlyHttpClient,
                               TruncatedResponseError)
import g3_fixtures as fx


class TimeTests(unittest.TestCase):
    def test_alignment_and_bounds(self):
        self.assertTrue(timeutil.is_aligned(fx.T0, "4h"))
        self.assertFalse(timeutil.is_aligned(fx.T0 + 1, "4h"))
        start, end = timeutil.bar_bounds(fx.T0, "4h")
        self.assertEqual(end - start, 4 * timeutil.HOUR_MS)
        with self.assertRaises(ValueError):
            timeutil.bar_bounds(fx.T0 + 5, "4h")

    def test_deterministic_cutoff(self):
        now = fx.T0 + 4 * timeutil.HOUR_MS + 55
        c1 = timeutil.deterministic_cutoff(now, "4h", 0)
        c2 = timeutil.deterministic_cutoff(now, "4h", 0)
        self.assertEqual(c1, c2)
        self.assertEqual(c1, fx.T0 + 4 * timeutil.HOUR_MS)
        # latencia de publicación retrasa el cutoff, nunca lo adelanta
        c3 = timeutil.deterministic_cutoff(now, "4h", 120_000)
        self.assertLessEqual(c3, c1)

    def test_expected_bar_starts_and_months(self):
        starts = timeutil.expected_bar_starts(fx.T0, fx.T0 + 12 * timeutil.HOUR_MS, "4h")
        self.assertEqual(len(starts), 3)
        months = timeutil.month_range_utc(fx.T0, fx.T0 + 40 * timeutil.DAY_MS)
        self.assertGreaterEqual(len(months), 2)


class CanonicalTests(unittest.TestCase):
    def test_logical_hash_excludes_ingested_at(self):
        a = fx.bar("BTCUSDT", fx.T0)
        b = dict(a, ingested_at=a["ingested_at"] + 999_999)
        self.assertEqual(canonical.normalized_logical_hash([a]),
                         canonical.normalized_logical_hash([b]))

    def test_logical_hash_sensitive_to_payload(self):
        a = fx.bar("BTCUSDT", fx.T0)
        b = dict(a, close="106")
        self.assertNotEqual(canonical.normalized_logical_hash([a]),
                            canonical.normalized_logical_hash([b]))

    def test_float_rejected(self):
        with self.assertRaises(TypeError):
            canonical.canonical_record_line({"x": 1.5})


class SchemaTests(unittest.TestCase):
    def test_valid_bar_passes(self):
        self.assertEqual(schemas.validate_record("bars", fx.bar("BTCUSDT", fx.T0)), [])

    def test_missing_available_time_fails(self):
        rec = fx.bar("BTCUSDT", fx.T0)
        rec.pop("available_time")
        errs = schemas.validate_record("bars", rec)
        self.assertTrue(any("available_time" in e for e in errs))

    def test_bar_available_before_close_fails(self):
        rec = fx.bar("BTCUSDT", fx.T0)
        rec["available_time"] = rec["event_time"] - 1
        errs = schemas.validate_record("bars", rec)
        self.assertTrue(any("available_time" in e for e in errs))

    def test_decimal_string_required(self):
        rec = fx.bar("BTCUSDT", fx.T0, o="not-a-number")
        errs = schemas.validate_record("bars", rec)
        self.assertTrue(any("open" in e for e in errs))

    def test_time_fields_must_be_int(self):
        rec = fx.bar("BTCUSDT", fx.T0)
        rec["event_time"] = str(rec["event_time"])
        errs = schemas.validate_record("bars", rec)
        self.assertTrue(any("event_time" in e for e in errs))


class PathSafetyTests(unittest.TestCase):
    def test_traversal_rejected(self):
        import pathlib
        root = pathlib.Path(".").resolve()
        for bad in ("..", "a/../b", ".hidden", "seg with space?"):
            with self.assertRaises(ValueError):
                pathsafe.safe_join(root, bad)


class _FakeResp:
    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None):
        self.body = body
        self.status = status
        self.headers = _H(headers or {"Content-Length": str(len(body))})

    def read(self, n): return self.body[:n]
    def getcode(self): return self.status
    def __enter__(self): return self
    def __exit__(self, *a): return False


class _H(dict):
    def items(self): return super().items()


class HttpClientTests(unittest.TestCase):
    def _client(self, opener):
        return ReadOnlyHttpClient(min_interval_ms=0, max_retries=3, opener=opener,
                                  sleep=lambda s: None)

    def test_allowlist_and_private_endpoints_blocked(self):
        client = self._client(lambda req, timeout: _FakeResp(b"{}"))
        with self.assertRaises(ForbiddenRequestError):
            client.get("https://evil.example.com/x")
        with self.assertRaises(ForbiddenRequestError):
            client.get("https://fapi.binance.com/fapi/v1/order?symbol=BTCUSDT")
        with self.assertRaises(ForbiddenRequestError):
            client.get("https://fapi.binance.com/fapi/v1/klines?apiKey=zzz")
        with self.assertRaises(ForbiddenRequestError):
            client.get("https://fapi.binance.com/fapi/v1/klines",
                       extra_headers={"X-MBX-APIKEY": "k"})

    def test_retry_then_success_is_idempotent(self):
        calls = {"n": 0}
        def opener(req, timeout):
            calls["n"] += 1
            if calls["n"] < 3:
                raise urllib.error.HTTPError(req.full_url, 500, "boom", None, io.BytesIO())
            return _FakeResp(b"ok")
        client = self._client(opener)
        resp = client.get("https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT")
        self.assertEqual(resp.body, b"ok")
        self.assertEqual(resp.attempts, 3)

    def test_truncated_response_detected(self):
        def opener(req, timeout):
            return _FakeResp(b"abc", headers={"Content-Length": "10"})
        client = self._client(opener)
        with self.assertRaises(RuntimeError):
            client.get("https://fapi.binance.com/fapi/v1/klines")

    def test_rate_limit_429_retries(self):
        calls = {"n": 0}
        def opener(req, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeResp(b"slow down", status=429)
            return _FakeResp(b"ok")
        client = self._client(opener)
        self.assertEqual(client.get("https://fapi.binance.com/fapi/v1/x").body, b"ok")

    def test_404_not_retried(self):
        calls = {"n": 0}
        def opener(req, timeout):
            calls["n"] += 1
            raise urllib.error.HTTPError(req.full_url, 404, "missing", None, io.BytesIO())
        client = self._client(opener)
        with self.assertRaises(urllib.error.HTTPError):
            client.get("https://data.binance.vision/data/x.zip")
        self.assertEqual(calls["n"], 1)


if __name__ == "__main__":
    unittest.main()
