from __future__ import annotations

import ast
import hashlib
import json
import unittest
from pathlib import Path

from g4sim.cli import parser


ROOT = Path(__file__).resolve().parents[1]
G4 = ROOT / "g4sim"


class DependencyBoundaryTests(unittest.TestCase):
    def test_domain_has_no_network_or_real_clock_imports(self):
        boundary_modules = {"cli.py", "gatekeeper.py", "registry.py", "artifacts.py"}
        forbidden = {"socket", "urllib", "http", "requests", "aiohttp", "websocket",
                     "time", "datetime"}
        for path in G4.glob("*.py"):
            if path.name in boundary_modules:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            imports = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module.split(".")[0])
            with self.subTest(module=path.name):
                self.assertFalse(imports & forbidden, imports & forbidden)

    def test_engine_has_no_strategy_dependency(self):
        tree = ast.parse((G4 / "engine.py").read_text(encoding="utf-8"))
        imported = " ".join(node.module or "" for node in ast.walk(tree)
                            if isinstance(node, ast.ImportFrom))
        for token in ("strategy", "tsmom", "r90", "direction_model", "g3data"):
            self.assertNotIn(token, imported.lower())

    def test_cli_exposes_no_prohibited_commands(self):
        command_action = next(action for action in parser()._actions
                              if action.dest == "command")
        commands = set(command_action.choices)
        prohibited = {"run-market", "run-strategy", "run-tsmom", "evaluate",
                      "optimize", "open-validation", "open-final-test",
                      "connect-testnet", "send-order", "live"}
        self.assertFalse(commands & prohibited)

    def test_maker_and_queue_capabilities_are_absent(self):
        production = "\n".join(path.read_text(encoding="utf-8").lower()
                               for path in G4.glob("*.py"))
        self.assertNotIn("maker_fill", production)
        self.assertNotIn("queue_model", production)
        self.assertNotIn("post_only", production)


class ProfileAndCoverageTests(unittest.TestCase):
    def setUp(self):
        self.status = json.loads((ROOT / "docs/gates/g4/G4_STATUS.json").read_text())
        self.coverage_path = ROOT / self.status["requirement_test_map_path"]
        self.coverage = json.loads(self.coverage_path.read_text())

    def test_requirement_map_is_exact_and_nonempty(self):
        expected = ({f"SA-{n:03d}" for n in range(1, 9)}
                    | {f"DATA-{n:03d}" for n in range(1, 11)}
                    | {f"BT-{n:03d}" for n in range(1, 13)}
                    | {f"CF-{n:03d}" for n in range(1, 10)}
                    | {f"RP-{n:03d}" for n in range(1, 11)}
                    | {f"TS-{n:03d}" for n in range(1, 6)})
        actual = set(self.coverage["requirements"])
        self.assertEqual(actual, expected)
        self.assertTrue(all(self.coverage["requirements"].values()))

    def test_config_and_map_are_versioned_and_immutable_by_hash(self):
        for path_key, hash_key in (("profile_path", "profile_sha256"),
                                   ("requirement_test_map_path",
                                    "requirement_test_map_sha256")):
            path = ROOT / self.status[path_key]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             self.status[hash_key])

    def test_no_g4_test_is_skipped(self):
        for path in (ROOT / "tests").glob("test_g4*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            skip_nodes = []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    skip_nodes.extend(
                        decorator for decorator in node.decorator_list
                        if "skip" in ast.unparse(decorator).lower())
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "skipTest"):
                    skip_nodes.append(node)
            with self.subTest(path=path.name):
                self.assertFalse(skip_nodes)

    def test_final_test_and_g5_are_blocked(self):
        self.assertTrue(self.status["test_final_locked"])
        self.assertFalse(self.status["g5_authorized"])
        self.assertIsNone(self.status["next_allowed_gate"])


if __name__ == "__main__":
    unittest.main()
