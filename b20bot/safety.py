"""Process/account arbitration, kill switch and reconciliation."""
from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from .config import DEMO_HOST, assert_authenticated_url


class SafetyError(RuntimeError):
    pass


class AccountBusy(SafetyError):
    pass


class ReconciliationError(SafetyError):
    pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        process_query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            process_query_limited_information, False, int(pid))
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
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
        payload = json.dumps({
            "pid": self.pid, "created_utc_epoch": self.now(),
        }, sort_keys=True)
        try:
            descriptor = os.open(
                self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                current = json.loads(
                    self.path.read_text(encoding="utf-8"))
                current_pid = int(current.get("pid", -1))
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                raise AccountBusy("process lock exists and is unreadable") from None
            if _pid_alive(current_pid):
                raise AccountBusy(f"process lock held by pid {current_pid}")
            resolved = self.path.resolve()
            if resolved.parent != self.path.parent.resolve():
                raise SafetyError("refusing unsafe stale-lock removal")
            self.path.unlink()
            descriptor = os.open(
                self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(descriptor, payload.encode("ascii"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self.acquired = True

    def release(self) -> None:
        if not self.acquired:
            return
        try:
            current = json.loads(self.path.read_text(encoding="utf-8"))
            if int(current.get("pid", -1)) != self.pid:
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
class ExecutionPermit:
    permit_id: str
    mode: str
    authenticated_host: str
    symbols: tuple[str, ...]
    issued_ms: int
    expires_ms: int
    account_reconciled: bool
    account_lock_path: str

    def assert_valid(self, now_ms: int, symbol: str) -> None:
        if self.mode != "DEMO" or self.authenticated_host != DEMO_HOST:
            raise SafetyError("execution permit is not Demo")
        assert_authenticated_url(self.authenticated_host + "/fapi/v1/time")
        if not self.account_reconciled:
            raise SafetyError("execution permit lacks reconciliation")
        if now_ms > self.expires_ms:
            raise SafetyError("execution permit expired")
        if symbol not in self.symbols:
            raise SafetyError("symbol outside execution permit")


def default_process_probe() -> list[str]:
    """Return only sanitized incompatible process labels, never command lines."""
    command = (
        "Get-CimInstance Win32_Process | "
        "Where-Object {$_.Name -match '^(python|pythonw)(.exe)?$'} | "
        "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            check=False, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ["PROCESS_PROBE_FAILED"]
    try:
        parsed = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        return ["PROCESS_PROBE_FAILED"]
    rows = parsed if isinstance(parsed, list) else [parsed]
    labels = []
    for row in rows:
        if int(row.get("ProcessId", -1)) == os.getpid():
            continue
        lower = str(row.get("CommandLine", "")).casefold()
        if "b13bot.demo72" in lower and " run" in lower:
            labels.append("B13_DEMO72")
        elif "b13bot.aggressive_demo" in lower and " run" in lower:
            labels.append("B13A_ECONOMIC")
        elif "b13bot.execution_stress_demo" in lower and " run" in lower:
            labels.append("B13A_STRESS")
        elif "b20bot.cli" in lower and " start" in lower:
            labels.append("B20_OTHER")
    return sorted(set(labels))


class AccountArbiter:
    def __init__(self, lock_path: Path, *, process_probe=None,
                 now_ms=None) -> None:
        self.lock = ProcessLock(lock_path)
        self.process_probe = process_probe or default_process_probe
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)

    def status(self) -> dict:
        incompatible = list(self.process_probe())
        return {
            "status": (
                "ACCOUNT_BUSY_SHADOW_ONLY" if incompatible
                else "ACCOUNT_AVAILABLE"),
            "incompatible_campaigns": incompatible,
            "lock_exists": self.lock.path.is_file(),
        }

    def acquire_permit(self, symbols, reconciliation: dict,
                       *, ttl_ms=30_000) -> ExecutionPermit:
        status = self.status()
        if status["incompatible_campaigns"]:
            raise AccountBusy(
                "incompatible campaigns active: "
                + ",".join(status["incompatible_campaigns"]))
        if reconciliation.get("status") != "PASS":
            raise ReconciliationError("account reconciliation is not PASS")
        if reconciliation.get("unknown_orders", 1) != 0:
            raise ReconciliationError("unknown orders present")
        if reconciliation.get("foreign_positions", 1) != 0:
            raise ReconciliationError("foreign positions present")
        self.lock.acquire()
        issued = int(self.now_ms())
        permit_id = f"b20-permit-{issued}-{os.getpid()}"
        return ExecutionPermit(
            permit_id=permit_id, mode="DEMO",
            authenticated_host=DEMO_HOST,
            symbols=tuple(sorted(set(symbols))),
            issued_ms=issued, expires_ms=issued + int(ttl_ms),
            account_reconciled=True,
            account_lock_path=str(self.lock.path))

    def release(self) -> None:
        self.lock.release()

    def renew_permit(self, permit: ExecutionPermit,
                     reconciliation: dict, *,
                     ttl_ms=30_000) -> ExecutionPermit:
        """Extend only the permit held by this process after reconciliation."""
        if not self.lock.acquired:
            raise SafetyError("account lock is not held")
        if reconciliation.get("status") != "PASS":
            raise ReconciliationError("permit renewal reconciliation failed")
        if reconciliation.get("unknown_orders", 1) != 0:
            raise ReconciliationError("unknown orders block permit renewal")
        if reconciliation.get("foreign_positions", 1) != 0:
            raise ReconciliationError("foreign positions block permit renewal")
        now = int(self.now_ms())
        permit.assert_valid(min(now, permit.expires_ms), permit.symbols[0])
        return replace(
            permit, issued_ms=now, expires_ms=now + int(ttl_ms),
            account_reconciled=True)


class KillSwitch:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def active(self) -> bool:
        return self.path.is_file()

    def activate(self, reason: str, *, now_ms=None) -> dict:
        record = {
            "active": True, "reason": str(reason),
            "activated_ms": int(
                now_ms if now_ms is not None
                else time.time_ns() // 1_000_000)}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(record, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
        os.replace(tmp, self.path)
        return record

    def clear(self, acknowledgement: str) -> None:
        if acknowledgement != "OPERATOR_ACK_B20_CLEAR":
            raise SafetyError("kill clear requires exact acknowledgement")
        if self.path.is_file():
            self.path.unlink()

    def state(self) -> dict:
        if not self.active:
            return {"active": False, "reason": None}
        return json.loads(self.path.read_text(encoding="utf-8"))


class AccountReconciler:
    def __init__(self, rest, *, prefix="b20-") -> None:
        self.rest = rest
        self.prefix = str(prefix)

    def reconcile(self, local_positions: dict[str, dict]) -> dict:
        assert_authenticated_url(self.rest.base_url + "/fapi/v1/time")
        exchange_positions = {
            row["symbol"]: row
            for row in self.rest.positions()
            if abs(float(row.get("positionAmt", 0))) > 0}
        orders = list(self.rest.open_orders())
        unknown_orders = [
            row for row in orders
            if not str(row.get("clientOrderId", "")).startswith(self.prefix)]
        foreign_positions = [
            symbol for symbol in exchange_positions
            if symbol not in local_positions]
        mismatches = []
        for symbol, local in local_positions.items():
            exchange = exchange_positions.get(symbol)
            if exchange is None:
                mismatches.append(
                    {"symbol": symbol, "reason": "LOCAL_ONLY"})
                continue
            local_amount = float(local.get("signed_quantity", 0))
            exchange_amount = float(exchange.get("positionAmt", 0))
            if abs(local_amount - exchange_amount) > 1e-12:
                mismatches.append({
                    "symbol": symbol, "reason": "QUANTITY",
                    "local": local_amount, "exchange": exchange_amount})
        status = (
            "PASS" if not unknown_orders
            and not foreign_positions and not mismatches else "FAIL")
        return {
            "status": status,
            "unknown_orders": len(unknown_orders),
            "foreign_positions": len(foreign_positions),
            "position_mismatches": mismatches,
            "open_orders": len(orders),
            "exchange_positions": len(exchange_positions),
            "local_positions": len(local_positions),
            "host": self.rest.base_url,
        }


def permit_payload(permit: ExecutionPermit) -> dict:
    return asdict(permit)
