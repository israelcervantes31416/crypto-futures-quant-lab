"""B21.3 preflight and persistent independent intraday runtime."""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from collections import deque
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_UP
from pathlib import Path
from types import SimpleNamespace

from .config import (
    CONFIG_SHA256, DEMO_REST, PUBLIC_REST, PUBLIC_WS, RUNTIME_CONTRACT,
    RUNTIME_CONTRACT_VERSION, canonical_json_bytes, load_config,
    runtime_root)
from .dashboard import DashboardServer
from .execution import (
    CredentialProvider, DemoAdapter, ExecutionError, client_algo_id)
from .intent import (
    EXIT_ACTIONS, DEFAULT_HORIZONS, IntentResolver, PositionBook,
    PositionRecord, SafetyContext)
from .lifecycle import LIFECYCLE_TRANSITIONS, LifecycleBook
from .market import (
    Kline, MarketError, MarketState, PublicRest, PublicWebSocket)
from .safety import (
    AccountBusy, AccountOwner, PositionRisk, PositionTTL,
    ProcessLock, RiskBook, reconcile_account,
    verify_protective_coverage)
from .state import Checkpoint, Journal, StateError
from .strategy import (
    CHAMPION_CONFIG_SHA256, CHAMPION_ID, LEVERAGE_LEVELS,
    FrozenChampion, net_edge_lower_bound)
from .accounting import (
    ACCOUNTING_ATTRIBUTION_FAILURE, is_economic_block,
    ATTRIBUTION_BUCKETS, RECONCILIATION_LATCH_REASONS, STRATEGY_ATTRIBUTION,
    AccountAttributionLedger, AccountingError, CampaignBoundary,
    PartialRealizationEvent, ReconciliationLatch, classify_attribution,
    dual_reconciliation)
from .telemetry import (
    ChallengerSuite, DriftDetector, EconomicLedger, OpenTrade)
from .user_stream import AuthenticatedStream, UserEventProcessor
from .risk_analytics import PortfolioRiskAnalytics
from .scheduler import (
    M15_MS, ClosedBarGap, ClosedBarScheduler, ExchangeClock,
    consecutive_slots)

GATE_SCHEMA = "b21-3-demo-gate-v1"
STATE_SCHEMA = "b21-3-runtime-state-v1"
HISTORY_SCHEMA = "b21-3-history-cache-v1"
PREFLIGHT_LIVE_SCHEMA = "b21-3-real-slot-preflight-v1"


class RuntimeErrorB21(RuntimeError):
    pass


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp",
        dir=str(path.parent))
    temp = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(canonical_json_bytes(value) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(20):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.01 * (attempt + 1))
    finally:
        if temp.is_file():
            try:
                temp.unlink()
            except OSError:
                pass


def _event_id(prefix: str, value: dict) -> str:
    digest = hashlib.sha256(canonical_json_bytes(value)).hexdigest()
    return f"{prefix}-{digest[:24]}"


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


#: Fields of the operational hashes that BIND the gate.  Every one of them
#: determines how the runtime behaves, so a change in any of them must
#: invalidate the authorisation.  ``git_commit`` is deliberately NOT here: it is
#: recorded as provenance, but making it a validity condition meant that
#: committing a document or a piece of evidence -- which cannot change a single
#: byte of executed code -- invalidated the gate.  Under a mandate to operate
#: persistently that is not strictness, it is a fragility: the supervisor
#: revalidates the gate on every restart, so one documentation commit would have
#: left the bot unable to come back up.
GATE_BINDING_HASHES = (
    "package_sha256",
    "config_sha256",
    "champion_sha256",
    "schema_sha256",
    "adapter_api_contract_sha256",
)


def _binding_hashes(value: dict) -> dict:
    return {
        key: (value or {}).get(key) for key in GATE_BINDING_HASHES}


def _operational_hashes() -> dict:
    root = Path(__file__).resolve().parents[1]
    package = root / "b21_3bot"
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root,
            check=True, capture_output=True, text=True,
            timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = "UNAVAILABLE"
    return {
        "git_commit": commit,
        "package_sha256": digest.hexdigest(),
        "config_sha256": CONFIG_SHA256,
        "champion_sha256": CHAMPION_CONFIG_SHA256,
        "schema_sha256": _file_sha256(
            root / "schemas/"
            "track_b_b21_3_aggressive_live_decision_runtime.schema.json"),
        "adapter_api_contract_sha256": _file_sha256(
            package / "execution.py"),
    }


def _kline_to_row(value: Kline) -> list:
    return [
        value.symbol, value.interval, value.open_time_ms,
        value.close_time_ms, value.open, value.high, value.low,
        value.close, value.volume, value.quote_volume,
        value.taker_buy_base, value.closed,
    ]


def _row_to_kline(value: list) -> Kline:
    return Kline(
        symbol=value[0], interval=value[1],
        open_time_ms=int(value[2]), close_time_ms=int(value[3]),
        open=float(value[4]), high=float(value[5]), low=float(value[6]),
        close=float(value[7]), volume=float(value[8]),
        quote_volume=float(value[9]), taker_buy_base=float(value[10]),
        closed=bool(value[11]))


class DemoGate:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def write(self, preflight: dict) -> dict:
        if preflight.get("status") != "PASS":
            raise RuntimeErrorB21("cannot enable Demo from failed preflight")
        checks = preflight.get("checks") or {}
        if not checks or not all(checks.values()):
            raise RuntimeErrorB21("Demo gate lacks simultaneous PASS checks")
        now = time.time_ns() // 1_000_000
        credential = CredentialProvider().load()
        document = {
            "schema": GATE_SCHEMA,
            "system_id": "B21-3-AGGRESSIVE-LIVE-DECISION-RUNTIME-V1",
            "config_sha256": CONFIG_SHA256,
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
            "authorized_host": DEMO_REST,
            "human_authority": "USER_B21_3_2026_07_25",
            "preflight_evidence_sha256": hashlib.sha256(
                canonical_json_bytes(preflight)).hexdigest(),
            "operational_hashes": _operational_hashes(),
            "account_mode": "ONE_WAY",
            "margin_mode": "ISOLATED",
            "approved_leverage_levels": [2, 3, 4, 5, 6],
            "credential_fingerprint_sha256": hashlib.sha256(
                ("B21.3-DEMO|" + credential.key).encode()
            ).hexdigest(),
            "enabled_utc_ms": now,
            "expires_utc_ms": now + 30 * 86_400_000,
            "mainnet_authenticated": False,
            "real_money": False,
        }
        document["gate_sha256"] = hashlib.sha256(
            canonical_json_bytes(document)).hexdigest()
        _atomic_json(self.path, document)
        return document

    def load(self) -> dict:
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise RuntimeErrorB21("Demo gate absent or unreadable") from exc
        claimed = document.pop("gate_sha256", None)
        actual = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
        credential = CredentialProvider().load()
        credential_fingerprint = hashlib.sha256(
            ("B21.3-DEMO|" + credential.key).encode()
        ).hexdigest()
        if (
            claimed != actual
            or document.get("schema") != GATE_SCHEMA
            or document.get("config_sha256") != CONFIG_SHA256
            or document.get("champion_config_sha256")
            != CHAMPION_CONFIG_SHA256
            or document.get("authorized_host") != DEMO_REST
            or document.get("mainnet_authenticated") is not False
            or document.get("real_money") is not False
            or _binding_hashes(document.get("operational_hashes"))
            != _binding_hashes(_operational_hashes())
            or not (document.get("operational_hashes") or {}).get(
                "git_commit")
            or int(document.get("expires_utc_ms", 0))
            <= time.time_ns() // 1_000_000
            or document.get("account_mode") != "ONE_WAY"
            or document.get("margin_mode") != "ISOLATED"
            or document.get("approved_leverage_levels")
            != [2, 3, 4, 5, 6]
            or document.get("credential_fingerprint_sha256")
            != credential_fingerprint
        ):
            raise RuntimeErrorB21("Demo gate invalid")
        document["gate_sha256"] = claimed
        return document


def independence_check() -> dict:
    package = Path(__file__).resolve().parent
    forbidden_imports = []
    forbidden_runtime_paths = []
    for path in sorted(package.glob("*.py")):
        if path.name == "policy_eval.py":
            # Offline historical development only; never imported by runtime.
            continue
        text = path.read_text(encoding="utf-8")
        for package_name in ("b13" + "bot", "b20" + "bot"):
            for prefix in ("from ", "import "):
                token = prefix + package_name
                if token in text:
                    forbidden_imports.append(f"{path.name}:{token}")
        legacy_root = "\\" + "\\".join(("track_b", "b10"))
        for token in tuple(
                legacy_root + "\\" + name
                for name in ("b13", "b20", "b21")):
            if token.casefold() in text.casefold():
                forbidden_runtime_paths.append(f"{path.name}:{token}")
    return {
        "status": (
            "PASS" if not forbidden_imports
            and not forbidden_runtime_paths else "FAIL"),
        "forbidden_imports": forbidden_imports,
        "forbidden_runtime_paths": forbidden_runtime_paths,
        "legacy_decisions_consumed": 0,
    }


def _mock_execution_checks() -> dict:
    class Rest:
        base_url = DEMO_REST

        def __init__(self):
            self.orders = []
            self.algos = []

        def place_order(self, params):
            self.orders.append(dict(params))
            return {
                "orderId": len(self.orders),
                "status": "NEW",
                "clientOrderId": params["newClientOrderId"],
            }

        def query_order(self, symbol, client_id):
            return {
                "symbol": symbol, "clientOrderId": client_id,
                "status": "NEW"}

        def place_algo(self, params):
            self.algos.append(dict(params))
            return {
                **params,
                "algoId": len(self.algos),
                "algoStatus": "NEW",
            }

        def query_algo(self, *, client_algo_id=None, algo_id=None):
            return next(
                row for row in self.algos
                if row.get("clientAlgoId") == client_algo_id)

        def open_algo_orders(self, symbol=None):
            return list(self.algos)

    from .safety import AccountLease
    with tempfile.TemporaryDirectory() as directory:
        journal = Journal(Path(directory) / "journal.jsonl")
        rest = Rest()
        adapter = DemoAdapter(
            ["BTCUSDT"], journal, rest=rest, now_ms=lambda: 1000)
        adapter.filters["BTCUSDT"] = {
            "LOT_SIZE": {"stepSize": "0.001"},
            "PRICE_FILTER": {"tickSize": "0.10"},
            "MIN_NOTIONAL": {"minNotional": "5"},
        }
        lease = AccountLease(
            lease_id="mock", owner_pid=1,
            issued_ms=1000, expires_ms=2000,
            authenticated_host=DEMO_REST,
            account_reconciled=True, config_sha256=CONFIG_SHA256)
        adapter.ensure_protection(
            lease, intent_id="preflight", symbol="BTCUSDT",
            side="LONG", quantity=0.1, stop_price=95,
            take_profit_price=110)
        fill_first = adapter.fill_delta(
            "mock", {"executedQty": "0.1", "cumQuote": "10"})
        fill_duplicate = adapter.fill_delta(
            "mock", {"executedQty": "0.1", "cumQuote": "10"})
        return {
            "status": "PASS",
            "protective_orders": len(rest.algos),
            "all_reduce_only": all(
                row.get("reduceOnly") is True for row in rest.algos),
            "partial_fill_delta": fill_first["delta_quantity"],
            "duplicate_fill_ignored": fill_duplicate["duplicate"],
        }


def _mock_transactional_recovery_checks() -> dict:
    windows = {
        "before_send": "ORDER_INTENT",
        "after_send_before_ack": "ORDER_SUBMITTED",
        "after_ack": "ACKNOWLEDGED",
        "after_partial_fill": "PARTIALLY_FILLED",
        "after_fill": "FILLED",
        "before_protection": "PROTECTION_PENDING",
        "after_stop": "PROTECTED",
        "after_take_profit": "PROTECTED",
        "during_sibling_cancel": "SIBLING_CANCEL_PENDING",
        "during_exit": "EXIT_PENDING",
        "before_checkpoint": "MANAGED",
        "after_checkpoint": "RECONCILED",
    }
    recovered = {}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for index, (name, target) in enumerate(windows.items()):
            scenario = root / str(index)
            journal = Journal(scenario / "journal.jsonl")
            book = LifecycleBook(journal, now_ms=lambda: 1_000)
            book.create(
                trade_id="trade", symbol="BTCUSDT", side="LONG",
                exchange_event_id=f"{name}-signal")
            path = [
                "DECISION", "ORDER_INTENT", "ORDER_SUBMITTED",
                "ACKNOWLEDGED", "PARTIALLY_FILLED", "FILLED",
                "PROTECTION_PENDING", "PROTECTED", "MANAGED",
            ]
            if target in {"EXIT_PENDING"}:
                path = path[:path.index("PROTECTED") + 1] + [
                    "EXIT_PENDING"]
            elif target in {"SIBLING_CANCEL_PENDING"}:
                path = path[:path.index("PROTECTED") + 1] + [
                    "SIBLING_CANCEL_PENDING"]
            elif target == "RECONCILED":
                path = path[:path.index("PROTECTED") + 1] + [
                    "EXIT_PENDING", "SIBLING_CANCEL_PENDING",
                    "CLOSED", "RECONCILED"]
            else:
                path = path[:path.index(target) + 1]
            for state in path:
                payload = {}
                if state == "ORDER_SUBMITTED":
                    payload = {
                        "normal_client_id": "b21-3-e-recovery",
                        "normal_order_id": 1,
                    }
                elif state == "PARTIALLY_FILLED":
                    payload = {
                        "cumulative_filled_quantity": "0.005",
                        "cumulative_quote": "250",
                        "commission": "0.1",
                    }
                elif state == "FILLED":
                    payload = {
                        "cumulative_filled_quantity": "0.01",
                        "cumulative_quote": "500",
                        "commission": "0.2",
                    }
                elif state == "PROTECTED":
                    payload = {
                        "client_algo_id": "b21-3-as-recovery",
                        "algo_id": 2,
                        "stop_client_algo_id": "b21-3-as-recovery",
                    }
                book.transition(
                    "trade", state,
                    exchange_event_id=f"{name}-{state}",
                    payload=payload)
            checkpoint = Checkpoint(scenario / "checkpoint.json")
            checkpoint.write({
                "journal_sequence": journal.sequence,
                "journal_hash": journal.last_hash,
                "lifecycle": book.snapshot(),
            })
            loaded = checkpoint.load()
            restored = LifecycleBook(journal, now_ms=lambda: 2_000)
            restored.restore(loaded["lifecycle"])
            recovered[name] = (
                restored.records["trade"].state == target
                and Journal(journal.path).hash_at(
                    loaded["journal_sequence"])
                == loaded["journal_hash"]
            )
    return {
        "status": "PASS" if all(recovered.values()) else "FAIL",
        "windows": recovered,
        "window_count": len(recovered),
    }


