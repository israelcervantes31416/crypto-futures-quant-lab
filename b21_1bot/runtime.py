"""B21.1 preflight and persistent independent intraday runtime."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    CONFIG_SHA256, DEMO_REST, PUBLIC_REST, PUBLIC_WS,
    canonical_json_bytes, load_config, runtime_root)
from .dashboard import DashboardServer
from .execution import DemoAdapter, ExecutionError
from .market import (
    Kline, MarketError, MarketState, PublicRest, PublicWebSocket)
from .safety import (
    AccountBusy, AccountOwner, PositionRisk, PositionTTL,
    ProcessLock, RiskBook, reconcile_account)
from .state import Checkpoint, Journal, StateError
from .strategy import (
    CHAMPION_CONFIG_SHA256, CHAMPION_ID, FrozenChampion)
from .telemetry import (
    ChallengerSuite, DriftDetector, EconomicLedger, OpenTrade)

GATE_SCHEMA = "b21-1-demo-gate-v1"
STATE_SCHEMA = "b21-1-runtime-state-v1"
HISTORY_SCHEMA = "b21-1-history-cache-v1"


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
        document = {
            "schema": GATE_SCHEMA,
            "system_id": "B21-1-SELF-CONTAINED-INTRADAY-DEMO-RUNTIME-V1",
            "config_sha256": CONFIG_SHA256,
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
            "authorized_host": DEMO_REST,
            "human_authority": "USER_B21_1_2026_07_25",
            "preflight_evidence_sha256": hashlib.sha256(
                canonical_json_bytes(preflight)).hexdigest(),
            "enabled_utc_ms": time.time_ns() // 1_000_000,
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
        if (
            claimed != actual
            or document.get("schema") != GATE_SCHEMA
            or document.get("config_sha256") != CONFIG_SHA256
            or document.get("champion_config_sha256")
            != CHAMPION_CONFIG_SHA256
            or document.get("authorized_host") != DEMO_REST
            or document.get("mainnet_authenticated") is not False
            or document.get("real_money") is not False
        ):
            raise RuntimeErrorB21("Demo gate invalid")
        document["gate_sha256"] = claimed
        return document


def independence_check() -> dict:
    package = Path(__file__).resolve().parent
    forbidden_imports = []
    forbidden_runtime_paths = []
    for path in sorted(package.glob("*.py")):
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
            "protective_orders": len(rest.orders),
            "all_reduce_only": all(
                row.get("reduceOnly") is True for row in rest.orders),
            "partial_fill_delta": fill_first["delta_quantity"],
            "duplicate_fill_ignored": fill_duplicate["duplicate"],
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
        self.champion = FrozenChampion()
        self.risk = RiskBook()
        self.ttl = PositionTTL(23)
        self.ledger = EconomicLedger()
        self.challengers = ChallengerSuite()
        self.drift = DriftDetector()
        self.adapter: DemoAdapter | None = None
        self.owner: AccountOwner | None = None
        self.lease = None
        self.dashboard: DashboardServer | None = None
        self.counters = {
            "cycles": 0, "decisions": 0, "signals": 0,
            "abstentions": 0, "orders": 0, "fills": 0,
            "reconnects": 0, "stale_events": 0, "errors": 0,
        }
        self.last_decision_slot = 0
        self.last_reconcile_ms = 0
        self.last_supplemental_ms = 0
        self.demo_ready = False
        self.active_symbols: set[str] = set()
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
        self.account = {
            "equity": None, "positions": 0, "orders": 0,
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

    def seed_history(self, *, force=False) -> dict:
        path = self._history_path()
        now = self.now_ms()
        if path.is_file() and not force:
            try:
                with gzip.open(path, "rt", encoding="utf-8") as handle:
                    document = json.load(handle)
                if (
                    document.get("schema") == HISTORY_SCHEMA
                    and document.get("config_sha256") == CONFIG_SHA256
                    and int(document.get("decision_time_ms", 0)) <= now
                    and now - int(document.get("decision_time_ms", 0))
                    < 3_600_000
                ):
                    for symbol, rows in document["histories"].items():
                        self.market.seed(
                            symbol, [_row_to_kline(row) for row in rows])
                    self.active_symbols = set(document["histories"])
                    return {
                        "status": "PASS", "source": "OWN_CACHE",
                        "symbols": len(document["histories"]),
                        "minimum_bars": min(
                            len(rows) for rows in document["histories"].values()),
                    }
            except (OSError, ValueError, KeyError, StateError):
                pass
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
        return {
            "status": "PASS", "source": "BINANCE_PUBLIC_REST",
            "symbols": len(histories),
            "minimum_bars": min(len(rows) for rows in histories.values()),
        }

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
        premium_count = 0
        open_interest_count = 0
        for symbol in sorted(self.active_symbols):
            premium = self.rest.premium_index(symbol)
            interest = self.rest.open_interest(symbol)
            self.market.latest[symbol].update({
                "mark_price": float(premium.get("markPrice", 0)),
                "index_price": float(premium.get("indexPrice", 0)),
                "premium_basis": float(
                    premium.get("lastFundingRate", 0)),
                "funding_rate": float(
                    premium.get("lastFundingRate", 0)),
                "next_funding_time_ms": int(
                    premium.get("nextFundingTime", 0)),
                "open_interest": float(
                    interest.get("openInterest", 0)),
                "quote_volume_24h": float(
                    tickers.get(symbol, {}).get("quoteVolume", 0)),
            })
            premium_count += 1
            open_interest_count += 1
        payload = {
            "source": "BINANCE_PUBLIC_REST",
            "observed_ms": now,
            "clock_offset_ms": offset,
            "ticker_24h_symbols": len(tickers),
            "premium_symbols": premium_count,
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

    def _own_positions(self) -> dict[str, dict]:
        return {
            symbol: {
                "signed_quantity": (
                    trade.quantity if trade.side == "LONG"
                    else -trade.quantity),
                "first_fill_ms": trade.entry_time_ms,
            }
            for symbol, trade in self.ledger.open.items()}

    def preflight(self, *, cycles=10, force_history=False) -> dict:
        started = self.now_ms()
        history = self.seed_history(force=force_history)
        supplementals = self._poll_supplementals()
        self.stream.connect()
        healthy = 0
        observed = []
        try:
            while healthy < int(cycles):
                event = self.stream.receive()
                if event is None:
                    continue
                accepted = self.market.apply(event)
                if not accepted:
                    continue
                healthy += 1
                observed.append(event.kind)
                self.journal.append(
                    "PUBLIC_MARKET",
                    f"preflight-{started}-{healthy}-{event.event_id}",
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
        slot = max(
            (rows[-1].close_time_ms for rows in self.market.klines_15m.values()
             if rows), default=self.now_ms())
        decision = self.champion.evaluate(
            self.histories, self.market.latest, slot)
        self.journal.append(
            "DECISION", f"preflight-{started}-{decision.decision_id}",
            self.now_ms(), decision.payload())
        checkpoint_state = {
            "preflight_marker": started,
            "journal_sequence": self.journal.sequence,
            "journal_hash": self.journal.last_hash,
            "decision_id": decision.decision_id,
            "positions": {},
        }
        self.checkpoint.write(checkpoint_state)
        recovered = self.checkpoint.load()
        journal_recovery = Journal(self.journal.path).verify()
        independence = independence_check()
        execution_mock = _mock_execution_checks()
        adapter = DemoAdapter(
            self.symbols, self.journal, now_ms=self.now_ms)
        account = adapter.preflight({})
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
        stale_probe = MarketState(["BTCUSDT"], stale_after_ms=1)
        stale_guard = (
            not stale_probe.fresh(self.now_ms())
            and not stale_probe.fresh(self.now_ms() + 10))
        forced_flat = self.ttl.forced_flat(
            1000, 1000 + 23 * 3_600_000)
        checks = {
            "ten_healthy_cycles": healthy >= 10,
            "public_data_fresh": self.market.fresh(self.now_ms()),
            "public_rest_direct": history["source"] in {
                "BINANCE_PUBLIC_REST", "OWN_CACHE"},
            "public_websocket_direct": bool(observed),
            "public_clock_sync": (
                abs(supplementals["clock_offset_ms"])
                <= self.config["market"]["maximum_clock_offset_ms"]),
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
            "controlled_reconnect": reconnect_pass,
            "stale_guard": stale_guard,
            "forced_flat": forced_flat,
            "protective_orders_mock": (
                execution_mock["status"] == "PASS"
                and execution_mock["all_reduce_only"]),
            "exact_once_mock": execution_mock["duplicate_fill_ignored"],
            "champion_hash": (
                self.config["champion"]["source_config_canonical_sha256"]
                == CHAMPION_CONFIG_SHA256),
            "ranking_top3": len(decision.ranking) <= 3,
            "legacy_independence": independence["status"] == "PASS",
            "demo_account": account["status"] == "PASS",
            "demo_host_exact": account["host"] == DEMO_REST,
            "mainnet_authenticated_blocked": (
                account["mainnet_authenticated_blocked"] is True),
            "account_flat": (
                account["reconciliation"]["exchange_positions"] == 0),
            "zero_unknowns": (
                account["reconciliation"]["unknown_orders"] == 0
                and account["reconciliation"]["unknown_positions"] == 0),
            "reconciliation": (
                account["reconciliation"]["status"] == "PASS"),
            "exclusive_account_ownership": ownership,
        }
        result = {
            "schema": "b21-1-preflight-v1",
            "status": "PASS" if all(checks.values()) else "FAIL",
            "started_ms": started,
            "completed_ms": self.now_ms(),
            "checks": checks,
            "healthy_cycles": healthy,
            "observed_event_kinds": sorted(set(observed)),
            "history": history,
            "supplementals": supplementals,
            "decision": decision.payload(),
            "journal": journal_recovery,
            "checkpoint_recovery": bool(recovered),
            "controlled_reconnect": reconnect_pass,
            "independence": independence,
            "execution_mock": execution_mock,
            "account": account,
            "account_conflicts": conflicts,
            "demo_transmission_enabled": False,
            "orders_sent": 0,
            "profitable_strategy_demonstrated": False,
        }
        evidence = self.root / "evidence" / "preflight.json"
        if result["status"] == "PASS":
            result["demo_transmission_enabled"] = True
            self.gate.write(result)
        _atomic_json(evidence, result)
        return result

    def _restore_checkpoint(self, checkpoint: dict | None) -> None:
        if not checkpoint:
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
        self.last_decision_slot = int(
            checkpoint.get("last_decision_slot", 0))
        for symbol, row in (checkpoint.get("entered_day") or {}).items():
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
        for symbol, row in (checkpoint.get("positions") or {}).items():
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
            self.ledger.open_trade(trade)
            self.risk.positions[symbol] = PositionRisk(
                symbol=symbol, side=trade.side,
                notional=trade.quantity * trade.entry_price,
                open_risk_fraction=(
                    self.config["risk"][
                        "risk_fraction_per_initial_position"]),
                first_fill_ms=trade.entry_time_ms,
                entry_price=trade.entry_price,
                current_price=trade.entry_price,
                adds=trade.adds)

    def bootstrap(self) -> dict:
        self._write_state("BOOTSTRAPPING")
        history = self.seed_history()
        checkpoint = self.checkpoint.load()
        self._restore_checkpoint(checkpoint)
        supplementals = self._poll_supplementals()
        self.stream.connect()
        if self.mode == "DEMO":
            self.gate.load()
            self.adapter = DemoAdapter(
                self.symbols, self.journal, now_ms=self.now_ms)
            account = self.adapter.preflight(self._own_positions())
            if account["status"] != "PASS":
                raise RuntimeErrorB21("Demo account preflight failed")
            self.owner = AccountOwner(
                self.root / "account.lock",
                self.root / "account.lease.json",
                now_ms=self.now_ms)
            self.lease = self.owner.acquire(account["reconciliation"])
            self.demo_ready = True
            self.account.update({
                "equity": account["equity_demo"],
                "positions": account["reconciliation"]["exchange_positions"],
                "orders": account["reconciliation"]["open_orders"],
                "unknown_positions":
                    account["reconciliation"]["unknown_positions"],
                "unknown_orders":
                    account["reconciliation"]["unknown_orders"],
                "reconciliation": account["reconciliation"]["status"],
            })
            equity = float(account["equity_demo"])
            self.initial_equity = equity
            self.peak_equity = equity
            self.day_start_equity = equity
            self.equity_day = self.now_ms() // 86_400_000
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
        self._write_state("RUNNING")
        return {
            "status": "PASS", "history": history,
            "supplementals": supplementals, "mode": self.mode}

    def _write_state(self, state: str) -> None:
        now = self.now_ms()
        economics = self.ledger.report()
        countdowns = {
            symbol: self.ttl.remaining_ms(trade.entry_time_ms, now)
            for symbol, trade in self.ledger.open.items()}
        value = {
            "schema": STATE_SCHEMA,
            "state": state,
            "mode": self.mode,
            "process": {"pid": os.getpid()},
            "heartbeat_ms": now,
            "public_host": PUBLIC_REST,
            "public_websocket": PUBLIC_WS + "/ws",
            "authenticated_demo_host": (
                DEMO_REST if self.mode == "DEMO" else None),
            "champion": CHAMPION_ID,
            "champion_config_sha256": CHAMPION_CONFIG_SHA256,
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
            "account": self.account,
            "economics": economics,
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
                for symbol, trade in self.ledger.open.items()},
            "kill_switches": {
                "entries_blocked": self.risk.entries_blocked_reason},
            "challengers": list(self.challengers.IDS),
            "drift": self.latest_drift,
            "drawdown": self.drawdown,
            "errors": self.errors[-20:],
            "order_transmission": (
                self.mode == "DEMO" and self.demo_ready),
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
            "schema": "b21-1-economic-report-v1",
            "system_id": "B21-1-SELF-CONTAINED-INTRADAY-DEMO-RUNTIME-V1",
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
            "last_decision_slot": self.last_decision_slot,
            "entered_day": self.champion.entered_day,
            "journal_sequence": self.journal.sequence,
            "journal_hash": self.journal.last_hash,
            "positions": {
                symbol: asdict(trade)
                for symbol, trade in self.ledger.open.items()},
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
        slot = int(event.payload["close_time_ms"])
        return slot if slot > self.last_decision_slot else None

    def _process_decision(self, slot: int) -> None:
        decision = self.champion.evaluate(
            self.histories, self.market.latest, slot)
        self.latest_ranking = [
            asdict(row) for row in decision.ranking]
        self.regime = (
            "CHAMPION_SIGNAL" if decision.ranking
            else "NO_FROZEN_CHAMPION_SIGNAL")
        self.last_decision_slot = slot
        self.counters["decisions"] += 1
        self.ledger.decisions += 1
        if decision.abstained:
            self.counters["abstentions"] += 1
            self.ledger.abstentions += 1
        else:
            self.counters["signals"] += len(decision.ranking)
        strengths = [
            abs(row.native_conviction) for row in decision.ranking]
        self.latest_drift = self.drift.update({
            "signal_count": float(len(decision.ranking)),
            "mean_conviction": (
                sum(strengths) / len(strengths)
                if strengths else 0.0),
            "abstention": 1.0 if decision.abstained else 0.0,
        })
        self.journal.append(
            "DECISION", decision.decision_id,
            self.now_ms(), decision.payload())
        self.journal.append(
            "REPORT", f"drift-{decision.decision_id}",
            self.now_ms(), self.latest_drift)
        for signal in decision.ranking:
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
            self.journal.append(
                "CHALLENGER",
                f"challenger-{decision.decision_id}-{signal.symbol}",
                self.now_ms(), challenger)
            if self.mode == "DEMO" and self.adapter and self.lease:
                self._execute_signal(decision, signal)
        self._checkpoint()

    def _execute_signal(self, decision, signal) -> None:
        if signal.symbol in self.ledger.open:
            return
        order_started_ms = self.now_ms()
        price = float(
            self.market.latest.get(signal.symbol, {}).get(
                "ask_price" if signal.side == "LONG" else "bid_price", 0))
        if price <= 0:
            return
        equity = float(self.account["equity"])
        notional = equity * 0.125
        risk_fraction = 0.008333333333333333
        permission = self.risk.permit_entry(
            symbol=signal.symbol, notional=notional,
            equity=equity, risk_fraction=risk_fraction,
            beta_after=0.0, expected_shortfall_after=risk_fraction,
            correlated_factor_fraction_after=notional / equity)
        if not permission["allowed"]:
            return
        quantity = notional / price
        side = "BUY" if signal.side == "LONG" else "SELL"
        limit = price * (1.0002 if side == "BUY" else 0.9998)
        response = self.adapter.send(
            self.lease, intent_id=decision.decision_id,
            symbol=signal.symbol, side=side, quantity=quantity,
            style="MARKETABLE_LIMIT", price=limit)
        self.counters["orders"] += 1
        self.ledger.order_count += 1
        client_id = response.get("clientOrderId")
        fill = response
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
        entry_fee = self.adapter.order_fees(
            signal.symbol, fill, order_started_ms)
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
        stop_pct = 0.04
        stop = fill_price * (
            1 - stop_pct if signal.side == "LONG" else 1 + stop_pct)
        target = fill_price * (
            1 + stop_pct if signal.side == "LONG" else 1 - stop_pct)
        try:
            protection = self.adapter.protect_or_flatten(
                self.lease, intent_id=decision.decision_id,
                symbol=signal.symbol, side=signal.side,
                quantity=filled, stop_price=stop,
                take_profit_price=target)
        except Exception:
            self.risk.entries_blocked_reason = "PROTECTION_FAILURE"
            raise
        now = self.now_ms()
        self.champion.mark_entered(signal.symbol, now)
        trade = OpenTrade(
            trade_id=f"trade-{decision.decision_id}-{signal.symbol}",
            signal_event_id=(
                f"signal-{decision.decision_id}-{signal.symbol}"),
            decision_id=decision.decision_id,
            symbol=signal.symbol, side=signal.side,
            engine=signal.engine, entry_regime="UNCLASSIFIED",
            entry_time_ms=now, entry_price=fill_price,
            quantity=filled, initial_risk_usdt=equity * risk_fraction,
            fees=entry_fee, slippage=entry_slippage,
            stop_client_id=(
                protection.get("stop", {}).get("clientOrderId")),
            take_profit_client_id=(
                protection.get("take_profit", {}).get("clientOrderId")))
        self.ledger.open_trade(trade)
        self.risk.positions[signal.symbol] = PositionRisk(
            symbol=signal.symbol, side=signal.side,
            notional=filled * fill_price,
            open_risk_fraction=risk_fraction,
            first_fill_ms=now, entry_price=fill_price,
            current_price=fill_price)
        self.account["positions"] = len(self.ledger.open)
        self.account["protective_coverage"] = "PASS"
        self._checkpoint()

    def _cancel_protection(self, trade: OpenTrade) -> None:
        if not self.adapter or not self.lease:
            raise RuntimeErrorB21("cannot cancel protection offline")
        for client_id in (
                trade.stop_client_id, trade.take_profit_client_id):
            if not client_id:
                continue
            try:
                order = self.adapter.rest.query_order(
                    trade.symbol, client_id)
                if str(order.get("status")) in {
                    "NEW", "PARTIALLY_FILLED", "PENDING_CANCEL"}:
                    self.adapter.cancel_owned(
                        self.lease, symbol=trade.symbol,
                        client_id=client_id)
            except ExecutionError:
                self.risk.entries_blocked_reason = (
                    "PROTECTION_RECONCILIATION_FAILURE")
                raise

    def _confirmed_close(self, trade: OpenTrade, *, reason: str,
                         reference_price: float) -> None:
        if not self.adapter or not self.lease:
            raise RuntimeErrorB21("cannot close Demo position offline")
        self._cancel_protection(trade)
        started = self.now_ms()
        response = self.adapter.close_position(
            self.lease,
            intent_id=f"{trade.decision_id}-{reason}",
            symbol=trade.symbol, side=trade.side,
            quantity=trade.quantity)
        client_id = response.get("clientOrderId")
        fill = response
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
        exit_price = (
            float(fill.get("avgPrice", 0))
            or float(delta["delta_quote"]) / filled
            or reference_price)
        fee = self.adapter.order_fees(
            trade.symbol, fill, started)
        funding = self.adapter.funding_cost(
            trade.symbol, trade.entry_time_ms, self.now_ms())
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
        closed = self.ledger.close_trade(
            trade.symbol, exit_time_ms=now, exit_price=exit_price,
            exit_regime=self.regime, exit_reason=reason,
            fees=fee, funding=funding, slippage=slippage)
        self.journal.append(
            "ACCOUNTING", f"close-{closed.trade_id}-{now}",
            now, asdict(closed))
        self.risk.positions.pop(trade.symbol, None)
        self._checkpoint()

    def _manage_positions(self) -> None:
        now = self.now_ms()
        for symbol, trade in list(self.ledger.open.items()):
            latest = self.market.latest.get(symbol, {})
            price = float(
                latest.get("mark_price") or latest.get("bid_price") or 0)
            if price <= 0:
                continue
            trade.mark(price, now)
            self.risk.positions[symbol].current_price = price
            age = now - trade.entry_time_ms
            target_exit = age >= 4 * 3_600_000
            forced = self.ttl.forced_flat(trade.entry_time_ms, now)
            if (target_exit or forced) and self.adapter and self.lease:
                reason = "TTL_FORCED_FLAT" if forced else "TARGET_4H_EXIT"
                self._confirmed_close(
                    trade, reason=reason,
                    reference_price=price)
        self.account["positions"] = len(self.ledger.open)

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
        if self.equity_day != day:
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
        self.last_reconcile_ms = now
        self.account.update({
            "positions": result["exchange_positions"],
            "orders": result["open_orders"],
            "unknown_positions": result["unknown_positions"],
            "unknown_orders": result["unknown_orders"],
            "reconciliation": result["status"],
        })
        if result["status"] != "PASS":
            self.risk.entries_blocked_reason = "RECONCILIATION_FAILURE"
            self.adapter.entries_blocked_reason = "RECONCILIATION_FAILURE"
        else:
            self.lease = self.owner.renew(result)
        self.journal.append(
            "RECONCILIATION", f"reconcile-{now}",
            now, result)
        self._checkpoint()

    def run(self, *, maximum_events: int | None = None) -> None:
        engine_lock = ProcessLock(self.root / "engine.lock")
        with engine_lock:
            self.bootstrap()
            processed = 0
            attempt = 0
            try:
                while True:
                    if (self.root / "stop.request").is_file():
                        break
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
                    processed += 1
                    self.counters["cycles"] += 1
                    if not self.market.fresh(self.now_ms()):
                        self.counters["stale_events"] += 1
                        self.risk.entries_blocked_reason = "STALE_MARKET"
                    slot = self._ready_decision_slot(event)
                    if slot is not None:
                        self._process_decision(slot)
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
                    if processed % 25 == 0:
                        self._checkpoint()
                        self._write_state("RUNNING")
                    if maximum_events and processed >= maximum_events:
                        break
            finally:
                self.stream.close()
                self.demo_ready = False
                self._checkpoint()
                self._write_state("STOPPED")
                if self.dashboard:
                    self.dashboard.stop()
                if self.owner:
                    self.owner.release()


def preflight(*, root: Path | None = None, cycles=10,
              force_history=False) -> dict:
    return Runtime(root=root).preflight(
        cycles=cycles, force_history=force_history)


def run_engine(*, mode="DEMO", root: Path | None = None,
               maximum_events=None) -> None:
    Runtime(mode=mode, root=root).run(maximum_events=maximum_events)
