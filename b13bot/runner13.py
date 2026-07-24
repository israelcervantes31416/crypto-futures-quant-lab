"""Runner del shadow forward B13: mercado público real, cero órdenes.

Flujo por barra 15m (idéntico en realtime y en catch-up REST):
  1) la barra t cierra y llega por WS (o REST backfill);
  2) se ejecuta en paper el target decidido al cierre de t-1 (paridad B10);
  3) riesgo post-barra (pérdida diaria, drawdown, turnover, staleness);
  4) el motor decide targets al cierre de t (o se abstiene) y quedan
     pendientes para t+1;
  5) journal con cadena de hash + checkpoint atómico (exact-once).

El inicio oficial del período forward queda sellado en un marker append-only
en docs/gates/b13/evidence/ con el SHA-256 del config congelado y el commit.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art

from .engine import decision_row
from .events15 import Bar15, Bar15Rejected, BarGuard15, bar_from_rest_kline
from .journal13 import CheckpointStore13, HashChainJournal, ProcessedBarsLedger
from .paper import PaperState, SCENARIOS
from .restpub import B13PublicRest
from .risk13 import KillSwitch13, RiskEngine13, RiskViolation
from .stream15 import MultiSymbolStream15, StreamError
from .universe13 import compute_universe, month_start_ms

REPO = Path(__file__).resolve().parents[1]
CANDIDATE_PATH = REPO / "configs/track_b/b13_forward_candidate_v1.0.json"
START_MARKER_PATH = REPO / "docs/gates/b13/evidence/B13_FORWARD_SHADOW_START.jsonl"

M15_MS = 900_000
DAY_MS = 86_400_000
H8_MS = 8 * 3_600_000
FUNDING_HOURS_MS = (0, H8_MS, 2 * H8_MS)


class BotError(RuntimeError):
    pass


def load_candidate() -> tuple[dict, str]:
    document = json.loads(CANDIDATE_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(b2art.canonical_json_bytes(document)).hexdigest()
    if document.get("classification") != "FORWARD_CANDIDATE_FROZEN":
        raise BotError("el config del candidato no está congelado")
    for key, value in document["prohibitions"].items():
        if value is not False:
            raise BotError(f"prohibición violada en config: {key}")
    if document["market"]["orders_allowed"] is not False:
        raise BotError("orders_allowed debe ser false")
    return document, digest


def strategy_sha256(candidate: dict) -> str:
    """Identidad canónica de la lógica económica, separada del config completo."""
    return hashlib.sha256(
        b2art.canonical_json_bytes(candidate["strategy"])).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_start_marker(*, config_sha256: str, strategy_sha256_value: str,
                       git_commit: str, run_id: str) -> dict:
    """Marca inmutable del inicio oficial del período forward (exact-once)."""
    START_MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    if START_MARKER_PATH.is_file():
        lines = [json.loads(x) for x in
                 START_MARKER_PATH.read_text(encoding="utf-8").splitlines() if x.strip()]
        started = [r for r in lines if r.get("phase") == "FORWARD_SHADOW_STARTED"]
        if started:
            if started[0]["config_sha256"] != config_sha256:
                raise BotError("el período forward ya inició con otro config congelado")
            if started[0].get("run_id") != run_id:
                raise BotError("un marker oficial existente no admite un run_id nuevo")
            marker_strategy = started[0].get("strategy_sha256")
            if marker_strategy is not None and marker_strategy != strategy_sha256_value:
                raise BotError("el período forward ya inició con otra estrategia")
            return started[0]
    record = {"phase": "FORWARD_SHADOW_STARTED", "run_id": run_id,
              "config_sha256": config_sha256,
              "strategy_sha256": strategy_sha256_value,
              "git_commit": git_commit,
              "started_utc": _now_iso(), "restart_counter_allowed": False}
    with open(START_MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    return record


class SymbolHistory:
    """Arrays alineados a la grilla 15m por símbolo (ventana acotada)."""

    FIELDS = ("close", "high", "low", "quote", "adv_usd")

    def __init__(self, window_bars: int) -> None:
        self.window = int(window_bars)
        self.grid_start: int | None = None
        self.arrays: dict[str, dict[str, list[float]]] = {}
        # quote diario oficial (klines 1d, días completos) tiene prioridad
        # sobre el acumulado intradía de barras 15m; nunca se suman entre sí.
        self.daily_quote: dict[str, dict[int, float]] = {}
        self.daily_quote_accum: dict[str, dict[int, float]] = {}
        self._accum_slots: dict[str, set[int]] = {}

    def ensure_symbol(self, symbol: str) -> None:
        if symbol not in self.arrays:
            self.arrays[symbol] = {f: [] for f in self.FIELDS}
            self.daily_quote.setdefault(symbol, {})
            self.daily_quote_accum.setdefault(symbol, {})
            self._accum_slots.setdefault(symbol, set())

    def grid_len(self) -> int:
        if not self.arrays:
            return 0
        return max((len(a["close"]) for a in self.arrays.values()), default=0)

    def append_slot(self) -> None:
        for arrays in self.arrays.values():
            for f in self.FIELDS:
                arrays[f].append(float("nan"))

    def pad_all(self, target_len: int) -> None:
        """Alinea TODOS los símbolos a la misma longitud de grilla (NaN)."""
        for arrays in self.arrays.values():
            while len(arrays["close"]) < target_len:
                for f in self.FIELDS:
                    arrays[f].append(float("nan"))

    def set_bar(self, symbol: str, slot_index: int, bar: Bar15, adv: float) -> None:
        arrays = self.arrays[symbol]
        while len(arrays["close"]) <= slot_index:
            for f in self.FIELDS:
                arrays[f].append(float("nan"))
        arrays["close"][slot_index] = bar.close
        arrays["high"][slot_index] = bar.high
        arrays["low"][slot_index] = bar.low
        arrays["quote"][slot_index] = bar.quote
        arrays["adv_usd"][slot_index] = adv
        day = (bar.open_ms // DAY_MS) * DAY_MS
        # idempotente por (símbolo, slot): un catch-up o re-entrega de la
        # misma barra no puede doble-contar el quote diario acumulado
        seen = self._accum_slots[symbol]
        if bar.open_ms not in seen:
            seen.add(bar.open_ms)
            accum = self.daily_quote_accum[symbol]
            accum[day] = accum.get(day, 0.0) + bar.quote

    def _day_quote(self, symbol: str, day: int) -> float | None:
        official = self.daily_quote.get(symbol, {})
        if day in official:
            return official[day]
        return self.daily_quote_accum.get(symbol, {}).get(day)

    def adv_for_day(self, symbol: str, day_ms: int, *, trailing_days: int = 30) -> float:
        values = []
        for k in range(1, trailing_days + 1):
            v = self._day_quote(symbol, day_ms - k * DAY_MS)
            if v is not None:
                values.append(v)
        if len(values) < trailing_days // 2:
            return float("nan")
        return float(np.median(values))

    def matrices(self, symbols: list[str], grid: np.ndarray) -> dict:
        """Corte EXACTO por posición de grilla (no last-n): la historia puede
        contener barras posteriores al final de `grid` (réplica offline)."""
        if self.grid_start is None:
            raise BotError("historia sin grid_start")
        n = grid.size
        a = (int(grid[0]) - self.grid_start) // M15_MS
        b = (int(grid[-1]) - self.grid_start) // M15_MS + 1
        out = {}
        for s in symbols:
            arrays = self.arrays[s]
            m = {}
            for f in self.FIELDS:
                seg = arrays[f][max(a, 0):b]
                col = np.array(seg, dtype=float)
                if col.size < n:
                    left = np.full(max(0, min(n - col.size, -a if a < 0 else 0)),
                                   np.nan)
                    right = np.full(n - col.size - left.size, np.nan)
                    col = np.concatenate([left, col, right])
                m[f] = col
            out[s] = m
        return out

    def trim(self) -> None:
        excess = self.grid_len() - self.window
        if excess > 0 and self.grid_start is not None:
            for arrays in self.arrays.values():
                for f in self.FIELDS:
                    del arrays[f][:excess]
            self.grid_start += excess * M15_MS


class ShadowBot:
    def __init__(self, *, run_dir: Path, duration_seconds: float | None,
                 official_start: bool, git_commit: str = "UNKNOWN",
                 rest: B13PublicRest | None = None, stream_factory=None,
                 injections: dict | None = None, log=print,
                 wall_time=None, journal_fsync: bool = True,
                 decision_fn=None) -> None:
        self.wall_time = wall_time or time.time
        self.stop_requested = False
        self.candidate, self.config_sha = load_candidate()
        self.strategy_sha = strategy_sha256(self.candidate)
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.duration_seconds = duration_seconds
        self.official_start = bool(official_start)
        self.git_commit = git_commit
        self.log = log
        self.injections = injections or {}
        self.run_id = f"b13-shadow-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
        pool = self.candidate["universe"]["pool"]
        self.rest = rest or B13PublicRest(pool)
        self.stream_factory = stream_factory or (
            lambda symbols: MultiSymbolStream15(symbols))
        self.journal = HashChainJournal(
            self.run_dir / "journal.jsonl", fsync=journal_fsync)
        self.checkpoint = CheckpointStore13(self.run_dir / "checkpoint.json")
        self.kill = KillSwitch13(self.run_dir / "kill_switch.flag")
        self.risk = RiskEngine13(self.candidate["risk_limits"], self.kill)
        self.warmup_bars = int(self.candidate["features"]["warmup_bars_min"])
        self.history = SymbolHistory(self.warmup_bars + 96)
        self.ledger = ProcessedBarsLedger()
        self.active_symbols: list[str] = list(self.candidate["universe"]["initial_active"])
        self.paper = PaperState(self.active_symbols,
                                self._runtime_costs())
        self.pending_target = np.zeros(len(self.active_symbols))
        self.pending_bars: dict[int, dict[str, Bar15]] = {}
        self.last_processed_slot: int | None = None
        self.universe_month_ms: int | None = None
        self.counts = {"bars_processed": 0, "decisions": 0, "abstentions": 0,
                       "duplicates_rejected": 0, "gaps_recovered": 0,
                       "reconnects": 0, "funding_events": 0, "rest_backfills": 0,
                       "checkpoint_recoveries": 0, "missing_bars_nan": 0,
                       "missing_bars_with_position": 0, "universe_refreshes": 0}
        self.stream = None
        self.clock_offset_ms = 0
        self.universe_fn = None  # inyectable en tests (reloj/replay local)
        self.decision_fn = decision_fn
        self._stream_rebuild_needed = False
        self._duplicate_injected = False
        self._recovery_injected = False

    # ---------- configuración ----------
    def _runtime_costs(self) -> dict:
        scen = self.candidate["costs_simulated"]["scenarios"]
        return {
            "taker_fee_per_side": "0.0005",
            "equity_notional_usdt": self.candidate["sizing"]["equity_notional_usdt_reference"],
            "max_participation_of_bar_quote_volume": "0.01",
            "impact_coeff_base_bps": "15",
            "scenarios": {k: {"spread_mult": str(v["spread_mult"]),
                              "slippage_mult": str(v["slippage_mult"])}
                          for k, v in scen.items()},
        }

    # ---------- bootstrap ----------
    def sync_clock(self) -> None:
        local_before = self.wall_time() * 1000
        server = self.rest.server_time()
        local_after = self.wall_time() * 1000
        midpoint = (local_before + local_after) / 2
        self.clock_offset_ms = int(server - midpoint)
        if abs(self.clock_offset_ms) > 5000:
            raise BotError(f"desfase de reloj excesivo: {self.clock_offset_ms} ms")

    def server_now_ms(self) -> int:
        return int(self.wall_time() * 1000) + self.clock_offset_ms

    def _bootstrap_symbol(self, symbol: str, *, end_slot_ms: int) -> None:
        self.history.ensure_symbol(symbol)
        start = end_slot_ms - self.warmup_bars * M15_MS
        rows = self.rest.klines_range(symbol, interval="15m",
                                      start_time=start, end_time=end_slot_ms)
        day_start = start - 45 * DAY_MS
        drows = self.rest.klines_range(symbol, interval="1d",
                                       start_time=day_start, end_time=end_slot_ms)
        today = (end_slot_ms // DAY_MS) * DAY_MS
        for r in drows:
            day = (int(r[0]) // DAY_MS) * DAY_MS
            if day >= today:
                continue  # la vela diaria en curso está incompleta
            self.history.daily_quote[symbol][day] = float(r[7])
        if self.history.grid_start is None:
            self.history.grid_start = start
        for r in rows:
            bar = bar_from_rest_kline(r, symbol=symbol, generation=0,
                                      source="PUBLIC_MAINNET_REST_BOOTSTRAP")
            slot = (bar.open_ms - self.history.grid_start) // M15_MS
            if slot < 0:
                continue
            day = (bar.open_ms // DAY_MS) * DAY_MS
            adv = self.history.adv_for_day(symbol, day)
            self.history.set_bar(symbol, int(slot), bar, adv)
        self.ledger.last_processed.setdefault(symbol, end_slot_ms - M15_MS)

    def bootstrap(self) -> None:
        self.risk.assert_not_killed()
        self.sync_clock()
        now = self.server_now_ms()
        last_closed_slot = (now // M15_MS - 1) * M15_MS
        end_slot = last_closed_slot + M15_MS  # exclusivo
        month = month_start_ms(now)
        self.universe_month_ms = month
        initial_month = month_start_ms(
            int(datetime.fromisoformat(
                self.candidate["frozen_utc"].replace("Z", "+00:00")).timestamp() * 1000))
        if month != initial_month:
            fn = self.universe_fn or (lambda asof: compute_universe(
                self.rest, self.candidate["universe"]["pool"], asof_day_ms=asof))
            refresh = fn(month)
            if not refresh["sufficient"]:
                raise BotError("universo insuficiente en refresh mensual")
            self.active_symbols = list(refresh["active"])
            self.journal.append("UNIVERSE_REFRESH", refresh)
        else:
            self.journal.append("UNIVERSE_INITIAL", {
                "active": self.active_symbols,
                "source": self.candidate["universe"]["initial_active_source"]})
        for symbol in self.active_symbols:
            self._bootstrap_symbol(symbol, end_slot_ms=end_slot)
        if self.history.grid_start is not None:
            self.history.pad_all((end_slot - self.history.grid_start) // M15_MS)
        self.paper = PaperState(self.active_symbols, self._runtime_costs())
        self.pending_target = np.zeros(len(self.active_symbols))
        self.last_processed_slot = last_closed_slot
        self.journal.append("BOOTSTRAP", {
            "run_id": self.run_id, "config_sha256": self.config_sha,
            "git_commit": self.git_commit, "clock_offset_ms": self.clock_offset_ms,
            "active_symbols": self.active_symbols,
            "warmup_bars": self.warmup_bars,
            "last_closed_slot_ms": last_closed_slot,
            "rest_requests": self.rest.request_count,
            "official_start": self.official_start})
        if self.official_start:
            marker = write_start_marker(config_sha256=self.config_sha,
                                        strategy_sha256_value=self.strategy_sha,
                                        git_commit=self.git_commit,
                                        run_id=self.run_id)
            self.journal.append("FORWARD_START_MARKER", marker)

    # ---------- recuperación ----------
    def _official_marker(self) -> dict | None:
        if not START_MARKER_PATH.is_file():
            return None
        records = [json.loads(line) for line in
                   START_MARKER_PATH.read_text(encoding="utf-8").splitlines()
                   if line.strip()]
        started = [r for r in records
                   if r.get("phase") == "FORWARD_SHADOW_STARTED"]
        return started[0] if started else None

    def _validate_resume_document(self, document: dict) -> None:
        required = {
            "run_id", "config_sha256", "strategy_sha256", "git_commit",
            "active_symbols", "paper", "risk", "risk_state", "ledger",
            "pending_target", "last_processed_slot", "counts",
            "journal_sequence", "journal_last_sha256",
        }
        missing = sorted(required - set(document))
        if missing:
            raise BotError(f"checkpoint incompleto para resume: {missing}")
        if document["config_sha256"] != self.config_sha:
            raise BotError("checkpoint de otro config congelado")
        if document["strategy_sha256"] != self.strategy_sha:
            raise BotError("checkpoint de otra estrategia congelada")
        if not document["run_id"]:
            raise BotError("checkpoint sin run_id")
        if list(document["active_symbols"]) != list(
                document["paper"].get("symbols", [])):
            raise BotError("universo de checkpoint no coincide con paper")
        if len(document["pending_target"]) != len(document["active_symbols"]):
            raise BotError("pending_target incompatible con universo")
        # El ledger retiene símbolos removidos por un refresh mensual para que
        # una eventual reentrada al universo no pueda reaplicar barras viejas.
        if not set(document["active_symbols"]) <= set(document["ledger"]):
            raise BotError("ledger no cubre el universo activo")

        chain = self.journal.verify_chain()
        if not chain["ok"]:
            raise BotError("journal chain inválido al reanudar")
        records = list(self.journal.iter_records())
        anchor_index = next(
            (i for i, r in enumerate(records)
             if r.get("record_sha256") == document["journal_last_sha256"]),
            None)
        if anchor_index is None:
            raise BotError("checkpoint no anclado en journal")
        if int(document["journal_sequence"]) != anchor_index + 1:
            raise BotError("secuencia de checkpoint no coincide con journal")
        last_slot = document["last_processed_slot"]
        slot_exec = any(r["kind"] == "EXECUTION"
                        and r["payload"].get("slot_ms") == last_slot
                        for r in records[:anchor_index + 1])
        slot_decision = any(r["kind"] == "DECISION"
                            and r["payload"].get("slot_ms") == last_slot
                            for r in records[:anchor_index + 1])
        if not slot_exec or not slot_decision:
            raise BotError("último evento económico del checkpoint no está sellado")

        risk_required = {
            "current_day", "day_turnover", "daily_pnl", "equity_peak",
            "drawdown", "losing_days_streak", "alerts",
            "kill_switch_state", "positions", "costs", "funding",
            "journal_sequence",
        }
        risk_missing = sorted(risk_required - set(document["risk_state"]))
        if risk_missing:
            raise BotError(f"estado de riesgo incompleto: {risk_missing}")
        checkpoint_kill = bool(document["risk_state"]["kill_switch_state"]
                               .get("active"))
        if checkpoint_kill != self.kill.active:
            raise BotError("estado del kill switch difiere del checkpoint")

        if self.official_start:
            marker = self._official_marker()
            if marker is None:
                raise BotError("resume oficial sin marker")
            if marker.get("run_id") != document["run_id"]:
                raise BotError("run_id del marker difiere del checkpoint")
            if marker.get("config_sha256") != self.config_sha:
                raise BotError("config del marker difiere del checkpoint")
            marker_strategy = marker.get("strategy_sha256")
            if marker_strategy is not None and marker_strategy != self.strategy_sha:
                raise BotError("estrategia del marker difiere del checkpoint")

    def try_resume(self) -> bool:
        document = self.checkpoint.read()
        if document is None:
            return False
        self._validate_resume_document(document)
        self._verify_commit_migration(document.get("git_commit"))
        self.run_id = document["run_id"]
        self.active_symbols = list(document["active_symbols"])
        self.paper = PaperState.restore(document["paper"], self._runtime_costs())
        if "risk" in document:
            self.risk.restore(document["risk"])
        self.ledger = ProcessedBarsLedger(document["ledger"])
        self.pending_target = np.array(document["pending_target"], dtype=float)
        self.last_processed_slot = document["last_processed_slot"]
        self.universe_month_ms = document.get("universe_month_ms")
        self.counts.update(document.get("counts", {}))
        self.counts["checkpoint_recoveries"] += 1
        self.journal.append("RESUME", {
            "run_id": self.run_id,
            "last_processed_slot": self.last_processed_slot,
            "positions": {s: self.paper.held["TAKER_BASE"][i]
                          for i, s in enumerate(self.active_symbols)
                          if abs(self.paper.held["TAKER_BASE"][i]) > 1e-12}})
        self.sync_clock()
        now = self.server_now_ms()
        end_slot = (now // M15_MS) * M15_MS
        for symbol in self.active_symbols:
            self._bootstrap_symbol(symbol, end_slot_ms=end_slot)
        return True

    def catch_up(self) -> int:
        """Procesa por REST los slots entre el checkpoint y ahora (causal)."""
        if self.last_processed_slot is None:
            return 0
        now = self.server_now_ms()
        last_closed = (now // M15_MS - 1) * M15_MS
        done = 0
        slot = self.last_processed_slot + M15_MS
        while slot <= last_closed:
            bars = {}
            for symbol in self.active_symbols:
                rows = self.rest.klines(symbol, interval="15m", start_time=slot,
                                        end_time=slot + M15_MS - 1, limit=1)
                if rows and int(rows[0][0]) == slot:
                    bars[symbol] = bar_from_rest_kline(
                        rows[0], symbol=symbol, generation=0,
                        source="PUBLIC_MAINNET_REST_CATCHUP")
            self.counts["rest_backfills"] += 1
            self._process_slot(slot, bars)
            done += 1
            slot += M15_MS
        return done

    # ---------- procesamiento económico ----------
    def _funding_vector(self, slot_close_ms: int) -> np.ndarray:
        S = len(self.active_symbols)
        out = np.zeros(S)
        if slot_close_ms % H8_MS != 0:
            return out
        for i, symbol in enumerate(self.active_symbols):
            try:
                events = self.rest.funding_rate(symbol,
                                                start_time=slot_close_ms - 60_000,
                                                end_time=slot_close_ms + 60_000)
            except Exception:
                self.journal.append("FUNDING_FETCH_ERROR",
                                    {"symbol": symbol, "slot_close": slot_close_ms})
                continue
            for e in events:
                f = round(int(e["fundingTime"]) / M15_MS) * M15_MS
                if f == slot_close_ms:
                    out[i] += float(e["fundingRate"])
        if np.any(out != 0):
            self.counts["funding_events"] += 1
        return out

    def _refresh_universe_if_new_month(self, slot_ms: int) -> None:
        """Refresh causal point-in-time al primer slot de un mes UTC nuevo."""
        month = month_start_ms(slot_ms)
        if self.universe_month_ms is None or month == self.universe_month_ms:
            return
        open_positions = self.paper.overnight_positions()
        if open_positions != 0:
            self.kill.activate("UNIVERSE_REFRESH_WITH_OPEN_POSITIONS")
            raise RiskViolation("UNIVERSE_REFRESH_WITH_OPEN_POSITIONS",
                                str(open_positions))
        fn = self.universe_fn or (lambda asof: compute_universe(
            self.rest, self.candidate["universe"]["pool"], asof_day_ms=asof))
        refresh = fn(month)
        if not refresh["sufficient"]:
            self.kill.activate("UNIVERSE_INSUFFICIENT_ON_REFRESH")
            raise RiskViolation("UNIVERSE_INSUFFICIENT_ON_REFRESH",
                                str(refresh["count"]))
        removed = sorted(set(self.active_symbols) - set(refresh["active"]))
        added = sorted(set(refresh["active"]) - set(self.active_symbols))
        self.active_symbols = list(refresh["active"])
        self.paper.resize(self.active_symbols)
        self.pending_target = np.zeros(len(self.active_symbols))
        for symbol in added:
            self._bootstrap_symbol(symbol, end_slot_ms=slot_ms)
        if self.history.grid_start is not None:
            self.history.pad_all((slot_ms - self.history.grid_start) // M15_MS)
        self.universe_month_ms = month
        self.counts["universe_refreshes"] += 1
        self._stream_rebuild_needed = True
        self.journal.append("UNIVERSE_REFRESH", {
            **refresh, "removed": removed, "added": added,
            "effective_from_slot": slot_ms})

    def _process_slot(self, slot_ms: int, bars: dict[str, Bar15]) -> None:
        self.risk.assert_not_killed()
        if self.last_processed_slot is not None and slot_ms <= self.last_processed_slot:
            raise BotError(f"slot regresivo: {slot_ms}")
        if self.history.grid_start is None:
            raise BotError("historia sin bootstrap")
        self._refresh_universe_if_new_month(slot_ms)
        slot_index = (slot_ms - self.history.grid_start) // M15_MS
        day_ms = (slot_ms // DAY_MS) * DAY_MS
        day = slot_ms // DAY_MS
        prev_day_net = self.paper.day_net["TAKER_BASE"] \
            if self.paper.last_day is not None and day != self.paper.last_day else None
        if self.risk.current_day != day:
            self.risk.new_day(day, prev_day_net)

        S = len(self.active_symbols)
        close = np.full(S, np.nan)
        quote = np.full(S, np.nan)
        adv = np.full(S, np.nan)
        available = np.zeros(S, dtype=bool)
        for i, symbol in enumerate(self.active_symbols):
            bar = bars.get(symbol)
            if bar is None:
                self.counts["missing_bars_nan"] += 1
                has_position = abs(self.paper.held["TAKER_BASE"][i]) > 1e-12
                if has_position:
                    self.counts["missing_bars_with_position"] += 1
                self.journal.append("MISSING_BAR", {"symbol": symbol,
                                                    "slot": slot_ms,
                                                    "open_position": has_position})
                self.history.ensure_symbol(symbol)
                continue
            if self.ledger.is_duplicate(symbol, bar.open_ms):
                self.counts["duplicates_rejected"] += 1
                self.journal.append("DUPLICATE_REJECTED", bar.to_record())
                continue
            a = self.history.adv_for_day(symbol, day_ms)
            self.history.set_bar(symbol, int(slot_index), bar, a)
            self.ledger.mark(symbol, bar.open_ms)
            close[i], quote[i], adv[i] = bar.close, bar.quote, a
            available[i] = True
            self.journal.append("BAR", bar.to_record())

        self.history.pad_all(int(slot_index) + 1)
        funding = self._funding_vector(slot_ms + M15_MS)
        execution_target = self.pending_target.copy()
        for i in np.nonzero(~available)[0]:
            held = float(self.paper.held["TAKER_BASE"][i])
            desired = float(execution_target[i])
            safe_reduction = (abs(desired) < abs(held) - 1e-12
                              and (desired == 0.0
                                   or np.sign(desired) == np.sign(held)))
            if not safe_reduction:
                execution_target[i] = held
            self.journal.append("GAP_RISK_ACTION", {
                "symbol": self.active_symbols[i],
                "slot": slot_ms,
                "action": "SAFE_REDUCTION_ONLY" if safe_reduction
                else "HOLD_NO_NEW_RISK",
                "held": held,
                "requested_target": desired,
                "applied_target": float(execution_target[i]),
            })
        results = self.paper.process_bar(bar_open_ms=slot_ms,
                                         target=execution_target,
                                         close=close, quote=quote, adv_usd=adv,
                                         funding=funding)
        self.counts["bars_processed"] += 1
        base = results["TAKER_BASE"]
        self.journal.append("EXECUTION", {
            "slot_ms": slot_ms, "scenarios": results,
            "positions_base": {s: round(float(self.paper.held["TAKER_BASE"][i]), 6)
                               for i, s in enumerate(self.active_symbols)
                               if abs(self.paper.held["TAKER_BASE"][i]) > 1e-12},
            "equity": {sc: self.paper.equity[sc] for sc in SCENARIOS},
            "trades_cum": self.paper.trades})
        stale_seconds = 0.0
        if self.stream is not None and self.stream.last_message_monotonic is not None:
            stale_seconds = max(0.0, time.monotonic() - self.stream.last_message_monotonic)
        self.risk.after_bar(day_net=self.paper.day_net["TAKER_BASE"],
                            drawdown=self.paper.drawdown(),
                            turnover=base["turnover"],
                            stale_seconds=stale_seconds)

        # decisión al cierre de este slot → target del siguiente
        grid = np.arange(self.history.grid_start,
                         slot_ms + M15_MS, M15_MS, dtype=np.int64)
        if self.decision_fn is None:
            matrices = self.history.matrices(self.active_symbols, grid)
            decision = decision_row(
                self.candidate, self.active_symbols, matrices,
                grid, set(self.active_symbols))
        else:
            decision = self.decision_fn(
                self.candidate, self.active_symbols, None,
                grid, set(self.active_symbols))
        target = np.array(decision["full_row"], dtype=float)
        # Una señal calculada en una fila con gap no puede abrir ni aumentar
        # riesgo. La única orden permisible para ese símbolo es reducir a flat.
        target[~available] = 0.0
        self.risk.check_targets(target)
        self.pending_target = target
        if decision["targets"]:
            self.counts["decisions"] += 1
        else:
            self.counts["abstentions"] += 1
        self.journal.append("DECISION", {
            "slot_ms": slot_ms, "targets": decision["targets"],
            "on_hour": decision["on_hour"],
            "hour_utc_close": decision["hour_utc_close"],
            "diagnostics": {s: d for s, d in decision["diagnostics"].items()
                            if d["target_weight"] != 0.0 or d["active"] is False}})
        self.last_processed_slot = slot_ms
        self.history.trim()
        self._write_checkpoint()

        # reconciliación de cierre de día: tras la última barra (23:45) flat
        if (slot_ms + M15_MS) % DAY_MS == 0:
            overnight = self.paper.overnight_positions()
            self.journal.append("DAY_CLOSE_RECONCILIATION", {
                "day_ms": day_ms, "overnight_positions": overnight,
                "day_net_base": self.paper.day_net["TAKER_BASE"],
                "status": "PASS" if overnight == 0 else "FAIL"})
            if overnight != 0:
                self.kill.activate("OVERNIGHT_POSITION_DETECTED")
                raise RiskViolation("OVERNIGHT_POSITION", str(overnight))

    def _write_checkpoint(self) -> None:
        risk_state = {
            "current_day": self.risk.current_day,
            "day_turnover": self.risk.day_turnover,
            "daily_pnl": dict(self.paper.day_net),
            "equity_peak": dict(self.paper.peak_equity),
            "drawdown": {sc: self.paper.drawdown(sc) for sc in SCENARIOS},
            "losing_days_streak": self.risk.losing_days_streak,
            "alerts": list(self.risk.alerts),
            "kill_switch_state": {
                "active": self.kill.active,
                "reason": self.kill.reason(),
            },
            "positions": {
                sc: {s: float(self.paper.held[sc][i])
                     for i, s in enumerate(self.active_symbols)
                     if abs(self.paper.held[sc][i]) > 1e-12}
                for sc in SCENARIOS
            },
            "costs": dict(self.paper.cost_cum),
            "funding": self.paper.funding_cum,
            "journal_sequence": self.journal.count,
        }
        self.checkpoint.write({
            "run_id": self.run_id, "config_sha256": self.config_sha,
            "strategy_sha256": self.strategy_sha,
            "git_commit": self.git_commit,
            "active_symbols": self.active_symbols,
            "paper": self.paper.snapshot(),
            "risk": self.risk.snapshot(),
            "ledger": self.ledger.snapshot(),
            "pending_target": self.pending_target.tolist(),
            "last_processed_slot": self.last_processed_slot,
            "universe_month_ms": self.universe_month_ms,
            "counts": self.counts,
            "risk_state": risk_state,
            "journal_sequence": self.journal.count,
            "journal_last_sha256": self.journal.last_hash,
        })

    def _verify_commit_migration(self, checkpoint_commit: str | None) -> None:
        """Un cambio de commit entre corridas exige un registro de migración."""
        if checkpoint_commit in (None, "UNKNOWN") or self.git_commit == "UNKNOWN":
            return
        if checkpoint_commit == self.git_commit:
            return
        evidence_dir = REPO / "docs/gates/b13/evidence"
        for path in sorted(evidence_dir.glob("B13_FORWARD_PROTOCOL_MIGRATION_*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                if (record.get("commit_original", "").startswith(checkpoint_commit[:12])
                        or checkpoint_commit.startswith(
                            record.get("commit_original", "")[:12])) \
                        and (record.get("commit_new", "").startswith(self.git_commit[:12])
                             or self.git_commit.startswith(
                                 record.get("commit_new", "")[:12])):
                    return
        raise BotError(
            f"commit {self.git_commit[:12]} difiere del checkpoint "
            f"{checkpoint_commit[:12]} sin registro de migración de protocolo")

    # ---------- gaps ----------
    def _recover_gap(self, symbol: str, from_slot: int, to_slot: int) -> dict[int, Bar15]:
        rows = self.rest.klines_range(symbol, interval="15m",
                                      start_time=from_slot, end_time=to_slot)
        out = {}
        for r in rows:
            bar = bar_from_rest_kline(r, symbol=symbol, generation=0,
                                      source="PUBLIC_MAINNET_REST_GAPFILL")
            out[bar.open_ms] = bar
        self.counts["gaps_recovered"] += len(out)
        return out

    # ---------- loop principal ----------
    def _ready_slots(self) -> list[int]:
        if self.last_processed_slot is None:
            return []
        ready = []
        now = self.server_now_ms()
        for slot in sorted(self.pending_bars):
            if slot <= self.last_processed_slot:
                del self.pending_bars[slot]
                continue
            have_all = all(s in self.pending_bars[slot] for s in self.active_symbols)
            grace_over = now >= slot + M15_MS + 60_000
            if have_all or grace_over:
                ready.append(slot)
        return ready

    def run(self) -> dict:
        started_monotonic = time.monotonic()
        state = "HALTED"
        error = None
        try:
            resumed = self.try_resume()
            if not resumed:
                self.bootstrap()
            caught = self.catch_up()
            if caught:
                self.log(f"catch-up: {caught} slots procesados por REST", flush=True)
            self.stream = self.stream_factory(self.active_symbols)
            self.stream.connect()
            self.journal.append("REALTIME_READY", {
                "streams": self.stream.streams, "resumed": resumed})
            self.log(f"{self.run_id}: realtime listo "
                     f"({len(self.active_symbols)} símbolos)", flush=True)
            reconnect_attempt = 0
            last_progress_monotonic = time.monotonic()
            while True:
                if self.stop_requested:
                    state = "STOPPED"
                    break
                if self.kill.active:
                    state = "KILLED"
                    break
                if (self.duration_seconds is not None
                        and time.monotonic() - started_monotonic >= self.duration_seconds):
                    state = "COMPLETE"
                    break
                inj = self.injections
                if (inj.get("checkpoint_recovery_after_seconds") is not None
                        and time.monotonic() - started_monotonic
                        >= inj["checkpoint_recovery_after_seconds"]
                        and not self._recovery_injected):
                    document = self.checkpoint.read()
                    if document is None or document.get("run_id") != self.run_id:
                        raise BotError("drill de recovery: checkpoint inválido")
                    self.counts["checkpoint_recoveries"] += 1
                    self.journal.append("RECOVERY_DRILL", {"status": "PASS"})
                    self._recovery_injected = True
                try:
                    bar = self.stream.receive()
                    reconnect_attempt = 0
                    last_progress_monotonic = time.monotonic()
                except Bar15Rejected as exc:
                    # payload inválido aislado: se journalea y se continúa;
                    # la barra faltante se recupera por REST en _ready_slots.
                    self.journal.append("MALFORMED_EVENT", {"reason": exc.reason})
                    continue
                except StreamError:
                    self.journal.append("RECONNECTING",
                                        {"attempt": reconnect_attempt})
                    try:
                        self.stream.reconnect(reconnect_attempt)
                    except Exception as exc:  # noqa: BLE001 - transitorio de red
                        # el fallo del PROPIO reintento (p.ej. timeout de
                        # handshake SSL) no debe detener el shadow: se reintenta
                        # con backoff hasta el límite de staleness congelado.
                        reconnect_attempt += 1
                        self.journal.append("RECONNECT_FAILED", {
                            "attempt": reconnect_attempt,
                            "error": type(exc).__name__})
                        outage = time.monotonic() - last_progress_monotonic
                        if outage > float(self.candidate["risk_limits"]
                                          ["stale_data_kill_seconds"]):
                            self.kill.activate(f"STALE_DATA outage={outage:.0f}s")
                            raise RiskViolation("STALE_DATA",
                                                f"outage {outage:.0f}s") from None
                        continue
                    reconnect_attempt += 1
                    self.counts["reconnects"] = self.stream.reconnect_count
                    self.journal.append("RESUBSCRIBED",
                                        {"generation": self.stream.connection_generation})
                    continue
                if bar is not None:
                    if (inj.get("duplicate_once") and not self._duplicate_injected):
                        self.pending_bars.setdefault(bar.open_ms, {})[bar.symbol] = bar
                        self._duplicate_injected = True
                    slot_bars = self.pending_bars.setdefault(bar.open_ms, {})
                    if bar.symbol in slot_bars:
                        self.counts["duplicates_rejected"] += 1
                        self.journal.append("DUPLICATE_REJECTED", bar.to_record())
                    else:
                        slot_bars[bar.symbol] = bar
                    expected_prev = bar.open_ms - M15_MS
                    last = self.ledger.last_processed.get(bar.symbol)
                    if (last is not None and expected_prev > last
                            and expected_prev > (self.last_processed_slot or 0)):
                        recovered = self._recover_gap(bar.symbol, last + M15_MS,
                                                      bar.open_ms)
                        for open_ms, rbar in recovered.items():
                            self.pending_bars.setdefault(open_ms, {}) \
                                .setdefault(bar.symbol, rbar)
                for slot in self._ready_slots():
                    bars = self.pending_bars.pop(slot)
                    missing = [s for s in self.active_symbols if s not in bars]
                    for symbol in missing:
                        try:
                            rows = self.rest.klines(symbol, interval="15m",
                                                    start_time=slot,
                                                    end_time=slot + M15_MS - 1,
                                                    limit=1)
                        except Exception:  # noqa: BLE001 - gap queda journalado
                            rows = []
                        if rows and int(rows[0][0]) == slot:
                            bars[symbol] = bar_from_rest_kline(
                                rows[0], symbol=symbol, generation=0,
                                source="PUBLIC_MAINNET_REST_LATE")
                    self._process_slot(slot, bars)
                    if self._stream_rebuild_needed:
                        self.stream.close()
                        self.stream = self.stream_factory(self.active_symbols)
                        self.stream.connect()
                        self._stream_rebuild_needed = False
                        self.journal.append("STREAM_REBUILT", {
                            "streams": self.stream.streams})
        except RiskViolation as exc:
            error = f"RiskViolation:{exc.code}"
            state = "KILLED"
        except Exception as exc:  # noqa: BLE001 - el runner sella y relanza
            error = f"{type(exc).__name__}:{exc}"
            if not self.kill.active:
                self.kill.activate(type(exc).__name__)
            state = "HALTED"
        finally:
            if self.stream is not None:
                self.stream.close()
        reconciliation = self.reconcile()
        summary = {
            "schema": "track-b-b13-shadow-run-summary-v1",
            "run_id": self.run_id, "state": state, "error": error,
            "official_start": self.official_start,
            "config_sha256": self.config_sha,
            "duration_seconds": round(time.monotonic() - started_monotonic, 3),
            "counts": self.counts,
            "equity": {sc: self.paper.equity[sc] for sc in SCENARIOS},
            "drawdown_base": self.paper.drawdown(),
            "trades": self.paper.trades,
            "turnover": self.paper.turnover_cum,
            "kill_switch_active": self.kill.active,
            "kill_reason": self.kill.reason(),
            "final_reconciliation": reconciliation,
            "journal_records": self.journal.count,
            "journal_last_sha256": self.journal.last_hash,
        }
        self.journal.append("RUN_SUMMARY", summary)
        (self.run_dir / "summary.json").write_text(
            json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n",
            encoding="utf-8", newline="\n")
        if state == "HALTED":
            raise BotError(f"B13 shadow halted: {error}")
        return summary

    def reconcile(self) -> dict:
        chain = self.journal.verify_chain()
        checkpoint = self.checkpoint.read()
        checkpoint_ok = (checkpoint is not None
                         and checkpoint.get("run_id") == self.run_id
                         and checkpoint.get("last_processed_slot")
                         == self.last_processed_slot)
        positions = {s: float(self.paper.held["TAKER_BASE"][i])
                     for i, s in enumerate(self.active_symbols)
                     if abs(self.paper.held["TAKER_BASE"][i]) > 1e-12}
        return {"journal_chain_ok": chain["ok"],
                "journal_records": chain.get("records"),
                "checkpoint_consistent": bool(checkpoint_ok),
                "open_positions_base": positions,
                "status": "PASS" if chain["ok"] and checkpoint_ok else "FAIL"}
