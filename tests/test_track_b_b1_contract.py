"""Focal semantic guard for the ratified B1 contract and B2 opening."""

from __future__ import annotations

import copy
import json
import re
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/specs/INTRADAY_B1_SPEC.md"
CONFIG = ROOT / "configs/track_b/b1_v1.0.json"
SCHEMA = ROOT / "schemas/track_b_b1.schema.json"
RATIFICATION = ROOT / "docs/gates/b1/ratifications/B1_RATIFICATION_2026-07-17.md"
B2_OPENING = ROOT / "docs/gates/b2/authorizations/B2_OPENING_2026-07-18.md"
CURRENT_STATE = ROOT / "docs/core/CURRENT_STATE.md"
OPEN_DECISIONS = ROOT / "docs/core/OPEN_DECISIONS.md"
ROADMAP = ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md"
TRACK_A_ROADMAP = ROOT / "docs/core/ROADMAP.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def schema_errors(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate the Draft 2020-12 keywords used by the local B1 schema.

    The repository intentionally has no third-party jsonschema dependency. This
    focal validator covers every assertion keyword present in the versioned B1
    schema and rejects unknown fields wherever the schema closes an object.
    """

    errors: list[str] = []

    for index, child in enumerate(schema.get("allOf", [])):
        errors.extend(schema_errors(instance, child, f"{path}.allOf[{index}]"))

    if "if" in schema:
        condition_matches = not schema_errors(instance, schema["if"], path)
        branch = schema.get("then") if condition_matches else schema.get("else")
        if branch is not None:
            errors.extend(schema_errors(instance, branch, path))

    expected_type = schema.get("type")
    type_matches = {
        "object": isinstance(instance, dict),
        "array": isinstance(instance, list),
        "string": isinstance(instance, str),
        "boolean": isinstance(instance, bool),
        "integer": isinstance(instance, int) and not isinstance(instance, bool),
        "number": isinstance(instance, (int, float)) and not isinstance(instance, bool),
        "null": instance is None,
    }
    if expected_type is not None and not type_matches[expected_type]:
        return errors + [f"{path}: expected {expected_type}"]

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is outside enum")

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required property {key}")
        properties = schema.get("properties", {})
        for key, value in instance.items():
            if key in properties:
                errors.extend(schema_errors(value, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {key}")

    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{path}: too few items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: too many items")
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in instance}) != len(instance):
            errors.append(f"{path}: items are not unique")
        if isinstance(schema.get("items"), dict):
            for index, item in enumerate(instance):
                errors.extend(schema_errors(item, schema["items"], f"{path}[{index}]"))

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum")
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: below exclusive minimum")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum")

    if isinstance(instance, str) and "pattern" in schema:
        if re.search(schema["pattern"], instance) is None:
            errors.append(f"{path}: pattern mismatch")
    return errors


class B1ArtifactsAndSchema(unittest.TestCase):
    def test_normative_artifacts_and_human_records_exist_and_config_validates(self) -> None:
        for path in (SPEC, CONFIG, SCHEMA, RATIFICATION, B2_OPENING):
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
        config = json.loads(read(CONFIG))
        schema = json.loads(read(SCHEMA))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema_errors(config, schema), [])

    def test_schema_rejects_risk_or_exposure_outside_contract(self) -> None:
        config = json.loads(read(CONFIG))
        schema = json.loads(read(SCHEMA))
        excessive = copy.deepcopy(config)
        excessive["risk"]["gross_exposure_max"] = 1.01
        self.assertTrue(schema_errors(excessive, schema))
        unknown = copy.deepcopy(config)
        unknown["risk"]["unratified_risk_override"] = 0.1
        self.assertTrue(schema_errors(unknown, schema))

    def test_schema_rejects_partial_eligibility_or_incoherent_b2_opening(self) -> None:
        config = json.loads(read(CONFIG))
        schema = json.loads(read(SCHEMA))

        for key in (
            "eligibility_confirmed",
            "futures_access_confirmed",
            "api_access_confirmed",
        ):
            partial = copy.deepcopy(config)
            partial["venue"][key] = False
            with self.subTest(partial_eligibility=key):
                self.assertTrue(schema_errors(partial, schema))

        no_data = copy.deepcopy(config)
        no_data["authorization"]["data_acquisition_authorized"] = False
        self.assertTrue(schema_errors(no_data, schema))

        for key in config["authorization"]["preconditions"]:
            missing_precondition = copy.deepcopy(config)
            missing_precondition["authorization"]["preconditions"][key] = False
            with self.subTest(missing_precondition=key):
                self.assertTrue(schema_errors(missing_precondition, schema))

        closed = copy.deepcopy(config)
        closed["authorization"]["b2_authorized"] = False
        self.assertTrue(schema_errors(closed, schema))
        closed["authorization"]["next_allowed_gate"] = None
        closed["authorization"]["data_acquisition_authorized"] = False
        self.assertEqual(schema_errors(closed, schema), [])

    def test_schema_rejects_premature_economic_or_execution_authorization(self) -> None:
        config = json.loads(read(CONFIG))
        schema = json.loads(read(SCHEMA))
        blocked = (
            "backtests_authorized",
            "signals_authorized",
            "validation_authorized",
            "test_authorized",
            "testnet_authorized",
            "shadow_authorized",
            "live_authorized",
            "real_money_authorized",
        )
        for key in blocked:
            premature = copy.deepcopy(config)
            premature["authorization"][key] = True
            with self.subTest(premature_authorization=key):
                self.assertTrue(schema_errors(premature, schema))


class B1ExactSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = json.loads(read(CONFIG))

    def test_market_frequency_universe_and_budget(self) -> None:
        config = self.config
        self.assertEqual(config["market_data"]["intervals"], ["15m", "5m", "1m"])
        self.assertEqual(config["universe"]["discovery_symbol"], "BTCUSDT")
        self.assertEqual(config["universe"]["replication_symbol"], "ETHUSDT")
        self.assertEqual(config["universe"]["replication_mode"], "LOCKED_FROM_BTC")
        self.assertFalse(config["universe"]["replication_retuning_allowed"])
        self.assertEqual(config["research"]["candidate_budget"], 6)

    def test_activity_horizon_and_risk_values(self) -> None:
        config = self.config
        self.assertEqual(config["activity"]["max_daily_new_entries"], 4)
        self.assertEqual(config["horizon"]["time_stop_hours"], 4)
        self.assertEqual(config["horizon"]["max_hold_hours"], 6)
        self.assertFalse(config["horizon"]["overnight_allowed"])
        expected = {
            "risk_per_trade": 0.0025,
            "soft_daily_loss": 0.0075,
            "hard_daily_loss": 0.01,
            "drawdown_reduce": 0.03,
            "drawdown_halt": 0.06,
            "gross_exposure_max": 1.0,
            "venue_leverage_max": 2.0,
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(config["risk"][key], value)
        self.assertFalse(config["costs"]["maker_credit"])
        self.assertFalse(config["activity"]["martingale_allowed"])

    def test_metric_classifications_and_parameter_states(self) -> None:
        config = self.config
        metric = config["evaluation"]["primary_metric"]
        self.assertEqual(metric["basis"], "DAILY_MEAN_NET_OOS_RETURN")
        self.assertEqual(metric["name"], "LOWER_95_CI_OOS_DAILY_MEAN_NET_RETURN")
        self.assertTrue(metric["include_no_trade_days"])
        self.assertEqual(
            config["evaluation"]["classifications"],
            ["POSITIVE", "NEGATIVE", "INCONCLUSIVE"],
        )
        self.assertEqual(
            config["parameter_states"]["allowed"],
            ["RATIFIED", "PROVISIONAL", "DEFERRED_TO_B2"],
        )

    def test_eligibility_and_b2_data_authorization_are_exact(self) -> None:
        venue = self.config["venue"]
        authorization = self.config["authorization"]
        preconditions = authorization["preconditions"]
        self.assertEqual(venue["venue_status"], "ELIGIBILITY_CONFIRMED")
        self.assertTrue(venue["eligibility_confirmed"])
        self.assertTrue(venue["futures_access_confirmed"])
        self.assertTrue(venue["api_access_confirmed"])
        self.assertTrue(all(preconditions.values()))
        self.assertEqual(authorization["b2_authorized"], all(preconditions.values()))
        self.assertEqual(authorization["next_allowed_gate"], "B2")
        self.assertTrue(authorization["data_acquisition_authorized"])
        blocked = (
            "backtests_authorized",
            "signals_authorized",
            "validation_authorized",
            "test_authorized",
            "testnet_authorized",
            "shadow_authorized",
            "live_authorized",
            "real_money_authorized",
        )
        for key in blocked:
            with self.subTest(blocked_authorization=key):
                self.assertFalse(authorization[key])


class B1CanonicalState(unittest.TestCase):
    def test_current_state_and_roadmaps_are_coherent(self) -> None:
        state = read(CURRENT_STATE)
        decisions = read(OPEN_DECISIONS)
        roadmap = read(ROADMAP)
        track_a = read(TRACK_A_ROADMAP)
        b7_campaign = json.loads(read(
            ROOT / "configs/track_b/b7_alpha_research_campaign_v1.0.json"))
        b7_results = [
            json.loads(read(
                ROOT / f"docs/gates/b7/evidence/{candidate}_TRAIN_RESULT_2026-07-22.json"))
            for candidate in ("B7_C01", "B7_C02", "B7_C03")
        ]
        b7_closeout = json.loads(read(
            ROOT / "docs/gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json"))
        self.assertRegex(state, r"(?i)Track A[^\n]*PAUSADO")
        self.assertRegex(state, r"(?i)B1[^\n]*(FORMALIZADO|COMPLETADO)")
        self.assertRegex(state, r"(?i)B2[^\n]*(AUTORIZADO[^\n]*ACTUAL|ACTUAL[^\n]*AUTORIZADO)")
        self.assertIn('next_allowed_gate="B2"', state)
        self.assertIn("data_acquisition_authorized=true", state)
        self.assertRegex(roadmap, r"B0[^\n]*COMPLETADO")
        self.assertRegex(roadmap, r"B0\.1[^\n]*COMPLETADO")
        self.assertRegex(roadmap, r"B1[^\n]*COMPLETADO")
        self.assertRegex(roadmap, r"B2[^\n]*(ACTUAL[^\n]*AUTORIZADO|AUTORIZADO[^\n]*ACTUAL)")
        # B6 avanzó a paper local, B7 cerró sin PASS, el acto USER B8 cerró shadow
        # público + Demo ready (canary CONSUMED_RECOVERED), B9 y B10 cerraron
        # CLOSED_NO_PASS; producción autónoma y escalamiento siguen bloqueados.
        for gate in (3, 4, 5):
            self.assertRegex(roadmap, rf"B{gate}[^\n]*PENDIENTE")
        self.assertRegex(roadmap, r"B6[^\n]*COMPLETE")
        self.assertRegex(roadmap, r"B8[^\n]*SHADOW_COMPLETE_DEMO_READY")
        self.assertRegex(roadmap, r"B9[^\n]*CLOSED_NO_PASS")
        self.assertRegex(roadmap, r"B10[^\n]*CLOSED_NO_PASS")
        self.assertRegex(roadmap, r"(?i)producci[oó]n aut[oó]noma[^\n]*BLOQUEADO")
        self.assertRegex(roadmap, r"(?i)escalamiento[^\n]*PENDIENTE")
        self.assertEqual(b7_campaign["state"], "CLOSED_NO_PASS")
        self.assertEqual((b7_campaign["budget_consumed"],
                          b7_campaign["budget_total"]), (3, 3))
        self.assertEqual(
            [item["execution_state"] for item in b7_campaign["candidates"]],
            ["CONSUMED_TRAIN_SCREEN_FAIL"] * 3)
        self.assertEqual(
            b7_campaign["next_increment"]["next_authorized_scope"],
            "NONE_B7_CLOSED")
        for key in ("validation_consumed", "test_consumed", "oos_consumed"):
            self.assertFalse(b7_campaign["scope_locks"][key])
        self.assertEqual(b7_closeout["state"], "CLOSED_NO_PASS")
        self.assertEqual((b7_closeout["budget_consumed"],
                          b7_closeout["budget_total"]), (3, 3))
        self.assertEqual((b7_closeout["train_screen_pass"],
                          b7_closeout["train_screen_fail"]), (0, 3))
        self.assertEqual(
            [item["candidate_id"] for item in b7_closeout["candidates"]],
            ["B7-C01", "B7-C02", "B7-C03"])
        self.assertEqual(
            [item["final_state"] for item in b7_closeout["candidates"]],
            ["TRAIN_SCREEN_FAIL"] * 3)
        self.assertEqual(
            [item["exact_once_state"] for item in b7_closeout["candidates"]],
            ["CONSUMED"] * 3)
        self.assertEqual(
            b7_closeout["next_authorized_scope"], "NONE_B7_CLOSED")
        for result, budget, next_scope in zip(
                b7_results, (1, 2, 3),
                ("B7_C02_ONLY", "B7_C03_ONLY", "NONE_B7_CLOSED")):
            self.assertEqual(result["final_state"], "TRAIN_SCREEN_FAIL")
            self.assertEqual(result["budget_consumed"], budget)
            self.assertEqual(result["next_authorized_scope"], next_scope)
            for key in ("validation_consumed", "test_consumed", "oos_consumed"):
                self.assertFalse(result[key])
        for key in (
                "validation_consumed", "test_consumed", "oos_consumed",
                "testnet_used", "live_used", "real_orders_sent",
                "real_money_used"):
            self.assertFalse(b7_closeout[key])
        for canonical_text in (state, roadmap):
            self.assertIn("B7-ALPHA-RESEARCH-2026-01", canonical_text)
            self.assertIn("CLOSED_NO_PASS", canonical_text)
            self.assertIn("TRAIN_SCREEN_FAIL", canonical_text)
            self.assertIn("3/3", canonical_text)
            self.assertIn("NONE_B7_CLOSED", canonical_text)
            self.assertIn("VALIDATION/TEST/OOS", canonical_text)
        b7_section = re.search(r"(?ms)^## B7\b.*?(?=^## B8\b)", roadmap)
        self.assertIsNotNone(b7_section)
        self.assertNotRegex(b7_section.group(0), r"(?m)^## B7[^\n]*PENDIENTE")
        self.assertRegex(decisions, r"B1-EXT-01\s*\|\s*RESOLVED")
        self.assertIn("B2_OPENING_2026-07-18.md", decisions)
        for decision in ("B2-DEF-01", "B2-DEF-02", "B2-DEF-03"):
            self.assertRegex(decisions, rf"{decision}\s*\|\s*DEFERRED_TO_B2")
        self.assertRegex(track_a, r"(?i)hist[oó]rico[^\n]*Track A|Track A[^\n]*hist[oó]rico")
        self.assertRegex(track_a, r"(?i)no es el roadmap operativo principal")


if __name__ == "__main__":
    unittest.main()