class Runtime:
    def __init__(self, *, mode="SHADOW", root: Path | None = None,
                 now_ms=None, sleep=None) -> None:
        if mode not in {"SHADOW", "DEMO"}:
            raise RuntimeErrorB21("mode must be SHADOW or DEMO")
        self.mode = mode
        self.root = Path(root or runtime_root())
        self.root.mkdir(parents=True, exist_ok=True)
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)
        self.sleep = sleep or time.sleep
        self.config = load_config()
        self.symbols = tuple(self.config["universe"]["symbols"])
        self.journal = Journal(self.root / "journal.jsonl")
        self.checkpoint = Checkpoint(self.root / "checkpoint.json")
        self.state_path = self.root / "state.json"
        self.gate = DemoGate(self.root / "demo.enable.json")
        self.market = MarketState(
            self.symbols,
            stale_after_ms=int(
                self.config["market"]["stale_after_seconds"] * 1000))
        self.rest = PublicRest(self.symbols)
        self.stream = PublicWebSocket(self.symbols)
        self.champion = FrozenChampion(symbol_order=self.symbols)
        market_config = self.config["market"]
        self.clock = ExchangeClock(
            local_now_ms=self.now_ms,
            maximum_offset_ms=int(
                market_config["maximum_clock_offset_ms"]),
            stale_after_ms=int(
                market_config["clock_stale_seconds"] * 1000))
        self.scheduler = ClosedBarScheduler(
            close_tolerance_ms=int(
                market_config["closed_bar_tolerance_seconds"] * 1000),
            maximum_catchup_slots=int(
                market_config["maximum_catchup_slots"]))
        self.gap_recovery_blocked = False
        self.gap_recovery_state: dict = {}
        self.risk = RiskBook(
            maximum_positions=int(
                self.config["risk"]["maximum_positions"]),
            maximum_symbol_fraction=float(
                self.config["risk"][
                    "maximum_symbol_exposure_fraction"]),
            maximum_open_risk=float(
                self.config["risk"][
                    "maximum_open_risk_fraction"]),
            daily_loss_limit=float(
                self.config["risk"]["daily_loss_limit_fraction"]),
            drawdown_kill=float(
                self.config["risk"]["drawdown_kill_fraction"]),
            maximum_beta=float(
                self.config["risk"]["maximum_absolute_btc_beta"]),
            maximum_es=float(
                self.config["risk"][
                    "maximum_expected_shortfall_fraction"]),
            maximum_correlated_fraction=float(
                RUNTIME_CONTRACT["maximum_correlated_factor_fraction"]))
        self.ttl = PositionTTL(23)
        # Durable holding horizons and the explicit intention resolver.  The
        # replay drives these very same objects, which is what makes the
        # lifecycle comparable transition by transition.
        self.positions = PositionBook(horizons=DEFAULT_HORIZONS)
        self.intents = IntentResolver(
            horizons=DEFAULT_HORIZONS, resize_up_authorized=False)
        self.latest_position_plans: dict = {}
        self.latest_intent: dict = {}
        self.latest_risk_analytics: dict = {}
        self.kill_switch_active = False
        # Safety inputs measured by the runtime and consumed by the resolver.
        # These exist because B21.3.1 declared them in SafetyContext but had
        # nowhere to read them from.
        self.market_data_stale = False
        self.clock_healthy = True
        self.authenticated_stream_healthy: bool | None = None
        self.unknown_symbols: set[str] = set()
        self.protective_coverage_failed: set[str] = set()
        self.de_risk_symbols: set[str] = set()
        #: De-risk demanded by the loss state, kept apart from the set above so
        #: recomputing one can never erase the other.
        self.loss_de_risk_symbols: set[str] = set()
        self.pending_ambiguous_orders: list[dict] = []
        self.intent_blocked_entries = 0
        # LIFECYCLE actions journalled after the last checkpoint, awaiting
        # freshly rebuilt position records.  The journal is the authority.
        self.pending_lifecycle_replay: dict[str, dict] = {}
        # Dos ledgers, no uno con una bandera. El de estrategia rechaza por
        # construccion cualquier material tecnico; el tecnico existe para que el
        # probe SI pueda contabilizarse, en su sitio y sin credito estrategico.
        self.ledger = EconomicLedger(attribution=STRATEGY_ATTRIBUTION)
        self.technical_ledger = EconomicLedger(attribution="TECHNICAL_PROBE")
        self.attribution = AccountAttributionLedger(baseline_equity=0.0)
        self.partial_realizations: list[dict] = []
        #: Identidades ya contabilizadas, para que una realizacion parcial se
        #: cuente EXACTAMENTE una vez pese a reinicios, replay del journal,
        #: respuestas ambiguas o el user stream llegando antes que el REST.
        self.recorded_partials: set[str] = set()
        self.campaign_boundary = None
        self.campaign_boundary_recovery: dict = {}
        self.reconciliation_latch = ReconciliationLatch()
        self.challengers = ChallengerSuite()
        self.drift = DriftDetector()
        self.risk_analytics = PortfolioRiskAnalytics(
            confidence=float(
                self.config["risk"]["expected_shortfall_confidence"]))
        self.adapter: DemoAdapter | None = None
        self.lifecycle = LifecycleBook(
            self.journal, now_ms=self.now_ms)
        self.user_processor = UserEventProcessor(
            self.journal, now_ms=self.now_ms)
        self.auth_stream: AuthenticatedStream | None = None
        self.auth_order_events: dict[str, dict] = {}
        self.auth_algo_events: dict[str, dict] = {}
        self.authenticated_event_history: deque[dict] = deque(
            maxlen=10_000)
        self.owner: AccountOwner | None = None
        self.lease = None
        self.dashboard: DashboardServer | None = None
        self.counters = {
            "cycles": 0, "decisions": 0, "signals": 0,
            "abstentions": 0, "orders": 0, "fills": 0,
            "reconnects": 0, "stale_events": 0, "errors": 0,
            "closed_bar_sync_cycles": 0,
            "decision_cycles": 0,
            "reconciliation_cycles": 0,
            "authenticated_stream_cycles": 0,
            "watchdog_cycles": 0,
        }
        self.last_decision_slot = 0
        self.pending_decision_slot = 0
        self.last_decision_completed_ms = 0
        self.last_clock_sync_attempt_ms = 0
        self.slot_telemetry: dict = {}
        self.universe_state = {
            "configured": list(self.symbols),
            "history_eligible": [],
            "formally_excluded": {},
            "controls": ["BTCUSDT", "ETHUSDT"],
            "status": "NOT_EVALUATED",
        }
        self.operational_state = "DEGRADED_NO_LIVE_DECISION_CYCLE"
        self.last_reconcile_ms = 0
        self.last_supplemental_ms = 0
        self.last_mark_refresh_ms = 0
        self.demo_ready = False
        self.active_symbols: set[str] = set()
        self.execution_eligible_symbols: set[str] | None = None
        self.latest_ranking: list[dict] = []
        self.regime = "UNCLASSIFIED"
        self.latest_drift = {
            "flags": {}, "any_drift": False,
            "live_retuning": False, "automatic_promotion": False}
        self.errors: list[dict] = []
        self.initial_equity: float | None = None
        self.peak_equity: float | None = None
        self.day_start_equity: float | None = None
        self.equity_day: int | None = None
        self.drawdown = 0.0
        self.recovered_auth_generation = 0
        self.account = {
            "equity": None, "positions": 0, "orders": 0,
            "normal_orders": 0, "algo_orders": 0,
            "unknown_positions": 0, "unknown_orders": 0,
            "reconciliation": "NOT_RUN",
            "protective_coverage": "NOT_APPLICABLE",
        }

    @property
    def histories(self) -> dict[str, list[Kline]]:
        return {
            symbol: list(rows)
            for symbol, rows in self.market.klines_15m.items()}

    def _history_path(self) -> Path:
        return self.root / "history-cache.json.gz"

    def _update_universe_state(self) -> dict:
        excluded_expected = set(
            self.config["universe"][
                "formally_excluded_insufficient_history"])
        history_eligible = {
            symbol for symbol, rows in self.market.klines_15m.items()
            if len(rows) >= 2977}
        excluded = {
            symbol: {
                "reason": "INSUFFICIENT_15M_HISTORY",
                "bars": len(self.market.klines_15m[symbol]),
                "formal": symbol in excluded_expected,
            }
            for symbol in self.symbols
            if symbol not in history_eligible
        }
        unexpected = sorted(set(excluded) - excluded_expected)
        controls_ok = {"BTCUSDT", "ETHUSDT"}.issubset(history_eligible)
        expected_count = int(
            self.config["universe"]["expected_history_eligible_count"])
        status = (
            "PASS"
            if controls_ok
            and not unexpected
            and len(history_eligible) >= expected_count
            else "DEGRADED_UNIVERSE_INCOMPLETE")
        self.active_symbols = set(history_eligible)
        self.universe_state = {
            "configured": list(self.symbols),
            "configured_count": len(self.symbols),
            "history_eligible": sorted(history_eligible),
            "history_eligible_count": len(history_eligible),
            "formally_excluded": excluded,
            "unexpected_exclusions": unexpected,
            "controls": ["BTCUSDT", "ETHUSDT"],
            "controls_available": controls_ok,
            "status": status,
        }
        return self.universe_state

    def _apply_execution_universe(self, account: dict) -> dict:
        """Declare the current Demo execution mask without hiding data coverage."""
        exchange_eligible = set(account.get("eligible_symbols") or [])
        execution_eligible = self.active_symbols & exchange_eligible
        execution_excluded = {
            symbol: {
                "reason": "DEMO_EXECUTION_FILTER_UNAVAILABLE",
                "formal": True,
            }
            for symbol in sorted(self.active_symbols - execution_eligible)
        }
        controls_ok = {
            "BTCUSDT", "ETHUSDT"}.issubset(execution_eligible)
        status = (
            "PASS"
            if controls_ok and len(execution_eligible) >= 2
            else "DEGRADED_UNIVERSE_INCOMPLETE")
        self.execution_eligible_symbols = execution_eligible
        self.universe_state = {
            **self.universe_state,
            "data_eligible": sorted(self.active_symbols),
            "data_eligible_count": len(self.active_symbols),
            "execution_eligible": sorted(execution_eligible),
            "execution_eligible_count": len(execution_eligible),
            "execution_formally_excluded": execution_excluded,
            "execution_controls_available": controls_ok,
            "status": status,
        }
        return self.universe_state

    def seed_history(self, *, force=False) -> dict:
        path = self._history_path()
        now = self.now_ms()
        cache_loaded = False
        if path.is_file() and not force:
            try:
                with gzip.open(path, "rt", encoding="utf-8") as handle:
                    document = json.load(handle)
                if (
                    document.get("schema") == HISTORY_SCHEMA
                    and document.get("config_sha256") == CONFIG_SHA256
                    and int(document.get("decision_time_ms", 0)) <= now
                ):
                    for symbol, rows in document["histories"].items():
                        self.market.seed(
                            symbol, [_row_to_kline(row) for row in rows])
                    self.active_symbols = set(document["histories"])
                    cache_loaded = True
            except (OSError, ValueError, KeyError, StateError):
                pass
        if cache_loaded:
            for symbol in sorted(self.active_symbols):
                missing = self.rest.causal_backfill(
                    symbol, "15m", now,
                    bars=int(self.config["market"]["rest_backfill_bars"]))
                self.market.seed(
                    symbol,
                    list(self.market.klines_15m[symbol]) + missing)
            histories = {
                symbol: [
                    _kline_to_row(row)
                    for row in self.market.klines_15m[symbol]
                ]
                for symbol in sorted(self.active_symbols)
            }
            minimum = min(len(rows) for rows in histories.values())
            if minimum < 2977:
                cache_loaded = False
            else:
                gap_symbols = []
                for symbol, rows in self.market.klines_15m.items():
                    if symbol not in self.active_symbols:
                        continue
                    values = list(rows)
                    if any(
                        right.open_time_ms - left.open_time_ms != 900_000
                        for left, right in zip(values, values[1:])
                    ):
                        gap_symbols.append(symbol)
                if gap_symbols:
                    # A laptop may resume after longer than the incremental REST
                    # window.  Appending that tail to an old cache leaves a hole
                    # and formerly caused every supervisor restart to fail in
                    # the same place.  Discard the derived cache view and fetch
                    # one complete recent window instead; the old cache file is
                    # replaced only after the complete window validates.
                    cache_loaded = False
                else:
                    document = {
                        "schema": HISTORY_SCHEMA,
                        "config_sha256": CONFIG_SHA256,
                        "decision_time_ms": now,
                        "histories": histories,
                    }
                    temp = path.with_suffix(".tmp")
                    with gzip.open(temp, "wt", encoding="utf-8") as handle:
                        json.dump(
                            document, handle, sort_keys=True,
                            separators=(",", ":"))
                    os.replace(temp, path)
                    universe = self._update_universe_state()
                    return {
                        "status": "PASS",
                        "source": "OWN_CACHE_PLUS_CAUSAL_BACKFILL",
                        "symbols": len(histories),
                        "minimum_bars": minimum,
                        "backfill_validated": True,
                        "universe": universe,
                    }
        info = self.rest.exchange_info()
        trading = {
            row.get("symbol") for row in info.get("symbols", [])
            if row.get("status") == "TRADING"}
        eligible = [
            symbol for symbol in self.symbols if symbol in trading]
        histories = {}
        for symbol in eligible:
            rows = self.rest.historical_15m(
                symbol, now, bars=3072)
            if len(rows) >= 2977:
                self.market.seed(symbol, rows)
                histories[symbol] = [_kline_to_row(row) for row in rows]
        if "BTCUSDT" not in histories or "ETHUSDT" not in histories:
            raise RuntimeErrorB21("BTC/ETH history warmup unavailable")
        self.active_symbols = set(histories)
        document = {
            "schema": HISTORY_SCHEMA,
            "config_sha256": CONFIG_SHA256,
            "decision_time_ms": now,
            "histories": histories,
        }
        temp = path.with_suffix(".tmp")
        with gzip.open(temp, "wt", encoding="utf-8") as handle:
            json.dump(document, handle, sort_keys=True, separators=(",", ":"))
        os.replace(temp, path)
        universe = self._update_universe_state()
        return {
            "status": "PASS", "source": "BINANCE_PUBLIC_REST",
            "symbols": len(histories),
            "minimum_bars": min(len(rows) for rows in histories.values()),
            "universe": universe,
        }

    def _poll_mark_prices(self) -> dict:
        now = self.now_ms()
        premiums = {
            str(row.get("symbol")): row
            for row in self.rest.premium_indexes()
            if str(row.get("symbol")) in self.active_symbols
        }
        missing = sorted(self.active_symbols - premiums.keys())
        if missing:
            raise RuntimeErrorB21(
                "public premium index missing active symbols: "
                + ",".join(missing))
        for symbol, premium in premiums.items():
            self.market.latest[symbol].update({
                "mark_price": float(premium.get("markPrice", 0)),
                "index_price": float(premium.get("indexPrice", 0)),
                "premium_basis": float(
                    premium.get("lastFundingRate", 0)),
                "funding_rate": float(
                    premium.get("lastFundingRate", 0)),
                "next_funding_time_ms": int(
                    premium.get("nextFundingTime", 0)),
            })
            for feed in (
                "mark_price", "index_price", "funding_rate",
            ):
                self.market.last_feed_ms[(symbol, feed)] = now
        payload = {
            "source": "BINANCE_PUBLIC_REST_PREMIUM_INDEX_ALL",
            "observed_ms": now,
            "symbols": len(premiums),
            "feeds": ["mark_price", "index_price", "funding_rate"],
        }
        self.journal.append(
            "PUBLIC_MARKET", _event_id("mark-refresh", payload),
            now, payload)
        self.last_mark_refresh_ms = now
        return {"status": "PASS", **payload}

    def _poll_supplementals(self) -> dict:
        now = self.now_ms()
        server_time = self.rest.server_time()
        offset = int(server_time - now)
        if abs(offset) > int(
                self.config["market"]["maximum_clock_offset_ms"]):
            raise RuntimeErrorB21("public clock offset outside bound")
        tickers = {
            str(row.get("symbol")): row
            for row in self.rest.ticker_24h()
            if str(row.get("symbol")) in self.active_symbols}
        marks = self._poll_mark_prices()
        open_interest_count = 0
        for symbol in sorted(self.active_symbols):
            interest = self.rest.open_interest(symbol)
            self.market.latest[symbol].update({
                "open_interest": float(
                    interest.get("openInterest", 0)),
                "quote_volume_24h": float(
                    tickers.get(symbol, {}).get("quoteVolume", 0)),
            })
            for feed in (
                "open_interest", "ticker_24h",
            ):
                self.market.last_feed_ms[(symbol, feed)] = now
            open_interest_count += 1
        payload = {
            "source": "BINANCE_PUBLIC_REST",
            "observed_ms": now,
            "clock_offset_ms": offset,
            "ticker_24h_symbols": len(tickers),
            "premium_symbols": marks["symbols"],
            "mark_source": marks["source"],
            "open_interest_symbols": open_interest_count,
            "feeds": [
                "mark_price", "index_price", "premium_basis",
                "funding_rate", "open_interest", "ticker_24h"],
        }
        self.journal.append(
            "PUBLIC_MARKET", _event_id("supplemental", payload),
            now, payload)
        self.last_supplemental_ms = now
        return {"status": "PASS", **payload}

    def _refresh_public_freshness(
            self, *, started_ms: int, timeout_seconds=30.0) -> dict:
        """Refresh the final public-feed observation after slow auth checks.

        This is deliberately not a decision or reconciliation cycle.  It
        proves that both low-latency book data and the one-second mark stream
        are live at the instant the preflight verdict is assembled.
        """
        required_book_symbols = {
            symbol for symbol in ("BTCUSDT", "ETHUSDT")
            if symbol in self.active_symbols
        }
        observed: set[str] = set()
        observed_books: set[str] = set()
        accepted = 0
        deadline = time.monotonic() + max(1.0, float(timeout_seconds))
        self.stream.connect()
        try:
            while time.monotonic() < deadline:
                event = self.stream.receive()
                if event is None or not self.market.apply(event):
                    continue
                accepted += 1
                observed.add(event.kind)
                if event.kind == "book_ticker":
                    observed_books.add(event.symbol)
                self.journal.append(
                    "PUBLIC_MARKET",
                    (
                        f"preflight-final-{started_ms}-{accepted}-"
                        f"{event.event_id}"
                    ),
                    self.now_ms(), {
                        "source": "BINANCE_PUBLIC_WEBSOCKET",
                        "phase": "FINAL_FRESHNESS_REFRESH",
                        "kind": event.kind,
                        "symbol": event.symbol,
                        "event_id": event.event_id,
                    })
                if (
                    required_book_symbols.issubset(observed_books)
                    and self.market.fresh(self.now_ms())
                ):
                    break
        finally:
            self.stream.close()
        completed = self.now_ms()
        mark_fresh_symbols = sorted(
            symbol for symbol in self.active_symbols
            if completed - self.market.last_feed_ms.get(
                (symbol, "mark_price"), 0
            ) <= self.market.stale_after_ms
        )
        all_marks_fresh = (
            bool(self.active_symbols)
            and len(mark_fresh_symbols) == len(self.active_symbols)
        )
        books_fresh = required_book_symbols.issubset(observed_books)
        return {
            "status": (
                "PASS"
                if books_fresh
                and all_marks_fresh
                and self.market.fresh(completed)
                else "FAIL"
            ),
            "accepted_events": accepted,
            "observed_event_kinds": sorted(observed),
            "observed_book_symbols": sorted(observed_books),
            "required_book_symbols": sorted(required_book_symbols),
            "book_source": "BINANCE_PUBLIC_WEBSOCKET",
            "mark_source": "BINANCE_PUBLIC_REST_PREMIUM_INDEX_ALL",
            "mark_fresh_symbols": len(mark_fresh_symbols),
            "mark_required_symbols": len(self.active_symbols),
            "fresh_at_completion": self.market.fresh(completed),
            "completed_ms": completed,
        }

    def _sync_exchange_clock(self, *, force=False) -> dict:
        now = self.now_ms()
        interval_ms = int(
            self.config["market"]["clock_sync_seconds"] * 1000)
        if (
            not force
            and self.clock.healthy(now)
            and now - self.last_clock_sync_attempt_ms < interval_ms
        ):
            return self.clock.snapshot()
        self.last_clock_sync_attempt_ms = now
        try:
            result = self.clock.sync(self.rest.server_time)
        except Exception:
            self.operational_state = "DEGRADED_CLOCK_SYNC"
            self.risk.entries_blocked_reason = "DEGRADED_CLOCK_SYNC"
            if self.adapter:
                self.adapter.entries_blocked_reason = (
                    "DEGRADED_CLOCK_SYNC")
            raise
        if self.adapter and self.adapter.rest:
            self.adapter.rest.set_timestamp_provider(self.now_ms)
            self.adapter.rest.clock_offset_ms = self.clock.offset_ms
        return result

    def _confirm_closed_slot(self, slot_ms: int) -> dict:
        """Confirm one exact closed slot by public REST and update state."""
        slot = int(slot_ms)
        confirmed = []
        rejected = {}
        now = self.now_ms()
        self._poll_mark_prices()
        for symbol in sorted(self.active_symbols):
            series = list(self.market.klines_15m[symbol])
            if (
                not series
                or series[-1].open_time_ms + M15_MS < slot
            ):
                rows = self.rest.causal_backfill(
                    symbol, "15m", slot,
                    bars=int(self.config["market"][
                        "rest_backfill_bars"]))
                self.market.seed(symbol, series + rows)
                series = list(self.market.klines_15m[symbol])
            exact = [
                row for row in series
                if row.open_time_ms + M15_MS == slot
                and row.close_time_ms < slot
                and row.closed]
            if len(exact) != 1:
                rejected[symbol] = "EXACT_CLOSED_BAR_NOT_CONFIRMED"
                continue
            if any(row.close_time_ms >= slot for row in exact):
                rejected[symbol] = "OPEN_OR_FUTURE_BAR"
                continue
            try:
                book = self.rest.book_ticker(symbol)
                bid = float(book.get("bidPrice", 0) or 0)
                ask = float(book.get("askPrice", 0) or 0)
                self.market.latest[symbol].update({
                    "bid_price": bid,
                    "bid_quantity": float(
                        book.get("bidQty", 0) or 0),
                    "ask_price": ask,
                    "ask_quantity": float(
                        book.get("askQty", 0) or 0),
                })
                self.market.last_feed_ms[
                    (symbol, "book_ticker")] = now
            except MarketError:
                rejected[symbol] = "BOOK_TICKER_UNAVAILABLE"
                continue
            confirmed.append(symbol)
        controls_ok = {"BTCUSDT", "ETHUSDT"}.issubset(confirmed)
        expected = int(
            self.config["universe"]["expected_history_eligible_count"])
        status = (
            "PASS"
            if controls_ok
            and len(confirmed) >= expected
            and not (
                set(rejected)
                - set(self.config["universe"][
                    "formally_excluded_insufficient_history"])
            )
            else "DEGRADED_UNIVERSE_INCOMPLETE")
        eligible = self.market.eligible_symbols(slot, now)
        execution_excluded = {}
        if self.execution_eligible_symbols is not None:
            execution_excluded = {
                symbol: "DEMO_EXECUTION_FILTER_UNAVAILABLE"
                for symbol in sorted(
                    eligible - self.execution_eligible_symbols)
            }
            eligible &= self.execution_eligible_symbols
        result = {
            "slot_ms": slot,
            "source": "BINANCE_PUBLIC_REST_EXACT_CLOSED_15M",
            "configured_count": len(self.symbols),
            "history_eligible_count": len(self.active_symbols),
            "confirmed_count": len(confirmed),
            "confirmed_symbols": confirmed,
            "decision_eligible_count": len(eligible),
            "decision_eligible_symbols": sorted(eligible),
            "execution_eligible_count": (
                len(self.execution_eligible_symbols)
                if self.execution_eligible_symbols is not None
                else None),
            "execution_excluded": execution_excluded,
            "rejected": rejected,
            "controls_confirmed": controls_ok,
            "open_bars_used": False,
            "status": status,
        }
        return result

    def _watchdog_operational_state(self) -> str:
        now = self.now_ms()
        if self.gap_recovery_blocked:
            state = "DEGRADED_GAP_RECOVERY"
        elif not self.clock.healthy(now):
            state = "DEGRADED_CLOCK_SYNC"
        elif self.universe_state.get("status") != "PASS":
            state = "DEGRADED_UNIVERSE_INCOMPLETE"
        elif (
            self.counters["closed_bar_sync_cycles"] < 1
            or self.counters["decision_cycles"] < 1
            or self.counters["decisions"] < 1
            or self.last_decision_slot <= 0
            or self.regime == "UNCLASSIFIED"
            or (
                self.counters["abstentions"] < 1
                and self.counters["signals"] < 1
            )
            or (
                self.last_decision_completed_ms > 0
                and now - self.last_decision_completed_ms
                > M15_MS
                + int(self.config["market"][
                    "closed_bar_tolerance_seconds"] * 1000)
                + 120_000
            )
        ):
            state = "DEGRADED_NO_LIVE_DECISION_CYCLE"
        else:
            state = "RUNNING"
        self.operational_state = state
        if state != "RUNNING":
            self.risk.entries_blocked_reason = state
            if self.adapter:
                self.adapter.entries_blocked_reason = state
        elif self.risk.entries_blocked_reason in {
            "DEGRADED_NO_LIVE_DECISION_CYCLE",
            "DEGRADED_UNIVERSE_INCOMPLETE",
            "DEGRADED_CLOCK_SYNC",
            "DEGRADED_GAP_RECOVERY",
        }:
            self.risk.entries_blocked_reason = None
            if self.adapter and self.adapter.entries_blocked_reason in {
                "DEGRADED_NO_LIVE_DECISION_CYCLE",
                "DEGRADED_UNIVERSE_INCOMPLETE",
                "DEGRADED_CLOCK_SYNC",
                "DEGRADED_GAP_RECOVERY",
            }:
                self.adapter.entries_blocked_reason = None
        return state

    def _recover_closed_bar_gap(self, gap: ClosedBarGap) -> bool:
        """Refresh complete history and resume without retroactive orders."""
        plan = gap.plan
        event_id = (
            f"closed-bar-gap-{plan.previous_completed_slot}-"
            f"{plan.latest_closed_slot}")
        try:
            history = self.seed_history(force=True)
            confirmation = self._confirm_closed_slot(
                plan.latest_closed_slot)
            complete = (
                history.get("status") == "PASS"
                and confirmation.get("status") == "PASS"
                and confirmation.get("open_bars_used") is False)
        except (MarketError, RuntimeErrorB21, StateError) as exc:
            history = {
                "status": "FAIL",
                "error_type": type(exc).__name__,
            }
            confirmation = {"status": "FAIL", "open_bars_used": False}
            complete = False
        if not complete:
            self.gap_recovery_blocked = True
            self.gap_recovery_state = {
                **plan.payload(),
                "status": "DEGRADED_GAP_RECOVERY",
                "history": history,
                "closed_bar_confirmation": confirmation,
                "historical_decisions_emitted": 0,
                "open_bars_used": False,
            }
            self.risk.entries_blocked_reason = "DEGRADED_GAP_RECOVERY"
            if self.adapter:
                self.adapter.entries_blocked_reason = (
                    "DEGRADED_GAP_RECOVERY")
            self._journal_once(
                "GATE", f"{event_id}-blocked",
                self.gap_recovery_state)
            self._checkpoint()
            return False
        recovered = self.scheduler.recover_gap(
            plan, verified_complete=True, recovered_ms=self.now_ms())
        self.gap_recovery_blocked = False
        self.gap_recovery_state = {
            **recovered,
            "status": "PASS",
            "history": history,
            "closed_bar_confirmation": confirmation,
            "historical_decisions_emitted": 0,
            "open_bars_used": False,
            "resume_policy": "LATEST_CLOSED_SLOT_ONLY",
        }
        self._journal_once(
            "GATE", f"{event_id}-recovered",
            self.gap_recovery_state)
        self._checkpoint()
        return True

    def _run_due_decisions(self) -> list[dict]:
        self._sync_exchange_clock()
        completed = []
        try:
            due = self.scheduler.due_slots(
                self.clock.exchange_now_ms())
        except ClosedBarGap as gap:
            if not self._recover_closed_bar_gap(gap):
                self._watchdog_operational_state()
                return completed
            due = self.scheduler.due_slots(
                self.clock.exchange_now_ms())
        for slot in due:
            confirmation = self._confirm_closed_slot(slot)
            self.universe_state = {
                **self.universe_state,
                "status": confirmation["status"],
                "last_slot_ms": slot,
                "decision_eligible_count":
                    confirmation["decision_eligible_count"],
                "decision_eligible_symbols":
                    confirmation["decision_eligible_symbols"],
            }
            reservation = self.scheduler.reserve(
                slot, self.now_ms())
            self.pending_decision_slot = slot
            self._checkpoint()
            allow_entries = (
                confirmation["status"] == "PASS"
                and self.clock.healthy())
            decision = self._process_decision(
                slot,
                slot_context=confirmation,
                allow_entries=allow_entries)
            self.scheduler.complete(slot)
            self.pending_decision_slot = 0
            self.last_decision_slot = slot
            self.last_decision_completed_ms = self.now_ms()
            self._watchdog_operational_state()
            self.slot_telemetry = {
                "slot_ms": slot,
                "reservation": asdict(reservation),
                "clock": self.clock.snapshot(),
                "closed_bar_confirmation": confirmation,
                "universe": self.universe_state,
                "regime": decision.regime,
                "ranking": [
                    asdict(row) for row in decision.ranking],
                "signals": [
                    asdict(row) for row in decision.entry_signals],
                "abstained": decision.abstained,
                "abstention_reason": decision.abstention_reason,
                "operational_state": self.operational_state,
                "new_entries_allowed":
                    self.operational_state == "RUNNING",
                "safe_reductions_allowed": True,
            }
            telemetry_id = f"slot-telemetry-{slot}"
            if telemetry_id not in self.journal.event_ids:
                self.journal.append(
                    "REPORT", telemetry_id,
                    self.now_ms(), self.slot_telemetry)
            self._checkpoint()
            completed.append(self.slot_telemetry)
        return completed

    # ---------------------------------------------------- ledgers separados
    def ledger_for(self, symbol: str):
        """El ledger que realmente sostiene esa posición.

        El lifecycle -- protección, resize, salidas, reconciliación -- es común
        a la estrategia y al probe, y debe seguir siéndolo. Lo que no puede
        compartirse es el crédito económico, así que las rutas compartidas
        preguntan aquí en lugar de asumir un único ledger.
        """
        if symbol in self.technical_ledger.open:
            return self.technical_ledger
        return self.ledger

    def ledger_for_trade(self, trade):
        """El ledger que corresponde a la atribución de ese trade."""
        attribution = classify_attribution(
            engine=getattr(trade, "engine", None),
            regime=getattr(trade, "entry_regime", None),
            trade_id=getattr(trade, "trade_id", None),
            decision_id=getattr(trade, "decision_id", None))
        return (self.ledger if attribution == STRATEGY_ATTRIBUTION
                else self.technical_ledger)

    def open_trades(self) -> dict:
        """Todas las posiciones abiertas, sea cual sea su atribución."""
        merged = dict(self.ledger.open)
        merged.update(self.technical_ledger.open)
        return merged

    def all_closed(self) -> list:
        return list(self.ledger.closed) + list(self.technical_ledger.closed)

    def strategy_net_pnl(self) -> float:
        return sum(row.net_pnl for row in self.ledger.closed)

    def technical_net_pnl(self) -> float:
        return sum(row.net_pnl for row in self.technical_ledger.closed)

    def strategy_consecutive_losses(self) -> int:
        """Sólo una pérdida ESTRATÉGICA puede bajar el techo de leverage."""
        losses = 0
        for row in self.ledger.closed:
            losses = losses + 1 if row.net_pnl < 0 else 0
        return losses

    def _observe_reconciliation(self, dual: dict, *, result: dict,
                                now: int) -> dict:
        """Alimenta el contador de PASS y decide si procede desbloquear.

        El desbloqueo exige TODAS las precondiciones, no sólo la racha: si la
        cuenta cuadra pero la estrategia no, o quedan unknowns, o la posición no
        está explicada, o el journal no verifica, no se levanta nada. Y levanta
        únicamente el bloqueo de reconciliación: cualquier otro kill switch
        sobrevive, porque una reconciliación recuperada no dice nada sobre una
        pérdida letal ni sobre una cobertura protectora ausente.
        """
        blocked = self.risk.entries_blocked_reason
        if blocked in RECONCILIATION_LATCH_REASONS and (
                self.reconciliation_latch.latched_reason != blocked):
            self.reconciliation_latch.latch(blocked)
            self._journal_once(
                "GATE", f"reconciliation-latched-{now}", {
                    "reason": blocked, "action": "LATCH",
                    "model_version": RUNTIME_CONTRACT_VERSION,
                })
        observation = self.reconciliation_latch.observe(dual["status"])
        journal_healthy = self.journal.verify()["status"] == "PASS"
        checkpoint_healthy = self.checkpoint.load() is not None
        flat_or_explained = (
            int(result.get("exchange_positions", 0)) == 0
            or not result.get("position_mismatches"))
        preconditions = {
            "consecutive_pass": observation["consecutive_pass"],
            "streak_required": observation["streak_required"],
            "streak_met": observation["consecutive_pass"]
            >= observation["streak_required"],
            "account_attribution_pass":
                dual["account"]["status"] == "PASS",
            "strategy_attribution_pass":
                dual["strategy"]["status"] == "PASS",
            "unattributed_within_tolerance": abs(float(
                dual["account"]["unattributed"] or 0.0)
            ) <= self.attribution.tolerance,
            "zero_unknowns": (
                int(result.get("unknown_positions", 0)) == 0
                and int(result.get("unknown_orders", 0)) == 0),
            "flat_or_fully_explained": flat_or_explained,
            "journal_healthy": journal_healthy,
            "checkpoint_healthy": checkpoint_healthy,
        }
        self.account["reconciliation_unlock"] = preconditions
        may_unlock = all(
            value for key, value in preconditions.items()
            if key not in ("consecutive_pass", "streak_required"))
        latched = self.reconciliation_latch.latched_reason
        if latched and may_unlock and self.reconciliation_latch.clear(
                reason=latched):
            # Sólo el suyo. Se comprueba el motivo vigente antes de tocarlo para
            # no borrar un kill switch distinto que haya llegado después.
            if self.risk.entries_blocked_reason in (
                    RECONCILIATION_LATCH_REASONS):
                self.risk.entries_blocked_reason = None
                if self.adapter:
                    self.adapter.entries_blocked_reason = None
            self._journal_once(
                "GATE", f"reconciliation-unlatched-{now}", {
                    "reason": latched, "action": "UNLATCH",
                    "preconditions": preconditions,
                    "cleared_only": latched,
                    "other_kill_switches_untouched": True,
                    "model_version": RUNTIME_CONTRACT_VERSION,
                })
        elif latched:
            self._journal_once(
                "GATE", f"reconciliation-still-latched-{now}", {
                    "reason": latched, "action": "HOLD",
                    "preconditions": preconditions,
                })
        return preconditions

    def seal_campaign_boundary(self, *, exchange_equity: float,
                               campaign_id: str | None = None,
                               after_probe: str | None = None,
                               probe_net_before: float | None = None,
                               probe_net_source: str | None = None) -> dict:
        """Cierra formalmente la etapa de probes y abre la campaña natural.

        Preserva toda la historia técnica: no borra ni altera las pérdidas del
        exchange. Lo que hace es fijar el baseline en el equity REAL observado
        ahora, de modo que la campaña natural empiece en cero y la pérdida
        técnica anterior quede fuera de ella, atribuida al probe.
        """
        now = self.now_ms()
        campaign_id = campaign_id or f"b21-3-3-campaign-{now}"
        # Lo tecnico de ESTE proceso, y ademas lo declarado desde fuera: la
        # perdida del probe de B21.3.2 vive en el journal historico, no en el
        # ledger de este proceso, asi que sin declararla un cero se leeria como
        # "no hubo perdida tecnica".
        in_process = self.technical_net_pnl()
        probe_net = (
            float(probe_net_before) if probe_net_before is not None
            else in_process)
        self.campaign_boundary = CampaignBoundary.seal(
            campaign_id=campaign_id, exchange_equity=float(exchange_equity),
            now_ms=now, after_probe=after_probe, probe_net_before=probe_net,
            probe_net_source=(
                probe_net_source or "IN_PROCESS_TECHNICAL_LEDGER"))
        # La atribución arranca de cero en el nuevo baseline: los buckets
        # anteriores pertenecen a la etapa de probes, no a la campaña.
        self.attribution = AccountAttributionLedger(
            baseline_equity=float(exchange_equity))
        # La estrategia empieza literalmente en cero, con su propio ledger nuevo.
        self.ledger = EconomicLedger(attribution=STRATEGY_ATTRIBUTION)
        self.ledger.initial_equity = float(exchange_equity)
        self.ledger.current_equity = float(exchange_equity)
        self.ledger.peak_equity = float(exchange_equity)
        self.ledger.day_start_equity = float(exchange_equity)
        payload = {
            **self.campaign_boundary.payload(),
            "technical_net_preserved": probe_net,
            "technical_closed_trades_preserved": len(
                self.technical_ledger.closed),
            "strategy_starts_at_zero": True,
            "history_preserved": True,
            "model_version": RUNTIME_CONTRACT_VERSION,
        }
        self._journal_once(
            "CAMPAIGN_BOUNDARY", f"campaign-boundary-{campaign_id}-{now}",
            payload)
        self._checkpoint()
        return payload

    def strategy_zero_state(self) -> dict:
        """Prueba comprobable de que la estrategia arranca en cero.

        El invariante no negociable de la mision, escrito como una sola
        conjuncion: cero ordenes naturales y cero fills naturales implican cero
        trades estrategicos, cero P&L estrategico y cero perdidas consecutivas.
        Se calcula, no se afirma, y por eso puede comprobarse desde fuera.
        """
        starts_at_zero = (
            int(self.ledger.order_count) == 0
            and int(self.ledger.fill_count) == 0
            and len(self.ledger.closed) == 0
            and abs(self.strategy_net_pnl()) < 1e-12
            and int(self.strategy_consecutive_losses()) == 0)
        return {
            "strategy_starts_at_zero": bool(starts_at_zero),
            # Sinonimos cortos para leer el estado sin conocer el prefijo.
            "closed_trades": len(self.ledger.closed),
            "net_pnl": self.strategy_net_pnl(),
            "consecutive_losses": self.strategy_consecutive_losses(),
            "natural_orders": int(self.ledger.order_count),
            "natural_fills": int(self.ledger.fill_count),
            "strategy_closed_trades": len(self.ledger.closed),
            "strategy_net_pnl": self.strategy_net_pnl(),
            "strategy_expectancy": (
                self.strategy_net_pnl() / len(self.ledger.closed)
                if self.ledger.closed else 0.0),
            "strategy_consecutive_losses":
                self.strategy_consecutive_losses(),
            "strategy_drawdown": 0.0 if not self.ledger.closed else max(
                0.0, (float(self.ledger.peak_equity or 0.0)
                      - float(self.ledger.current_equity or 0.0))
                / max(float(self.ledger.peak_equity or 1.0), 1e-12)),
            "technical_net_preserved": self.technical_net_pnl(),
        }

    def economic_campaign_state(self) -> dict:
        """Estado económico de la campaña, separado del estado de proceso.

        Un proceso vivo con las entradas bloqueadas **no** es una campaña
        profit-seeking activa. B21.3.2 podía anunciar
        ``CAMPAIGN_RUNNING`` mientras el bloqueo de reconciliación seguía
        pegado, lo que es una afirmación falsa sobre lo que el bot puede hacer.
        """
        blocked_reason = self.risk.entries_blocked_reason
        latched = self.reconciliation_latch.latched_reason
        dual = getattr(self, "latest_dual_reconciliation", None)
        dual_pass = bool(dual and dual.get("status") == "PASS")
        boundary = self.campaign_boundary
        reasons = []
        if blocked_reason:
            reasons.append(blocked_reason)
        if latched:
            reasons.append(f"LATCHED:{latched}")
        if boundary is None:
            reasons.append("NO_CAMPAIGN_BOUNDARY")
        if dual is not None and not dual_pass:
            reasons.append("DUAL_RECONCILIATION_FAIL")
        state = "ACTIVE" if not reasons else "BLOCKED"
        economic = [
            reason for reason in reasons if is_economic_block(reason)]
        return {
            "economic_campaign_state": state,
            # Que clase de bloqueo es, para no llamar problema contable a un
            # arranque que todavia no ha completado su primer ciclo.
            "block_kind": (
                None if not reasons
                else "ECONOMIC" if economic else "OPERATIONAL"),
            "economic_block_reasons": economic,
            "new_entries_allowed": state == "ACTIVE",
            "block_reason": reasons[0] if reasons else None,
            "block_reasons": reasons,
            "campaign_id": boundary.campaign_id if boundary else None,
            "baseline_equity": (
                boundary.baseline_equity if boundary else None),
            "dual_reconciliation_status": (
                dual.get("status") if dual else None),
        }

    def _attribute_closed(self, closed, *, reason: str) -> str:
        """Atribuye un cierre al bucket que le corresponde y lo journaliza.

        La atribución se deriva del propio material (engine, régimen,
        identificadores), no de una bandera que alguien deba recordar poner.
        """
        bucket = classify_attribution(
            engine=getattr(closed, "engine", None),
            regime=getattr(closed, "entry_regime", None),
            trade_id=getattr(closed, "trade_id", None),
            decision_id=getattr(closed, "decision_id", None))
        self.attribution.attribute(
            bucket, float(closed.net_pnl), reason=reason,
            reference=getattr(closed, "trade_id", None),
            timestamp_ms=self.now_ms())
        self._journal_once(
            "ATTRIBUTION",
            f"attribution-{getattr(closed, 'trade_id', 'unknown')}-"
            f"{self.now_ms()}", {
                "bucket": bucket,
                "amount": float(closed.net_pnl),
                "reason": reason,
                "trade_id": getattr(closed, "trade_id", None),
                "engine": getattr(closed, "engine", None),
                "entry_regime": getattr(closed, "entry_regime", None),
                "strategy_pnl_credit": bucket == STRATEGY_ATTRIBUTION,
                "model_version": RUNTIME_CONTRACT_VERSION,
            })
        return bucket

    def _own_positions(self) -> dict[str, dict]:
        return {
            symbol: {
                "signed_quantity": (
                    trade.quantity if trade.side == "LONG"
                    else -trade.quantity),
                "first_fill_ms": trade.entry_time_ms,
            }
            for symbol, trade in self.open_trades().items()}

    def _authenticated_reconcile_callback(self) -> None:
        if not self.adapter:
            return
        result = reconcile_account(
            self.adapter.rest, self._own_positions())
        if result["status"] != "PASS":
            self.risk.entries_blocked_reason = (
                "AUTHENTICATED_RECONNECT_RECONCILIATION_FAILURE")
            self.adapter.entries_blocked_reason = (
                "AUTHENTICATED_RECONNECT_RECONCILIATION_FAILURE")
            raise RuntimeErrorB21(
                "authenticated reconnect reconciliation failed")

    def _trade_id_for_order(self, event: dict) -> str | None:
        client_id = (
            event.get("client_order_id")
            or event.get("client_algo_id"))
        for trade_id, record in self.lifecycle.records.items():
            if (
                client_id in record.normal_client_ids
                or client_id in record.algo_client_ids
            ):
                return trade_id
        return None

    def _consume_authenticated(self, maximum=1_000) -> list[dict]:
        if not self.auth_stream:
            return []
        events = self.auth_stream.drain(maximum)
        for event in events:
            self.authenticated_event_history.append(event)
            self.counters["authenticated_stream_cycles"] += 1
            kind = event.get("kind")
            if event.get("domain") == "NORMAL":
                client_id = str(event.get("client_order_id", ""))
                if client_id:
                    self.auth_order_events[client_id] = event
            elif event.get("domain") == "ALGO":
                client_id = str(event.get("client_algo_id", ""))
                if client_id:
                    self.auth_algo_events[client_id] = event
            if kind == "ACCOUNT_CONFIG_CHANGED":
                self.risk.entries_blocked_reason = (
                    "UNEXPECTED_ACCOUNT_CONFIG_CHANGE")
                if self.adapter:
                    self.adapter.entries_blocked_reason = (
                        "UNEXPECTED_ACCOUNT_CONFIG_CHANGE")
            trade_id = self._trade_id_for_order(event)
            if trade_id:
                record = self.lifecycle.records[trade_id]
                if event.get("domain") == "NORMAL":
                    if kind == "ACK" and record.state == "ORDER_SUBMITTED":
                        self.lifecycle.transition(
                            trade_id, "ACKNOWLEDGED",
                            exchange_event_id=event["event_id"],
                            payload={
                                "normal_client_id":
                                    event.get("client_order_id"),
                                "normal_order_id": event.get("order_id"),
                            })
                    elif kind in {"PARTIAL_FILL", "FILLED"} and record.state in {
                        "ORDER_SUBMITTED", "ACKNOWLEDGED",
                        "PARTIALLY_FILLED", "SUBMISSION_UNKNOWN",
                        "PARTIAL_UNKNOWN",
                    }:
                        self.lifecycle.apply_cumulative_fill(
                            trade_id,
                            cumulative_quantity=event[
                                "cumulative_quantity"],
                            cumulative_quote=event["cumulative_quote"],
                            commission=event["commission_cumulative"],
                            realized_pnl=event[
                                "realized_pnl_cumulative"],
                            filled=kind == "FILLED",
                            exchange_event_id=event["event_id"])
                    elif kind == "FILLED" and record.state in {
                        "EXIT_PENDING", "EXIT_UNKNOWN",
                    }:
                        self.lifecycle.transition(
                            trade_id, "CLOSED",
                            exchange_event_id=event["event_id"],
                            payload={
                                "normal_client_id":
                                    event.get("client_order_id"),
                                "normal_order_id": event.get("order_id"),
                                "commission":
                                    event.get("commission_cumulative"),
                                "realized_pnl":
                                    event.get("realized_pnl_cumulative"),
                            })
            if kind == "FUNDING":
                symbols = event.get("symbols") or []
                if len(symbols) == 1 and symbols[0] in self.open_trades():
                    self.open_trades()[symbols[0]].funding += -float(
                        event.get("amount", 0))
            if (
                kind == "POSITION_CHANGED"
                and abs(float(event.get("quantity", 0))) <= 1e-12
                and event.get("symbol") in self.open_trades()
            ):
                self._finalize_exchange_protective_close(
                    str(event["symbol"]), event)
        return events

    def booked_fill_identities(self) -> set:
        """Fills del exchange ya contabilizados en una realizacion parcial.

        El cierre final tiene que excluirlos. Sin esto sumaba TODOS los fills
        del lado de salida desde la entrada -- incluida la reduccion reduceOnly
        -- y cerraba el tramo remanente a un precio promediado con el de la
        reduccion: un precio al que nadie opero nunca. Las comisiones ya estaban
        aisladas por fees_booked; al precio le faltaba el mismo cuidado.
        """
        identities = set()
        for row in self.partial_realizations:
            for key in ("order_id", "client_order_id"):
                value = str(row.get(key) or "")
                if value:
                    identities.add(value)
        return identities

    def _finalize_exchange_protective_close(
            self, symbol: str, event: dict) -> None:
        if not self.adapter or not self.lease:
            return
        trade = self.open_trades()[symbol]
        positions = [
            row for row in self.adapter.rest.positions()
            if row.get("symbol") == symbol
            and abs(float(row.get("positionAmt", 0))) > 1e-12
        ]
        if positions:
            return
        record = self.lifecycle.records.get(trade.trade_id)
        if record and record.state in {"PROTECTED", "MANAGED"}:
            self.lifecycle.transition(
                trade.trade_id, "SIBLING_CANCEL_PENDING",
                exchange_event_id=event["event_id"])
        for row in self.adapter.rest.open_algo_orders(symbol):
            client_id = str(row.get("clientAlgoId", ""))
            if client_id.startswith("b21-3-"):
                self.adapter.cancel_owned_algo(
                    self.lease, client_algo_id_value=client_id)
        trades = self.adapter.rest.user_trades(
            symbol, trade.entry_time_ms)
        exit_side = "SELL" if trade.side == "LONG" else "BUY"
        booked = self.booked_fill_identities()
        exits = [
            row for row in trades
            if row.get("side") == exit_side
            and float(row.get("qty", 0)) > 0
            and str(row.get("orderId") or "") not in booked
            and str(row.get("clientOrderId") or "") not in booked
        ]
        quantity = sum(float(row.get("qty", 0)) for row in exits)
        if quantity <= 0:
            self.risk.entries_blocked_reason = (
                "PROTECTIVE_EXIT_ECONOMICS_UNRESOLVED")
            return
        exit_price = sum(
            float(row.get("price", 0)) * float(row.get("qty", 0))
            for row in exits) / quantity
        all_fees = sum(
            abs(float(row.get("commission", 0))) for row in trades)
        # Las comisiones ya incluidas en una realizacion parcial NO se vuelven a
        # cobrar aqui: sin este descuento la comision del resize entraba dos
        # veces y rompia la identidad parcial + final = total.
        exit_fees = max(
            0.0, all_fees - trade.fees - float(
                getattr(trade, "fees_booked", 0.0)))
        funding_total = self.adapter.funding_cost(
            symbol, trade.entry_time_ms, self.now_ms())
        funding_delta = funding_total - trade.funding
        now = self.now_ms()
        # Cierra en el ledger que sostiene la posicion y atribuye el resultado:
        # un cierre por algo protector puede ser de la estrategia o del probe, y
        # cargarlo siempre a la estrategia fue justo el defecto de B21.3.2.
        closed = self.ledger_for(symbol).close_trade(
            symbol, exit_time_ms=now, exit_price=exit_price,
            exit_regime=self.regime,
            exit_reason="EXCHANGE_PROTECTIVE_ALGO",
            fees=exit_fees, funding=funding_delta,
            slippage=0.0)
        self._attribute_closed(closed, reason="cierre por algo protector")
        self.risk.positions.pop(symbol, None)
        if record and record.state == "SIBLING_CANCEL_PENDING":
            self.lifecycle.transition(
                trade.trade_id, "CLOSED",
                exchange_event_id=f"{event['event_id']}-closed")
            self.lifecycle.transition(
                trade.trade_id, "RECONCILED",
                exchange_event_id=f"{event['event_id']}-reconciled")
        self.journal.append(
            "ACCOUNTING", f"protective-close-{closed.trade_id}-{now}",
            now, asdict(closed))
        self._checkpoint()

    def _wait_order_event(self, client_id: str, *,
                          timeout_seconds=8.0) -> dict | None:
        deadline = time.monotonic() + float(timeout_seconds)
        while time.monotonic() < deadline:
            self._consume_authenticated()
            event = self.auth_order_events.get(client_id)
            if event and event.get("kind") in {
                "PARTIAL_FILL", "FILLED", "CANCELED",
                "EXPIRED", "REJECTED",
            }:
                return event
            self.sleep(0.05)
        return self.auth_order_events.get(client_id)

    def preflight(self, *, cycles=10, force_history=False) -> dict:
        started = self.now_ms()
        required_cycles = max(10, int(cycles))
        history = self.seed_history(force=force_history)
        supplementals = self._poll_supplementals()
        self.stream.connect()
        market_events = 0
        observed = []
        try:
            while market_events < required_cycles:
                event = self.stream.receive()
                if event is None:
                    continue
                accepted = self.market.apply(event)
                if not accepted:
                    continue
                market_events += 1
                observed.append(event.kind)
                self.journal.append(
                    "PUBLIC_MARKET",
                    f"preflight-{started}-{market_events}-{event.event_id}",
                    self.now_ms(), {
                        "source": "BINANCE_PUBLIC_WEBSOCKET",
                        "kind": event.kind, "symbol": event.symbol,
                        "event_id": event.event_id})
            self.stream.reconnect(0)
            reconnect_event = None
            for _ in range(50):
                reconnect_event = self.stream.receive()
                if reconnect_event is not None:
                    break
            reconnect_pass = reconnect_event is not None
        finally:
            self.stream.close()

        common_slots = sorted({
            row.open_time_ms + 900_000
            for rows in self.market.klines_15m.values()
            for row in list(rows)[-required_cycles:]
        })
        latest_slots = common_slots[-required_cycles:]
        replay = FrozenChampion(symbol_order=self.symbols)
        decisions = []
        closed_bar_sync_cycles = 0
        for slot in latest_slots:
            replay_histories = {
                symbol: [
                    row for row in rows
                    if row.open_time_ms + 900_000 <= slot
                ]
                for symbol, rows in self.histories.items()
            }
            eligible = {
                symbol for symbol, rows in replay_histories.items()
                if len(rows) >= 2977
                and rows[-1].open_time_ms + 900_000 == slot
            }
            if len(eligible) < 2:
                continue
            closed_bar_sync_cycles += 1
            decision = replay.evaluate(
                replay_histories, self.market.latest, slot,
                eligible_symbols=eligible)
            decisions.append(decision)
            self.journal.append(
                "DECISION",
                f"preflight-{started}-{decision.decision_id}",
                self.now_ms(), decision.payload())
        decision = decisions[-1]
        checkpoint_state = {
            "preflight_marker": started,
            "journal_sequence": self.journal.sequence,
            "journal_hash": self.journal.last_hash,
            "decision_id": decision.decision_id,
            "champion": replay.snapshot(),
            "ledger": self.ledger.snapshot(),
            "lifecycle": self.lifecycle.snapshot(),
            "authenticated_stream": self.user_processor.snapshot(),
            "positions": {},
        }
        self.checkpoint.write(checkpoint_state)
        recovered = self.checkpoint.load()
        journal_recovery = Journal(self.journal.path).verify()
        independence = independence_check()
        execution_mock = _mock_execution_checks()
        recovery_mock = _mock_transactional_recovery_checks()
        adapter = DemoAdapter(
            self.symbols, self.journal, now_ms=self.now_ms)
        account = adapter.preflight({})
        execution_state = self._apply_execution_universe(account)
        execution_universe = {
            "status": execution_state["status"],
            "data_eligible_count":
                execution_state["data_eligible_count"],
            "data_eligible_symbols":
                execution_state["data_eligible"],
            "execution_eligible_count":
                execution_state["execution_eligible_count"],
            "execution_eligible_symbols":
                execution_state["execution_eligible"],
            "execution_formally_excluded":
                execution_state["execution_formally_excluded"],
            "controls_available":
                execution_state["execution_controls_available"],
        }
        reconciliation_results = [account["reconciliation"]]
        for _ in range(required_cycles - 1):
            reconciliation_results.append(
                reconcile_account(adapter.rest, {}))

        preflight_processor = UserEventProcessor(
            self.journal, now_ms=self.now_ms)
        auth_reconciliations = []

        def auth_reconcile():
            value = reconcile_account(adapter.rest, {})
            auth_reconciliations.append(value)
            if value["status"] != "PASS":
                raise RuntimeErrorB21(
                    "preflight authenticated reconciliation failed")

        authenticated = AuthenticatedStream(
            adapter.rest, preflight_processor,
            reconcile_callback=auth_reconcile)
        authenticated_cycles = 0
        authenticated_reconnect = False
        try:
            authenticated.connect()
            for _ in range(required_cycles):
                authenticated.poll_once()
                authenticated_cycles += 1
            authenticated.reconnect(0)
            authenticated_reconnect = (
                authenticated.health()["connected"]
                and authenticated.reconciliations >= 1)
        finally:
            authenticated.close_connection()

        owner = AccountOwner(
            self.root / "account.lock",
            self.root / "account.lease.json",
            now_ms=self.now_ms)
        conflicts = owner.conflicts()
        ownership = False
        if not conflicts and account["status"] == "PASS":
            acquired = owner.acquire(account["reconciliation"])
            acquired.assert_valid(self.now_ms())
            owner.release()
            ownership = True

        # Account-mode configuration and authenticated reconciliation can take
        # longer than the market staleness bound on a first Demo run.  Refresh
        # both REST supplementals and the two required websocket feeds before
        # calculating the final verdict; these observations are not counted as
        # economic/decision cycles.
        supplementals = self._poll_supplementals()
        final_public_refresh = self._refresh_public_freshness(
            started_ms=started)

        stale_probe = MarketState(["BTCUSDT"], stale_after_ms=1)
        stale_guard = (
            not stale_probe.fresh(self.now_ms())
            and not stale_probe.fresh(self.now_ms() + 10))
        forced_flat = self.ttl.forced_flat(
            1000, 1000 + 23 * 3_600_000)
        parity_path = (
            Path(__file__).resolve().parents[1]
            / "docs/gates/b21_3/evidence/"
            "B21_3_CHAMPION_PARITY_2026-07-25.json")
        parity = json.loads(parity_path.read_text(encoding="utf-8"))
        live_slot_path = (
            self.root / "evidence" / "real-slot-preflight.json")
        try:
            live_slots = json.loads(
                live_slot_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            live_slots = {}
        live_slot_checks = live_slots.get("checks") or {}
        checks = {
            "market_events_observed": market_events >= required_cycles,
            "closed_bar_sync_cycles":
                closed_bar_sync_cycles >= required_cycles,
            "decision_cycles": len(decisions) >= required_cycles,
            "reconciliation_cycles": (
                len(reconciliation_results) >= required_cycles
                and all(
                    row["status"] == "PASS"
                    for row in reconciliation_results)),
            "authenticated_stream_cycles":
                authenticated_cycles >= required_cycles,
            "authenticated_stream_reconnect": authenticated_reconnect,
            "public_data_fresh": (
                final_public_refresh["status"] == "PASS"
                and self.market.fresh(self.now_ms())),
            "public_rest_direct": history["source"] in {
                "BINANCE_PUBLIC_REST",
                "OWN_CACHE_PLUS_CAUSAL_BACKFILL"},
            "public_websocket_direct": bool(observed),
            "server_clock_offset_applied": account["checks"]["clock"],
            "required_supplemental_feeds": (
                supplementals["premium_symbols"] == history["symbols"]
                and supplementals["open_interest_symbols"]
                == history["symbols"]
                and supplementals["ticker_24h_symbols"] >= 2),
            "history_warmup": history["minimum_bars"] >= 2977,
            "btc_eth_permanent": (
                len(self.market.klines_15m["BTCUSDT"]) >= 2977
                and len(self.market.klines_15m["ETHUSDT"]) >= 2977),
            "journal_chain": journal_recovery["status"] == "PASS",
            "checkpoint_recovery": (
                recovered and recovered.get("preflight_marker") == started),
            "public_controlled_reconnect": reconnect_pass,
            "stale_guard": stale_guard,
            "forced_flat": forced_flat,
            "protective_orders_mock": (
                execution_mock["status"] == "PASS"
                and execution_mock["all_reduce_only"]),
            "exact_once_mock": execution_mock["duplicate_fill_ignored"],
            "transactional_recovery_mock": (
                recovery_mock["status"] == "PASS"
                and recovery_mock["window_count"] >= 12),
            "champion_hash": (
                self.config["operational_policy"][
                    "selection_evidence_sha256"]
                == CHAMPION_CONFIG_SHA256),
            "champion_parity": (
                parity["status"] == "PASS"
                and parity["decision_differences"] == 0),
            "operational_policy_frozen": (
                self.config["operational_policy"]["selected_candidate"]
                == "C2_LARGER_TOP_K"
                and self.config["operational_policy"]["frozen"] is True),
            "signal_cap_three": len(decision.entry_signals) <= 3,
            "legacy_independence": independence["status"] == "PASS",
            "demo_account": account["status"] == "PASS",
            "demo_host_exact": account["host"] == DEMO_REST,
            "mainnet_authenticated_blocked": (
                account["mainnet_authenticated_blocked"] is True),
            "account_flat": (
                account["reconciliation"]["exchange_positions"] == 0),
            "normal_orders_zero": (
                account["reconciliation"]["normal_open_orders"] == 0),
            "algo_orders_zero": (
                account["reconciliation"]["algo_open_orders"] == 0),
            "zero_unknowns": (
                account["reconciliation"]["unknown_orders"] == 0
                and account["reconciliation"]["unknown_positions"] == 0),
            "reconciliation": (
                account["reconciliation"]["status"] == "PASS"),
            "isolated_margin_and_leverage": (
                account["checks"]["symbol_configuration"]),
            "execution_universe_declared": (
                execution_universe["status"] == "PASS"
                and execution_universe["controls_available"]
                and execution_universe["execution_eligible_count"] >= 2
                and set(
                    execution_universe[
                        "execution_eligible_symbols"]
                ).issubset(set(
                    execution_universe["data_eligible_symbols"]))
                and set(
                    execution_universe[
                        "execution_formally_excluded"]
                ).issubset(set(
                    execution_universe["data_eligible_symbols"]))),
            "gate_code_material_available": all(
                value and value != "UNAVAILABLE"
                for value in _operational_hashes().values()),
            "exclusive_account_ownership": ownership,
            "real_slot_preflight": (
                live_slots.get("schema") == PREFLIGHT_LIVE_SCHEMA
                and live_slots.get("status") == "PASS"
                and live_slots.get("config_sha256") == CONFIG_SHA256
                and live_slots.get("champion_sha256")
                == CHAMPION_CONFIG_SHA256
                and live_slots.get("selected_candidate")
                == self.config["operational_policy"][
                    "selected_candidate"]
                and live_slots.get(
                    "preflight_decisions_count_as_live") is False
                and live_slot_checks
                and all(live_slot_checks.values())),
        }
        result = {
            "schema": "b21-3-preflight-v1",
            "status": "PASS" if all(checks.values()) else "FAIL",
            "started_ms": started,
            "completed_ms": self.now_ms(),
            "checks": checks,
            "cycle_counts": {
                "market_events": market_events,
                "closed_bar_sync_cycles": closed_bar_sync_cycles,
                "decision_cycles": len(decisions),
                "reconciliation_cycles": len(
                    reconciliation_results),
                "authenticated_stream_cycles":
                    authenticated_cycles,
                "watchdog_cycles": required_cycles,
            },
            "observed_event_kinds": sorted(set(observed)),
            "final_public_refresh": final_public_refresh,
            "history": history,
            "supplementals": supplementals,
            "decision": decision.payload(),
            "decision_cycle_ids": [
                row.decision_id for row in decisions],
            "journal": journal_recovery,
            "checkpoint_recovery": bool(recovered),
            "public_controlled_reconnect": reconnect_pass,
            "authenticated_stream": authenticated.health(),
            "authenticated_reconnect_reconciliations":
                auth_reconciliations,
            "independence": independence,
            "execution_mock": execution_mock,
            "transactional_recovery_mock": recovery_mock,
            "account": account,
            "execution_universe": execution_universe,
            "account_conflicts": conflicts,
            "operational_hashes": _operational_hashes(),
            "champion_parity": parity,
            "real_slot_preflight": live_slots,
            "demo_transmission_enabled": False,
            "orders_sent": 0,
            "profitable_strategy_demonstrated": False,
        }
        evidence = self.root / "evidence" / "preflight.json"
        if result["status"] == "PASS":
            result["demo_transmission_enabled"] = True
            self.gate.write(result)
        _atomic_json(evidence, result)
        _atomic_json(
            self.root / "evidence" / (
                f"preflight-{started}-"
                f"{result['status'].lower()}.json"
            ),
            result)
        return result

    def observe_real_slot_preflight(
            self, *, required_consecutive=3,
            required_after_restart=1,
            restart_phase=False) -> dict:
        """Observe future real slots without mutating live decision counters."""
        required = max(3, int(required_consecutive))
        after_restart = max(1, int(required_after_restart))
        evidence_path = (
            self.root / "evidence" / "real-slot-preflight.json")
        existing = {}
        if restart_phase:
            try:
                existing = json.loads(
                    evidence_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError) as exc:
                raise RuntimeErrorB21(
                    "real-slot restart handoff is unreadable") from exc
            if (
                existing.get("status") != "RESTART_HANDOFF"
                or existing.get("config_sha256") != CONFIG_SHA256
                or existing.get("champion_sha256")
                != CHAMPION_CONFIG_SHA256
                or existing.get("selected_candidate")
                != self.config["operational_policy"][
                    "selected_candidate"]
            ):
                raise RuntimeErrorB21(
                    "real-slot restart handoff is invalid")
        started = int(
            existing.get("started_ms", self.now_ms()))
        history = self.seed_history()
        self._sync_exchange_clock(force=True)
        observations = list(existing.get("observations") or [])
        if restart_phase:
            before_slots = [
                int(row["slot_ms"]) for row in observations
                if row.get("phase") == "BEFORE_RESTART"]
            if (
                len(before_slots) < required
                or not consecutive_slots(before_slots)
            ):
                raise RuntimeErrorB21(
                    "real-slot restart handoff lacks consecutive slots")
            anchor = int(existing["anchor_slot_ms"])
            self.scheduler.last_completed_slot = before_slots[-1]
        else:
            anchor = self.scheduler.latest_closed_slot(
                self.clock.exchange_now_ms())
            self.scheduler.last_completed_slot = anchor

        def observe(runtime, count, phase):
            while len([
                    row for row in observations
                    if row["phase"] == phase]) < count:
                runtime._sync_exchange_clock()
                due = runtime.scheduler.due_slots(
                    runtime.clock.exchange_now_ms())
                if not due:
                    wait_ms = (
                        runtime.scheduler.last_completed_slot
                        + M15_MS
                        + runtime.scheduler.close_tolerance_ms
                        - runtime.clock.exchange_now_ms())
                    progress = {
                        "schema": PREFLIGHT_LIVE_SCHEMA,
                        "status": "OBSERVING_REAL_SLOTS",
                        "started_ms": started,
                        "phase": phase,
                        "anchor_slot_ms": anchor,
                        "required_consecutive": required,
                        "required_after_restart": after_restart,
                        "config_sha256": CONFIG_SHA256,
                        "champion_sha256": CHAMPION_CONFIG_SHA256,
                        "selected_candidate":
                            runtime.config["operational_policy"][
                                "selected_candidate"],
                        "observations": observations,
                        "next_slot_wait_ms": max(0, wait_ms),
                        "preflight_decisions_count_as_live": False,
                    }
                    _atomic_json(evidence_path, progress)
                    self.sleep(min(30.0, max(1.0, wait_ms / 1000)))
                    continue
                slot = due[0]
                confirmation = runtime._confirm_closed_slot(slot)
                eligible = set(
                    confirmation["decision_eligible_symbols"])
                decision = runtime.champion.evaluate(
                    runtime.histories, runtime.market.latest, slot,
                    eligible_symbols=eligible)
                observations.append({
                    "phase": phase,
                    "process_id": os.getpid(),
                    "slot_ms": slot,
                    "observed_ms": runtime.now_ms(),
                    "decision_id": decision.decision_id,
                    "config_sha256": CONFIG_SHA256,
                    "champion_sha256": CHAMPION_CONFIG_SHA256,
                    "selected_candidate":
                        runtime.config["operational_policy"][
                            "selected_candidate"],
                    "decision_id_has_preflight_prefix":
                        decision.decision_id.startswith("preflight"),
                    "closed_bar_confirmation": confirmation,
                    "regime": decision.regime,
                    "ranking_count": len(decision.ranking),
                    "signal_count": len(decision.entry_signals),
                    "abstained": decision.abstained,
                    "open_bars_used": False,
                })
                runtime.scheduler.pending_slot = slot
                runtime.scheduler.complete(slot)
                _atomic_json(evidence_path, {
                    "schema": PREFLIGHT_LIVE_SCHEMA,
                    "status": "OBSERVING_REAL_SLOTS",
                    "started_ms": started,
                    "phase": phase,
                    "required_consecutive": required,
                    "required_after_restart": after_restart,
                    "config_sha256": CONFIG_SHA256,
                    "champion_sha256": CHAMPION_CONFIG_SHA256,
                    "selected_candidate":
                        runtime.config["operational_policy"][
                            "selected_candidate"],
                    "observations": observations,
                    "preflight_decisions_count_as_live": False,
                })

        if not restart_phase:
            observe(self, required, "BEFORE_RESTART")
            handoff = {
                "schema": PREFLIGHT_LIVE_SCHEMA,
                "status": "RESTART_HANDOFF",
                "started_ms": started,
                "phase": "PROCESS_RESTART",
                "anchor_slot_ms": anchor,
                "required_consecutive": required,
                "required_after_restart": after_restart,
                "config_sha256": CONFIG_SHA256,
                "champion_sha256": CHAMPION_CONFIG_SHA256,
                "selected_candidate":
                    self.config["operational_policy"][
                        "selected_candidate"],
                "before_restart_process_id": os.getpid(),
                "observations": observations,
                "preflight_decisions_count_as_live": False,
            }
            _atomic_json(evidence_path, handoff)
            completed = subprocess.run(
                [
                    sys.executable, "-m", "b21_3bot.cli",
                    "observe-real-slots-after-restart",
                    "--consecutive", str(required),
                    "--after-restart", str(after_restart),
                ],
                cwd=Path(__file__).resolve().parents[1],
                check=False, capture_output=True, text=True,
                timeout=max(1_200, after_restart * 1_200))
            if completed.returncode != 0:
                failure = {
                    **handoff,
                    "status": "FAIL",
                    "completed_ms": self.now_ms(),
                    "restart_child_returncode":
                        completed.returncode,
                    "restart_child_error": (
                        completed.stderr[-500:]
                        if completed.stderr else None),
                    "mainnet_authenticated": False,
                    "real_money": False,
                }
                _atomic_json(evidence_path, failure)
                return failure
            try:
                return json.loads(
                    evidence_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError) as exc:
                raise RuntimeErrorB21(
                    "real-slot restart result is unreadable") from exc
        observe(self, after_restart, "AFTER_RESTART")
        before = [
            row["slot_ms"] for row in observations
            if row["phase"] == "BEFORE_RESTART"]
        after = [
            row["slot_ms"] for row in observations
            if row["phase"] == "AFTER_RESTART"]
        checks = {
            "three_consecutive_real_slots":
                len(before) >= required
                and consecutive_slots(before),
            "restart_observed": (
                bool(after)
                and all(
                    row["process_id"]
                    != int(existing["before_restart_process_id"])
                    for row in observations
                    if row["phase"] == "AFTER_RESTART")),
            "first_post_restart_is_next_slot": (
                bool(after)
                and after[0] - before[-1] == M15_MS),
            "all_rest_confirmed": all(
                row["closed_bar_confirmation"]["status"] == "PASS"
                for row in observations),
            "no_open_bars": all(
                row["open_bars_used"] is False
                for row in observations),
            "no_preflight_event_ids": all(
                row["decision_id_has_preflight_prefix"] is False
                for row in observations),
            "frozen_material_matches": all(
                row["config_sha256"] == CONFIG_SHA256
                and row["champion_sha256"]
                == CHAMPION_CONFIG_SHA256
                and row["selected_candidate"]
                == self.config["operational_policy"][
                    "selected_candidate"]
                for row in observations),
            "not_live_counters": True,
        }
        result = {
            "schema": PREFLIGHT_LIVE_SCHEMA,
            "status": "PASS" if all(checks.values()) else "FAIL",
            "started_ms": started,
            "completed_ms": self.now_ms(),
            "history": history,
            "checks": checks,
            "required_consecutive": required,
            "required_after_restart": after_restart,
            "config_sha256": CONFIG_SHA256,
            "champion_sha256": CHAMPION_CONFIG_SHA256,
            "selected_candidate":
                self.config["operational_policy"][
                    "selected_candidate"],
            "restart_boundary": {
                "before_last_slot_ms": before[-1],
                "after_first_slot_ms": after[0] if after else None,
                "before_process_id":
                    int(existing["before_restart_process_id"]),
                "after_process_id": next(
                    (
                        row["process_id"] for row in observations
                        if row["phase"] == "AFTER_RESTART"
                    ),
                    None),
                "process_restart_verified": checks[
                    "restart_observed"],
            },
            "observations": observations,
            "preflight_decisions_count_as_live": False,
            "live_counter_delta": {
                "closed_bar_sync_cycles": 0,
                "decision_cycles": 0,
                "decisions": 0,
                "abstentions": 0,
                "signals": 0,
            },
            "profitable_strategy_demonstrated": False,
            "mainnet_authenticated": False,
            "real_money": False,
        }
        _atomic_json(evidence_path, result)
        return result

    def _recover_campaign_boundary_from_journal(
            self, records: list[dict], *,
            checkpoint_sequence: int | None) -> None:
        """Make the journal authoritative for the campaign boundary.

        A checkpoint is an acceleration structure.  Deleting it, or restoring
        one written immediately before the boundary, must not erase the
        campaign ID and baseline that the append-only journal already sealed.
        """
        boundaries = [
            record for record in records
            if record.get("kind") == "CAMPAIGN_BOUNDARY"]
        if not boundaries:
            return
        source = boundaries[-1]
        payload = dict(source.get("payload") or {})
        recovered = CampaignBoundary.restore(payload)
        if (
            recovered is None
            or not recovered.campaign_id
            or recovered.baseline_equity <= 0
            or recovered.sealed_at_ms <= 0
            or recovered.natural_only is not True
        ):
            raise RuntimeErrorB21(
                "journal campaign boundary is incomplete")
        source_sequence = int(source.get("sequence", 0))
        current = (
            self.campaign_boundary.snapshot()
            if self.campaign_boundary else None)
        expected = recovered.snapshot()
        reset_economics = (
            checkpoint_sequence is None
            or source_sequence > int(checkpoint_sequence))
        if current != expected:
            if reset_economics and self.open_trades():
                raise RuntimeErrorB21(
                    "campaign boundary after checkpoint is not flat")
            self.campaign_boundary = recovered
            if reset_economics:
                self.attribution = AccountAttributionLedger(
                    baseline_equity=recovered.baseline_equity)
                self.ledger = EconomicLedger(
                    attribution=STRATEGY_ATTRIBUTION)
                self.ledger.initial_equity = recovered.baseline_equity
                self.ledger.current_equity = recovered.baseline_equity
                self.ledger.peak_equity = recovered.baseline_equity
                self.ledger.day_start_equity = recovered.baseline_equity
        self.campaign_boundary_recovery = {
            "status": "PASS",
            "source": "JOURNAL",
            "source_sequence": source_sequence,
            "source_record_hash": source.get("record_hash"),
            "campaign_id": recovered.campaign_id,
            "baseline_equity": recovered.baseline_equity,
            "checkpoint_sequence": checkpoint_sequence,
            "checkpoint_matched": current == expected,
            "economics_reset_at_boundary": reset_economics,
        }

    def _restore_checkpoint(self, checkpoint: dict | None) -> None:
        if not checkpoint:
            records = self.journal.records()
            self._recover_campaign_boundary_from_journal(
                records, checkpoint_sequence=None)
            self._replay_runtime_records(records)
            self.lifecycle.replay(records)
            self._replay_partial_realizations(records)
            return
        checkpoint_sequence = int(
            checkpoint.get("journal_sequence", self.journal.sequence))
        checkpoint_hash = str(
            checkpoint.get("journal_hash", self.journal.last_hash))
        if (
            checkpoint_sequence > self.journal.sequence
            or self.journal.hash_at(checkpoint_sequence)
            != checkpoint_hash
        ):
            raise RuntimeErrorB21(
                "checkpoint is not anchored to journal chain")
        stored_hashes = checkpoint.get("operational_hashes")
        if stored_hashes and (
                _binding_hashes(stored_hashes)
                != _binding_hashes(_operational_hashes())):
            # The checkpoint was written by DIFFERENT CODE, which may have meant
            # something else by the same fields, so it is not reused.  It is not
            # deleted either: it is preserved beside the journal and the state is
            # rebuilt from the journal, which this contract declares to be the
            # durable authority.  Raising instead would turn every code upgrade
            # with state on disk into a supervisor crash loop.
            #
            # Only CODE identity is compared. Comparing the whole dict included
            # git_commit, so committing a document -- which cannot change a byte
            # of executed code -- made the checkpoint unresumable. That is how a
            # real Demo position ended up orphaned during the hold probe.
            superseded = self.checkpoint.path.with_name(
                f"{self.checkpoint.path.stem}"
                f".superseded-{self.journal.sequence}.json")
            try:
                if not superseded.exists():
                    superseded.write_bytes(self.checkpoint.path.read_bytes())
            except OSError:
                pass
            self._journal_once(
                "RISK", f"checkpoint-superseded-{self.journal.sequence}", {
                    "reason": "OPERATIONAL_MATERIAL_CHANGED",
                    "preserved_as": superseded.name,
                    "stored": _binding_hashes(stored_hashes),
                    "current": _binding_hashes(_operational_hashes()),
                    "state_source": "JOURNAL",
                })
            records = self.journal.records()
            self._replay_runtime_records(records)
            self.lifecycle.replay(records)
            self._replay_partial_realizations(records)
            return
        self.last_decision_slot = int(
            checkpoint.get("last_decision_slot", 0))
        self.pending_decision_slot = int(
            checkpoint.get("pending_decision_slot", 0))
        self.last_decision_completed_ms = int(
            checkpoint.get("last_decision_completed_ms", 0))
        scheduler_state = checkpoint.get("scheduler") or {
            "last_completed_slot": self.last_decision_slot,
            "pending_slot": self.pending_decision_slot,
        }
        self.scheduler.restore(scheduler_state)
        self.gap_recovery_state = dict(
            checkpoint.get("gap_recovery_state") or {})
        self.gap_recovery_blocked = (
            self.gap_recovery_state.get("status")
            == "DEGRADED_GAP_RECOVERY")
        self.clock.restore(checkpoint.get("clock") or {})
        self.slot_telemetry = dict(
            checkpoint.get("slot_telemetry") or {})
        self.universe_state = dict(
            checkpoint.get("universe_state")
            or self.universe_state)
        champion_state = checkpoint.get("champion")
        if champion_state:
            self.champion.restore(champion_state)
        else:
            for symbol, row in (
                    checkpoint.get("entered_day") or {}).items():
                if symbol not in self.symbols:
                    raise RuntimeErrorB21(
                        "checkpoint entered-day symbol outside universe")
                self.champion.entered_day[symbol] = int(row)
        saved_counters = checkpoint.get("counters") or {}
        for key in self.counters:
            if key in saved_counters:
                value = int(saved_counters[key])
                if value < 0:
                    raise RuntimeErrorB21(
                        "checkpoint counter cannot be negative")
                self.counters[key] = value
        ledger_state = checkpoint.get("ledger")
        if ledger_state:
            self.ledger.restore(ledger_state)
        # Contabilidad B21.3.3: se restaura ANTES de reproducir el journal, de
        # modo que las realizaciones parciales ya contabilizadas no se cuenten
        # dos veces al releer los registros posteriores al checkpoint.
        technical_state = checkpoint.get("technical_ledger")
        if technical_state:
            self.technical_ledger.restore(technical_state)
        attribution_state = checkpoint.get("attribution")
        if attribution_state:
            self.attribution = AccountAttributionLedger.restore(
                attribution_state)
        boundary_state = checkpoint.get("campaign_boundary")
        if boundary_state:
            self.campaign_boundary = CampaignBoundary.restore(boundary_state)
        latch_state = checkpoint.get("reconciliation_latch")
        if latch_state:
            self.reconciliation_latch = ReconciliationLatch.restore(latch_state)
        self.partial_realizations = list(
            checkpoint.get("partial_realizations") or [])
        self.recorded_partials = {
            f"{row.get('trade_id')}::{row.get('resize_count')}"
            for row in self.partial_realizations}
        for symbol, row in (
                {} if ledger_state else (
                    checkpoint.get("positions") or {})).items():
            if symbol not in self.symbols or row.get("symbol") != symbol:
                raise RuntimeErrorB21(
                    "checkpoint position symbol invalid")
            trade = OpenTrade(**row)
            if (
                trade.quantity <= 0
                or trade.entry_price <= 0
                or trade.entry_time_ms <= 0
                or trade.side not in {"LONG", "SHORT"}
            ):
                raise RuntimeErrorB21(
                    "checkpoint position values invalid")
            # Enrutado por atribucion: un probe restaurado desde
            # checkpoint jamas debe volver al ledger de estrategia.
            self.ledger_for_trade(trade).open_trade(trade)
            self.risk.positions[symbol] = PositionRisk(
                symbol=symbol, side=trade.side,
                notional=trade.quantity * trade.entry_price,
                open_risk_fraction=trade.risk_fraction,
                first_fill_ms=trade.entry_time_ms,
                entry_price=trade.entry_price,
                current_price=trade.entry_price,
                leverage_level=trade.leverage_level,
                adds=trade.adds)
        if ledger_state:
            for symbol, trade in self.open_trades().items():
                self.risk.positions[symbol] = PositionRisk(
                    symbol=symbol, side=trade.side,
                    notional=trade.quantity * trade.entry_price,
                    open_risk_fraction=trade.risk_fraction,
                    first_fill_ms=trade.entry_time_ms,
                    entry_price=trade.entry_price,
                    current_price=trade.entry_price,
                    leverage_level=trade.leverage_level,
                    adds=trade.adds)
        self.lifecycle.restore(checkpoint.get("lifecycle") or {})
        # Durable holding horizons.  An older checkpoint has no holding book;
        # _sync_position_records rebuilds it from the ledger's first fill, so
        # a restart never loses a position and never resets its horizons.
        self.positions.restore(checkpoint.get("holding_book") or {})
        self.user_processor.restore(
            checkpoint.get("authenticated_stream") or {})
        risk_state = checkpoint.get("risk_state") or {}
        blocked = risk_state.get("entries_blocked_reason")
        self.risk.entries_blocked_reason = (
            str(blocked) if blocked else None)
        equity_state = checkpoint.get("equity_state") or {}
        for name in (
            "initial_equity", "peak_equity", "day_start_equity",
            "drawdown",
        ):
            raw = equity_state.get(name)
            if raw is not None:
                setattr(self, name, float(raw))
        raw_day = equity_state.get("equity_day")
        self.equity_day = (
            int(raw_day) if raw_day is not None else None)
        self.recovered_auth_generation = max(
            0, int(checkpoint.get("listen_key_generation", 0)))
        all_records = self.journal.records()
        self._recover_campaign_boundary_from_journal(
            all_records, checkpoint_sequence=checkpoint_sequence)
        records = self.journal.records(
            after_sequence=checkpoint_sequence)
        self._replay_runtime_records(records)
        self.lifecycle.replay(records)
        self._replay_position_actions(records)
        self._replay_partial_realizations(records)

    def _replay_partial_realizations(self, records: list[dict]) -> None:
        """Recupera reducciones parciales journalizadas y no checkpointeadas.

        El journal es la autoridad. La ventana peligrosa es la que va del
        ``append`` al ``_checkpoint``: si el proceso muere ahi, el exchange YA
        ejecuto la reduccion -- cobro su comision y realizo su P&L -- mientras
        el checkpoint no la conoce. Reconstruir el indice de exactly-once solo
        desde el checkpoint hacia que ese dinero desapareciera de la
        contabilidad local y reapareciera como diferencia sin explicar, que es
        exactamente la clase de defecto que esta mision existe para erradicar.

        Es idempotente por identidad ``(trade, numero de resize)``: los
        registros anteriores al checkpoint ya estan aplicados y no se vuelven a
        contar; solo se aplican los que el checkpoint no alcanzo a ver.
        """
        for record in records:
            if record.get("kind") != "PARTIAL_REALIZATION":
                continue
            payload = dict(record.get("payload") or {})
            trade_id = str(payload.get("trade_id") or "")
            if not trade_id:
                continue
            identity = f"{trade_id}::{payload.get('resize_count')}"
            if identity in self.recorded_partials:
                continue
            realized = float(payload.get("realized_pnl") or 0.0)
            self.recorded_partials.add(identity)
            self.partial_realizations.append(payload)
            self.attribution.attribute(
                str(payload.get("attribution") or STRATEGY_ATTRIBUTION),
                realized,
                reason="reduccion parcial recuperada del journal",
                reference=trade_id,
                timestamp_ms=int(record.get("timestamp_ms") or 0) or None)
            symbol = str(payload.get("symbol") or "")
            trade = self.open_trades().get(symbol)
            if trade is None or trade.trade_id != trade_id:
                # La posicion ya no esta abierta: el resultado sigue atribuido
                # en la cuenta, que es donde la reconciliacion lo busca.
                continue
            # El tramo reducido no puede seguir viviendo en el P&L no realizado
            # ni volver a pagar su comision en el cierre final.
            trade.realized_partial_pnl = float(
                getattr(trade, "realized_partial_pnl", 0.0)) + realized
            trade.fees_booked = float(
                getattr(trade, "fees_booked", 0.0)) + float(
                    payload.get("fees") or 0.0)
            trade.fees = float(trade.fees) - float(
                payload.get("entry_fee_share") or 0.0)
            self.counters["partials_recovered_from_journal"] = (
                int(self.counters.get(
                    "partials_recovered_from_journal", 0)) + 1)

    def _replay_position_actions(self, records: list[dict]) -> None:
        """Rebuild holding state from LIFECYCLE actions after the checkpoint.

        The durable order is: journal the action, mutate the book in memory,
        transmit, checkpoint.  A crash between the journal write and the
        checkpoint would otherwise lose EXIT_REQUESTED and let the next slot
        re-plan the position as HOLD, silently abandoning an exit that may
        already have been sent to the exchange.  The journal is the authority.
        """
        pending: dict[str, dict] = {}
        for record in records:
            if record.get("kind") != "POSITION_ACTION":
                continue
            payload = dict(record.get("payload") or {})
            action = str(payload.get("action") or "")
            symbol = str(payload.get("symbol") or "")
            if not action or not symbol:
                continue
            previous = pending.get(symbol)
            slot_ms = int(payload.get("slot_ms") or 0)
            if previous and slot_ms < int(previous.get("slot_ms") or 0):
                continue
            pending[symbol] = payload
        # Applied after records exist: a position opened AFTER the checkpoint
        # has no record yet, and _sync_position_records rebuilds it from the
        # ledger and the adopted exchange state before these are applied.
        self.pending_lifecycle_replay = pending
        if pending:
            self.counters["lifecycle_actions_replayed"] = (
                int(self.counters.get("lifecycle_actions_replayed", 0))
                + len(pending))

    def _apply_pending_lifecycle_replay(self) -> None:
        """Fold journal-recovered actions into freshly rebuilt records."""
        if not self.pending_lifecycle_replay:
            return
        for symbol, payload in list(self.pending_lifecycle_replay.items()):
            position = self.positions.records.get(symbol)
            if position is None:
                continue
            action = str(payload.get("action") or "")
            slot_ms = int(payload.get("slot_ms") or 0)
            position.last_action = action
            if slot_ms:
                position.last_action_slot = slot_ms
            if action in EXIT_ACTIONS:
                position.lifecycle_state = "EXIT_REQUESTED"
                position.exit_reason = str(
                    payload.get("exit_reason") or action)
            elif action == "RESIZE_DOWN":
                target = payload.get("target_quantity")
                if target is not None:
                    position.current_quantity = float(target)
                recovered_count = payload.get("resize_count")
                if recovered_count is not None:
                    # Sin esto el contador volveria a empezar y el mismo tramo
                    # tendria una identidad distinta: doble contabilizacion.
                    position.resize_count = max(
                        int(position.resize_count), int(recovered_count))
            if payload.get("protection_state"):
                position.protection_state = str(payload["protection_state"])
            if payload.get("stop_client_algo_id"):
                position.protection_state = "PROTECTED"
            if payload.get("current_stop") is not None:
                position.current_stop = float(payload["current_stop"])
            if payload.get("take_profit") is not None:
                position.take_profit = float(payload["take_profit"])
            self.pending_lifecycle_replay.pop(symbol, None)

    def _replay_runtime_records(self, records: list[dict]) -> None:
        """Recover durable real-decision effects written after a checkpoint."""
        for record in records:
            if record.get("kind") != "DECISION":
                continue
            payload = dict(record.get("payload") or {})
            if payload.get("preflight") is not False:
                continue
            decision_id = str(record.get("event_id", ""))
            if not decision_id.startswith("b21-3-decision-"):
                raise RuntimeErrorB21(
                    "real decision journal identity is invalid")
            ranking = payload.get("ranking")
            # B21.3.1 renamed the payload key to entry_signals so that no
            # reader can mistake "no new entry" for "close everything".
            # Journals written by B21.3 still carry the legacy key.
            signals = payload.get("entry_signals")
            if signals is None:
                signals = payload.get("signals")
            if not isinstance(ranking, list) or not isinstance(signals, list):
                raise RuntimeErrorB21(
                    "real decision journal payload is incomplete")
            abstained = bool(payload.get("abstained"))
            if abstained and signals:
                raise RuntimeErrorB21(
                    "abstained decision journal contains signals")
            self.counters["decisions"] += 1
            self.counters["decision_cycles"] += 1
            self.counters["closed_bar_sync_cycles"] += 1
            self.counters["abstentions"] += int(abstained)
            self.counters["signals"] += len(signals)
            self.ledger.decisions += 1
            self.ledger.abstentions += int(abstained)
            self.latest_ranking = list(ranking)
            self.regime = str(
                payload.get("regime") or "UNCLASSIFIED")

    def _adopt_recoverable_exchange_state(
            self, adapter: DemoAdapter) -> dict:
        """Adopt only exchange exposure proven by durable B21.3 IDs."""
        rest = adapter.connect()
        server = rest.server_time()
        offset = int(server - self.now_ms())
        rest.set_timestamp_provider(lambda: self.now_ms() + offset)
        positions = [
            row for row in rest.positions()
            if abs(float(row.get("positionAmt", 0))) > 1e-12
        ]
        normal_orders = list(rest.open_orders())
        algo_orders = list(rest.open_algo_orders())
        known_normal = {
            value
            for record in self.lifecycle.records.values()
            for value in record.normal_client_ids
        }
        known_algo = {
            value
            for record in self.lifecycle.records.values()
            for value in record.algo_client_ids
        }
        untracked_normal = [
            row for row in normal_orders
            if str(row.get("clientOrderId", "")).startswith("b21-3-")
            and str(row.get("clientOrderId", "")) not in known_normal
        ]
        untracked_algo = [
            row for row in algo_orders
            if str(row.get("clientAlgoId", "")).startswith("b21-3-")
            and str(row.get("clientAlgoId", "")) not in known_algo
        ]
        if untracked_normal or untracked_algo:
            raise RuntimeErrorB21(
                "owned exchange order lacks durable lifecycle identity")
        account = rest.account()
        equity = float(account.get("totalMarginBalance", 0) or 0)
        adopted = []
        pending_entry_cancels = []
        open_normal_by_id = {
            str(row.get("clientOrderId", "")): row
            for row in normal_orders
        }
        for position in positions:
            symbol = str(position.get("symbol", ""))
            if symbol in self.open_trades():
                continue
            candidates = [
                record
                for record in self.lifecycle.records.values()
                if (
                    record.symbol == symbol
                    and record.state not in {
                        "CLOSED", "RECONCILED",
                        "LOCAL_ONLY_POSITION",
                    }
                    and record.normal_client_ids
                )
            ]
            if len(candidates) != 1:
                raise RuntimeErrorB21(
                    "exchange position is not uniquely attributable")
            record = candidates[0]
            signed_quantity = float(position.get("positionAmt", 0))
            side = "LONG" if signed_quantity > 0 else "SHORT"
            if side != record.side:
                raise RuntimeErrorB21(
                    "recovered position side conflicts with lifecycle")
            quantity = abs(signed_quantity)
            entry_price = float(position.get("entryPrice", 0) or 0)
            if quantity <= 0 or entry_price <= 0:
                raise RuntimeErrorB21(
                    "recovered exchange position has invalid economics")
            related_open = [
                open_normal_by_id[value]
                for value in record.normal_client_ids
                if value in open_normal_by_id
                and open_normal_by_id[value].get("reduceOnly")
                not in (True, "true")
            ]
            order_evidence = None
            for client_id in reversed(record.normal_client_ids):
                try:
                    current = rest.query_order(symbol, client_id)
                except ExecutionError:
                    continue
                if float(current.get("executedQty", 0) or 0) > 0:
                    order_evidence = current
                    break
            if (
                order_evidence is None
                and Decimal(record.cumulative_filled_quantity) <= 0
            ):
                raise RuntimeErrorB21(
                    "exchange position lacks proven owned fill")
            if record.state == "ORDER_INTENT":
                client_id = record.normal_client_ids[-1]
                self.lifecycle.transition(
                    record.trade_id, "ORDER_SUBMITTED",
                    exchange_event_id=(
                        f"recovery-submitted-{client_id}"),
                    payload={
                        "normal_client_id": client_id,
                        "normal_order_id": (
                            order_evidence or {}).get("orderId"),
                    })
            if record.state in {
                "ORDER_SUBMITTED", "ACKNOWLEDGED",
                "PARTIALLY_FILLED", "SUBMISSION_UNKNOWN",
                "PARTIAL_UNKNOWN",
            }:
                cumulative_quote = (
                    float((order_evidence or {}).get("cumQuote", 0) or 0)
                    or quantity * entry_price)
                commission = float(record.commission)
                try:
                    trades = rest.user_trades(
                        symbol,
                        max(0, int(record.first_fill_ms or record.updated_ms)
                            - 60_000))
                    owned_order_ids = set(record.normal_order_ids)
                    commission = max(
                        commission,
                        sum(
                            abs(float(row.get("commission", 0) or 0))
                            for row in trades
                            if not owned_order_ids
                            or str(row.get("orderId", ""))
                            in owned_order_ids
                        ))
                except ExecutionError:
                    pass
                self.lifecycle.apply_cumulative_fill(
                    record.trade_id,
                    cumulative_quantity=quantity,
                    cumulative_quote=cumulative_quote,
                    commission=commission,
                    realized_pnl=record.realized_pnl,
                    filled=not related_open,
                    exchange_event_id=(
                        f"recovery-fill-{symbol}-{quantity}"))
            stop_orders = [
                row for row in algo_orders
                if (
                    row.get("symbol") == symbol
                    and str(row.get("clientAlgoId", ""))
                    in record.algo_client_ids
                    and str(row.get("orderType") or row.get("type"))
                    == "STOP_MARKET"
                )
            ]
            initial_risk = float(record.initial_risk_usdt)
            if initial_risk <= 0 and stop_orders:
                initial_risk = (
                    abs(
                        entry_price
                        - float(stop_orders[0].get("triggerPrice", 0) or 0)
                    ) * quantity
                )
            if initial_risk <= 0:
                initial_risk = max(
                    0.01,
                    equity * float(record.risk_fraction))
            first_fill_ms = int(
                record.first_fill_ms
                or (order_evidence or {}).get("updateTime", 0)
                or record.updated_ms
                or self.now_ms())
            trade = OpenTrade(
                trade_id=record.trade_id,
                signal_event_id=f"recovered-{record.trade_id}",
                decision_id=record.decision_id or record.trade_id,
                symbol=symbol, side=side,
                engine=record.engine,
                entry_regime=record.entry_regime,
                entry_time_ms=first_fill_ms,
                entry_price=entry_price,
                quantity=quantity,
                initial_risk_usdt=initial_risk,
                leverage_level=int(record.leverage_level),
                leverage=int(record.leverage),
                risk_fraction=float(record.risk_fraction),
                maximum_notional_fraction=float(
                    record.maximum_notional_fraction),
                initial_margin_usdt=float(
                    record.initial_margin_usdt),
                fees=float(record.commission),
                funding=float(record.funding),
                stop_client_id=record.stop_client_algo_id,
                take_profit_client_id=(
                    record.take_profit_client_algo_id),
            )
            # Igual en la recuperacion desde el exchange.
            self.ledger_for_trade(trade).open_trade(trade)
            self.risk.positions[symbol] = PositionRisk(
                symbol=symbol, side=side,
                notional=quantity * entry_price,
                open_risk_fraction=float(record.risk_fraction),
                first_fill_ms=first_fill_ms,
                entry_price=entry_price,
                current_price=entry_price,
                leverage_level=int(record.leverage_level),
            )
            pending_entry_cancels.extend(
                (symbol, str(row.get("clientOrderId", "")))
                for row in related_open
            )
            adopted.append(record.trade_id)
        return {
            "adopted_trade_ids": adopted,
            "pending_entry_cancels": pending_entry_cancels,
            "normal_open_orders": len(normal_orders),
            "algo_open_orders": len(algo_orders),
        }

    def _repair_recovered_exchange_state(
            self, recovery: dict) -> dict:
        if not self.adapter or not self.lease:
            raise RuntimeErrorB21("recovery requires account ownership")
        for symbol, client_id in recovery["pending_entry_cancels"]:
            try:
                self.adapter.cancel_owned(
                    self.lease, symbol=symbol, client_id=client_id)
            except ExecutionError:
                current = self.adapter.rest.query_order(
                    symbol, client_id)
                if current.get("status") not in {
                    "FILLED", "CANCELED", "EXPIRED", "REJECTED",
                }:
                    raise
        positions = {
            str(row.get("symbol", "")): row
            for row in self.adapter.rest.positions()
            if abs(float(row.get("positionAmt", 0))) > 1e-12
        }
        normal_orders = self.adapter.rest.open_orders()
        algo_orders = self.adapter.rest.open_algo_orders()
        repaired = []
        for symbol, trade in list(self.open_trades().items()):
            position = positions.get(symbol)
            if not position:
                raise RuntimeErrorB21(
                    "recovered local trade no longer exists at exchange")
            quantity = abs(float(position.get("positionAmt", 0)))
            entry_price = float(position.get("entryPrice", 0) or 0)
            trade.quantity = quantity
            trade.entry_price = entry_price
            risk_position = self.risk.positions[symbol]
            risk_position.notional = quantity * entry_price
            risk_position.entry_price = entry_price
            risk_position.current_price = entry_price
            record = self.lifecycle.records[trade.trade_id]
            if record.state == "PARTIALLY_FILLED":
                self.lifecycle.apply_cumulative_fill(
                    trade.trade_id,
                    cumulative_quantity=quantity,
                    cumulative_quote=quantity * entry_price,
                    commission=record.commission,
                    realized_pnl=record.realized_pnl,
                    filled=True,
                    exchange_event_id=(
                        f"recovery-entry-complete-{symbol}-{quantity}"))
            coverage = verify_protective_coverage(
                position, algo_orders, normal_orders)
            if coverage["status"] == "PASS":
                continue
            if record.state in {"PROTECTED", "MANAGED"}:
                self.lifecycle.transition(
                    trade.trade_id, "PROTECTION_FAILED",
                    exchange_event_id=f"recovery-coverage-lost-{symbol}")
            if record.state in {"FILLED", "PROTECTION_FAILED"}:
                self.lifecycle.transition(
                    trade.trade_id, "PROTECTION_PENDING",
                    exchange_event_id=f"recovery-protection-{symbol}",
                    payload={
                        "active_intent_id": trade.decision_id,
                    })
            if record.state != "PROTECTION_PENDING":
                raise RuntimeErrorB21(
                    "recovered exposure cannot enter protection state")
            stop_distance = (
                trade.initial_risk_usdt / max(quantity, 1e-12))
            stop_fraction = min(
                0.08, max(0.002, stop_distance / entry_price))
            stop_price = entry_price * (
                1 - stop_fraction
                if trade.side == "LONG" else 1 + stop_fraction)
            protection = self.adapter.protect_or_flatten(
                self.lease,
                intent_id=trade.decision_id,
                symbol=symbol, side=trade.side,
                quantity=quantity, stop_price=stop_price,
                take_profit_price=None)
            stop = protection["stop"]
            stop_id = str(stop.get("clientAlgoId", ""))
            self.lifecycle.transition(
                trade.trade_id, "PROTECTED",
                exchange_event_id=f"recovery-protected-{stop_id}",
                payload={
                    "client_algo_id": stop_id,
                    "algo_id": stop.get("algoId"),
                    "stop_client_algo_id": stop_id,
                    "initial_risk_usdt":
                        abs(entry_price - stop_price) * quantity,
                })
            trade.stop_client_id = stop_id
            repaired.append(symbol)
            algo_orders = self.adapter.rest.open_algo_orders()
        final = reconcile_account(
            self.adapter.rest, self._own_positions())
        if final["status"] != "PASS":
            raise RuntimeErrorB21(
                "recovered exchange state failed final reconciliation")
        final_algos = self.adapter.rest.open_algo_orders()
        final_normal = self.adapter.rest.open_orders()
        coverage = [
            verify_protective_coverage(
                row, final_algos, final_normal)
            for row in self.adapter.rest.positions()
            if abs(float(row.get("positionAmt", 0))) > 1e-12
        ]
        if not all(row["status"] == "PASS" for row in coverage):
            raise RuntimeErrorB21(
                "recovered exchange exposure lacks protection")
        return {
            "status": "PASS",
            "repaired_symbols": repaired,
            "coverage": coverage,
            "reconciliation": final,
        }

    def bootstrap(self) -> dict:
        self._write_state("BOOTSTRAPPING")
        history = self.seed_history()
        checkpoint = self.checkpoint.load()
        self._restore_checkpoint(checkpoint)
        self._sync_exchange_clock(force=True)
        supplementals = self._poll_supplementals()
        self.stream.connect()
        if self.mode == "DEMO":
            self.gate.load()
            self.adapter = DemoAdapter(
                self.symbols, self.journal, now_ms=self.now_ms)
            self.adapter.connect()
            self.adapter.rest.set_timestamp_provider(self.now_ms)
            self.adapter.rest.clock_offset_ms = self.clock.offset_ms
            if self.risk.entries_blocked_reason:
                self.adapter.entries_blocked_reason = (
                    self.risk.entries_blocked_reason)
            recovery = self._adopt_recoverable_exchange_state(
                self.adapter)
            account = self.adapter.preflight(self._own_positions())
            if account["status"] != "PASS":
                raise RuntimeErrorB21("Demo account preflight failed")
            execution_universe = self._apply_execution_universe(account)
            if execution_universe["status"] != "PASS":
                raise RuntimeErrorB21(
                    "Demo execution universe is incomplete")
            self.owner = AccountOwner(
                self.root / "account.lock",
                self.root / "account.lease.json",
                now_ms=self.now_ms)
            self.lease = self.owner.acquire(account["reconciliation"])
            recovery_result = self._repair_recovered_exchange_state(
                recovery)
            recovered_account = recovery_result["reconciliation"]
            self.demo_ready = True
            self.account.update({
                "equity": account["equity_demo"],
                "positions": recovered_account["exchange_positions"],
                "orders": recovered_account["open_orders"],
                "normal_orders":
                    recovered_account["normal_open_orders"],
                "algo_orders":
                    recovered_account["algo_open_orders"],
                "unknown_positions":
                    recovered_account["unknown_positions"],
                "unknown_orders":
                    recovered_account["unknown_orders"],
                "reconciliation": recovered_account["status"],
                "recovery": recovery_result,
            })
            equity = float(account["equity_demo"])
            self.initial_equity = (
                self.initial_equity
                if self.initial_equity is not None else equity)
            self.peak_equity = max(
                self.peak_equity or equity, equity)
            current_day = self.now_ms() // 86_400_000
            new_day = self.equity_day != current_day
            if self.day_start_equity is None or new_day:
                self.day_start_equity = equity
            self.equity_day = current_day
            self.ledger.reconcile_equity(
                equity, day_boundary=new_day,
                exchange_payload=account)
            self.auth_stream = AuthenticatedStream(
                self.adapter.rest, self.user_processor,
                reconcile_callback=self._authenticated_reconcile_callback)
            self.auth_stream.generation = (
                self.recovered_auth_generation)
            self.auth_stream.start()
        self.dashboard = DashboardServer(
            self.state_path,
            host=self.config["operations"]["dashboard_host"],
            port=self.config["operations"]["dashboard_port"])
        self.dashboard.start()
        self.journal.append(
            "SYSTEM", f"boot-{self.now_ms()}-{os.getpid()}",
            self.now_ms(), {
                "mode": self.mode, "history": history,
                "supplementals": supplementals,
                "source": "BINANCE_PUBLIC_DIRECT",
                "legacy_dependency": False})
        self._write_state(self._watchdog_operational_state())
        return {
            "status": "PASS", "history": history,
            "supplementals": supplementals, "mode": self.mode}

    def _write_state(self, state: str) -> None:
        now = self.now_ms()
        economics = self.ledger.report()
        countdowns = {
            symbol: self.ttl.remaining_ms(trade.entry_time_ms, now)
            for symbol, trade in self.open_trades().items()}
        value = {
            "schema": STATE_SCHEMA,
            "state": state,
            "operational_state": self._watchdog_operational_state(),
            "mode": self.mode,
            "process": {"pid": os.getpid()},
            "heartbeat_ms": now,
            "public_host": PUBLIC_REST,
            "public_websocket": PUBLIC_WS + "/ws",
            "authenticated_demo_host": (
                DEMO_REST if self.mode == "DEMO" else None),
            "champion": CHAMPION_ID,
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
            "operational_policy": self.config["operational_policy"],
            "config_sha256": CONFIG_SHA256,
            "market": {
                **self.market.snapshot(),
                "heartbeat_ms": self.market.last_event_ms,
                "supplemental_heartbeat_ms": self.last_supplemental_ms,
                "feeds": [
                    "agg_trade", "kline_1m", "kline_15m",
                    "book_ticker", "mark_price", "index_price",
                    "premium_basis", "funding_rate", "open_interest"],
                "reconnects": self.stream.reconnects,
                "stale_events": self.counters["stale_events"],
            },
            "clock": self.clock.snapshot(),
            "scheduler": self.scheduler.snapshot(),
            "last_decision_slot": self.last_decision_slot,
            "pending_decision_slot": self.pending_decision_slot,
            "last_decision_completed_ms":
                self.last_decision_completed_ms,
            "universe": self.universe_state,
            "slot_telemetry": self.slot_telemetry,
            "account": self.account,
            "authenticated_stream": (
                self.auth_stream.health()
                if self.auth_stream else {
                    "connected": False,
                    "mode": "SHADOW_NOT_REQUIRED",
                }),
            "economics": economics,
            # Contabilidad B21.3.3 proyectada al estado observable: el status no
            # puede afirmar que una campana esta operando si las entradas estan
            # bloqueadas, y para saberlo necesita ver esto.
            "economic_campaign": self.economic_campaign_state(),
            "strategy_economics": {
                "closed_trades": len(self.ledger.closed),
                "net_pnl": self.strategy_net_pnl(),
                "consecutive_losses": self.strategy_consecutive_losses(),
                "natural_orders": int(self.ledger.order_count),
                "natural_fills": int(self.ledger.fill_count),
            },
            "technical_economics": {
                "closed_trades": len(self.technical_ledger.closed),
                "net_pnl": self.technical_net_pnl(),
                "strategy_pnl_credit": False,
            },
            "attribution_buckets": self.attribution.buckets(),
            "partial_realizations": len(self.partial_realizations),
            "reconciliation_latch": self.reconciliation_latch.snapshot(),
            **self.counters,
            "ranking": self.latest_ranking,
            "regime": self.regime,
            "open_risk": sum(
                row.open_risk_fraction
                for row in self.risk.positions.values()),
            "exposure": sum(
                row.notional for row in self.risk.positions.values()),
            "forced_flat_countdowns": countdowns,
            "position_durations": {
                symbol: now - trade.entry_time_ms
                for symbol, trade in self.open_trades().items()},
            # Lifecycle observability: the explicit per-position action of the
            # last slot, the holding schedule and the operational contract.
            # Without these the operator cannot tell HOLD from "nothing
            # happened", which is how the premature-exit P0 stayed invisible.
            "runtime_contract": RUNTIME_CONTRACT,
            "position_plans": self.latest_position_plans,
            "portfolio_intent": {
                key: value for key, value in self.latest_intent.items()
                if key != "plans"},
            "holding_schedule": {
                symbol: {
                    "minimum_hold_until": record.minimum_hold_until,
                    "central_review_at": record.central_review_at,
                    "maximum_hold_at": record.maximum_hold_at,
                    "hard_cap_at": record.hard_cap_at,
                    "forced_flat_at": record.forced_flat_at,
                    "lifecycle_state": record.lifecycle_state,
                    "last_action": record.last_action,
                    "exit_reason": record.exit_reason,
                    "protection_state": record.protection_state,
                }
                for symbol, record in self.positions.records.items()},
            "risk_context": self._portfolio_context(),
            "kill_switches": {
                "entries_blocked": self.risk.entries_blocked_reason},
            "challengers": list(self.challengers.IDS),
            "drift": self.latest_drift,
            "drawdown": self.drawdown,
            "errors": self.errors[-20:],
            "order_transmission": (
                self.mode == "DEMO" and self.demo_ready),
            "new_entries_allowed": (
                self.mode == "DEMO"
                and self.demo_ready
                and self.operational_state == "RUNNING"
                and not self.risk.entries_blocked_reason),
            "safe_reductions_allowed": True,
            "mainnet_authenticated": False,
            "real_money": False,
            "profitable_strategy_demonstrated": False,
        }
        _atomic_json(self.state_path, value)
        self._write_reports(now, economics)

    def _write_reports(self, now_ms: int, economics: dict) -> None:
        instant = datetime.fromtimestamp(
            int(now_ms) / 1000, tz=timezone.utc)
        common = {
            "schema": "b21-3-economic-report-v1",
            "system_id": "B21-3-AGGRESSIVE-LIVE-DECISION-RUNTIME-V1",
            "mode": self.mode,
            "generated_ms": int(now_ms),
            "classification": economics["classification"],
            "economics": economics,
            "demo_only": True,
            "stress_credit": False,
            "historical_credit": False,
            "profitable_strategy_demonstrated": False,
        }
        daily = {
            **common, "period": "DAILY_UTC",
            "period_id": instant.strftime("%Y-%m-%d")}
        iso_year, iso_week, _ = instant.isocalendar()
        weekly = {
            **common, "period": "WEEKLY_UTC",
            "period_id": f"{iso_year}-W{iso_week:02d}"}
        _atomic_json(
            self.root / "reports" / "daily"
            / f"{daily['period_id']}.json", daily)
        _atomic_json(
            self.root / "reports" / "weekly"
            / f"{weekly['period_id']}.json", weekly)

    def _checkpoint(self) -> None:
        self.checkpoint.write({
            # Contabilidad B21.3.3. Sin esto en el checkpoint, un reinicio
            # perderia la atribucion y la frontera de campana, y la
            # reconciliacion volveria a no poder cuadrar.
            "attribution": self.attribution.snapshot(),
            "economic_campaign": self.economic_campaign_state(),
            "technical_ledger": self.technical_ledger.snapshot(),
            "campaign_boundary": (
                self.campaign_boundary.snapshot()
                if self.campaign_boundary else None),
            "campaign_boundary_recovery":
                dict(self.campaign_boundary_recovery),
            "reconciliation_latch": self.reconciliation_latch.snapshot(),
            "partial_realizations": list(self.partial_realizations),
            "last_decision_slot": self.last_decision_slot,
            "pending_decision_slot": self.pending_decision_slot,
            "last_decision_completed_ms":
                self.last_decision_completed_ms,
            "scheduler": self.scheduler.snapshot(),
            "gap_recovery_state": dict(self.gap_recovery_state),
            "clock": self.clock.snapshot(),
            "slot_telemetry": self.slot_telemetry,
            "universe_state": self.universe_state,
            "champion": self.champion.snapshot(),
            "journal_sequence": self.journal.sequence,
            "journal_hash": self.journal.last_hash,
            "positions": {
                symbol: asdict(trade)
                for symbol, trade in self.open_trades().items()},
            "ledger": self.ledger.snapshot(),
            "lifecycle": self.lifecycle.snapshot(),
            "holding_book": self.positions.snapshot(),
            "authenticated_stream": self.user_processor.snapshot(),
            "listen_key_generation": (
                self.auth_stream.generation
                if self.auth_stream else self.recovered_auth_generation),
            "risk_state": {
                "entries_blocked_reason":
                    self.risk.entries_blocked_reason,
                "adapter_entries_blocked_reason": (
                    self.adapter.entries_blocked_reason
                    if self.adapter else None),
            },
            "equity_state": {
                "initial_equity": self.initial_equity,
                "peak_equity": self.peak_equity,
                "day_start_equity": self.day_start_equity,
                "equity_day": self.equity_day,
                "drawdown": self.drawdown,
            },
            "operational_hashes": _operational_hashes(),
            "counters": self.counters,
        })

    def _ready_decision_slot(self, event) -> int | None:
        if event.kind != "kline_15m" or not event.payload.get("closed"):
            return None
        open_ms = int(event.payload["open_time_ms"])
        same = sum(
            1 for rows in self.market.klines_15m.values()
            if rows and rows[-1].open_time_ms == open_ms)
        warm_symbols = sum(
            1 for rows in self.market.klines_15m.values()
            if len(rows) >= 2977)
        if warm_symbols < 2 or same < max(2, int(warm_symbols * 0.8)):
            return None
        slot = open_ms + 900_000
        return slot if slot > self.last_decision_slot else None

    def _process_decision(
            self, slot: int, *, slot_context: dict | None = None,
            allow_entries=True):
        eligible = self.market.eligible_symbols(
            slot, self.now_ms())
        if self.execution_eligible_symbols is not None:
            eligible &= self.execution_eligible_symbols
        portfolio_context = self._portfolio_context()
        decision = self.champion.evaluate(
            self.histories, self.market.latest, slot,
            eligible_symbols=eligible,
            portfolio_context=portfolio_context)
        self.latest_ranking = [
            asdict(row) for row in decision.ranking]
        self.regime = decision.regime
        already_persisted = decision.decision_id in self.journal.event_ids
        if not already_persisted:
            self.counters["decisions"] += 1
            self.counters["decision_cycles"] += 1
            self.counters["closed_bar_sync_cycles"] += 1
            self.ledger.decisions += 1
            if decision.abstained:
                self.counters["abstentions"] += 1
                self.ledger.abstentions += 1
            else:
                self.counters["signals"] += len(decision.entry_signals)
        strengths = [
            abs(row.native_conviction) for row in decision.entry_signals]
        self.latest_drift = self.drift.update({
            "signal_count": float(len(decision.entry_signals)),
            "mean_conviction": (
                sum(strengths) / len(strengths)
                if strengths else 0.0),
            "abstention": 1.0 if decision.abstained else 0.0,
        })
        if not already_persisted:
            payload = decision.payload()
            payload["slot_context"] = slot_context or {}
            payload["preflight"] = False
            self.journal.append(
                "DECISION", decision.decision_id,
                self.now_ms(), payload)
            self.journal.append(
                "REPORT", f"drift-{decision.decision_id}",
                self.now_ms(), self.latest_drift)
        intent = self._resolve_intent(decision)
        self._apply_intent(intent)
        # The intent resolver is the ONLY authority that may open a position.
        # B21.3.1 iterated decision.entry_signals here and consulted just
        # risk.entries_blocked_reason, so a FLAT_NO_POSITION plan issued for a
        # safety reason did not stop the entry.  Signals are now observed for
        # telemetry, and execution is driven exclusively by intent.new_entries.
        authorised = set(intent.new_entries)
        signals_by_symbol = {
            signal.symbol: signal for signal in decision.entry_signals}
        for signal in decision.entry_signals:
            challenger = self.challengers.observe({
                "net_edge": signal.net_edge,
                "liquidity": 1.0,
                "stability": min(1.0, signal.native_conviction / 3),
                "uncertainty": 0.5,
                "expected_mae": -signal.estimated_cost,
                "expected_mfe": signal.gross_edge,
                "fill_probability": 0.9,
                "expected_slippage_bps":
                    signal.estimated_cost * 10_000,
            })
            challenger_id = (
                f"challenger-{decision.decision_id}-{signal.symbol}")
            if challenger_id not in self.journal.event_ids:
                self.journal.append(
                    "CHALLENGER", challenger_id,
                    self.now_ms(), challenger)
            if signal.symbol not in authorised:
                self.intent_blocked_entries += 1
                plan = intent.plan_for(signal.symbol)
                block_id = (
                    f"entry-blocked-{decision.slot_ms}-{signal.symbol}")
                if block_id not in self.journal.event_ids:
                    self.journal.append(
                        "RISK", block_id, self.now_ms(), {
                            "symbol": signal.symbol,
                            "slot_ms": decision.slot_ms,
                            "entry_signal_present": True,
                            "authorised_by_intent": False,
                            "plan_action": (
                                plan.action if plan else "NO_PLAN"),
                            "plan_reason": (
                                plan.reason if plan else "NO_PLAN"),
                        })
        for symbol in sorted(authorised):
            signal = signals_by_symbol.get(symbol)
            if signal is None:
                # A plan without a signal cannot be executed; refuse loudly
                # rather than inventing an entry.
                self._journal_once(
                    "RISK", f"entry-planless-{decision.slot_ms}-{symbol}", {
                        "symbol": symbol, "slot_ms": decision.slot_ms,
                        "reason": "AUTHORISED_WITHOUT_SIGNAL"})
                continue
            if (
                allow_entries
                and not already_persisted
                and self.mode == "DEMO"
                and self.adapter
                and self.lease
                and self.operational_state == "RUNNING"
                and not self.risk.entries_blocked_reason
            ):
                self._execute_signal(decision, signal)
        self._checkpoint()
        return decision

    def _consecutive_losses(self) -> int:
        streak = 0
        for closed in reversed(self.ledger.closed):  # solo estrategia
            if float(closed.net_pnl) < 0:
                streak += 1
                continue
            break
        return streak

    def _portfolio_context(self) -> dict:
        """Real risk state handed to the frozen policy.

        Before B21.3.1 the champion received only open levels and open risk
        fractions, so loss_state, current_level, adding_to_loser and the
        beta / expected-shortfall penalties were dead parameters: the policy
        implemented them but nobody ever supplied a value.  They are wired to
        measured state here, and every path can only ever LOWER exposure.
        """
        positions = list(self.risk.positions.values())
        open_levels = [
            int(getattr(row, "leverage_level", 1)) for row in positions]
        equity = float(self.account.get("equity") or 0.0) or None
        day_start = float(self.day_start_equity or 0.0)
        daily_return = (
            equity / day_start - 1.0
            if equity and day_start > 0 else 0.0)
        drawdown = float(self.drawdown or 0.0)
        consecutive_losses = self._consecutive_losses()
        losing = sorted(
            symbol for symbol, row in self.risk.positions.items()
            if not row.winning)
        # Penalties are normalised against the frozen risk limits: 1.0 means
        # the limit is reached.  The policy treats >= 0.50 as one reduction.
        analytics = self.latest_risk_analytics or {}
        aggregate_beta = float(
            analytics.get("maximum_absolute_aggregate_beta_after") or 0.0)
        expected_shortfall = float(
            analytics.get("expected_shortfall_fraction") or 0.0)
        beta_penalty = (
            min(1.0, aggregate_beta / self.risk.maximum_beta)
            if self.risk.maximum_beta > 0 else 0.0)
        shortfall_penalty = (
            min(1.0, expected_shortfall / self.risk.maximum_es)
            if self.risk.maximum_es > 0 else 0.0)
        return {
            "open_levels": open_levels,
            "open_risk_fractions": [
                row.open_risk_fraction for row in positions],
            "current_level": max(open_levels) if open_levels else None,
            "loss_state": min(
                0.0, daily_return) - drawdown - 0.01 * consecutive_losses,
            "drawdown": drawdown,
            "daily_return": daily_return,
            "consecutive_losses": consecutive_losses,
            "losing_symbols": losing,
            "beta_penalty": beta_penalty,
            "expected_shortfall_penalty": shortfall_penalty,
            "aggregate_beta_after": aggregate_beta,
            "expected_shortfall_after": expected_shortfall,
        }

    # ------------------------------------------------------------ intents
    def _stop_and_target(self, trade) -> tuple[float | None, float | None]:
        """Reconstruct the protective levels implied by the entry risk."""
        if trade.quantity <= 0 or trade.initial_risk_usdt <= 0:
            return None, None
        distance = trade.initial_risk_usdt / trade.quantity
        if trade.side == "LONG":
            return trade.entry_price - distance, None
        return trade.entry_price + distance, None

    def _sync_position_records(self) -> dict:
        """Keep the durable holding book aligned with the economic ledger.

        Self-healing by design: a checkpoint written before B21.3.1 has no
        holding records, so they are rebuilt from the ledger's first fill.
        """
        for symbol, trade in self.open_trades().items():
            record = self.positions.records.get(symbol)
            stop, take_profit = self._stop_and_target(trade)
            if record is None:
                record = PositionRecord(
                    trade_id=trade.trade_id,
                    symbol=symbol,
                    side=trade.side,
                    entry_intent_slot=int(trade.entry_time_ms),
                    first_fill_ms=int(trade.entry_time_ms),
                    last_fill_ms=int(trade.entry_time_ms),
                    average_entry_price=float(trade.entry_price),
                    original_quantity=float(trade.quantity),
                    current_quantity=float(trade.quantity),
                    isolated_margin=float(trade.initial_margin_usdt),
                    leverage=int(trade.leverage),
                    leverage_level=int(trade.leverage_level),
                    initial_risk_fraction=float(trade.risk_fraction),
                    current_risk_fraction=float(trade.risk_fraction),
                    initial_stop=stop,
                    current_stop=stop,
                    take_profit=take_profit,
                    entry_regime=trade.entry_regime,
                    lifecycle_state="HELD",
                    last_action=(
                        "OPEN_LONG" if trade.side == "LONG"
                        else "OPEN_SHORT"),
                    protection_state=(
                        "PROTECTED" if trade.stop_client_id
                        else "UNPROTECTED"),
                    reconciliation_state=str(
                        self.account.get("reconciliation") or
                        "UNRECONCILED"),
                )
                record.apply_schedule(self.positions.horizons)
                self.positions.records[symbol] = record
                continue
            record.current_quantity = float(trade.quantity)
            record.average_entry_price = float(trade.entry_price)
            record.isolated_margin = float(trade.initial_margin_usdt)
            record.current_risk_fraction = float(trade.risk_fraction)
            record.leverage = int(trade.leverage)
            record.leverage_level = int(trade.leverage_level)
            if record.current_stop is None:
                record.current_stop = stop
            record.protection_state = (
                "PROTECTED" if trade.stop_client_id else "UNPROTECTED")
            record.reconciliation_state = str(
                self.account.get("reconciliation") or "UNRECONCILED")
            mark = self.market.latest.get(symbol, {}).get("mark_price")
            if mark:
                record.current_unrealized_pnl = record.unrealized(float(mark))
        for symbol in list(self.positions.records):
            if symbol not in self.open_trades():
                self.positions.records.pop(symbol)
        # Journal-recovered actions win over anything rebuilt from the ledger:
        # the ledger cannot know that an exit was already requested.
        self._apply_pending_lifecycle_replay()
        return self.positions.records

    @staticmethod
    def _as_count(value) -> int:
        """The account snapshot reports COUNTS, not symbol collections."""
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float)):
            return int(value)
        try:
            return len(value)
        except TypeError:
            return 0

    def _market_feed_healthy(self) -> bool:
        age_ms = self.now_ms() - int(self.market.last_event_ms or 0)
        return bool(self.market.last_event_ms) and age_ms <= 180_000

    def _authenticated_stream_healthy(self) -> bool:
        """None means "measure it"; an explicit bool is authoritative.

        Measured from the stream itself in DEMO, because without the user data
        stream the runtime cannot observe its own fills and must not open.
        """
        if isinstance(self.authenticated_stream_healthy, bool):
            return self.authenticated_stream_healthy
        if self.mode != "DEMO":
            return True
        if not self.auth_stream:
            return False
        return bool(self.auth_stream.health().get("connected"))

    def _refresh_safety_state(self) -> None:
        """Recompute the safety state from live signals.

        Transporting a field into ``SafetyContext`` is not wiring it: a gate
        whose input is only ever initialised can never fire, which is the same
        defect as the correlation limit that was passed in and never evaluated.
        Everything below is derived from state the runtime already measures.
        """
        # Kill switch: RiskBook.loss_guard is the authority on lethal loss.
        self.kill_switch_active = self.risk.entries_blocked_reason in {
            "DAILY_LOSS_KILL", "DRAWDOWN_KILL"}
        # Clock: the same signal that drives DEGRADED_CLOCK_SYNC.
        try:
            self.clock_healthy = bool(self.clock.healthy(self.now_ms()))
        except Exception:  # noqa: BLE001 - unmeasurable clock is unhealthy
            self.clock_healthy = False
        # Market data: a decision needs a fresh feed, and the scheduler's own
        # freshness check is the measurement.
        self.market_data_stale = not self._market_feed_healthy()
        # Unknown symbols: reconciliation reports which positions it could not
        # attribute to us. A count alone cannot say WHICH symbol to avoid.
        self.unknown_symbols = set(
            self.account.get("unknown_position_symbols") or ())
        # Ambiguous orders: any lifecycle record whose outcome the exchange has
        # not confirmed. Sending a second order beside one of these is how a
        # single ambiguous response becomes two real positions.
        ambiguous = {
            "SUBMISSION_UNKNOWN", "PARTIAL_UNKNOWN", "EXIT_UNKNOWN"}
        self.pending_ambiguous_orders = [
            {"trade_id": trade_id, "symbol": record.symbol,
             "state": record.state}
            for trade_id, record in sorted(self.lifecycle.records.items())
            if record.state in ambiguous]
        # De-risk: a loss state may only ever REDUCE exposure, never add. The
        # trigger is half the kill threshold, so the book is trimmed before it
        # is frozen, and losses can only lower the leverage cap.
        drawdown = float(self.account.get("drawdown") or 0.0)
        day_return = float(self.account.get("day_return") or 0.0)
        share = float(RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"])
        de_risking = (
            bool(RUNTIME_CONTRACT["de_risk_enabled"])
            and (
                drawdown >= self.risk.drawdown_kill * share
                or day_return <= -self.risk.daily_loss_limit * share))
        # Written to its OWN set: assigning self.de_risk_symbols here would
        # silently erase a de-risk flagged by anything else, and losing a
        # de-risk instruction is strictly worse than keeping a stale one.
        self.loss_de_risk_symbols = (
            set(self.open_trades()) if de_risking else set())

    def _safety_context(self) -> SafetyContext:
        """Every field is measured runtime state; none is decorative."""
        self._refresh_safety_state()
        return SafetyContext(
            kill_switch=bool(self.kill_switch_active),
            reconciliation_state=str(
                self.account.get("reconciliation") or "NOT_RUN"),
            unknown_position_count=self._as_count(
                self.account.get("unknown_positions")),
            unknown_order_count=self._as_count(
                self.account.get("unknown_orders")),
            unknown_symbols=tuple(sorted(self.unknown_symbols)),
            protective_coverage_failed=tuple(
                sorted(self.protective_coverage_failed)),
            stale_market_data=bool(
                self.market_data_stale or not self._market_feed_healthy()),
            entries_blocked_reason=self.risk.entries_blocked_reason,
            de_risk_symbols=tuple(sorted(
                set(self.de_risk_symbols) | set(self.loss_de_risk_symbols))),
            clock_healthy=bool(self.clock_healthy),
            authenticated_stream_healthy=self._authenticated_stream_healthy(),
            market_feed_healthy=self._market_feed_healthy(),
            pending_ambiguous_order_count=len(self.pending_ambiguous_orders),
        )

    def _resolve_intent(self, decision):
        """Explicit action for every open position and every new entry."""
        records = self._sync_position_records()
        marks = {
            symbol: float(
                self.market.latest.get(symbol, {}).get("mark_price")
                or self.market.latest.get(symbol, {}).get("bid_price")
                or trade.entry_price)
            for symbol, trade in self.open_trades().items()}
        forced_flat = (
            decision.abstention_reason == "HISTORICAL_FORCED_FLAT")
        intent = self.intents.resolve(
            slot_ms=decision.slot_ms,
            records=records,
            entry_signals=decision.entry_signals,
            entry_candidates=decision.entry_candidates,
            forced_flat=forced_flat,
            marks=marks,
            safety=self._safety_context())
        self.latest_intent = intent.payload()
        self.latest_position_plans = {
            symbol: plan.payload()
            for symbol, plan in intent.plans.items()}
        return intent

    def _apply_intent(self, intent) -> None:
        """Act only on explicit exits; journal every action durably."""
        for symbol, plan in sorted(intent.plans.items()):
            event_id = (
                f"intent-{intent.slot_ms}-{symbol}-{plan.action}")
            if event_id not in self.journal.event_ids:
                self.journal.append(
                    "POSITION_ACTION", event_id, self.now_ms(), {
                        "trade_id": plan.trade_id,
                        "symbol": symbol,
                        "slot_ms": intent.slot_ms,
                        "action": plan.action,
                        "reason": plan.reason,
                        "exit_reason": plan.exit_reason,
                        "held_ms": plan.held_ms,
                        "model_version": intent.model_version,
                    })
            self.positions.apply_plan(plan)
        if self.mode != "DEMO" or not self.adapter or not self.lease:
            return
        for symbol, plan in sorted(intent.plans.items()):
            if plan.action == "RESIZE_DOWN":
                self._execute_resize_down(plan)
        for plan in intent.exits():
            trade = self.ledger_for(plan.symbol).open.get(plan.symbol)
            if trade is None:
                continue
            price = float(
                self.market.latest.get(plan.symbol, {}).get("mark_price")
                or self.market.latest.get(plan.symbol, {}).get("bid_price")
                or trade.entry_price)
            self._confirmed_close(
                trade, reason=plan.exit_reason, reference_price=price)

    def _execute_signal(self, decision, signal) -> None:
        if signal.symbol in self.open_trades():
            return
        order_started_ms = self.now_ms()
        price = float(
            self.market.latest.get(signal.symbol, {}).get(
                "ask_price" if signal.side == "LONG" else "bid_price", 0))
        if price <= 0:
            return
        equity = float(self.account["equity"])
        portfolio_weights = {
            symbol: (
                row.notional / equity
                * (1 if row.side == "LONG" else -1))
            for symbol, row in self.risk.positions.items()
        }
        candidate_weight = (
            float(signal.maximum_notional_fraction)
            * (1 if signal.side == "LONG" else -1))
        analytics = self.risk_analytics.evaluate(
            self.histories, portfolio_weights,
            candidate_symbol=signal.symbol,
            candidate_weight=candidate_weight)
        self.latest_risk_analytics = dict(analytics)
        risk_config = self.config["risk"]
        context = self._portfolio_context()
        discipline = self.champion.loss_discipline.maximum_level(
            drawdown=context["drawdown"],
            daily_return=context["daily_return"],
            consecutive_losses=context["consecutive_losses"])
        lower_bound = net_edge_lower_bound(
            gross_edge=signal.gross_edge,
            estimated_cost=signal.estimated_cost,
            uncertainty=signal.quality_components["uncertainty"])
        adaptive = self.champion.leverage_policy.select(
            signal.quality_score,
            net_edge=signal.net_edge,
            volatility_penalty=_clip01(
                analytics["candidate_volatility_15m"] / 0.02),
            spread_penalty=signal.quality_components[
                "spread_penalty"],
            depth_penalty=signal.quality_components[
                "depth_penalty"],
            correlation_penalty=_clip01(
                analytics["correlated_existing_fraction"]
                / max(float(
                    risk_config[
                        "maximum_symbol_exposure_fraction"]),
                    1e-12)),
            # AGGREGATE factor beta, not the candidate's own beta: two modest
            # individual betas can still add up to a concentrated factor bet.
            beta_penalty=_clip01(
                analytics["maximum_absolute_aggregate_beta_after"]
                / max(float(
                    risk_config["maximum_absolute_btc_beta"]),
                    1e-12)),
            expected_shortfall_penalty=_clip01(
                analytics["expected_shortfall_fraction"]
                / max(float(
                    risk_config[
                        "maximum_expected_shortfall_fraction"]),
                    1e-12)),
            loss_state=context["loss_state"],
            current_level=context["current_level"],
            adding_to_loser=signal.symbol in set(context["losing_symbols"]),
            level5_already_open=any(
                row.leverage_level == 5
                for row in self.risk.positions.values()),
            maximum_level_allowed=discipline["maximum_level_allowed"],
            net_edge_lower_bound=lower_bound,
        )
        effective_level_number = min(
            int(signal.leverage_level),
            int(adaptive["level"]))
        effective_level = LEVERAGE_LEVELS[
            effective_level_number]
        if effective_level.level <= 0:
            self.journal.append(
                "RISK",
                f"risk-{decision.decision_id}-{signal.symbol}",
                self.now_ms(), {
                    "symbol": signal.symbol,
                    "analytics": analytics,
                    "adaptive_leverage": adaptive,
                    "permission": {
                        "allowed": False,
                        "reasons": [
                            "ADAPTIVE_RISK_REDUCED_TO_FLAT"],
                    },
                })
            return
        latest_bar = self.market.klines_15m[signal.symbol][-1]
        sizing = self.risk_analytics.size(
            equity=equity, price=price,
            risk_fraction=effective_level.risk_fraction,
            volatility_15m=analytics["candidate_volatility_15m"],
            maximum_notional_fraction=(
                effective_level.maximum_notional_fraction),
            quote_volume_15m=latest_bar.quote_volume)
        notional = sizing["notional"]
        risk_fraction = sizing["risk_fraction"]
        permission = self.risk.permit_entry(
            symbol=signal.symbol, notional=notional,
            equity=equity, risk_fraction=risk_fraction,
            # AGGREGATE beta after adding the candidate, not the candidate's
            # own beta: three individually-permitted positions must not be
            # able to exceed the aggregate limit silently.
            beta_after=analytics["maximum_absolute_aggregate_beta_after"],
            expected_shortfall_after=analytics[
                "expected_shortfall_fraction"],
            correlated_factor_fraction_after=analytics[
                "correlated_factor_fraction"])
        configuration = None
        execution_blocks = []
        initial_margin = (
            notional / max(effective_level.leverage, 1))
        liquidation_distance_floor = (
            0.55 / float(effective_level.leverage))
        if sizing["stop_fraction"] >= liquidation_distance_floor:
            execution_blocks.append(
                "LIQUIDATION_BUFFER_INSUFFICIENT")
        if initial_margin > equity * 0.95:
            execution_blocks.append(
                "ISOLATED_MARGIN_INSUFFICIENT")
        if permission["allowed"] and not execution_blocks:
            configuration = (
                self.adapter.ensure_symbol_configuration(
                    signal.symbol,
                    leverage=effective_level.leverage))
            if (
                notional
                > float(configuration["maximum_notional"])
                + 1e-12
            ):
                execution_blocks.append(
                    "LEVERAGE_BRACKET_MAX_NOTIONAL")
        permission = {
            **permission,
            "allowed": (
                permission["allowed"]
                and not execution_blocks),
            "reasons": (
                list(permission["reasons"])
                + execution_blocks),
        }
        self.journal.append(
            "RISK", f"risk-{decision.decision_id}-{signal.symbol}",
            self.now_ms(), {
                "symbol": signal.symbol,
                "analytics": analytics,
                "adaptive_leverage": {
                    **adaptive,
                    "source_level": int(signal.leverage_level),
                    "effective_level": effective_level.level,
                    "effective_leverage":
                        effective_level.leverage,
                    "risk_fraction":
                        effective_level.risk_fraction,
                    "maximum_notional_fraction":
                        effective_level.maximum_notional_fraction,
                    "penalties_only_reduce": True,
                },
                "sizing": sizing,
                "initial_margin_usdt": initial_margin,
                "liquidation_distance_floor":
                    liquidation_distance_floor,
                "symbol_configuration": configuration,
                "permission": permission,
            })
        if not permission["allowed"]:
            return
        if effective_level.leverage not in {2, 3, 4, 5, 6}:
            return
        quantity = sizing["quantity"]
        side = "BUY" if signal.side == "LONG" else "SELL"
        limit = price * (1.0002 if side == "BUY" else 0.9998)
        trade_id = (
            f"trade-{decision.decision_id}-{signal.symbol}")
        self.lifecycle.create(
            trade_id=trade_id, symbol=signal.symbol,
            side=signal.side,
            exchange_event_id=(
                f"signal-{decision.decision_id}-{signal.symbol}"))
        self.lifecycle.transition(
            trade_id, "DECISION",
            exchange_event_id=decision.decision_id,
            payload={
                "decision_id": decision.decision_id,
                "entry_regime": self.regime,
                "engine": CHAMPION_ID,
                "leverage_level": effective_level.level,
                "leverage": effective_level.leverage,
                "risk_fraction": risk_fraction,
                "maximum_notional_fraction":
                    effective_level.maximum_notional_fraction,
                "initial_margin_usdt": initial_margin,
            })
        self.lifecycle.transition(
            trade_id, "ORDER_INTENT",
            exchange_event_id=f"intent-{decision.decision_id}",
            payload={"active_intent_id": decision.decision_id})
        response = self.adapter.send(
            self.lease, intent_id=decision.decision_id,
            symbol=signal.symbol, side=side, quantity=quantity,
            style="MARKETABLE_LIMIT", price=limit)
        client_id = (
            response.get("clientOrderId")
            or response.get("newClientOrderId"))
        self.lifecycle.transition(
            trade_id, "ORDER_SUBMITTED",
            exchange_event_id=f"submitted-{client_id}",
            payload={
                "normal_client_id": client_id,
                "normal_order_id": response.get("orderId"),
            })
        self.counters["orders"] += 1
        self.ledger.order_count += 1
        fill = response
        authenticated = self._wait_order_event(
            client_id, timeout_seconds=3.0)
        if authenticated and authenticated.get("kind") in {
            "PARTIAL_FILL", "FILLED",
        }:
            fill = {
                **response,
                "status": (
                    "FILLED" if authenticated["kind"] == "FILLED"
                    else "PARTIALLY_FILLED"),
                "executedQty": authenticated["cumulative_quantity"],
                "cumQuote": authenticated["cumulative_quote"],
                "avgPrice": authenticated["average_price"],
            }
        terminal = {"FILLED", "CANCELED", "EXPIRED", "REJECTED"}
        for _ in range(5):
            if str(fill.get("status")) in terminal:
                break
            self.sleep(1)
            fill = self.adapter.rest.query_order(
                signal.symbol, client_id)
        executed = float(fill.get("executedQty", 0))
        if str(fill.get("status")) not in terminal:
            if executed <= 0:
                current_price = float(
                    self.market.latest.get(signal.symbol, {}).get(
                        "ask_price" if signal.side == "LONG"
                        else "bid_price", price))
                replacement_price = current_price * (
                    1.0002 if side == "BUY" else 0.9998)
                fill = self.adapter.cancel_replace(
                    self.lease, intent_id=decision.decision_id,
                    symbol=signal.symbol, side=side,
                    quantity=quantity, price=replacement_price,
                    original_client_id=client_id, sequence=1)
                self.counters["orders"] += 1
                self.ledger.order_count += 1
                client_id = fill.get("clientOrderId")
                for _ in range(5):
                    if str(fill.get("status")) in terminal:
                        break
                    self.sleep(1)
                    fill = self.adapter.rest.query_order(
                        signal.symbol, client_id)
            if str(fill.get("status")) not in terminal:
                fill = self.adapter.cancel_owned(
                    self.lease, symbol=signal.symbol,
                    client_id=client_id)
        delta = self.adapter.fill_delta(client_id, fill)
        filled = float(delta["delta_quantity"])
        if filled <= 0:
            return
        fill_price = (
            float(fill.get("avgPrice", 0))
            or float(delta["delta_quote"]) / filled
            or price)
        self.counters["fills"] += 1
        self.ledger.fill_count += 1
        entry_fee = (
            float(authenticated.get("commission_cumulative", 0))
            if authenticated else self.adapter.order_fees(
                signal.symbol, fill, order_started_ms))
        lifecycle_record = self.lifecycle.records[trade_id]
        if lifecycle_record.state != "FILLED":
            self.lifecycle.apply_cumulative_fill(
                trade_id,
                cumulative_quantity=fill.get("executedQty", filled),
                cumulative_quote=fill.get("cumQuote", delta["delta_quote"]),
                commission=entry_fee,
                realized_pnl=(
                    authenticated.get(
                        "realized_pnl_cumulative", 0)
                    if authenticated else 0),
                filled=True,
                exchange_event_id=f"rest-fill-{client_id}")
        entry_slippage = (
            (fill_price - price) * filled
            if signal.side == "LONG"
            else (price - fill_price) * filled)
        self.journal.append(
            "FILL",
            f"fill-{client_id}-{fill.get('executedQty', filled)}",
            self.now_ms(), {
                "client_order_id": client_id,
                "order_id": fill.get("orderId"),
                "symbol": signal.symbol,
                "side": signal.side,
                "quantity": filled,
                "price": fill_price,
                "fees": entry_fee,
                "slippage": entry_slippage,
                "cumulative": delta["cumulative_quantity"],
            })
        stop_pct = float(sizing["stop_fraction"])
        stop = fill_price * (
            1 - stop_pct if signal.side == "LONG" else 1 + stop_pct)
        self.lifecycle.transition(
            trade_id, "PROTECTION_PENDING",
            exchange_event_id=f"protection-intent-{client_id}")
        try:
            protection = self.adapter.protect_or_flatten(
                self.lease, intent_id=decision.decision_id,
                symbol=signal.symbol, side=signal.side,
                quantity=filled, stop_price=stop,
                take_profit_price=None)
        except Exception:
            self.risk.entries_blocked_reason = "PROTECTION_FAILURE"
            if self.lifecycle.records[trade_id].state == "PROTECTION_PENDING":
                self.lifecycle.transition(
                    trade_id, "PROTECTION_FAILED",
                    exchange_event_id=f"protection-failed-{client_id}")
            raise
        stop_client_algo_id = (
            protection.get("stop", {}).get("clientAlgoId"))
        self.lifecycle.transition(
            trade_id, "PROTECTED",
            exchange_event_id=f"protected-{stop_client_algo_id}",
            payload={
                "client_algo_id": stop_client_algo_id,
                "algo_id": protection.get("stop", {}).get("algoId"),
                "stop_client_algo_id": stop_client_algo_id,
                "initial_risk_usdt": sizing["risk_usdt"],
            })
        now = self.now_ms()
        self.champion.mark_entered(signal.symbol, now)
        trade = OpenTrade(
            trade_id=trade_id,
            signal_event_id=(
                f"signal-{decision.decision_id}-{signal.symbol}"),
            decision_id=decision.decision_id,
            symbol=signal.symbol, side=signal.side,
            engine=signal.engine, entry_regime=self.regime,
            entry_time_ms=now, entry_price=fill_price,
            quantity=filled, initial_risk_usdt=sizing["risk_usdt"],
            leverage_level=effective_level.level,
            leverage=effective_level.leverage,
            risk_fraction=risk_fraction,
            maximum_notional_fraction=(
                effective_level.maximum_notional_fraction),
            initial_margin_usdt=initial_margin,
            fees=entry_fee, slippage=entry_slippage,
            stop_client_id=(
                stop_client_algo_id),
            take_profit_client_id=None)
        self.ledger.open_trade(trade)
        self.risk.positions[signal.symbol] = PositionRisk(
            symbol=signal.symbol, side=signal.side,
            notional=filled * fill_price,
            open_risk_fraction=risk_fraction,
            first_fill_ms=now, entry_price=fill_price,
            current_price=fill_price,
            leverage_level=effective_level.level)
        self.account["positions"] = len(self.open_trades())
        coverage = verify_protective_coverage(
            {
                "symbol": signal.symbol,
                "positionAmt": (
                    filled if signal.side == "LONG" else -filled),
            },
            self.adapter.rest.open_algo_orders(signal.symbol),
            self.adapter.rest.open_orders(signal.symbol))
        self.account["protective_coverage"] = coverage["status"]
        if coverage["status"] != "PASS":
            self.risk.entries_blocked_reason = (
                "EXCHANGE_PROTECTIVE_COVERAGE_FAILURE")
            raise RuntimeErrorB21(
                "exchange protective coverage failed after entry")
        self._checkpoint()

    def _cancel_protection(self, trade: OpenTrade) -> None:
        if not self.adapter or not self.lease:
            raise RuntimeErrorB21("cannot cancel protection offline")
        for client_id in (
                trade.stop_client_id, trade.take_profit_client_id):
            if not client_id:
                continue
            try:
                order = self.adapter.rest.query_algo(
                    client_algo_id=client_id)
                if str(
                    order.get("algoStatus")
                    or order.get("status")
                ) in {"NEW", "WORKING", "PENDING_CANCEL"}:
                    self.adapter.cancel_owned_algo(
                        self.lease,
                        client_algo_id_value=client_id)
            except ExecutionError:
                self.risk.entries_blocked_reason = (
                    "PROTECTION_RECONCILIATION_FAILURE")
                raise

    def _confirmed_close(self, trade: OpenTrade, *, reason: str,
                         reference_price: float) -> None:
        if not self.adapter or not self.lease:
            raise RuntimeErrorB21("cannot close Demo position offline")
        lifecycle = self.lifecycle.records.get(trade.trade_id)
        exit_intent_id = f"{trade.decision_id}-{reason}"
        if lifecycle and lifecycle.state in {
            "PROTECTED", "MANAGED", "PROTECTION_FAILED",
        }:
            self.lifecycle.transition(
                trade.trade_id, "EXIT_PENDING",
                exchange_event_id=f"exit-intent-{reason}-{self.now_ms()}",
                payload={"active_intent_id": exit_intent_id})
        started = self.now_ms()
        response = self.adapter.close_position(
            self.lease,
            intent_id=exit_intent_id,
            symbol=trade.symbol, side=trade.side,
            quantity=trade.quantity)
        client_id = response.get("clientOrderId")
        if lifecycle:
            lifecycle.normal_client_ids.append(str(client_id))
        fill = response
        authenticated = self._wait_order_event(
            client_id, timeout_seconds=3.0)
        if authenticated and authenticated.get("kind") == "FILLED":
            fill = {
                **response, "status": "FILLED",
                "executedQty": authenticated["cumulative_quantity"],
                "cumQuote": authenticated["cumulative_quote"],
                "avgPrice": authenticated["average_price"],
            }
        for _ in range(10):
            if str(fill.get("status")) == "FILLED":
                break
            self.sleep(0.5)
            fill = self.adapter.rest.query_order(
                trade.symbol, client_id)
        delta = self.adapter.fill_delta(client_id, fill)
        filled = float(delta["delta_quantity"])
        if (
            str(fill.get("status")) != "FILLED"
            or filled + 1e-12 < trade.quantity
        ):
            self.risk.entries_blocked_reason = (
                "EXIT_CONFIRMATION_FAILURE")
            self.adapter.entries_blocked_reason = (
                "EXIT_CONFIRMATION_FAILURE")
            raise RuntimeErrorB21(
                "reduce-only exit was not fully confirmed")
        # Exposure is confirmed closed before protection is touched.
        self._cancel_protection(trade)
        if lifecycle and self.lifecycle.records[
                trade.trade_id].state in {"EXIT_PENDING", "EXIT_UNKNOWN"}:
            self.lifecycle.transition(
                trade.trade_id, "CLOSED",
                exchange_event_id=f"rest-exit-fill-{client_id}",
                payload={
                    "normal_client_id": client_id,
                    "normal_order_id": fill.get("orderId"),
                })
        exit_price = (
            float(fill.get("avgPrice", 0))
            or float(delta["delta_quote"]) / filled
            or reference_price)
        fee = (
            float(authenticated.get("commission_cumulative", 0))
            if authenticated else self.adapter.order_fees(
                trade.symbol, fill, started))
        funding_total = self.adapter.funding_cost(
            trade.symbol, trade.entry_time_ms, self.now_ms())
        funding = funding_total - trade.funding
        slippage = (
            (reference_price - exit_price) * filled
            if trade.side == "LONG"
            else (exit_price - reference_price) * filled)
        self.counters["fills"] += 1
        self.ledger.fill_count += 1
        now = self.now_ms()
        self.journal.append(
            "FILL",
            f"fill-{client_id}-{fill.get('executedQty', filled)}",
            now, {
                "client_order_id": client_id,
                "order_id": fill.get("orderId"),
                "symbol": trade.symbol,
                "side": (
                    "SHORT" if trade.side == "LONG" else "LONG"),
                "quantity": filled,
                "price": exit_price,
                "fees": fee,
                "funding": funding,
                "slippage": slippage,
                "reduce_only": True,
                "exit_reason": reason,
            })
        closed = self.ledger_for(trade.symbol).close_trade(
            trade.symbol, exit_time_ms=now, exit_price=exit_price,
            exit_regime=self.regime, exit_reason=reason,
            fees=fee, funding=funding, slippage=slippage)
        self._attribute_closed(closed, reason=f"cierre confirmado {reason}")
        self.journal.append(
            "ACCOUNTING", f"close-{closed.trade_id}-{now}",
            now, asdict(closed))
        self.risk.positions.pop(trade.symbol, None)
        if lifecycle and self.lifecycle.records[
                trade.trade_id].state == "CLOSED":
            self.lifecycle.transition(
                trade.trade_id, "RECONCILED",
                exchange_event_id=f"close-reconciled-{now}")
        self._checkpoint()

    def _manage_positions(self) -> None:
        now = self.now_ms()
        normal_orders = (
            self.adapter.rest.open_orders()
            if self.adapter and self.lease else [])
        algo_orders = (
            self.adapter.rest.open_algo_orders()
            if self.adapter and self.lease else [])
        for symbol, trade in list(self.open_trades().items()):
            latest = self.market.latest.get(symbol, {})
            price = float(
                latest.get("mark_price") or latest.get("bid_price") or 0)
            if price <= 0:
                continue
            trade.mark(price, now)
            self.risk.positions[symbol].current_price = price
            coverage = verify_protective_coverage(
                {
                    "symbol": symbol,
                    "positionAmt": (
                        trade.quantity if trade.side == "LONG"
                        else -trade.quantity),
                },
                algo_orders, normal_orders)
            if coverage["status"] != "PASS" and self.adapter and self.lease:
                self.risk.entries_blocked_reason = (
                    "PROTECTIVE_COVERAGE_REPAIR")
                self.protective_coverage_failed.add(symbol)
                stop_distance = (
                    trade.initial_risk_usdt
                    / max(trade.quantity, 1e-12))
                stop_price = (
                    trade.entry_price - stop_distance
                    if trade.side == "LONG"
                    else trade.entry_price + stop_distance)
                # The repaired protection identity MUST become durable, or a
                # restart cannot recognise it: B21.3.1 discarded this response
                # entirely, so a repaired stop looked like an unknown order.
                repaired = self.adapter.protect_or_flatten(
                    self.lease, intent_id=trade.decision_id,
                    symbol=symbol, side=trade.side,
                    quantity=trade.quantity,
                    stop_price=stop_price,
                    take_profit_price=None)
                self._persist_protection_repair(
                    trade, repaired, stop_price=stop_price)
            forced = self.ttl.forced_flat(trade.entry_time_ms, now)
            if forced and self.adapter and self.lease:
                self._confirmed_close(
                    trade, reason="TTL_FORCED_FLAT",
                    reference_price=price)
        self.account["positions"] = len(self.open_trades())

    def _execute_resize_down(self, plan) -> dict | None:
        """Real partial de-risk: a reduceOnly order, never a reversal.

        RESIZE_DOWN was declared by the intent model but only full exits were
        ever transmitted, so a declared action was not executable.  Reducing
        exposure can never create new risk, which is why it is implemented
        rather than removed.
        """
        symbol = plan.symbol
        trade = self.ledger_for(symbol).open.get(symbol)
        record = self.positions.records.get(symbol)
        if trade is None or record is None:
            return None
        current = float(trade.quantity)
        target = float(plan.target_quantity or 0.0)
        if target <= 0 or target >= current:
            return None
        reduce_by = current - target
        try:
            quantised, _ = self.adapter.quantize(
                symbol, reduce_by, None, enforce_min_notional=False)
            remaining_text, _ = self.adapter.quantize(
                symbol, target, None, enforce_min_notional=False)
        except Exception as exc:  # noqa: BLE001 - quantisation refusal
            self._journal_once(
                "RISK", f"resize-refused-{plan.slot_ms}-{symbol}", {
                    "symbol": symbol, "reason": "QUANTISATION_REFUSED",
                    "detail": type(exc).__name__,
                    "requested_reduction": reduce_by})
            return None
        reduce_quantity = float(quantised)
        remaining = float(remaining_text)
        if reduce_quantity <= 0 or remaining <= 0:
            # A dust remainder is worse than no resize: refuse and keep the
            # position whole so the ordinary exit path handles it.
            self._journal_once(
                "RISK", f"resize-dust-{plan.slot_ms}-{symbol}", {
                    "symbol": symbol, "reason": "REMAINDER_WOULD_BE_DUST",
                    "current": current, "target": target})
            return None
        exit_side = "SELL" if trade.side == "LONG" else "BUY"
        sequence = 900 + int(record.resize_count)
        response = self.adapter.send(
            self.lease, intent_id=trade.decision_id, symbol=symbol,
            side=exit_side, quantity=reduce_quantity,
            style="TAKER_MARKET", reduce_only=True, phase="EXIT",
            sequence=sequence)
        # A market ack routinely reports executedQty as the STRING "0", which is
        # truthy, so `response.get("executedQty") or reduce_quantity` evaluated
        # to 0.0 and the runtime recorded that it had reduced NOTHING while the
        # exchange had really reduced the position.  Observed on Demo: the
        # journal said reduced_by 0.0012 and target_quantity 0.0024 in the same
        # record, risk and margin stayed at pre-resize size, and the later exit
        # asked to close twice what was left -- saved only by reduceOnly.
        #
        # The fill is therefore confirmed, never assumed: the authenticated
        # stream first, then the order itself, and finally the exchange position,
        # which is the only authority on how much is actually left.
        filled = self._confirmed_reduction(
            symbol, response, requested=reduce_quantity, before=current)
        if filled is None:
            self._journal_once(
                "RISK", f"resize-unconfirmed-{plan.slot_ms}-{symbol}", {
                    "symbol": symbol, "reason": "REDUCTION_UNCONFIRMED",
                    "requested": reduce_quantity,
                    "client_order_id": response.get("clientOrderId"),
                })
            # Refusing to update local state on an unconfirmed reduction is the
            # conservative side: risk stays overstated, never understated.
            self.risk.entries_blocked_reason = "RESIZE_UNCONFIRMED"
            return None
        new_quantity = max(0.0, current - filled)
        if new_quantity <= 0:
            # Never let a de-risk step invert or fully close silently.
            new_quantity = remaining
        fill_price, reduction_fees, economics_source = self._reduction_economics(
            symbol, response, quantity=filled,
            since_ms=int(trade.entry_time_ms),
            fallback_price=float(
                self.market.latest.get(symbol, {}).get("mark_price")
                or trade.entry_price))
        scale = new_quantity / current if current > 0 else 0.0
        # La comision de entrada se reparte: la parte del tramo reducido se
        # realiza con el, y solo la del remanente sigue viva en el trade. Asi la
        # suma de comisiones parciales y finales es exactamente la del exchange.
        entry_fee_share = float(trade.fees) * (1.0 - scale)
        realization_fees = float(reduction_fees) + entry_fee_share
        trade.quantity = new_quantity
        trade.initial_risk_usdt = float(trade.initial_risk_usdt) * scale
        record.current_quantity = new_quantity
        record.current_risk_fraction = (
            float(record.current_risk_fraction) * scale)
        record.isolated_margin = float(record.isolated_margin) * scale
        record.resize_count = int(record.resize_count) + 1
        position_risk = self.risk.positions.get(symbol)
        if position_risk is not None:
            position_risk.notional = new_quantity * float(trade.entry_price)
            position_risk.open_risk_fraction = (
                float(position_risk.open_risk_fraction) * scale)
        # The protective stop must match the remaining position.
        stop_price = record.current_stop
        if stop_price is None:
            distance = (
                float(trade.initial_risk_usdt) / max(new_quantity, 1e-12))
            stop_price = (
                float(trade.entry_price) - distance if trade.side == "LONG"
                else float(trade.entry_price) + distance)
        previous_stop_id = trade.stop_client_id
        try:
            # Secuencia propia de este resize, de modo que el stop se instale de
            # verdad para el remanente en lugar de encontrar el anterior y
            # conservarlo a la cantidad previa. Se instala el nuevo ANTES de
            # cancelar el viejo: una sobrecobertura momentanea entre dos ordenes
            # reduceOnly es inocua, un hueco sin stop no lo es.
            repaired = self.adapter.protect_or_flatten(
                self.lease, intent_id=trade.decision_id, symbol=symbol,
                side=trade.side, quantity=new_quantity,
                stop_price=float(stop_price), take_profit_price=None,
                sequence=int(record.resize_count))
            self._persist_protection_repair(
                trade, repaired, stop_price=float(stop_price))
            new_stop_id = trade.stop_client_id
            if previous_stop_id and previous_stop_id != new_stop_id:
                try:
                    self.adapter.cancel_owned_algo(
                        self.lease, client_algo_id_value=previous_stop_id)
                except ExecutionError:
                    # El stop viejo sobrevive: es sobrecobertura reduceOnly, no
                    # falta de proteccion, y queda registrado en lugar de
                    # afirmar una reinstalacion limpia que no ocurrio.
                    self._journal_once(
                        "RISK",
                        f"resize-stale-stop-{plan.slot_ms}-{symbol}", {
                            "symbol": symbol,
                            "reason": "PREVIOUS_STOP_NOT_CANCELLED",
                            "previous_stop_client_algo_id": previous_stop_id,
                            "new_stop_client_algo_id": new_stop_id,
                            "consequence": "OVER_COVERAGE_NOT_UNDER_COVERAGE",
                        })
        except Exception as exc:  # noqa: BLE001 - fail closed, but say why
            # Falla cerrado, pero deja el tipo de excepcion en el journal: un
            # TypeError de programacion no puede parecer un problema del
            # exchange, que es como se pierden horas buscando en el sitio
            # equivocado.
            self.protective_coverage_failed.add(symbol)
            self.risk.entries_blocked_reason = "PROTECTION_FAILURE"
            self._journal_once(
                "RISK", f"resize-protection-failed-{plan.slot_ms}-{symbol}", {
                    "symbol": symbol, "reason": "PROTECTION_FAILURE",
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:200],
                })
        payload = {
            "trade_id": trade.trade_id, "symbol": symbol,
            "slot_ms": plan.slot_ms, "action": "RESIZE_DOWN",
            "reason": plan.reason, "exit_reason": None,
            "reduced_by": reduce_quantity,
            "target_quantity": new_quantity,
            "current_stop": float(stop_price),
            "resize_count": record.resize_count,
            "model_version": RUNTIME_CONTRACT_VERSION,
        }
        # El hecho economico completo de la reduccion. B21.3.2 registraba
        # cantidad, riesgo y margen pero ni precio de fill, ni comisiones, ni
        # P&L realizado parcial, de modo que la mitad reducida en el exchange
        # desaparecia de la contabilidad y reaparecia como una diferencia de
        # reconciliacion que nadie podia explicar.
        realization = PartialRealizationEvent.compute(
            trade_id=trade.trade_id, symbol=symbol, side=trade.side,
            slot_ms=int(plan.slot_ms), entry_price=float(trade.entry_price),
            fill_price=float(fill_price), reduced_quantity=filled,
            remaining_quantity=new_quantity, fees=realization_fees,
            attribution=self.attribution_of_trade(trade),
            reason=str(plan.reason), resize_count=record.resize_count,
            entry_fee_share=entry_fee_share,
            economics_source=economics_source,
            order_id=str(response.get("orderId") or ""),
            client_order_id=str(response.get("clientOrderId") or ""))
        payload.update(realization.payload())
        # EXACTAMENTE una vez. La identidad es (trade, numero de resize), asi que
        # un reinicio, un replay del journal, una respuesta ambigua o el user
        # stream llegando antes que el REST no pueden contabilizar dos veces el
        # mismo tramo. Duplicar una reduccion es tan grave como omitirla: la
        # omision falsea el P&L y la duplicacion lo falsea al doble.
        if economics_source != "USER_TRADES":
            # La reduccion YA se ejecuto, asi que no se puede deshacer: lo que
            # se puede es no fingir que la cifra es exacta. La reconciliacion
            # vera la diferencia y cerrara entradas, que es el lado seguro.
            self._journal_once(
                "RISK", f"resize-economics-estimated-{plan.slot_ms}-{symbol}", {
                    "symbol": symbol, "trade_id": trade.trade_id,
                    "reason": "REDUCTION_ECONOMICS_NOT_MEASURED",
                    "economics_source": economics_source,
                    "consequence": "PARTIAL_FEES_AND_PRICE_ARE_ESTIMATES",
                })
        identity = f"{trade.trade_id}::{record.resize_count}"
        if identity in self.recorded_partials:
            self._journal_once(
                "RISK", f"partial-duplicate-refused-{identity}", {
                    "trade_id": trade.trade_id,
                    "resize_count": record.resize_count,
                    "reason": "PARTIAL_ALREADY_RECORDED",
                })
        else:
            self.recorded_partials.add(identity)
            self.partial_realizations.append(realization.payload())
            self.attribution.attribute(
                realization.attribution, realization.realized_pnl,
                reason=f"reduccion parcial {plan.reason}",
                reference=trade.trade_id, timestamp_ms=self.now_ms())
            # El tramo reducido ya no forma parte de la posicion abierta, asi
            # que su resultado no puede seguir viviendo en el P&L no realizado.
            trade.realized_partial_pnl = float(
                getattr(trade, "realized_partial_pnl", 0.0)
            ) + realization.realized_pnl
            trade.fees_booked = float(
                getattr(trade, "fees_booked", 0.0)) + realization_fees
            trade.fees = float(trade.fees) - entry_fee_share
            self._journal_once(
                "PARTIAL_REALIZATION",
                f"partial-{trade.trade_id}-{record.resize_count}",
                realization.payload())
        event_id = f"resize-{plan.slot_ms}-{symbol}-{record.resize_count}"
        if event_id not in self.journal.event_ids:
            self.journal.append(
                "POSITION_ACTION", event_id, self.now_ms(), payload)
        self.counters["resize_downs"] = (
            int(self.counters.get("resize_downs", 0)) + 1)
        self._checkpoint()
        return payload

    def attribution_of_trade(self, trade) -> str:
        return classify_attribution(
            engine=getattr(trade, "engine", None),
            regime=getattr(trade, "entry_regime", None),
            trade_id=getattr(trade, "trade_id", None),
            decision_id=getattr(trade, "decision_id", None))

    def _reduction_economics(self, symbol: str, response: dict, *,
                             quantity: float, since_ms: int,
                             fallback_price: float
                             ) -> tuple[float, float, str]:
        """Precio de fill y comisiones REALES del tramo reducido.

        Los user trades del exchange son la autoridad: el ack de una market no
        trae precio medio fiable. Si no se pueden leer, se usa la marca como
        precio y se estima la comisión con la tasa taker congelada, y eso queda
        dicho en el registro en lugar de fingir precisión que no hay.
        """
        client_id = str(response.get("clientOrderId") or "")
        try:
            trades = self.adapter.rest.user_trades(symbol, int(since_ms))
        except Exception:  # noqa: BLE001 - se degrada de forma declarada
            trades = []
        matched = [
            row for row in trades
            if not client_id or str(row.get("orderId", "")) == str(
                response.get("orderId", "")) or client_id in str(
                row.get("clientOrderId", ""))]
        rows = matched or []
        filled = sum(float(r.get("qty", 0) or 0) for r in rows)
        if filled > 0:
            price = sum(
                float(r.get("price", 0) or 0) * float(r.get("qty", 0) or 0)
                for r in rows) / filled
            fees = sum(abs(float(r.get("commission", 0) or 0)) for r in rows)
            return float(price), float(fees), "USER_TRADES"
        acked_price = float(response.get("avgPrice", 0) or 0)
        price = acked_price if acked_price > 0 else float(fallback_price)
        taker = float(
            self.config.get("costs", {}).get("taker_fee_rate", 0.0005)
            if isinstance(self.config.get("costs"), dict) else 0.0005)
        # Estimado, y dicho. Sin este marcador una comision inventada entraba
        # en el journal indistinguible de una medida por el exchange, y la
        # identidad parcial + final = total dejaba de cuadrar sin que nada lo
        # explicara.
        return (
            price, abs(float(quantity)) * price * taker,
            "ESTIMATED_FROM_MARK")

    def _confirmed_reduction(self, symbol: str, response: dict, *,
                             requested: float, before: float):
        """How much a reduceOnly order really reduced, confirmed not assumed.

        Returns ``None`` when it cannot be established, because acting on a
        guess here mis-states risk, margin and every later exit size.
        """
        # A positive executedQty on the ack is already the exchange telling us
        # what it filled; only a zero or absent value needs confirming, and it
        # is exactly that case -- the STRING "0" -- that used to be read as
        # "reduced nothing".
        acked = float(response.get("executedQty", 0) or 0)
        if acked > 0:
            return min(acked, before)
        client_id = str(response.get("clientOrderId") or "")
        if client_id:
            # Short window on purpose: a taker reduceOnly fills in well under a
            # second, the ack fast path above covers the normal case, and the
            # exchange position below is authoritative regardless.
            event = self._wait_order_event(client_id, timeout_seconds=5)
            if event and event.get("kind") == "FILLED":
                quantity = float(event.get("cumulative_quantity", 0) or 0)
                if quantity > 0:
                    return min(quantity, before)
            for _ in range(20):
                try:
                    current = self.adapter.rest.query_order(symbol, client_id)
                except Exception:  # noqa: BLE001 - fall through to positions
                    break
                executed = float(current.get("executedQty", 0) or 0)
                status = str(current.get("status", ""))
                if status in {"FILLED", "CANCELED", "EXPIRED", "REJECTED"}:
                    return min(executed, before) if executed > 0 else None
                self.sleep(0.25)
        # The exchange position is the final authority on what is left.
        try:
            remaining_on_exchange = next((
                abs(float(row.get("positionAmt", 0) or 0))
                for row in self.adapter.rest.positions()
                if row.get("symbol") == symbol), None)
        except Exception:  # noqa: BLE001 - unconfirmed is the honest answer
            return None
        if remaining_on_exchange is None:
            return None
        reduction = before - remaining_on_exchange
        return reduction if reduction > 0 else None

    def _persist_protection_repair(self, trade, repaired: dict, *,
                                   stop_price: float) -> dict:
        """Make a repaired stop durable: IDs, record, journal, checkpoint.

        Without this the exchange holds a protective order the runtime cannot
        claim after a restart, so reconciliation would classify our own stop as
        an unknown order and the position would look unprotected.
        """
        stop = dict((repaired or {}).get("stop") or {})
        stop_client_algo_id = str(stop.get("clientAlgoId") or "")
        stop_algo_id = stop.get("algoId")
        record = self.positions.records.get(trade.symbol)
        lifecycle = self.lifecycle.records.get(trade.trade_id)
        if lifecycle is not None and stop_client_algo_id:
            # A repair means coverage was lost and then restored, and the
            # lifecycle machine says so explicitly: neither MANAGED nor
            # PROTECTED may jump straight back to PROTECTED, so the loss is
            # recorded first.  Forcing the jump raised LifecycleError on the
            # very first real repair, which would have propagated out of
            # _manage_positions and stopped the engine while a position was
            # open and unprotected -- the worst possible moment.
            if lifecycle.state in {"MANAGED", "PROTECTED"}:
                self.lifecycle.transition(
                    trade.trade_id, "PROTECTION_FAILED",
                    exchange_event_id=(
                        f"protection-lost-{trade.trade_id}-"
                        f"{stop_client_algo_id}"),
                    payload={"reason": "PROTECTIVE_COVERAGE_FAILED"})
            if "PROTECTED" in LIFECYCLE_TRANSITIONS.get(
                    self.lifecycle.records[trade.trade_id].state, set()):
                self.lifecycle.transition(
                    trade.trade_id, "PROTECTED",
                    exchange_event_id=(
                        f"protection-repair-{stop_client_algo_id}"),
                    payload={
                        "client_algo_id": stop_client_algo_id,
                        "algo_id": stop_algo_id,
                        "stop_client_algo_id": stop_client_algo_id,
                    })
        if stop_client_algo_id:
            trade.stop_client_id = stop_client_algo_id
        if record is not None:
            record.current_stop = float(stop_price)
            record.protection_state = (
                "PROTECTED" if stop_client_algo_id else "PROTECTION_FAILED")
        payload = {
            "trade_id": trade.trade_id,
            "symbol": trade.symbol,
            "slot_ms": int(self.last_decision_slot or 0),
            "action": "PROTECTION_REPAIRED",
            "reason": "PROTECTIVE_COVERAGE_REPAIR",
            "exit_reason": None,
            "stop_client_algo_id": stop_client_algo_id or None,
            "algo_id": stop_algo_id,
            "current_stop": float(stop_price),
            "protection_state": (
                "PROTECTED" if stop_client_algo_id else "PROTECTION_FAILED"),
            "model_version": RUNTIME_CONTRACT_VERSION,
        }
        event_id = (
            f"protection-repair-{trade.trade_id}-{stop_client_algo_id}"
            if stop_client_algo_id
            else f"protection-repair-failed-{trade.trade_id}-{self.now_ms()}")
        if event_id not in self.journal.event_ids:
            self.journal.append(
                "POSITION_ACTION", event_id, self.now_ms(), payload)
        if stop_client_algo_id:
            # Coverage is restored; clear the block that the repair raised.
            self.protective_coverage_failed.discard(trade.symbol)
            if self.risk.entries_blocked_reason == (
                    "PROTECTIVE_COVERAGE_REPAIR"):
                self.risk.entries_blocked_reason = None
        else:
            self.protective_coverage_failed.add(trade.symbol)
        self._checkpoint()
        return payload

    def _reconcile(self) -> None:
        if not self.adapter or not self.owner or not self.lease:
            return
        now = self.now_ms()
        if now - self.last_reconcile_ms < 15_000:
            return
        result = reconcile_account(
            self.adapter.rest, self._own_positions())
        account_snapshot = self.adapter.rest.account()
        equity = float(account_snapshot.get("totalMarginBalance", 0))
        if equity <= 0:
            raise RuntimeErrorB21("Demo equity invalid during reconcile")
        day = now // 86_400_000
        new_day = self.equity_day != day
        if new_day:
            self.equity_day = day
            self.day_start_equity = equity
        self.peak_equity = max(self.peak_equity or equity, equity)
        self.day_start_equity = self.day_start_equity or equity
        self.drawdown = max(
            0.0, (self.peak_equity - equity)
            / max(self.peak_equity, 1e-12))
        day_return = (
            equity / max(self.day_start_equity, 1e-12) - 1)
        self.risk.loss_guard(
            day_return=day_return,
            drawdown_fraction=self.drawdown)
        self.account["equity"] = equity
        self.account["day_return"] = day_return
        self.account["drawdown"] = self.drawdown
        ledger_equity = self.ledger.reconcile_equity(
            equity,
            day_boundary=new_day,
            exchange_payload=account_snapshot)
        local_net = sum(
            row.net_pnl for row in self.ledger.closed)
        equity_change = (
            equity - self.ledger.initial_equity
            if self.ledger.initial_equity is not None else 0.0)
        accounting_difference = equity_change - local_net
        legacy_accounting_pass = (
            bool(self.open_trades())
            or abs(accounting_difference) <= 0.05)
        accounting_anchored = self.campaign_boundary is not None
        # Reconciliacion DUAL y vinculante. Son dos preguntas distintas y
        # B21.3.2 las confundia en una: la cuenta pregunta si toda la variacion
        # de equity esta explicada, y la estrategia pregunta si su P&L se
        # corresponde con la actividad natural que realmente tuvo. Una PASS de
        # cuenta no puede tapar una FAIL de estrategia ni al contrario.
        if self.campaign_boundary is not None:
            self.attribution.baseline_equity = float(
                self.campaign_boundary.baseline_equity)
        account_report = self.attribution.reconcile(
            exchange_equity=float(equity), timestamp_ms=now)
        dual = dual_reconciliation(
            account_report=account_report,
            strategy_net=self.strategy_net_pnl(),
            strategy_closed_trades=len(self.ledger.closed),
            natural_orders=int(self.ledger.order_count),
            natural_fills=int(self.ledger.fill_count),
            boundary=self.campaign_boundary)
        self.latest_dual_reconciliation = dual
        self.account["dual_reconciliation"] = dual
        self.account["attribution_buckets"] = account_report["buckets"]
        self.account["unattributed"] = account_report["unattributed"]
        self.account["strategy_net_pnl"] = dual["strategy"]["net_pnl"]
        self.account["technical_probe_net_pnl"] = self.technical_net_pnl()
        self.account["economic_reconciliation"] = {
            "status": "PASS" if (
                (accounting_anchored or legacy_accounting_pass)
                and dual["status"] == "PASS") else "FAIL",
            "binding_check": (
                "ATTRIBUTION_IDENTITY" if accounting_anchored
                else "LEGACY_EQUITY_DIFFERENCE"),
            "legacy_accounting_pass": legacy_accounting_pass,
            "account_status": account_report["status"],
            "strategy_status": dual["strategy"]["status"],
            "strategy_reasons": dual["strategy"]["reasons"],
            "local_closed_net_pnl": local_net,
            "exchange_equity_change": equity_change,
            "difference": accounting_difference,
            "unattributed": account_report["unattributed"],
            "open_positions_defer_flat_classification":
                bool(self.open_trades()),
            "equity_metrics": ledger_equity,
        }
        self.last_reconcile_ms = now
        self.account.update({
            "positions": result["exchange_positions"],
            "orders": result["open_orders"],
            "normal_orders": result["normal_open_orders"],
            "algo_orders": result["algo_open_orders"],
            "unknown_positions": result["unknown_positions"],
            "unknown_orders": result["unknown_orders"],
            # The identities, not only the tally: the safety gate has to know
            # which symbol it must refuse to touch.
            "unknown_position_symbols": sorted(
                set(result.get("unknown_position_symbols") or ())
                | set(result.get("unknown_order_symbols") or ())),
            "reconciliation": result["status"],
        })
        normal_orders = self.adapter.rest.open_orders()
        algo_orders = self.adapter.rest.open_algo_orders()
        coverages = [
            verify_protective_coverage(
                row, algo_orders, normal_orders)
            for row in self.adapter.rest.positions()
            if abs(float(row.get("positionAmt", 0))) > 1e-12
        ]
        coverage_pass = all(
            row["status"] == "PASS" for row in coverages)
        self.account["protective_coverage"] = (
            "PASS" if coverage_pass else "FAIL")
        self.account["protective_coverage_details"] = coverages
        if (
            result["status"] != "PASS"
            or not coverage_pass
            or (not accounting_anchored and not legacy_accounting_pass)
        ):
            self.risk.entries_blocked_reason = "RECONCILIATION_FAILURE"
            self.adapter.entries_blocked_reason = "RECONCILIATION_FAILURE"
        elif dual["status"] != "PASS":
            # Vinculante, no informativo. La comprobacion heredada de arriba
            # pasa incondicionalmente mientras haya posicion abierta y tolera
            # 0.05 USDT, asi que jamas habria visto la contaminacion de
            # B21.3.2: probe acreditado a la estrategia con cero ordenes
            # naturales y la cuenta cuadrando perfectamente.
            self.risk.entries_blocked_reason = ACCOUNTING_ATTRIBUTION_FAILURE
            self.adapter.entries_blocked_reason = (
                ACCOUNTING_ATTRIBUTION_FAILURE)
        else:
            self.lease = self.owner.renew(result)
        # Despues de decidir, no antes: el enganche tiene que ver el bloqueo del
        # ciclo en curso, no el del anterior.
        self._observe_reconciliation(dual, result=result, now=now)
        self.journal.append(
            "RECONCILIATION", f"reconcile-{now}",
            now, {
                **result,
                "protective_coverage": coverages,
                "economic_reconciliation":
                    self.account["economic_reconciliation"],
                "dual_reconciliation": dual,
                "attribution_buckets": account_report["buckets"],
            })
        self.counters["reconciliation_cycles"] += 1
        self._checkpoint()

    def seal_campaign(self, *, campaign_id: str | None = None,
                      after_probe: str | None = None,
                      probe_net_before: float | None = None,
                      probe_net_source: str | None = None) -> dict:
        """Cierra la etapa de probes y abre la campana natural, si procede.

        Sella SOLO con la cuenta realmente limpia: cero posiciones, cero
        ordenes, cero algo y cero desconocidos, verificado contra el exchange en
        este momento y no contra memoria local. El baseline es el equity REAL
        observado ahora, de modo que la perdida tecnica anterior queda fuera de
        la campana y la estrategia empieza en cero de verdad.

        No borra nada: la historia tecnica sigue en el journal y en su bucket.
        """
        if self.mode != "DEMO":
            raise RuntimeErrorB21("sealing a campaign requires DEMO mode")
        self.bootstrap()
        checks: dict = {}
        clean = reconcile_account(self.adapter.rest, {})
        checks["exchange_positions"] = int(clean["exchange_positions"])
        checks["open_orders"] = int(clean["open_orders"])
        checks["normal_open_orders"] = int(clean["normal_open_orders"])
        checks["algo_open_orders"] = int(clean["algo_open_orders"])
        checks["unknown_positions"] = int(clean["unknown_positions"])
        checks["unknown_orders"] = int(clean["unknown_orders"])
        checks["reconciliation"] = clean["status"]
        flat = (
            clean["status"] == "PASS"
            and not any(
                checks[name] for name in (
                    "exchange_positions", "open_orders", "normal_open_orders",
                    "algo_open_orders", "unknown_positions", "unknown_orders")))
        account = self.adapter.rest.account()
        equity = float(account.get("totalMarginBalance", 0) or 0)
        checks["equity"] = equity
        if not flat or equity <= 0:
            # Sellar sobre una cuenta sucia fijaria el baseline encima de una
            # posicion viva y volveria a mezclar lo tecnico con lo natural.
            self._journal_once(
                "GATE", f"campaign-seal-refused-{self.now_ms()}", {
                    "reason": "ACCOUNT_NOT_FLAT", "checks": checks,
                })
            return {"status": "REFUSED", "reason": "ACCOUNT_NOT_FLAT",
                    "checks": checks}
        # Lo tecnico ANTERIOR a la frontera no vive en el ledger de este
        # proceso: vive en el journal historico y esta atribuido en el informe
        # de migracion. Si no se declara aqui, un cero se leeria como "no hubo
        # perdida tecnica", que es falso y es justo la confusion a evitar.
        technical_before = self.technical_net_pnl()
        declared_before = (
            float(probe_net_before) if probe_net_before is not None
            else technical_before)
        sealed = self.seal_campaign_boundary(
            exchange_equity=equity, campaign_id=campaign_id,
            after_probe=after_probe, probe_net_before=declared_before,
            probe_net_source=probe_net_source)
        zero = self.strategy_zero_state()
        self._checkpoint()
        return {
            "status": "PASS" if zero["strategy_starts_at_zero"] else "FAIL",
            "checks": checks,
            "boundary": sealed,
            "strategy_zero_state": zero,
            "technical_net_in_process_ledger": technical_before,
            "technical_net_before_boundary": declared_before,
            "technical_net_before_boundary_source": (
                probe_net_source or "IN_PROCESS_TECHNICAL_LEDGER"),
            "host": clean["host"],
        }

    def run_probe(self) -> dict:
        """One real, minimum-size Demo lifecycle; never strategy P&L."""
        if self.mode != "DEMO":
            raise RuntimeErrorB21("probe requires DEMO mode")
        evidence_path = self.root / "evidence" / "probe.json"
        if evidence_path.is_file():
            prior = json.loads(evidence_path.read_text(encoding="utf-8"))
            if prior.get("status") == "PASS":
                return prior
        self.bootstrap()
        started = self.now_ms()
        probe_id = f"B21-3-PROBE-{started}"
        symbol = "BTCUSDT"
        steps: dict[str, bool] = {}
        details: dict = {}
        try:
            auth_deadline = time.monotonic() + 15
            while time.monotonic() < auth_deadline:
                if (
                    self.auth_stream
                    and self.auth_stream.health()["connected"]
                ):
                    break
                self.sleep(0.05)
            steps["authenticated_stream_ready"] = bool(
                self.auth_stream
                and self.auth_stream.health()["connected"])
            if not steps["authenticated_stream_ready"]:
                raise RuntimeErrorB21(
                    "probe authenticated stream did not become ready")
            clean = reconcile_account(self.adapter.rest, {})
            steps["initial_flat_and_zero_unknowns"] = (
                clean["status"] == "PASS"
                and clean["exchange_positions"] == 0
                and clean["open_orders"] == 0)
            if not steps["initial_flat_and_zero_unknowns"]:
                raise RuntimeErrorB21("probe initial account not clean")
            self.lease = self.owner.renew(
                clean, ttl_ms=120_000)
            configuration_sequence = [
                self.adapter.ensure_symbol_configuration(
                    symbol, leverage=2),
                self.adapter.ensure_symbol_configuration(
                    symbol, leverage=3),
            ]
            configuration = configuration_sequence[-1]
            steps["isolated_and_leverage"] = (
                all(
                    row["status"] == "PASS"
                    and row["margin_type"] == "ISOLATED"
                    for row in configuration_sequence)
                and [
                    row["leverage"]
                    for row in configuration_sequence
                ] == [2, 3])
            steps["variable_leverage"] = (
                configuration["leverage"] == 3)
            ticker = self.rest.book_ticker(symbol)
            bid = float(ticker["bidPrice"])
            ask = float(ticker["askPrice"])
            price = (bid + ask) / 2
            filters = self.adapter.filters[symbol]
            step = Decimal(filters["LOT_SIZE"]["stepSize"])
            minimum_quantity = Decimal(
                filters["LOT_SIZE"].get("minQty", str(step)))
            minimum_notional = self.adapter.minimum_notional(symbol)
            quantity = max(
                minimum_quantity,
                (
                    minimum_notional * Decimal("1.10")
                    / Decimal(str(price)) / step
                ).to_integral_value(rounding=ROUND_UP) * step)
            quantity_text = format(quantity, "f")
            trade_id = f"probe-trade-{started}"
            self.lifecycle.create(
                trade_id=trade_id, symbol=symbol, side="LONG",
                exchange_event_id=f"{probe_id}-signal")
            self.lifecycle.transition(
                trade_id, "DECISION",
                exchange_event_id=f"{probe_id}-decision",
                payload={
                    "decision_id": probe_id,
                    "entry_regime": "TECHNICAL_PROBE",
                    "engine": "B21_3_TECHNICAL_PROBE",
                })
            self.lifecycle.transition(
                trade_id, "ORDER_INTENT",
                exchange_event_id=f"{probe_id}-entry-intent",
                payload={"active_intent_id": probe_id})
            entry = self.adapter.send(
                self.lease, intent_id=probe_id, symbol=symbol,
                side="BUY", quantity=float(quantity),
                style="TAKER_MARKET", technical_probe=True)
            entry_client = str(entry.get("clientOrderId"))
            self.lifecycle.transition(
                trade_id, "ORDER_SUBMITTED",
                exchange_event_id=f"{probe_id}-entry-submitted",
                payload={
                    "normal_client_id": entry_client,
                    "normal_order_id": entry.get("orderId"),
                })
            event = self._wait_order_event(
                entry_client, timeout_seconds=15)
            steps["entry_authenticated_ack"] = event is not None
            if not event or event.get("kind") != "FILLED":
                for _ in range(20):
                    entry = self.adapter.rest.query_order(
                        symbol, entry_client)
                    if entry.get("status") in {
                        "FILLED", "CANCELED", "EXPIRED", "REJECTED",
                    }:
                        break
                    self.sleep(0.25)
                event = None
            executed = Decimal(str(
                event.get("cumulative_quantity")
                if event else entry.get("executedQty", "0")))
            entry_quote = Decimal(str(
                event.get("cumulative_quote")
                if event else entry.get("cumQuote", "0")))
            if executed <= 0:
                raise RuntimeErrorB21("probe entry did not fill")
            entry_price = (
                float(event.get("average_price", 0))
                if event else float(entry.get("avgPrice", 0)))
            if entry_price <= 0:
                entry_price = float(entry_quote / executed)
            steps["entry_fill"] = executed > 0
            if self.lifecycle.records[trade_id].state != "FILLED":
                self.lifecycle.apply_cumulative_fill(
                    trade_id,
                    cumulative_quantity=executed,
                    cumulative_quote=entry_quote,
                    commission=(
                        event.get("commission_cumulative", 0)
                        if event else 0),
                    realized_pnl=(
                        event.get("realized_pnl_cumulative", 0)
                        if event else 0),
                    filled=True,
                    exchange_event_id=f"{probe_id}-entry-fill")
            account_deadline = time.monotonic() + 10
            while time.monotonic() < account_deadline:
                self._consume_authenticated()
                if any(
                    row.get("kind") == "POSITION_CHANGED"
                    and row.get("symbol") == symbol
                    and abs(float(row.get("quantity", 0))) > 0
                    for row in self.authenticated_event_history
                ):
                    break
                self.sleep(0.05)
            steps["account_update_open"] = any(
                row.get("kind") == "POSITION_CHANGED"
                and row.get("symbol") == symbol
                and abs(float(row.get("quantity", 0))) > 0
                for row in self.authenticated_event_history)
            self.lifecycle.transition(
                trade_id, "PROTECTION_PENDING",
                exchange_event_id=f"{probe_id}-protection-intent")
            protection = self.adapter.ensure_protection(
                self.lease, intent_id=probe_id, symbol=symbol,
                side="LONG", quantity=float(executed),
                stop_price=entry_price * 0.80,
                take_profit_price=entry_price * 1.20)
            stop_id = protection["stop"]["clientAlgoId"]
            target_id = protection["take_profit"]["clientAlgoId"]
            self.lifecycle.transition(
                trade_id, "PROTECTED",
                exchange_event_id=f"{probe_id}-protected",
                payload={
                    "client_algo_id": stop_id,
                    "algo_id": protection["stop"].get("algoId"),
                    "stop_client_algo_id": stop_id,
                    "take_profit_client_algo_id": target_id,
                    "initial_risk_usdt": (
                        entry_price * 0.20 * float(executed)),
                })
            open_algo = self.adapter.rest.open_algo_orders(symbol)
            coverage = verify_protective_coverage(
                {"symbol": symbol, "positionAmt": str(executed)},
                open_algo, self.adapter.rest.open_orders(symbol))
            steps["stop_algo"] = any(
                row.get("clientAlgoId") == stop_id
                for row in open_algo)
            steps["take_profit_algo"] = any(
                row.get("clientAlgoId") == target_id
                for row in open_algo)
            steps["open_algo_orders"] = len(open_algo) >= 2
            steps["coverage_exchange_pass"] = coverage["status"] == "PASS"
            self.adapter.cancel_owned_algo(
                self.lease, client_algo_id_value=target_id)
            replacement_id = client_algo_id(
                probe_id, "TAKE_PROFIT", 1)
            replacement_quantity, replacement_trigger = (
                self.adapter.quantize(
                    symbol, float(executed), entry_price * 1.25,
                    round_price_up=True,
                    enforce_min_notional=False))
            self.journal.append(
                "ORDER_INTENT", replacement_id, self.now_ms(), {
                    "domain": "ALGO", "probe": True,
                    "action": "REPLACE_TAKE_PROFIT",
                    "symbol": symbol,
                    "intent_id": probe_id,
                })
            replacement = self.adapter.rest.place_algo({
                "symbol": symbol, "side": "SELL",
                "algoType": "CONDITIONAL",
                "type": "TAKE_PROFIT_MARKET",
                "quantity": replacement_quantity,
                "triggerPrice": replacement_trigger,
                "reduceOnly": True,
                "clientAlgoId": replacement_id,
                "workingType": "MARK_PRICE",
            })
            self.journal.append(
                "ORDER_ACK", f"ack-{replacement_id}",
                self.now_ms(), {
                    "domain": "ALGO",
                    "client_algo_id": replacement_id,
                    "algo_id": replacement.get("algoId"),
                    "probe": True,
                })
            steps["algo_adjustment"] = any(
                row.get("clientAlgoId") == replacement_id
                for row in self.adapter.rest.open_algo_orders(symbol))
            self.lifecycle.transition(
                trade_id, "EXIT_PENDING",
                exchange_event_id=f"{probe_id}-exit-intent",
                payload={
                    "active_intent_id": f"{probe_id}-EXIT",
                })
            exit_order = self.adapter.close_position(
                self.lease, intent_id=f"{probe_id}-EXIT",
                symbol=symbol, side="LONG",
                quantity=float(executed))
            exit_client = str(exit_order.get("clientOrderId"))
            self.lifecycle.records[trade_id].normal_client_ids.append(
                exit_client)
            exit_event = self._wait_order_event(
                exit_client, timeout_seconds=15)
            if not exit_event or exit_event.get("kind") != "FILLED":
                exit_order = self.adapter.rest.query_order(
                    symbol, exit_client)
            exit_executed = Decimal(str(
                exit_event.get("cumulative_quantity")
                if exit_event else exit_order.get("executedQty", "0")))
            steps["reduce_only_exit"] = (
                exit_executed + Decimal("0.000000000001")
                >= executed)
            if not steps["reduce_only_exit"]:
                raise RuntimeErrorB21("probe exit did not fully fill")
            if self.lifecycle.records[trade_id].state != (
                    "SIBLING_CANCEL_PENDING"):
                self.lifecycle.transition(
                    trade_id, "SIBLING_CANCEL_PENDING",
                    exchange_event_id=f"{probe_id}-exit-fill",
                    payload={
                        "normal_client_id": exit_client,
                        "normal_order_id": exit_order.get("orderId"),
                    })
            for algo_id in (stop_id, replacement_id):
                try:
                    self.adapter.cancel_owned_algo(
                        self.lease,
                        client_algo_id_value=algo_id)
                except ExecutionError:
                    pass
            final = reconcile_account(self.adapter.rest, {})
            steps["sibling_cancellation"] = (
                final["algo_open_orders"] == 0)
            steps["position_zero"] = final["exchange_positions"] == 0
            steps["normal_orders_zero"] = (
                final["normal_open_orders"] == 0)
            steps["algo_orders_zero"] = final["algo_open_orders"] == 0
            steps["final_reconciliation"] = final["status"] == "PASS"
            trades = self.adapter.rest.user_trades(symbol, started)
            fees = sum(abs(float(row.get("commission", 0))) for row in trades)
            realized = sum(float(row.get("realizedPnl", 0)) for row in trades)
            steps["fees_observed"] = fees >= 0 and bool(trades)
            steps["pnl_observed"] = math.isfinite(realized)
            self.lifecycle.transition(
                trade_id, "CLOSED",
                exchange_event_id=f"{probe_id}-siblings-canceled")
            self.lifecycle.transition(
                trade_id, "RECONCILED",
                exchange_event_id=f"{probe_id}-reconciled")
            self.journal.append(
                "PROBE", probe_id, self.now_ms(), {
                    "classification": "TECHNICAL_DEMO_ONLY",
                    "strategy_pnl_credit": False,
                    "symbol": symbol,
                    "quantity": str(executed),
                    "steps": steps,
                    "fees": fees,
                    "realized_pnl": realized,
                })
            self._checkpoint()
            loaded = self.checkpoint.load()
            steps["journal"] = (
                self.journal.verify()["status"] == "PASS")
            steps["checkpoint"] = (
                loaded is not None
                and trade_id in loaded["lifecycle"])
            details = {
                "symbol": symbol,
                "quantity": str(executed),
                "entry_client_order_id": entry_client,
                "stop_client_algo_id": stop_id,
                "take_profit_replacement_client_algo_id":
                    replacement_id,
                "exit_client_order_id": exit_client,
                "fees": fees,
                "realized_pnl": realized,
                "coverage": coverage,
                "configuration_sequence":
                    configuration_sequence,
                "final_reconciliation": final,
            }
            status = "PASS" if all(steps.values()) else "FAIL"
        except Exception as exc:
            status = "FAIL"
            details = {
                **details,
                "error_type": type(exc).__name__,
                "error": str(exc)[:300],
            }
            cleanup = {"attempted": False, "status": "NOT_REQUIRED"}
            if self.adapter and self.lease:
                try:
                    positions = [
                        row for row in self.adapter.rest.positions()
                        if abs(float(row.get("positionAmt", 0))) > 1e-12
                    ]
                    cleanup["attempted"] = bool(positions)
                    for row in positions:
                        amount = float(row["positionAmt"])
                        response = self.adapter.safe_flatten(
                            self.lease,
                            intent_id=f"{probe_id}-FAILSAFE",
                            symbol=row["symbol"],
                            side="LONG" if amount > 0 else "SHORT",
                            quantity=abs(amount))
                        client_id = response.get("clientOrderId")
                        for _ in range(20):
                            current = self.adapter.rest.query_order(
                                row["symbol"], client_id)
                            if current.get("status") == "FILLED":
                                break
                            self.sleep(0.25)
                    for row in self.adapter.rest.open_algo_orders():
                        client_id = str(row.get("clientAlgoId", ""))
                        if client_id.startswith("b21-3-"):
                            self.adapter.cancel_owned_algo(
                                self.lease,
                                client_algo_id_value=client_id)
                    cleanup_result = reconcile_account(
                        self.adapter.rest, {})
                    cleanup["status"] = cleanup_result["status"]
                    cleanup["reconciliation"] = cleanup_result
                except Exception as cleanup_exc:
                    cleanup["status"] = "FAIL"
                    cleanup["error_type"] = type(cleanup_exc).__name__
            details["failsafe_cleanup"] = cleanup
        self._release_components()
        if status == "PASS":
            recovered_runtime = Runtime(
                mode="DEMO", root=self.root,
                now_ms=self.now_ms, sleep=self.sleep)
            try:
                recovered_runtime.bootstrap()
                recovered_account = reconcile_account(
                    recovered_runtime.adapter.rest, {})
                steps["restart_posterior"] = (
                    recovered_account["status"] == "PASS"
                    and recovered_account["exchange_positions"] == 0
                    and recovered_account["open_orders"] == 0
                    and trade_id
                    in recovered_runtime.lifecycle.records
                    and recovered_runtime.lifecycle.records[
                        trade_id].state == "RECONCILED")
            except Exception as exc:
                steps["restart_posterior"] = False
                details["restart_error_type"] = type(exc).__name__
                details["restart_error"] = str(exc)[:300]
            finally:
                recovered_runtime._release_components()
            status = "PASS" if all(steps.values()) else "FAIL"
        result = {
            "schema": "b21-3-real-demo-probe-v1",
            "status": status,
            "classification": "TECHNICAL_DEMO_ONLY_NOT_STRATEGY",
            "started_ms": started,
            "completed_ms": self.now_ms(),
            "probe_id": probe_id,
            "steps": steps,
            "details": details,
            "strategy_pnl_credit": False,
            "profitable_strategy_demonstrated": False,
            "mainnet_authenticated": False,
            "real_money": False,
        }
        _atomic_json(evidence_path, result)
        _atomic_json(
            self.root / "evidence" / (
                f"probe-{started}-{status.lower()}.json"
            ),
            result)
        # B21.3.1 writes its own probe evidence.  The B21.3 path was
        # hardcoded, so running a probe here silently OVERWROTE B21.3's
        # committed evidence with a different run -- evidence corruption
        # across a preserved rollback gate.  The B21.3 artefact is now
        # read-only from this runtime.
        repository_evidence = (
            Path(__file__).resolve().parents[1]
            / "docs/gates/b21_3_1/evidence/"
            "B21_3_1_REAL_DEMO_PROBE.json")
        _atomic_json(repository_evidence, result)
        return result

    # ------------------------------------------------- B21.3.2 hold probe
    def _journal_once(self, kind: str, event_id: str, payload: dict) -> bool:
        """Append unless already present. Journal.append RAISES on duplicates.

        Refusal branches fire precisely when the runtime is already in an
        anomalous state, and the same slot can be processed again after a
        restart.  An unguarded append there turns a handled anomaly into a
        StateError, so every refusal goes through here.
        """
        if event_id in self.journal.event_ids:
            return False
        self.journal.append(kind, event_id, self.now_ms(), payload)
        return True

    def _next_close_ms(self, after_ms: int) -> int:
        """The next real 15-minute close strictly after ``after_ms``."""
        return ((int(after_ms) // M15_MS) + 1) * M15_MS

    def _await_real_close(self, after_ms: int, *,
                          settle_seconds: float = 20.0,
                          timeout_seconds: float = 1_200.0) -> int | None:
        """Block until a real 15-minute close has happened. No simulation."""
        target = self._next_close_ms(after_ms)
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if self.now_ms() >= target + int(settle_seconds * 1000):
                return target
            self.sleep(1.0)
        return None

    def _hold_verdict(self, symbol: str, slot_ms: int) -> dict:
        """What the real resolver decides for this position at this close."""
        self._sync_position_records()
        record = self.positions.records.get(symbol)
        if record is None:
            return {"present": False}
        latest = self.market.latest.get(symbol, {})
        mark = float(
            latest.get("mark_price") or latest.get("bid_price")
            or record.average_entry_price)
        intent = self.intents.resolve(
            slot_ms=slot_ms, records=self.positions.records,
            marks={symbol: mark}, safety=self._safety_context())
        plan = intent.plan_for(symbol)
        exchange = [
            row for row in self.adapter.rest.positions()
            if row.get("symbol") == symbol
            and abs(float(row.get("positionAmt", 0) or 0)) > 1e-12]
        algo = self.adapter.rest.open_algo_orders(symbol)
        coverage = verify_protective_coverage(
            {"symbol": symbol,
             "positionAmt": str(record.current_quantity
                                if record.side == "LONG"
                                else -record.current_quantity)},
            algo, self.adapter.rest.open_orders(symbol))
        return {
            "present": True,
            "slot_ms": slot_ms,
            "action": plan.action if plan else None,
            "reason": plan.reason if plan else None,
            "held_ms": plan.held_ms if plan else None,
            "exchange_position_open": bool(exchange),
            "exchange_position_amt": (
                exchange[0].get("positionAmt") if exchange else "0"),
            "protective_algos": len(algo),
            "coverage_status": coverage["status"],
            "current_stop": record.current_stop,
            "lifecycle_state": record.lifecycle_state,
        }

    def run_hold_probe(self) -> dict:
        """One real Demo lifecycle that actually HOLDS across real closes.

        The B21.3.1 probe opened and closed inside a single slot, so it could
        not have caught the premature-exit P0 and cannot demonstrate the
        durable holding this runtime claims.  This probe crosses real
        15-minute closes, is interrupted by a real worker restart while the
        position is open, holds again afterwards, reduces exposure for real,
        and only then closes reduceOnly.  It is technical: never strategy P&L.
        """
        if self.mode != "DEMO":
            raise RuntimeErrorB21("hold probe requires DEMO mode")
        evidence_path = self.root / "evidence" / "hold_probe.json"
        if evidence_path.is_file():
            prior = json.loads(evidence_path.read_text(encoding="utf-8"))
            if prior.get("status") == "PASS":
                return prior
        started = self.now_ms()
        probe_id = f"B21-3-2-HOLDPROBE-{started}"
        symbol = "BTCUSDT"
        steps: dict[str, bool] = {}
        details: dict = {"closes": [], "probe_id": probe_id}
        stop_id = None
        trade_id = f"hold-probe-{started}"
        try:
            self.bootstrap()
            auth_deadline = time.monotonic() + 20
            while time.monotonic() < auth_deadline:
                if self.auth_stream and self.auth_stream.health()["connected"]:
                    break
                self.sleep(0.05)
            steps["authenticated_stream_ready"] = bool(
                self.auth_stream and self.auth_stream.health()["connected"])
            if not steps["authenticated_stream_ready"]:
                raise RuntimeErrorB21("authenticated stream not ready")
            clean = reconcile_account(self.adapter.rest, {})
            steps["initial_flat_and_zero_unknowns"] = (
                clean["status"] == "PASS"
                and clean["exchange_positions"] == 0
                and clean["open_orders"] == 0)
            if not steps["initial_flat_and_zero_unknowns"]:
                raise RuntimeErrorB21("account not clean before hold probe")
            self.lease = self.owner.renew(clean, ttl_ms=3_600_000)
            configuration = self.adapter.ensure_symbol_configuration(
                symbol, leverage=2)
            steps["isolated_and_leverage"] = (
                configuration["status"] == "PASS"
                and configuration["margin_type"] == "ISOLATED")
            details["configuration"] = configuration

            # Size for TWO admissible halves so the resize down is real: both
            # the reduction and the remainder must clear minQty and minNotional.
            ticker = self.rest.book_ticker(symbol)
            price = (float(ticker["bidPrice"]) + float(ticker["askPrice"])) / 2
            filters = self.adapter.filters[symbol]
            step = Decimal(filters["LOT_SIZE"]["stepSize"])
            minimum_quantity = Decimal(
                filters["LOT_SIZE"].get("minQty", str(step)))
            minimum_notional = self.adapter.minimum_notional(symbol)
            # Each HALF must clear the exchange minimum on its own, because the
            # de-risk step sends one half and leaves the other: a 1.15x margin
            # would leave both sides within rounding distance of rejection, and
            # discovering that after 45 minutes of real closes wastes the run.
            half = max(
                minimum_quantity,
                (minimum_notional * Decimal("1.5") / Decimal(str(price))
                 / step).to_integral_value(rounding=ROUND_UP) * step)
            quantity = half * 2
            details["sizing"] = {
                "price": price, "half": str(half),
                "quantity": str(quantity),
                "minimum_notional": str(minimum_notional),
                "minimum_quantity": str(minimum_quantity)}

            self.lifecycle.create(
                trade_id=trade_id, symbol=symbol, side="LONG",
                exchange_event_id=f"{probe_id}-signal")
            self.lifecycle.transition(
                trade_id, "DECISION",
                exchange_event_id=f"{probe_id}-decision",
                payload={
                    "decision_id": probe_id,
                    "entry_regime": "TECHNICAL_HOLD_PROBE",
                    "engine": "B21_3_2_TECHNICAL_PROBE"})
            self.lifecycle.transition(
                trade_id, "ORDER_INTENT",
                exchange_event_id=f"{probe_id}-entry-intent",
                payload={"active_intent_id": probe_id})
            entry = self.adapter.send(
                self.lease, intent_id=probe_id, symbol=symbol, side="BUY",
                quantity=float(quantity), style="TAKER_MARKET",
                technical_probe=True)
            entry_client = str(entry.get("clientOrderId"))
            self.lifecycle.transition(
                trade_id, "ORDER_SUBMITTED",
                exchange_event_id=f"{probe_id}-entry-submitted",
                payload={
                    "normal_client_id": entry_client,
                    "normal_order_id": entry.get("orderId")})
            event = self._wait_order_event(entry_client, timeout_seconds=20)
            if not event or event.get("kind") != "FILLED":
                for _ in range(40):
                    entry = self.adapter.rest.query_order(
                        symbol, entry_client)
                    if entry.get("status") in {
                            "FILLED", "CANCELED", "EXPIRED", "REJECTED"}:
                        break
                    self.sleep(0.25)
                event = None
            executed = Decimal(str(
                event.get("cumulative_quantity") if event
                else entry.get("executedQty", "0")))
            entry_quote = Decimal(str(
                event.get("cumulative_quote") if event
                else entry.get("cumQuote", "0")))
            steps["entry_fill"] = executed > 0
            if executed <= 0:
                raise RuntimeErrorB21("hold probe entry did not fill")
            # Average price first, quote/quantity second, and the exchange's own
            # position entry price last: a real fill came back with an empty
            # cumQuote, which made the price 0.0 and would have placed the
            # protective stop at zero -- a position with no real protection.
            entry_price = float(
                (event or {}).get("average_price", 0)
                or entry.get("avgPrice", 0) or 0)
            if entry_price <= 0 and executed > 0:
                entry_price = float(entry_quote / executed)
            if entry_price <= 0:
                entry_price = next((
                    float(row.get("entryPrice", 0) or 0)
                    for row in self.adapter.rest.positions()
                    if row.get("symbol") == symbol
                    and abs(float(row.get("positionAmt", 0) or 0)) > 1e-12), 0.0)
            steps["entry_price_known"] = entry_price > 0
            if entry_price <= 0:
                raise RuntimeErrorB21(
                    "hold probe could not establish a real entry price")
            details["entry"] = {
                "client_order_id": entry_client,
                "executed": str(executed), "price": entry_price}
            # The authenticated stream may already have moved the record to
            # FILLED; transitioning again is an illegal FILLED->FILLED.
            if self.lifecycle.records[trade_id].state != "FILLED":
                self.lifecycle.transition(
                    trade_id, "FILLED",
                    exchange_event_id=f"{probe_id}-entry-fill",
                    payload={"filled_quantity": str(executed)})

            # A stop, and only a stop: the contract claims no strategic target.
            # The intent to protect is declared BEFORE the order is sent, so a
            # crash between the two leaves PROTECTION_PENDING in the journal
            # rather than a filled position that never mentioned protection.
            if self.lifecycle.records[trade_id].state != "PROTECTION_PENDING":
                self.lifecycle.transition(
                    trade_id, "PROTECTION_PENDING",
                    exchange_event_id=f"{probe_id}-protection-intent")
            stop_price = entry_price * 0.97
            protection = self.adapter.protect_or_flatten(
                self.lease, intent_id=probe_id, symbol=symbol, side="LONG",
                quantity=float(executed), stop_price=stop_price,
                take_profit_price=None)
            stop_id = str((protection.get("stop") or {}).get("clientAlgoId")
                          or "")
            steps["stop_installed"] = bool(stop_id)
            steps["no_strategic_take_profit"] = (
                protection.get("take_profit") in (None, {}, []))
            if not steps["stop_installed"]:
                raise RuntimeErrorB21("hold probe stop not installed")
            # `client_algo_id` and `algo_id` are the keys LifecycleBook merges
            # into algo_client_ids / algo_order_ids, and those lists are what a
            # restarted worker uses to claim its own protective order. Recording
            # only stop_client_algo_id left the list empty, so the restart saw
            # our own live stop as an order with no durable identity and refused
            # to start -- with the position open. Every other PROTECTED
            # transition in this runtime passes both; this one did not.
            stop_algo_id = (protection.get("stop") or {}).get("algoId")
            self.lifecycle.transition(
                trade_id, "PROTECTED",
                exchange_event_id=f"{probe_id}-protected",
                payload={
                    "client_algo_id": stop_id,
                    "algo_id": stop_algo_id,
                    "stop_client_algo_id": stop_id,
                    "stop_algo_id": stop_algo_id})
            details["protection"] = {
                "stop_client_algo_id": stop_id, "stop_price": stop_price}

            # Register the position in the runtime's own books so the resolver
            # and the checkpoint see exactly what the strategy would see.
            trade = OpenTrade(
                trade_id=trade_id, signal_event_id=f"{probe_id}-signal",
                decision_id=probe_id, symbol=symbol, side="LONG",
                engine="B21_3_2_TECHNICAL_PROBE",
                entry_regime="TECHNICAL_HOLD_PROBE",
                entry_time_ms=self.now_ms(), entry_price=entry_price,
                quantity=float(executed),
                initial_risk_usdt=float(executed) * entry_price * 0.03,
                leverage_level=1, leverage=2, risk_fraction=0.0,
                maximum_notional_fraction=0.0,
                initial_margin_usdt=float(executed) * entry_price / 2,
                stop_client_id=stop_id)
            self.technical_ledger.open_trade(trade)
            self.risk.positions[symbol] = PositionRisk(
                symbol=symbol, side="LONG",
                notional=float(executed) * entry_price,
                open_risk_fraction=trade.risk_fraction,
                first_fill_ms=trade.entry_time_ms,
                entry_price=entry_price, current_price=entry_price,
                leverage_level=trade.leverage_level, adds=trade.adds)
            self._sync_position_records()
            # Persist the protective identity durably. This is the INITIAL
            # install, not a repair, so it must not journal a coverage loss
            # that never happened -- the repair path deliberately records one.
            record = self.positions.records[symbol]
            record.current_stop = float(stop_price)
            record.initial_stop = float(stop_price)
            record.protection_state = "PROTECTED"
            self._journal_once(
                "POSITION_ACTION",
                f"protection-installed-{trade_id}-{stop_id}", {
                    "trade_id": trade_id, "symbol": symbol,
                    "action": "PROTECTION_INSTALLED",
                    "reason": "TECHNICAL_HOLD_PROBE",
                    "stop_client_algo_id": stop_id,
                    "algo_id": (protection.get("stop") or {}).get("algoId"),
                    "current_stop": float(stop_price),
                    "protection_state": "PROTECTED",
                    "model_version": RUNTIME_CONTRACT_VERSION})
            steps["protection_persisted_durably"] = (
                record.protection_state == "PROTECTED"
                and self.technical_ledger.open[symbol]
                .stop_client_id == stop_id)
            self._checkpoint()

            # ---- two real 15-minute closes, holding through both ----
            for index in (1, 2):
                # A close that is already seconds away proves nothing about
                # holding, so never count one closer than 90s to the entry.
                reference = self.now_ms()
                if self._next_close_ms(reference) - reference < 90_000:
                    reference += 90_000
                closed_at = self._await_real_close(reference)
                steps[f"real_close_{index}_observed"] = closed_at is not None
                if closed_at is None:
                    raise RuntimeErrorB21(
                        f"real close {index} did not arrive in time")
                verdict = self._hold_verdict(symbol, closed_at)
                details["closes"].append({"phase": "pre_restart", **verdict})
                steps[f"hold_across_close_{index}"] = (
                    verdict["present"]
                    and verdict["action"] == "HOLD"
                    and verdict["exchange_position_open"]
                    and verdict["coverage_status"] == "PASS")
                if not steps[f"hold_across_close_{index}"]:
                    raise RuntimeErrorB21(
                        f"position did not hold across close {index}")

            details["pre_restart_lifecycle"] = (
                self.lifecycle.records[trade_id].state)
            steps["journal_before_restart"] = (
                self.journal.verify()["status"] == "PASS")
        except Exception as exc:
            return self._hold_probe_failure(
                started, probe_id, steps, details, exc,
                evidence_path=evidence_path)

        # ---- real worker restart WITH THE POSITION STILL OPEN ----
        self._release_components()
        recovered = Runtime(
            mode="DEMO", root=self.root,
            now_ms=self.now_ms, sleep=self.sleep)
        try:
            recovered.bootstrap()
            auth_deadline = time.monotonic() + 20
            while time.monotonic() < auth_deadline:
                if (recovered.auth_stream
                        and recovered.auth_stream.health()["connected"]):
                    break
                recovered.sleep(0.05)
            # The claim set comes from what the restarted worker restored from
            # its own checkpoint: if the position or the stop were not
            # recovered, they show up here as UNKNOWN, which is the failure
            # this probe exists to detect.
            reconciled = reconcile_account(
                recovered.adapter.rest, recovered._own_positions())
            details["restart_reconciliation"] = reconciled
            steps["restart_with_position_open"] = (
                reconciled["exchange_positions"] == 1)
            steps["restart_claims_position_not_unknown"] = (
                int(reconciled.get("unknown_positions", 0) or 0) == 0)
            steps["restart_claims_stop_not_unknown"] = (
                int(reconciled.get("unknown_orders", 0) or 0) == 0
                and reconciled["algo_open_orders"] >= 1)
            steps["restart_reconciliation_pass"] = (
                reconciled["status"] == "PASS")
            recovered.lease = recovered.owner.renew(
                reconciled, ttl_ms=3_600_000)
            recovered._sync_position_records()
            restored = recovered.positions.records.get(symbol)
            steps["position_record_survived_restart"] = (
                restored is not None
                and abs(float(restored.current_quantity)
                        - float(details["entry"]["executed"])) < 1e-12
                and restored.current_stop is not None)
            details["post_restart_record"] = (
                asdict(restored) if restored is not None else None)

            # ---- a third real close, held by the RESTARTED worker ----
            closed_at = recovered._await_real_close(recovered.now_ms())
            steps["real_close_3_observed"] = closed_at is not None
            if closed_at is None:
                raise RuntimeErrorB21("post-restart close did not arrive")
            verdict = recovered._hold_verdict(symbol, closed_at)
            details["closes"].append({"phase": "post_restart", **verdict})
            steps["hold_after_restart"] = (
                verdict["present"] and verdict["action"] == "HOLD"
                and verdict["exchange_position_open"]
                and verdict["coverage_status"] == "PASS")
            if not steps["hold_after_restart"]:
                raise RuntimeErrorB21("position did not hold after restart")

            # ---- a real partial de-risk ----
            trade_now = recovered.ledger.open[symbol]
            before = float(trade_now.quantity)
            plan = SimpleNamespace(
                symbol=symbol, action="RESIZE_DOWN",
                target_quantity=before / 2.0,
                slot_ms=closed_at, reason="TECHNICAL_PROBE_DE_RISK")
            resize = recovered._execute_resize_down(plan)
            steps["resize_down_executed"] = resize is not None
            details["resize"] = resize
            exchange_after = [
                row for row in recovered.adapter.rest.positions()
                if row.get("symbol") == symbol
                and abs(float(row.get("positionAmt", 0) or 0)) > 1e-12]
            exchange_amount = (
                abs(float(exchange_after[0]["positionAmt"]))
                if exchange_after else 0.0)
            steps["exchange_position_reduced"] = (
                0 < exchange_amount < before - 1e-12)
            algo_after = recovered.adapter.rest.open_algo_orders(symbol)
            steps["stop_reinstalled_for_remainder"] = bool(algo_after)
            coverage_after = verify_protective_coverage(
                {"symbol": symbol, "positionAmt": str(exchange_amount)},
                algo_after, recovered.adapter.rest.open_orders(symbol))
            steps["coverage_pass_after_resize"] = (
                coverage_after["status"] == "PASS")
            details["post_resize"] = {
                "exchange_amount": exchange_amount,
                "protective_algos": len(algo_after),
                "coverage": coverage_after}

            # ---- reduceOnly close of the remainder, then siblings ----
            remaining = float(recovered.ledger.open[symbol].quantity)
            exit_order = recovered.adapter.close_position(
                recovered.lease, intent_id=f"{probe_id}-EXIT",
                symbol=symbol, side="LONG", quantity=remaining)
            exit_client = str(exit_order.get("clientOrderId"))
            exit_event = recovered._wait_order_event(
                exit_client, timeout_seconds=20)
            if not exit_event or exit_event.get("kind") != "FILLED":
                exit_order = recovered.adapter.rest.query_order(
                    symbol, exit_client)
            exit_executed = Decimal(str(
                exit_event.get("cumulative_quantity") if exit_event
                else exit_order.get("executedQty", "0")))
            steps["reduce_only_exit"] = (
                float(exit_executed) + 1e-12 >= remaining)
            details["exit"] = {
                "client_order_id": exit_client,
                "executed": str(exit_executed), "requested": remaining}
            for row in recovered.adapter.rest.open_algo_orders(symbol):
                identifier = str(row.get("clientAlgoId", ""))
                if identifier.startswith("b21-3-"):
                    try:
                        recovered.adapter.cancel_owned_algo(
                            recovered.lease,
                            client_algo_id_value=identifier)
                    except ExecutionError:
                        pass
            final = reconcile_account(recovered.adapter.rest, {})
            details["final_reconciliation"] = final
            steps["sibling_cancellation"] = final["algo_open_orders"] == 0
            steps["position_zero"] = final["exchange_positions"] == 0
            steps["final_reconciliation"] = final["status"] == "PASS"
            trades = recovered.adapter.rest.user_trades(symbol, started)
            fees = sum(abs(float(row.get("commission", 0))) for row in trades)
            realized = sum(
                float(row.get("realizedPnl", 0)) for row in trades)
            steps["fees_observed"] = fees > 0 and bool(trades)
            steps["pnl_observed"] = math.isfinite(realized)
            details["economics"] = {
                "fees": fees, "realized_pnl": realized,
                "fills": len(trades),
                "strategy_pnl_credit": False}
            recovered.journal.append(
                "PROBE", probe_id, recovered.now_ms(), {
                    "classification": "TECHNICAL_DEMO_ONLY",
                    "strategy_pnl_credit": False,
                    "symbol": symbol, "steps": steps,
                    "fees": fees, "realized_pnl": realized})
            recovered._checkpoint()
            steps["journal_after_restart"] = (
                recovered.journal.verify()["status"] == "PASS")
            status = "PASS" if all(steps.values()) else "FAIL"
        except Exception as exc:
            status = "FAIL"
            details = {
                **details,
                "error_type": type(exc).__name__,
                "error": str(exc)[:300]}
            details["failsafe_cleanup"] = recovered._hold_probe_failsafe(
                probe_id)
        finally:
            recovered._release_components()
        result = self._hold_probe_result(
            started, probe_id, status, steps, details)
        _atomic_json(evidence_path, result)
        _atomic_json(
            self.root / "evidence"
            / f"hold-probe-{started}-{status.lower()}.json", result)
        _atomic_json(
            Path(__file__).resolve().parents[1]
            / "docs/gates/b21_3_2/evidence"
            / "B21_3_2_REAL_DEMO_HOLD_PROBE.json", result)
        return result

    def _hold_probe_result(self, started, probe_id, status, steps,
                           details) -> dict:
        return {
            "schema": "b21-3-2-real-demo-hold-probe-v1",
            "status": status,
            "classification": "TECHNICAL_DEMO_ONLY_NOT_STRATEGY",
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "started_ms": started,
            "completed_ms": self.now_ms(),
            "probe_id": probe_id,
            "steps": steps,
            "details": details,
            "strategy_pnl_credit": False,
            "profitable_strategy_demonstrated": False,
            "mainnet_authenticated": False,
            "real_money": False,
        }

    def _remediation_lease(self):
        """A self-issued lease for REDUCTION ONLY.

        A failsafe that needs a lease it does not have is not a failsafe.  The
        restart leg of the hold probe failed during bootstrap, so the recovered
        runtime had no lease, the failsafe returned NOT_REQUIRED and a real
        protected position was left open on the exchange.  Ownership cannot be
        acquired the normal way in that state either: the position is unknown to
        a fresh runtime, so reconciliation FAILS and acquisition is refused --
        a catch-22 that leaves exposure behind precisely when something is
        already wrong.

        Reducing exposure is always permitted (``safe_reduction_allowed`` stays
        true through a failed reconciliation, and reduceOnly bypasses the entry
        block), so the failsafe issues its own short-lived lease and uses it for
        nothing but closing and cancelling.
        """
        from .safety import AccountLease

        now = self.now_ms()
        return AccountLease(
            lease_id=f"b21-3-failsafe-{now}",
            owner_pid=os.getpid(), issued_ms=now,
            expires_ms=now + 600_000,
            authenticated_host=DEMO_REST,
            account_reconciled=True,
            config_sha256=CONFIG_SHA256)

    def _hold_probe_failsafe(self, probe_id: str) -> dict:
        """Leave no position and no orphan protection behind, ever."""
        cleanup = {"attempted": False, "status": "NOT_REQUIRED"}
        if not self.adapter:
            return cleanup
        if not self.lease:
            cleanup["lease"] = "SELF_ISSUED_REDUCTION_ONLY"
            self.lease = self._remediation_lease()
        if not self.adapter.filters:
            # quantize() needs the exchange filters, and a failsafe that cannot
            # quantise cannot close anything.
            try:
                self.adapter.preflight({})
            except Exception as exc:  # noqa: BLE001 - report, never mask
                cleanup["status"] = "FAIL"
                cleanup["error_type"] = type(exc).__name__
                return cleanup
        try:
            positions = [
                row for row in self.adapter.rest.positions()
                if abs(float(row.get("positionAmt", 0) or 0)) > 1e-12]
            cleanup["attempted"] = bool(positions)
            for row in positions:
                amount = float(row["positionAmt"])
                response = self.adapter.safe_flatten(
                    self.lease, intent_id=f"{probe_id}-FAILSAFE",
                    symbol=row["symbol"],
                    side="LONG" if amount > 0 else "SHORT",
                    quantity=abs(amount))
                client_id = response.get("clientOrderId")
                for _ in range(40):
                    current = self.adapter.rest.query_order(
                        row["symbol"], client_id)
                    if current.get("status") == "FILLED":
                        break
                    self.sleep(0.25)
            for row in self.adapter.rest.open_algo_orders():
                identifier = str(row.get("clientAlgoId", ""))
                if identifier.startswith("b21-3-"):
                    self.adapter.cancel_owned_algo(
                        self.lease, client_algo_id_value=identifier)
            result = reconcile_account(self.adapter.rest, {})
            cleanup["status"] = result["status"]
            cleanup["reconciliation"] = result
        except Exception as exc:  # noqa: BLE001 - report, never mask
            cleanup["status"] = "FAIL"
            cleanup["error_type"] = type(exc).__name__
        return cleanup

    def _hold_probe_failure(self, started, probe_id, steps, details, exc, *,
                            evidence_path: Path) -> dict:
        details = {
            **details,
            "error_type": type(exc).__name__,
            "error": str(exc)[:300]}
        details["failsafe_cleanup"] = self._hold_probe_failsafe(probe_id)
        result = self._hold_probe_result(
            started, probe_id, "FAIL", steps, details)
        _atomic_json(evidence_path, result)
        _atomic_json(
            self.root / "evidence" / f"hold-probe-{started}-fail.json", result)
        self._release_components()
        return result

    def _release_components(self) -> None:
        if self.auth_stream:
            self.auth_stream.stop()
        self.stream.close()
        self.demo_ready = False
        if self.dashboard:
            self.dashboard.stop()
            self.dashboard = None
        if self.owner:
            self.owner.release()
            self.owner = None
            self.lease = None
        self.journal.close()

    def run(self, *, maximum_events: int | None = None) -> None:
        engine_lock = ProcessLock(
            self.root / "engine.lock",
            lease_path=self.root / "engine.lease.json",
            role="engine", runtime_root=self.root,
            command=[sys.executable, "-m", "b21_3bot.cli",
                     "run-engine", "--mode", self.mode])
        with engine_lock:
            engine_lock.heartbeat(
                operational_state="BOOTSTRAPPING",
                mode=self.mode)
            self.journal.begin_writer_session()
            try:
                self.bootstrap()
            except Exception:
                self._release_components()
                raise
            engine_lock.heartbeat(
                operational_state="RUNNING",
                mode=self.mode,
                journal_sequence=self.journal.sequence)
            processed = 0
            attempt = 0
            last_lock_heartbeat = time.monotonic()
            try:
                while True:
                    if (self.root / "stop.request").is_file():
                        break
                    if time.monotonic() - last_lock_heartbeat >= 2:
                        engine_lock.heartbeat(
                            operational_state=self.operational_state,
                            mode=self.mode,
                            journal_sequence=self.journal.sequence,
                            last_decision_slot=self.last_decision_slot)
                        last_lock_heartbeat = time.monotonic()
                    try:
                        self._run_due_decisions()
                    except (MarketError, RuntimeErrorB21) as exc:
                        self.errors.append({
                            "time_ms": self.now_ms(),
                            "kind": type(exc).__name__,
                            "scope": "UTC_CLOSED_BAR_SCHEDULER",
                        })
                        self._watchdog_operational_state()
                    try:
                        event = self.stream.receive()
                        if event is None:
                            continue
                        attempt = 0
                    except MarketError:
                        attempt += 1
                        self.stream.reconnect(attempt)
                        self.counters["reconnects"] += 1
                        continue
                    if not self.market.apply(event):
                        continue
                    self._consume_authenticated()
                    processed += 1
                    self.counters["cycles"] += 1
                    if not self.market.fresh(self.now_ms()):
                        self.counters["stale_events"] += 1
                        self.risk.entries_blocked_reason = "STALE_MARKET"
                    if (
                        self.now_ms() - self.last_mark_refresh_ms
                        >= 30_000
                    ):
                        try:
                            self._poll_mark_prices()
                        except (MarketError, RuntimeErrorB21) as exc:
                            self.risk.entries_blocked_reason = (
                                "MARK_PRICE_DATA_FAILURE")
                            self.errors.append({
                                "time_ms": self.now_ms(),
                                "kind": type(exc).__name__,
                                "scope": "PUBLIC_MARK_PRICES"})
                    if (
                        self.now_ms() - self.last_supplemental_ms
                        >= 300_000
                    ):
                        try:
                            self._poll_supplementals()
                        except (MarketError, RuntimeErrorB21) as exc:
                            self.risk.entries_blocked_reason = (
                                "SUPPLEMENTAL_DATA_FAILURE")
                            self.errors.append({
                                "time_ms": self.now_ms(),
                                "kind": type(exc).__name__,
                                "scope": "PUBLIC_SUPPLEMENTALS"})
                    self._manage_positions()
                    self._reconcile()
                    self.counters["watchdog_cycles"] += 1
                    self._watchdog_operational_state()
                    if self.auth_stream:
                        auth_health = self.auth_stream.health()
                        age = auth_health.get(
                            "last_io_age_seconds")
                        if (
                            not auth_health["connected"]
                            or auth_health["dropped_events"] > 0
                            or (
                                age is not None
                                and age > self.config["operations"][
                                    "authenticated_watchdog_stale_seconds"]
                            )
                        ):
                            self.risk.entries_blocked_reason = (
                                "AUTHENTICATED_STREAM_UNHEALTHY")
                    if processed % 25 == 0:
                        self._checkpoint()
                        self._write_state(self.operational_state)
                    if maximum_events and processed >= maximum_events:
                        break
            finally:
                engine_lock.heartbeat(
                    operational_state="STOPPING",
                    mode=self.mode,
                    journal_sequence=self.journal.sequence,
                    last_decision_slot=self.last_decision_slot)
                self._checkpoint()
                self._write_state("STOPPED")
                self._release_components()


def preflight(*, root: Path | None = None, cycles=10,
              force_history=False) -> dict:
    return Runtime(root=root).preflight(
        cycles=cycles, force_history=force_history)


def seal_campaign(*, root: Path | None = None,
                  campaign_id: str | None = None,
                  after_probe: str | None = None,
                  probe_net_before: float | None = None,
                  probe_net_source: str | None = None) -> dict:
    return Runtime(mode="DEMO", root=root).seal_campaign(
        campaign_id=campaign_id, after_probe=after_probe,
        probe_net_before=probe_net_before, probe_net_source=probe_net_source)


def run_probe(*, root: Path | None = None) -> dict:
    return Runtime(mode="DEMO", root=root).run_probe()


def run_hold_probe(*, root: Path | None = None) -> dict:
    return Runtime(mode="DEMO", root=root).run_hold_probe()


def observe_real_slots(*, root: Path | None = None,
                       consecutive=3, after_restart=1) -> dict:
    return Runtime(mode="SHADOW", root=root).observe_real_slot_preflight(
        required_consecutive=consecutive,
        required_after_restart=after_restart)


def observe_real_slots_after_restart(
        *, root: Path | None = None,
        consecutive=3, after_restart=1) -> dict:
    return Runtime(
        mode="SHADOW", root=root).observe_real_slot_preflight(
            required_consecutive=consecutive,
            required_after_restart=after_restart,
            restart_phase=True)


def run_engine(*, mode="DEMO", root: Path | None = None,
               maximum_events=None) -> None:
    Runtime(mode=mode, root=root).run(maximum_events=maximum_events)
