"""Exclusive account ownership, reconciliation, risk and TTL for B21.3."""
from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import (
    CLIENT_ALGO_PREFIX, CLIENT_ORDER_PREFIX, CONFIG_SHA256, DEMO_REST,
    assert_authenticated_url, canonical_json_bytes)


class SafetyError(RuntimeError):
    pass


class AccountBusy(SafetyError):
    pass


class ReconciliationError(SafetyError):
    pass


def pid_alive(pid: int) -> bool:
    if int(pid) <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(
            0x1000, False, int(pid))
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


class ProcessLock:
    def __init__(self, path: Path, *, pid=None, now=None) -> None:
        self.path = Path(path)
        self.pid = int(pid or os.getpid())
        self.now = now or time.time
        self.acquired = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = canonical_json_bytes({
            "pid": self.pid,
            "created_utc_epoch": float(self.now()),
        })
        try:
            descriptor = os.open(
                self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                current = json.loads(self.path.read_text(encoding="utf-8"))
                holder = int(current.get("pid", -1))
            except (OSError, ValueError, TypeError):
                raise AccountBusy("process lock exists and is unreadable") from None
            if pid_alive(holder):
                raise AccountBusy(f"process lock held by pid {holder}")
            if self.path.resolve().parent != self.path.parent.resolve():
                raise SafetyError("unsafe stale lock path")
            self.path.unlink()
            descriptor = os.open(
                self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(descriptor, payload)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self.acquired = True

    def release(self) -> None:
        if not self.acquired:
            return
        try:
            record = json.loads(self.path.read_text(encoding="utf-8"))
            if int(record.get("pid", -1)) != self.pid:
                raise SafetyError("process lock ownership changed")
            self.path.unlink()
        finally:
            self.acquired = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_):
        self.release()


@dataclass(frozen=True)
class AccountLease:
    lease_id: str
    owner_pid: int
    issued_ms: int
    expires_ms: int
    authenticated_host: str
    account_reconciled: bool
    config_sha256: str

    def assert_valid(self, now_ms: int) -> None:
        if self.authenticated_host != DEMO_REST:
            raise SafetyError("account lease is not Demo")
        assert_authenticated_url(DEMO_REST + "/fapi/v1/time")
        if not self.account_reconciled:
            raise SafetyError("account lease lacks reconciliation")
        if int(now_ms) > self.expires_ms:
            raise SafetyError("account lease expired")
        if self.config_sha256 != CONFIG_SHA256:
            raise SafetyError("account lease config mismatch")


def default_process_probe() -> list[dict]:
    """Return sanitized conflicting bot labels/PIDs; never emit command lines."""
    command = (
        "Get-CimInstance Win32_Process | "
        "Where-Object {$_.Name -match '^(python|pythonw)(.exe)?$'} | "
        "Select-Object ProcessId,ParentProcessId,CommandLine | "
        "ConvertTo-Json -Compress")
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            check=False, capture_output=True, text=True, timeout=10)
        parsed = json.loads(result.stdout or "[]")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return [{"label": "PROCESS_PROBE_FAILED", "pid": -1, "parent_pid": -1}]
    rows = parsed if isinstance(parsed, list) else [parsed]
    output = []
    for row in rows:
        pid = int(row.get("ProcessId", -1))
        if pid == os.getpid():
            continue
        lower = str(row.get("CommandLine", "")).casefold()
        label = None
        if "b13bot" in lower and ("demo" in lower or "official" in lower):
            label = "B13_RUNTIME"
        elif "b20bot.cli" in lower and (
            "run-engine" in lower or "supervise" in lower):
            label = "B20_RUNTIME"
        elif "b20bot.b21_shadow" in lower:
            label = "B21_LEGACY_RUNTIME"
        elif "b21_1bot" in lower and (
            "run-engine" in lower or "supervise" in lower
        ):
            label = "B21_1_LEGACY_RUNTIME"
        elif "b21_2bot" in lower and (
            "run-engine" in lower or "supervise" in lower
        ):
            label = "B21_2_ROLLBACK_RUNTIME"
        elif "b21_3bot" in lower and "run-engine" in lower:
            label = "B21_3_OTHER_RUNTIME"
        if label:
            output.append({
                "label": label, "pid": pid,
                "parent_pid": int(row.get("ParentProcessId", -1))})
    return sorted(output, key=lambda row: (row["label"], row["pid"]))


