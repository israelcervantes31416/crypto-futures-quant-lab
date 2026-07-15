"""Guardias de gate: frozen G2 intacto, sin estrategia/backtest, sin secretos,
sin endpoints privados, datos reales fuera de Git."""
from __future__ import annotations

import hashlib
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"
FROZEN_SHA = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"

G3_SOURCES = sorted((ROOT / "g3data").rglob("*.py"))

FORBIDDEN_DEF = re.compile(
    r"def\s+\w*(signal|tsmom|backtest|sharpe|drawdown|pnl|position_state|weights?)\w*\s*\(",
    re.IGNORECASE)
FORBIDDEN_PRIVATE = re.compile(
    r"(listenKey|X-MBX-APIKEY|OK-ACCESS-KEY|/fapi/v1/order|/api/v5/trade|websocket.*order)",
    re.IGNORECASE)
SECRET_PATTERN = re.compile(
    r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9+/]{16,}", re.IGNORECASE)


class FrozenG2Tests(unittest.TestCase):
    def test_frozen_bytes_intact(self):
        digest = hashlib.sha256(FROZEN.read_bytes()).hexdigest()
        self.assertEqual(digest, FROZEN_SHA,
                         "los bytes frozen de G2 fueron modificados: FAIL duro")

    def test_frozen_manifest_intact(self):
        manifest = (ROOT / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256").read_text(encoding="utf-8")
        self.assertIn(FROZEN_SHA, manifest)


class NoTradingCodeTests(unittest.TestCase):
    def test_no_strategy_or_result_functions_in_g3(self):
        for src in G3_SOURCES:
            text = src.read_text(encoding="utf-8")
            self.assertIsNone(FORBIDDEN_DEF.search(text),
                              f"identificador de estrategia/resultado en {src.name}")

    def test_no_private_endpoints_in_g3(self):
        for src in G3_SOURCES:
            if src.name == "httpclient.py":
                continue  # define la blocklist de enforcement; la cubre test_g3_core
            text = src.read_text(encoding="utf-8")
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("#") or '"""' in stripped:
                    continue  # las prohibiciones pueden citarse en docs/comentarios
                match = FORBIDDEN_PRIVATE.search(line)
                if match and "FORBIDDEN" not in line and "blocklist" not in line.lower():
                    self.fail(f"endpoint privado en {src.name}: {line.strip()[:80]}")

    def test_no_hardcoded_secrets(self):
        for src in G3_SOURCES:
            self.assertIsNone(SECRET_PATTERN.search(src.read_text(encoding="utf-8")),
                              f"posible secreto en {src.name}")

    def test_g3_does_not_import_strategy_modules(self):
        for src in G3_SOURCES:
            for line in src.read_text(encoding="utf-8").splitlines():
                if re.match(r"\s*(from|import)\s+\w*(backtest|strategy|signal)", line):
                    self.fail(f"import prohibido en {src.name}: {line.strip()}")


class RealDataNotTrackedTests(unittest.TestCase):
    def _tracked(self) -> list[str]:
        out = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=ROOT)
        return out.stdout.splitlines()

    def test_data_dirs_not_tracked(self):
        tracked = self._tracked()
        offenders = [f for f in tracked
                     if f.startswith(("data/raw", "data/normalized", "data/runs", "data/quarantine"))]
        self.assertEqual(offenders, [], "datos reales bajo control de versiones")

    def test_data_root_is_ignored(self):
        result = subprocess.run(["git", "check-ignore", "data/raw/probe"],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, "data/ debe estar en .gitignore")

    def test_no_large_binaries_tracked_outside_allowlist(self):
        allow = ("docs/archive/source_material/",)
        for f in self._tracked():
            if f.lower().endswith((".zip", ".parquet", ".h5", ".db", ".pdf")):
                if not f.startswith(allow):
                    self.fail(f"binario no permitido tracked: {f}")


class StatusInvariantsTests(unittest.TestCase):
    def test_g2_status_invariants_hold(self):
        import json
        status = json.loads((ROOT / "docs/gates/g2/G2_PREREGISTRATION_STATUS.json")
                            .read_text(encoding="utf-8"))
        self.assertFalse(status["results_present"])
        self.assertFalse(status["backtests_authorized"])
        self.assertFalse(status["signals_authorized"])
        self.assertTrue(status["test_final_locked"])
        self.assertFalse(status["testnet_authorized"])
        self.assertFalse(status["live_authorized"])
        self.assertFalse(status["real_money_authorized"])

    def test_g3_status_if_present_does_not_authorize_g4(self):
        import json
        path = ROOT / "docs/gates/g3/G3_STATUS.json"
        if not path.exists():
            self.skipTest("G3_STATUS.json aún no creado")
        status = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn(status["status"], ("G3_IN_PROGRESS", "G3_READY_FOR_FINAL_AUDIT",
                                         "G3_BLOCKED_INCOMPLETE_ACQUISITION",
                                         "G3_CLOSED_G4_BLOCKED"))
        self.assertFalse(status["backtests_authorized"])
        self.assertFalse(status["signals_authorized"])
        self.assertTrue(status["test_final_locked"])
        self.assertEqual(status["next_allowed_gate"], None)
        if status["status"] == "G3_CLOSED_G4_BLOCKED":
            self.assertTrue(status["g3_closed"])
            self.assertTrue(status["g3_final_audit_passed"])
            self.assertFalse(status["g4_authorized"])
            self.assertFalse(status["validation_open"])


if __name__ == "__main__":
    unittest.main()
