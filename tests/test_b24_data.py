import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b24alpha import archive, panel


class B24ArchiveContractTests(unittest.TestCase):
    def test_only_official_public_sources_are_configured(self):
        config = archive.load_config()
        self.assertTrue(config["source"]["public_only"])
        self.assertFalse(config["source"]["credentials_allowed"])
        self.assertFalse(config["source"]["mainnet_authenticated"])
        self.assertEqual(
            config["source"]["archive_base"], archive.OFFICIAL_ARCHIVE
        )
        self.assertEqual(
            config["source"]["exchange_info_url"],
            archive.OFFICIAL_EXCHANGE_INFO,
        )

    def test_archive_url_shapes(self):
        self.assertEqual(
            archive.archive_url("klines", "BTCUSDT", "2020-01", "15m"),
            "https://data.binance.vision/data/futures/um/monthly/"
            "klines/BTCUSDT/15m/BTCUSDT-15m-2020-01.zip",
        )
        self.assertEqual(
            archive.archive_url(
                "fundingRate", "BTCUSDT", "2020-01", "15m"
            ),
            "https://data.binance.vision/data/futures/um/monthly/"
            "fundingRate/BTCUSDT/BTCUSDT-fundingRate-2020-01.zip",
        )
        with self.assertRaises(archive.B24ArchiveError):
            archive.archive_url("orders", "BTCUSDT", "2020-01", "15m")

    def test_checksum_parser_is_fail_closed(self):
        digest = hashlib.sha256(b"archive").hexdigest()
        self.assertEqual(
            archive._official_checksum(
                f"{digest}  BTCUSDT-15m-2020-01.zip\n".encode(),
                "BTCUSDT-15m-2020-01.zip",
            ),
            digest,
        )
        with self.assertRaises(archive.B24ArchiveError):
            archive._official_checksum(
                f"{digest}  wrong.zip\n".encode(),
                "BTCUSDT-15m-2020-01.zip",
            )

    def test_ledger_rejects_unverified_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger = archive.ArchiveLedger(root)
            path = root / "raw/archive/klines/BTCUSDT/example.zip"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"bad")
            ledger.entries["key"] = {
                "relative_path": path.relative_to(root).as_posix(),
                "bytes": 3,
                "sha256": "0" * 64,
                "official_sha256": "0" * 64,
            }
            self.assertFalse(ledger.verified("key"))


class B24PanelContractTests(unittest.TestCase):
    def test_validation_and_test_are_structurally_sealed(self):
        for split in ("VALIDATION", "TEST"):
            with self.assertRaises(panel.SealedSplitAccessError):
                panel.assert_research_split(split)
        panel.assert_research_split("WARMUP")
        panel.assert_research_split("TRAIN")

    def test_point_in_time_universe_uses_only_trailing_data(self):
        start = panel._utc_ms("2020-01-01T00:00:00Z")
        bars = 181 * 24 * 4
        opens = np.arange(start, start + bars * panel.M15_MS, panel.M15_MS)
        base = {
            "close": np.ones(bars),
            "quote_volume": np.ones(bars) * 10.0,
        }
        late = {
            "close": np.full(bars, np.nan),
            "quote_volume": np.full(bars, np.nan),
        }
        late["close"][-20 * 24 * 4:] = 1.0
        late["quote_volume"][-20 * 24 * 4:] = 1_000.0
        universe = panel.build_point_in_time_universe(
            opens,
            {"EARLYUSDT": base, "LATEUSDT": late},
            maximum_active_symbols=2,
            minimum_active_symbols=1,
        )
        self.assertTrue(any("EARLYUSDT" in row for row in universe.values()))
        self.assertFalse(any("LATEUSDT" in row for row in universe.values()))

    def test_split_windows_are_contiguous_and_nonoverlapping(self):
        config = archive.load_config()
        names = ("warmup", "train", "validation", "test")
        for left, right in zip(names, names[1:]):
            self.assertEqual(
                panel._utc_ms(config["splits"][left]["end_utc_exclusive"]),
                panel._utc_ms(config["splits"][right]["start_utc"]),
            )


if __name__ == "__main__":
    unittest.main()