class AccountOwner:
    def __init__(self, lock_path: Path, lease_path: Path,
                 *, process_probe=None, now_ms=None, pid=None) -> None:
        self.process_lock = ProcessLock(lock_path, pid=pid)
        self.lease_path = Path(lease_path)
        self.process_probe = process_probe or default_process_probe
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)
        self.pid = int(pid or os.getpid())
        self.current: AccountLease | None = None

    def conflicts(self) -> list[dict]:
        return [
            row for row in self.process_probe()
            if row.get("pid") != self.pid]

    def acquire(self, reconciliation: dict, *, ttl_ms=30_000) -> AccountLease:
        conflicts = self.conflicts()
        if conflicts:
            labels = ",".join(
                f"{row['label']}:{row['pid']}" for row in conflicts)
            raise AccountBusy(f"other bot runtime active: {labels}")
        assert_reconciliation(reconciliation)
        self.process_lock.acquire()
        now = int(self.now_ms())
        lease = AccountLease(
            lease_id=f"b21-3-lease-{uuid.uuid4().hex[:16]}",
            owner_pid=self.pid, issued_ms=now,
            expires_ms=now + int(ttl_ms),
            authenticated_host=DEMO_REST,
            account_reconciled=True,
            config_sha256=CONFIG_SHA256)
        self._write(lease)
        self.current = lease
        return lease

    def renew(self, reconciliation: dict, *, ttl_ms=30_000) -> AccountLease:
        if not self.process_lock.acquired or self.current is None:
            raise SafetyError("cannot renew an unowned account")
        assert_reconciliation(reconciliation)
        now = int(self.now_ms())
        self.current.assert_valid(min(now, self.current.expires_ms))
        lease = AccountLease(
            **{
                **asdict(self.current),
                "issued_ms": now,
                "expires_ms": now + int(ttl_ms),
            })
        self._write(lease)
        self.current = lease
        return lease

    def _write(self, lease: AccountLease) -> None:
        self.lease_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.lease_path.with_suffix(".tmp")
        temp.write_bytes(canonical_json_bytes(asdict(lease)) + b"\n")
        os.replace(temp, self.lease_path)

    def release(self) -> None:
        if self.current and self.lease_path.is_file():
            try:
                value = json.loads(self.lease_path.read_text(encoding="utf-8"))
                if value.get("lease_id") == self.current.lease_id:
                    self.lease_path.unlink()
            finally:
                self.current = None
        self.process_lock.release()


def reconcile_account(rest, local_positions: dict[str, dict]) -> dict:
    assert_authenticated_url(rest.base_url + "/fapi/v3/account")
    exchange_positions = {
        row["symbol"]: row
        for row in rest.positions()
        if abs(float(row.get("positionAmt", 0))) > 1e-12}
    normal_orders = list(rest.open_orders())
    algo_orders = list(rest.open_algo_orders())
    unknown_normal_orders = [
        row for row in normal_orders
        if not str(row.get("clientOrderId", "")).startswith(
            CLIENT_ORDER_PREFIX)]
    unknown_algo_orders = [
        row for row in algo_orders
        if not str(row.get("clientAlgoId", "")).startswith(
            CLIENT_ALGO_PREFIX)]
    unknown_positions = [
        symbol for symbol in exchange_positions
        if symbol not in local_positions]
    mismatches = []
    for symbol, local in local_positions.items():
        exchange = exchange_positions.get(symbol)
        if exchange is None:
            mismatches.append({"symbol": symbol, "reason": "LOCAL_ONLY"})
            continue
        local_qty = float(local.get("signed_quantity", 0))
        exchange_qty = float(exchange.get("positionAmt", 0))
        if abs(local_qty - exchange_qty) > 1e-12:
            mismatches.append({
                "symbol": symbol, "reason": "QUANTITY",
                "local": local_qty, "exchange": exchange_qty})
    status = (
        "PASS" if not unknown_normal_orders and not unknown_algo_orders
        and not unknown_positions
        and not mismatches else "FAIL")
    unknown_orders = len(unknown_normal_orders) + len(unknown_algo_orders)
    return {
        "status": status,
        "host": rest.base_url,
        "exchange_positions": len(exchange_positions),
        "local_positions": len(local_positions),
        "open_orders": len(normal_orders) + len(algo_orders),
        "normal_open_orders": len(normal_orders),
        "algo_open_orders": len(algo_orders),
        "unknown_orders": unknown_orders,
        "unknown_normal_orders": len(unknown_normal_orders),
        "unknown_algo_orders": len(unknown_algo_orders),
        "unknown_positions": len(unknown_positions),
        # A count cannot say WHICH symbol is unattributable, and a gate that
        # must avoid a specific symbol needs the identity, not the tally.
        "unknown_position_symbols": sorted(unknown_positions),
        "unknown_order_symbols": sorted({
            str(row.get("symbol", ""))
            for row in (unknown_normal_orders + unknown_algo_orders)
            if row.get("symbol")}),
        "position_mismatches": mismatches,
        "new_entries_allowed": status == "PASS",
        "safe_reduction_allowed": True,
    }


