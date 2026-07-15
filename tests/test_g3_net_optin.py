"""Smoke de red OPT-IN (G3_NET_TESTS=1): endpoints públicos read-only, límites estrictos.

La suite offline NUNCA depende de estos tests; sin la variable quedan skipped
con razón explícita (TS-004/TS-005).
"""
from __future__ import annotations

import os
import unittest

NET_ENABLED = os.environ.get("G3_NET_TESTS") == "1"


@unittest.skipUnless(NET_ENABLED, "red deshabilitada por defecto; exporta G3_NET_TESTS=1 (opt-in)")
class NetworkSmokeTests(unittest.TestCase):
    def test_binance_public_book_ticker(self):
        from g3data.httpclient import ReadOnlyHttpClient
        from g3data.venues.binance import BinanceUsdmAdapter
        http = ReadOnlyHttpClient(min_interval_ms=500, max_retries=2)
        resp, data = BinanceUsdmAdapter(http).fetch_book_ticker("BTCUSDT")
        self.assertEqual(resp.status, 200)
        self.assertIn("bidPrice", data)

    def test_okx_public_instruments(self):
        from g3data.httpclient import ReadOnlyHttpClient
        from g3data.venues.okx import OkxSwapAdapter
        http = ReadOnlyHttpClient(min_interval_ms=500, max_retries=2)
        resp, data = OkxSwapAdapter(http).fetch_instruments("BTC-USDT-SWAP")
        self.assertEqual(resp.status, 200)
        self.assertEqual(data[0]["instId"], "BTC-USDT-SWAP")


if __name__ == "__main__":
    unittest.main()
