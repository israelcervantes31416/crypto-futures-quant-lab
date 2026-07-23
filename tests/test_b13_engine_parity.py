"""Paridad motor realtime B13 ↔ backtest offline sobre el dataset real B10.

Se omite limpiamente si el dataset local no está disponible. Para varias
ventanas terminadas en filas de decisión del último día completo del panel,
la fila decidida por el motor del bot debe ser idéntica a la fila de la
matriz decided offline del candidato (DEV-06).
"""
from __future__ import annotations

import unittest

import numpy as np

M15 = 900_000
DAY = 86_400_000


def _dataset_available() -> bool:
    try:
        from b10alpha import download as dl
        root = dl.data_root(dl.load_config())
        return (root / "dataset" / "manifest.json").is_file()
    except Exception:
        return False


@unittest.skipUnless(_dataset_available(), "dataset B10 local no disponible")
class TestEngineRealDataParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from b13bot import development as dev
        from b13bot.runner13 import load_candidate
        cls.candidate, _ = load_candidate()
        cls.bundle = dev.load_known_history()
        cls.ctx = dev.build_context(cls.bundle)
        cls.decided_offline = dev._decided_for(dev.SLOT_SPECS["DEV-06"], cls.ctx)

    def test_last_row_parity_multiple_endpoints(self):
        from b13bot.engine import decision_row
        mats = self.ctx["mats"]
        active = self.ctx["active"]
        opens = mats["opens"]
        n = opens.size
        warmup = int(self.candidate["features"]["warmup_bars_min"])
        # último día completo cuyo final no toca el borde del panel
        last_full_day_start = ((int(opens[-1]) // DAY) - 1) * DAY
        day_rows = np.nonzero((opens >= last_full_day_start)
                              & (opens < last_full_day_start + DAY))[0]
        # filas de decisión representativas: 16:00, 17:00, 20:00, 23:30 UTC
        candidates_rows = [t for t in day_rows
                           if ((int(opens[t]) + M15) % 3_600_000 == 0
                               and (((int(opens[t]) + M15) // 3_600_000) % 24)
                               in (16, 17, 20))]
        flat_row = [t for t in day_rows
                    if (int(opens[t]) + 2 * M15) % DAY == 0]
        rows = sorted(set(candidates_rows[:3] + flat_row))
        self.assertGreaterEqual(len(rows), 3)
        # universo activo del mes de ese día (point-in-time del panel)
        month_syms = {s for i, s in enumerate(self.bundle["symbols"])
                      if active[day_rows[0], i]}
        compared = 0
        for t in rows:
            start = t + 1 - warmup
            if start < 0:
                continue
            grid = opens[start:t + 1]
            history = {}
            for i, s in enumerate(self.bundle["symbols"]):
                history[s] = {
                    "close": mats["close"][start:t + 1, i],
                    "high": mats["high"][start:t + 1, i],
                    "low": mats["low"][start:t + 1, i],
                    "quote": mats["quote"][start:t + 1, i],
                    "adv_usd": mats["adv_usd"][start:t + 1, i],
                }
            decision = decision_row(self.candidate, self.bundle["symbols"],
                                    history, grid, month_syms)
            realtime_row = np.array(decision["full_row"])
            offline_row = self.decided_offline[t]
            np.testing.assert_allclose(realtime_row, offline_row,
                                       rtol=0, atol=1e-12,
                                       err_msg=f"divergencia en fila {t} "
                                               f"(open={int(opens[t])})")
            compared += 1
        self.assertGreaterEqual(compared, 3)


if __name__ == "__main__":
    unittest.main()