def verify_protective_coverage(position: dict, algo_orders: list[dict],
                               normal_orders: list[dict] | None = None
                               ) -> dict:
    """Verify exchange-visible stop or active reduce-only exit coverage."""
    symbol = str(position.get("symbol", ""))
    signed_quantity = float(
        position.get("positionAmt",
                     position.get("signed_quantity", 0)) or 0)
    required = abs(signed_quantity)
    exit_side = "SELL" if signed_quantity > 0 else "BUY"
    active = {"NEW", "WORKING", "PARTIALLY_FILLED", "PENDING_CANCEL"}
    protective = []
    for row in algo_orders:
        status = str(row.get("algoStatus") or row.get("status") or "")
        order_type = str(row.get("type") or row.get("orderType") or "")
        if (
            row.get("symbol") == symbol
            and row.get("side") == exit_side
            and row.get("reduceOnly") in (True, "true")
            and order_type == "STOP_MARKET"
            and status in active
        ):
            protective.append(row)
    active_exit = []
    for row in normal_orders or []:
        status = str(row.get("status") or "")
        if (
            row.get("symbol") == symbol
            and row.get("side") == exit_side
            and row.get("reduceOnly") in (True, "true")
            and status in active
        ):
            active_exit.append(row)
    protected_quantity = sum(
        float(row.get("quantity", row.get("origQty", 0)) or 0)
        for row in protective)
    exit_quantity = sum(
        max(
            0.0,
            float(row.get("origQty", 0) or 0)
            - float(row.get("executedQty", 0) or 0),
        )
        for row in active_exit)
    covered = max(protected_quantity, exit_quantity)
    passed = required <= 1e-12 or covered + 1e-12 >= required
    return {
        "status": "PASS" if passed else "FAIL",
        "symbol": symbol,
        "required_quantity": required,
        "stop_quantity": protected_quantity,
        "active_exit_quantity": exit_quantity,
        "covered_quantity": covered,
        "stop_client_algo_ids": [
            str(row.get("clientAlgoId", "")) for row in protective],
        "active_exit_client_order_ids": [
            str(row.get("clientOrderId", "")) for row in active_exit],
        "exchange_verified": True,
    }


def assert_reconciliation(value: dict) -> None:
    if (
        value.get("status") != "PASS"
        or int(value.get("unknown_orders", 1)) != 0
        or int(value.get("unknown_positions", 1)) != 0
        or value.get("position_mismatches")
    ):
        raise ReconciliationError("account reconciliation is not clean")


@dataclass
class PositionRisk:
    symbol: str
    side: str
    notional: float
    open_risk_fraction: float
    first_fill_ms: int
    entry_price: float
    current_price: float
    leverage_level: int = 1
    adds: int = 0

    @property
    def winning(self) -> bool:
        signed = 1 if self.side == "LONG" else -1
        return signed * (self.current_price - self.entry_price) > 0


