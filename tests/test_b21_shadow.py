import json
import tempfile
import unittest
from pathlib import Path

from b13bot.journal13 import HashChainJournal
from b20bot import b21_shadow as shadow


def _decision(slot=1):
    return {
        "slot_ms": slot,
        "hour_utc_close": 16,
        "targets": {
            "BTCUSDT": 0.0625,
            "ETHUSDT": -0.0625,
            "SOLUSDT": 0.0625,
            "XRPUSDT": -0.0625,
        },
        "diagnostics": {
            "BTCUSDT": {
                "active": True, "z_daymom": 2.0,
                "vol_compressed": False},
            "ETHUSDT": {
                "active": True, "z_daymom": -1.9,
                "vol_compressed": False},
            "SOLUSDT": {
                "active": True, "z_daymom": 1.8,
                "vol_compressed": True},
            "XRPUSDT": {
                "active": True, "z_daymom": -1.7,
                "vol_compressed": False},
        },
    }


class B21ShadowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.champion = shadow.load_champion()

    def test_champion_is_frozen(self):
        self.assertEqual(
            self.champion["champion_id"],
            "R1-V02-RANKED-B13-ENSEMBLE")
        self.assertEqual(
            shadow.load_champion()["selection_evidence"][
                "artifact_sha256"],
            "e05ed9d024459cadced6d645eb452c3016683f18c84d54b66f4a7fe20b8c92f9")

    def test_risk_limits(self):
        result = shadow.rank_shadow_decision(
            _decision(), self.champion)
        self.assertEqual(len(result["targets"]), 3)
        self.assertLessEqual(
            max(abs(value) for value in result["targets"].values()),
            0.2)
        self.assertLessEqual(
            result["total_open_risk_fraction"], 0.025)

    def test_rank_is_deterministic(self):
        left = shadow.rank_shadow_decision(
            _decision(), self.champion)
        right = shadow.rank_shadow_decision(
            _decision(), self.champion)
        self.assertEqual(left, right)
        self.assertEqual(
            [row["symbol"] for row in left["ranking"]],
            ["SOLUSDT", "BTCUSDT", "ETHUSDT"])

    def test_no_order_transmission_surface(self):
        source = Path(shadow.__file__).read_text(encoding="utf-8")
        for forbidden in (
                "Demo" + "Adapter", "B20" + "DemoRest",
                "place_" + "limit_" + "order",
                "place_" + "market_" + "order",
                "/fapi/v1/" + "order"):
            self.assertNotIn(forbidden, source)
        self.assertFalse(self.champion["shadow"]["order_transmission"])

    def test_mainnet_authenticated_blocked(self):
        self.assertFalse(
            self.champion["shadow"]["mainnet_authenticated"])
        self.assertFalse(
            self.champion["shadow"]["authenticated_requests"])

    def test_profitability_claim_false(self):
        self.assertFalse(
            self.champion["profitable_strategy_demonstrated"])

    def test_runtime_isolation_and_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "b21"
            source = Path(temp) / "b13-journal.jsonl"
            journal = HashChainJournal(source)
            journal.append("BAR", {"slot_ms": 1})
            journal.append("DECISION", _decision(1))
            engine = shadow.B21ShadowEngine(
                root=root, source_path=source)
            state = engine.run(once=True)
            self.assertEqual(state["state"], "ONCE_COMPLETE")
            self.assertEqual(state["source_seq"], 2)
            self.assertEqual(state["decisions_observed"], 1)
            self.assertEqual(state["signals_observed"], 1)
            recovered = shadow.B21ShadowEngine(
                root=root, source_path=source)
            state2 = recovered.run(once=True)
            self.assertEqual(state2["decisions_observed"], 1)
            self.assertEqual(state2["source_seq"], 2)

    def test_source_tamper_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.jsonl"
            journal = HashChainJournal(source)
            journal.append("DECISION", _decision())
            record = json.loads(
                source.read_text(encoding="utf-8").strip())
            record["payload"]["slot_ms"] = 999
            source.write_text(
                json.dumps(record) + "\n", encoding="utf-8")
            with self.assertRaises(shadow.B21ShadowError):
                shadow.B21ShadowEngine(
                    root=Path(temp) / "b21",
                    source_path=source).preflight()

    def test_maximum_classification(self):
        self.assertEqual(
            shadow.CLASSIFICATION,
            "B21_AMBITIOUS_ROBUST_CHAMPION_SHADOW_RUNNING")

    def test_supervisor_contract(self):
        parser = shadow.build_parser()
        for command in (
                "preflight", "start", "status", "stop",
                "install-service", "run-once"):
            self.assertEqual(
                parser.parse_args([command]).command, command)


if __name__ == "__main__":
    unittest.main()
