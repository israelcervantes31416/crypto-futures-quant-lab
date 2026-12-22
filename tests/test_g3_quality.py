"""Calidad: barras, funding, specs, gaps, cobertura y elegibilidad (solo infraestructura)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


import unittest

from g3data.quality import (check_bars, check_funding, check_specs,
                            check_l1_quote, coverage_metrics, eligibility_inputs_4h,
                            find_bar_gaps, observed_funding_schedule)
from g3data.timeutil import DAY_MS, HOUR_MS
import g3_fixtures as fx

CUT = fx.T0 + 40 * DAY_MS


class BarQualityTests(unittest.TestCase):
    def test_valid_series_clean(self):
        self.assertEqual(check_bars(fx.bars_series("BTCUSDT", 10), "4h", CUT), [])

    def test_invalid_ohlc(self):
        bad = fx.bar("BTCUSDT", fx.T0, h="80")  # high < open
        self.assertTrue(any("invalid OHLC" in e for e in check_bars([bad], "4h", CUT)))

    def test_negative_volume(self):
        bad = fx.bar("BTCUSDT", fx.T0, v="-1")
        self.assertTrue(any("negative volume" in e for e in check_bars([bad], "4h", CUT)))

    def test_misaligned_timestamp(self):
        bad = fx.bar("BTCUSDT", fx.T0)
        bad["interval_start"] += 60_000
        bad["interval_end"] += 60_000
        bad["event_time"] += 60_000
        bad["available_time"] += 60_000
        self.assertTrue(any("misaligned" in e for e in check_bars([bad], "4h", CUT)))

    def test_wrong_duration_partial_bar(self):
        bad = fx.bar("BTCUSDT", fx.T0)
        bad["interval_end"] -= HOUR_MS  # barra parcial
        errs = check_bars([bad], "4h", CUT)
        self.assertTrue(any("wrong duration" in e for e in errs))

    def test_out_of_order(self):
        series = fx.bars_series("BTCUSDT", 3)
        swapped = [series[1], series[0], series[2]]
        self.assertTrue(any("non-monotonic" in e for e in check_bars(swapped, "4h", CUT)))

    def test_future_bar_beyond_cutoff(self):
        series = fx.bars_series("BTCUSDT", 3)
        cut = series[-1]["interval_end"] - 1
        self.assertTrue(any("beyond cutoff" in e for e in check_bars(series, "4h", cut)))

    def test_combined_violations_each_keep_their_diagnostic(self):
        control = fx.bars_series("BTCUSDT", 4)
        broken = [dict(record) for record in control]
        broken[1]["record_id"] = broken[0]["record_id"]
        broken[2]["source_close_time"] += 1
        broken[3]["available_time"] = broken[3]["interval_end"] - 1

        self.assertEqual(check_bars(broken, "4h", CUT), [
            f"duplicate record_id {control[0]['record_id']}",
            f"source_close_time != interval_end-1 at {control[2]['interval_start']}",
            f"available_time before close at {control[3]['interval_start']}",
        ])
        # The control shares no state with the damaged copy and stays clean.
        self.assertEqual(control, fx.bars_series("BTCUSDT", 4))
        self.assertEqual(check_bars(control, "4h", CUT), [])

    def test_one_bar_can_report_several_violations(self):
        record = fx.bar("BTCUSDT", fx.T0, h="80", v="-1")
        record["event_time"] += 1
        start = record["interval_start"]
        self.assertEqual(check_bars([record], "4h", CUT), [
            f"event_time != interval_end at {start}",
            f"invalid OHLC at {start}",
            f"negative volume at {start}",
        ])


class FundingQualityTests(unittest.TestCase):
    def test_valid_series(self):
        self.assertEqual(check_funding(fx.funding_series("BTCUSDT", 10), CUT), [])

    def test_signs_preserved_and_zero_ok(self):
        recs = [fx.funding("BTCUSDT", fx.T0, "0.0001"),
                fx.funding("BTCUSDT", fx.T0 + 8 * HOUR_MS, "-0.0002"),
                fx.funding("BTCUSDT", fx.T0 + 16 * HOUR_MS, "0")]
        self.assertEqual(check_funding(recs, CUT), [])
        self.assertEqual([r["funding_rate"] for r in recs], ["0.0001", "-0.0002", "0"])

    def test_duplicate_settlement(self):
        recs = fx.funding_series("BTCUSDT", 2) + [fx.funding("BTCUSDT", fx.T0)]
        recs.sort(key=lambda r: r["funding_time"])
        self.assertTrue(any("duplicate" in e for e in check_funding(recs, CUT)))

    def test_schedule_change_observed_not_interpolated(self):
        recs = fx.funding_schedule_change("BTCUSDT", 6, 6)
        sched = observed_funding_schedule(recs)
        self.assertIn(8 * HOUR_MS, sched["intervals_observed_ms"])
        self.assertIn(4 * HOUR_MS, sched["intervals_observed_ms"])
        self.assertEqual(sched["n_settlements"], 12)  # nada añadido, nada interpolado

    def test_missing_funding_settlement_remains_missing(self):
        recs = [fx.funding("BTCUSDT", fx.T0),
                fx.funding("BTCUSDT", fx.T0 + 8 * HOUR_MS),
                fx.funding("BTCUSDT", fx.T0 + 24 * HOUR_MS)]
        sched = observed_funding_schedule(recs)
        self.assertEqual(sched["n_settlements"], 3)
        self.assertIn(16 * HOUR_MS, sched["intervals_observed_ms"])


class SpecQualityTests(unittest.TestCase):
    def test_valid_spec(self):
        self.assertEqual(check_specs([fx.spec("BTCUSDT", fx.T0)]), [])

    def test_tick_and_step_changes_are_new_snapshots(self):
        s1 = fx.spec("BTCUSDT", fx.T0, tick="0.10")
        s2 = fx.spec("BTCUSDT", fx.T0 + DAY_MS, tick="0.05", step="0.002",
                     min_notional="50")
        self.assertEqual(check_specs([s1, s2]), [])
        self.assertNotEqual(s1["record_id"], s2["record_id"])

    def test_invalid_tick(self):
        bad = fx.spec("BTCUSDT", fx.T0, tick="0")
        self.assertTrue(any("tick_size" in e for e in check_specs([bad])))

    def test_unknown_status(self):
        bad = fx.spec("BTCUSDT", fx.T0, status="")
        self.assertTrue(any("status" in e for e in check_specs([bad])))

    def test_retroactive_validity_rejected(self):
        bad = fx.spec("BTCUSDT", fx.T0)
        bad["valid_from"] = bad["observed_at"] - DAY_MS  # aplicar snapshot al pasado
        self.assertTrue(any("PIT" in e for e in check_specs([bad])))


class GapAndCoverageTests(unittest.TestCase):
    def test_internal_gap_detected_and_unknown(self):
        series = fx.bars_series("BTCUSDT", 6)
        with_gap = series[:2] + series[3:]
        gaps = find_bar_gaps(with_gap, "4h", None, series[-1]["interval_end"])
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["classification"], "unknown")

    def test_gap_before_listing_classified(self):
        series = fx.bars_series("BTCUSDT", 6)
        listing = series[2]["interval_start"]
        with_gap = [series[0]] + series[2:]  # falta la barra 1, anterior al listing
        gaps = find_bar_gaps(with_gap, "4h", listing, series[-1]["interval_end"])
        self.assertEqual(gaps[0]["classification"], "before_listing")

    def test_coverage_metrics(self):
        series = fx.bars_series("BTCUSDT", 12)
        cov = coverage_metrics(series, "4h", series[-1]["interval_end"])
        self.assertEqual(cov["rows"], 12)
        self.assertEqual(cov["missing_total"], 0)
        self.assertEqual(cov["completeness_total"], 1.0)

    def test_after_delisting_tail_classified(self):
        series = fx.bars_series("BTCUSDT", 3)
        cutoff = series[-1]["interval_end"] + 3 * 4 * HOUR_MS
        delisted = series[-1]["interval_end"]
        gaps = find_bar_gaps(series, "4h", fx.T0, cutoff, delisted)
        self.assertEqual(len(gaps), 3)
        self.assertEqual({g["classification"] for g in gaps}, {"after_delisting"})


class L1QualityTests(unittest.TestCase):
    def test_stale_quote_detected_without_cost_calibration(self):
        observed = fx.T0 + 60_000
        quote = fx.l1_quote(fx.T0)
        self.assertIn("stale L1 quote", check_l1_quote(quote, observed, 10_000))
        self.assertEqual(check_l1_quote(quote, observed, 60_000), [])


class EligibilityInfraTests(unittest.TestCase):
    """Regla frozen 99%/180: SOLO se valida que la infraestructura la calcula.
    No se genera señal, estado ni clasificación de desempeño."""

    def test_full_window_meets(self):
        decision = fx.T0 + 30 * DAY_MS
        # lag 0: en el borde exacto la última barra es utilizable en el mismo instante
        series = fx.bars_series("BTCUSDT", 180, available_lag=0)
        out = eligibility_inputs_4h(series, decision)
        self.assertEqual(out["expected_bars"], 180)
        self.assertTrue(out["meets_99pct"])
        self.assertTrue(out["lookback_endpoint_first_present"])
        self.assertTrue(out["lookback_endpoint_last_present"])
        self.assertIn("no signal", out["note"])

    def test_recent_listing_warmup_insufficient(self):
        decision = fx.T0 + 30 * DAY_MS
        series = fx.bars_series("BTCUSDT", 60, start=decision - 60 * 4 * HOUR_MS)
        out = eligibility_inputs_4h(series, decision)
        self.assertFalse(out["meets_99pct"])
        self.assertFalse(out["lookback_endpoint_first_present"])

    def test_available_time_respected(self):
        decision = fx.T0 + 30 * DAY_MS
        series = fx.bars_series("BTCUSDT", 180)
        series[-1]["available_time"] = decision + 1  # publicada después de la decisión
        out = eligibility_inputs_4h(series, decision)
        self.assertEqual(out["usable_bars"], 179)


if __name__ == "__main__":
    unittest.main()