class RiskBook:
    def __init__(self, *, maximum_positions=3,
                 maximum_symbol_fraction=0.30,
                 maximum_open_risk=0.04,
                 daily_loss_limit=0.03,
                 drawdown_kill=0.08,
                 maximum_beta=1.0,
                 maximum_es=0.025,
                 maximum_correlated_fraction=0.45) -> None:
        self.maximum_positions = int(maximum_positions)
        self.maximum_symbol_fraction = float(maximum_symbol_fraction)
        self.maximum_open_risk = float(maximum_open_risk)
        self.daily_loss_limit = float(daily_loss_limit)
        self.drawdown_kill = float(drawdown_kill)
        self.maximum_beta = float(maximum_beta)
        self.maximum_es = float(maximum_es)
        self.maximum_correlated_fraction = float(
            maximum_correlated_fraction)
        self.positions: dict[str, PositionRisk] = {}
        self.entries_blocked_reason: str | None = None

    def permit_entry(self, *, symbol: str, notional: float,
                     equity: float, risk_fraction: float,
                     beta_after: float, expected_shortfall_after: float,
                     correlated_factor_fraction_after: float) -> dict:
        reasons = []
        if self.entries_blocked_reason:
            reasons.append(self.entries_blocked_reason)
        if symbol in self.positions:
            reasons.append("ONE_NET_POSITION_PER_SYMBOL")
        if len(self.positions) >= self.maximum_positions:
            reasons.append("MAXIMUM_POSITIONS")
        if notional / max(equity, 1e-12) > self.maximum_symbol_fraction:
            reasons.append("SYMBOL_EXPOSURE")
        total_risk = sum(
            row.open_risk_fraction for row in self.positions.values())
        if total_risk + risk_fraction > self.maximum_open_risk + 1e-12:
            reasons.append("OPEN_RISK")
        if abs(beta_after) > self.maximum_beta:
            reasons.append("AGGREGATE_BETA")
        if expected_shortfall_after > self.maximum_es:
            reasons.append("EXPECTED_SHORTFALL")
        # Hard correlation limit.  A score or leverage penalty is NOT a gate:
        # three individually-permitted positions in the same factor cluster
        # would otherwise pass while the book is effectively one bet.
        if (
            float(correlated_factor_fraction_after)
            > self.maximum_correlated_fraction + 1e-12
        ):
            reasons.append("CORRELATED_FACTOR_EXPOSURE")
        return {
            "allowed": not reasons,
            "reasons": reasons,
            "aggregate_beta_after": float(beta_after),
            "correlated_factor_fraction_after": float(
                correlated_factor_fraction_after),
            "maximum_correlated_fraction": self.maximum_correlated_fraction,
            "expected_shortfall_after": float(expected_shortfall_after),
            "open_risk_after": total_risk + risk_fraction,
        }

    def loss_guard(self, *, day_return: float,
                   drawdown_fraction: float) -> bool:
        if day_return <= -self.daily_loss_limit:
            self.entries_blocked_reason = "DAILY_LOSS_KILL"
        if drawdown_fraction >= self.drawdown_kill:
            self.entries_blocked_reason = "DRAWDOWN_KILL"
        return self.entries_blocked_reason is None

    def permit_add(self, symbol: str, *,
                   aggregate_risk_after: float,
                   edge_alive: bool, regime_allowed: bool) -> bool:
        position = self.positions.get(symbol)
        return bool(
            position and position.winning and edge_alive and regime_allowed
            and position.adds < 3
            and aggregate_risk_after <= self.maximum_open_risk)


class PositionTTL:
    def __init__(self, hard_cap_hours=23) -> None:
        self.hard_cap_ms = int(float(hard_cap_hours) * 3_600_000)
        if self.hard_cap_ms >= 24 * 3_600_000:
            raise SafetyError("TTL must be strictly under 24 hours")

    def remaining_ms(self, first_fill_ms: int, now_ms: int) -> int:
        return max(0, first_fill_ms + self.hard_cap_ms - int(now_ms))

    def forced_flat(self, first_fill_ms: int, now_ms: int) -> bool:
        return self.remaining_ms(first_fill_ms, now_ms) == 0
