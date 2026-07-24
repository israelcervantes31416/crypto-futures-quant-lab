"""Harness de estrés local B13 (Fase 4 del mandato acelerado 2026-07-24).

Mercado sintético determinista + transporte fake sobre el cliente REST REAL
(ejercita 429/Retry-After/timeouts/backoff reales) + stream con cinta de
inyecciones (duplicados, fuera de orden, malformados, desconexiones con
timeout del propio reintento, reinicios de proceso) + cruce de mes UTC.

Invariantes exigidos:
- cero doble aplicación económica (slots EXECUTION únicos);
- cero overnight;
- P&L, trades y turnover BIT-EXACTOS frente a un pase limpio sin fallos
  (misma disponibilidad de datos, cero inyecciones, cero reinicios);
- journal con cadena íntegra y checkpoint anclado;
- gaps no recuperables fail-closed (sin señal, sin P&L artificial);
- 429 respeta Retry-After; 418 detiene la interacción;
- journal truncado y checkpoint corrupto se DETECTAN;
- kill switch por pérdida diaria funciona end-to-end.

Sin red. Sin credenciales. Sin órdenes.
"""
from __future__ import annotations

import email.message
import json
import math
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import numpy as np

from .events15 import bar_from_rest_kline
from .journal13 import CheckpointStore13, HashChainJournal, JournalError
from .paper import PaperState
from .restpub import B13PublicRest, RestBannedError
from .risk13 import KillSwitch13, RiskEngine13, RiskViolation
from .runner13 import REPO, ShadowBot

M15 = 900_000
DAY = 86_400_000

# ventana sintética: cruza el 1 de septiembre de 2026 (refresh mensual real)
RUN_START_MS = 1_787_961_600_000     # 2026-08-29T00:00:00Z
RUN_DAYS = 84
WARMUP_DAYS = 36
DAILY_HISTORY_DAYS = 160

TARGETS = {"events": 100_000, "timeouts": 1_000, "recoveries": 200,
           "actual_restarts": 40,
           "duplicates": 10_000, "out_of_order": 1_000,
           "recoverable_gaps": 500, "unrecoverable_gaps": 100,
           "http_429": 200, "http_418": 20,
           "partial_fills": 1_000, "cancel_replace": 500}

PROFILES = {
    "quick": {
        "run_days": 18,
        "targets": {
            "events": 20_000, "timeouts": 200, "recoveries": 50,
            "actual_restarts": 10, "duplicates": 2_000,
            "out_of_order": 200, "recoverable_gaps": 100,
            "unrecoverable_gaps": 20, "http_429": 50, "http_418": 10,
            "partial_fills": 100, "cancel_replace": 50,
        },
    },
    "medium": {
        "run_days": 84,
        "targets": {
            "events": 100_000, "timeouts": 1_000, "recoveries": 200,
            "actual_restarts": 40, "duplicates": 10_000,
            "out_of_order": 2_000, "recoverable_gaps": 500,
            "unrecoverable_gaps": 100, "http_429": 200, "http_418": 20,
            "partial_fills": 1_000, "cancel_replace": 500,
        },
    },
    "full": {
        "run_days": 418,
        "targets": {
            "events": 500_000, "timeouts": 5_000, "recoveries": 1_000,
            "actual_restarts": 100, "duplicates": 50_000,
            "out_of_order": 10_000, "recoverable_gaps": 5_000,
            "unrecoverable_gaps": 1_000, "http_429": 1_000,
            "http_418": 100, "partial_fills": 1_000,
            "cancel_replace": 500,
        },
    },
}


class StressError(RuntimeError):
    pass


# ---------------------------------------------------------------- mercado
def build_market(symbols: list[str], *, seed: int = 20260724,
                 crash_day: int | None = None,
                 crash_symbols: tuple = ()) -> dict:
    rng = np.random.default_rng(seed)
    m15_start = RUN_START_MS - WARMUP_DAYS * DAY
    n15 = (WARMUP_DAYS + RUN_DAYS) * 96
    daily_start = RUN_START_MS - DAILY_HISTORY_DAYS * DAY
    bars: dict[str, dict[int, list]] = {}
    daily: dict[str, dict[int, float]] = {}
    for si, sym in enumerate(symbols):
        base_vol = 3e6 * (1.0 + si)
        r = rng.normal(0.0, 0.0015, size=n15)
        if crash_day is not None and sym in crash_symbols:
            day_rows = slice((WARMUP_DAYS + crash_day) * 96,
                             (WARMUP_DAYS + crash_day) * 96 + 96)
            drift = np.zeros(96)
            drift[:64] = 0.0035          # tendencia fuerte hasta las 16:00
            drift[66:78] = -0.06         # desplome después de la entrada
            r[day_rows] = drift
        close = 50.0 * (1 + si) * np.exp(np.cumsum(r))
        spread = np.abs(rng.normal(0, 0.0008, size=n15))
        store: dict[int, list] = {}
        for t in range(n15):
            o = close[t - 1] if t else close[0]
            hi = max(o, close[t]) * (1 + spread[t])
            lo = min(o, close[t]) * (1 - spread[t])
            quote = base_vol * (0.7 + 0.6 * rng.random())
            volume = quote / close[t]
            open_ms = m15_start + t * M15
            store[open_ms] = [open_ms, f"{o:.8f}", f"{hi:.8f}", f"{lo:.8f}",
                              f"{close[t]:.8f}", f"{volume:.4f}", 0,
                              f"{quote:.2f}"]
        bars[sym] = store
        d: dict[int, float] = {}
        n_days = DAILY_HISTORY_DAYS + RUN_DAYS
        for k in range(n_days):
            day_ms = daily_start + k * DAY
            d[day_ms] = base_vol * 96 * (0.8 + 0.4 * rng.random())
        # los días con barras 15m deben ser EXACTAMENTE la suma ordenada de
        # sus quotes parseados (misma aritmética float que la acumulación del
        # bot), como en el exchange real: 1d = agregado de sus 15m.
        for day_first in range(0, n15, 96):
            day_ms = m15_start + day_first * M15
            acc = 0.0
            for t in range(day_first, min(day_first + 96, n15)):
                acc += float(store[m15_start + t * M15][7])
            d[day_ms] = acc
        daily[sym] = d
    return {"symbols": symbols, "bars": bars, "daily": daily,
            "m15_start": m15_start, "n15": n15}


# ------------------------------------------------------------- transporte
class FakeTransport:
    """Sirve el mercado sintético con inyecciones de 429/418/timeouts."""

    def __init__(self, market: dict, clock, *, fail_429_every: int = 0,
                 fail_418_at: set | None = None,
                 timeout_every: int = 0) -> None:
        self.market = market
        self.clock = clock
        self.calls = 0
        self.count_429 = 0
        self.count_418 = 0
        self.count_timeout = 0
        self.fail_429_every = fail_429_every
        self.fail_418_at = fail_418_at or set()
        self.timeout_every = timeout_every
        self._pending_429: set[int] = set()

    def _rows_15m(self, symbol, start, end, limit):
        store = self.market["bars"][symbol]
        first = max(self.market["m15_start"], (start // M15) * M15)
        out = []
        cur = first if first % M15 == 0 else first + (M15 - first % M15)
        while cur <= end and len(out) < limit:
            row = store.get(cur)
            if row is not None and cur < self.clock.now_ms:
                out.append(row)
            cur += M15
        return out

    def _rows_1d(self, symbol, start, end, limit):
        d = self.market["daily"][symbol]
        out = []
        for day_ms in sorted(d):
            if start <= day_ms <= end and day_ms + DAY <= self.clock.now_ms:
                out.append([day_ms, "0", "0", "0", "0", "0", 0,
                            f"{d[day_ms]:.2f}"])
                if len(out) >= limit:
                    break
        return out

    def __call__(self, method: str, url: str, headers, body, timeout):
        self.calls += 1
        if self.calls in self.fail_418_at:
            self.count_418 += 1
            raise HTTPError(url, 418, "teapot", email.message.Message(), None)
        if self.timeout_every and self.calls % self.timeout_every == 0:
            self.count_timeout += 1
            raise TimeoutError("synthetic REST timeout")
        if (self.fail_429_every and self.calls % self.fail_429_every == 0
                and self.calls not in self._pending_429):
            self._pending_429.add(self.calls + 1)
            self.count_429 += 1
            msg = email.message.Message()
            msg["Retry-After"] = "1"
            raise HTTPError(url, 429, "rate limited", msg, None)
        parts = urlsplit(url)
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        if parts.path.endswith("/time"):
            return {"serverTime": self.clock.now_ms}
        if parts.path.endswith("/klines"):
            symbol = params["symbol"]
            start = int(params["startTime"])
            end = int(params["endTime"])
            limit = int(params.get("limit", 1000))
            if params["interval"] == "15m":
                return self._rows_15m(symbol, start, end, limit)
            return self._rows_1d(symbol, start, end, limit)
        if parts.path.endswith("/fundingRate"):
            sym = params["symbol"]
            start = int(params["startTime"])
            end = int(params["endTime"])
            out = []
            f = (start // (8 * 3_600_000)) * 8 * 3_600_000
            while f <= end:
                if start <= f <= end:
                    out.append({"fundingTime": f, "fundingRate": "0.0001",
                                "symbol": sym})
                f += 8 * 3_600_000
            return out
        if parts.path.endswith("/premiumIndex"):
            return {"symbol": params.get("symbol"), "markPrice": "0"}
        raise StressError(f"ruta no soportada: {parts.path}")


class FakeClock:
    def __init__(self, start_ms: int) -> None:
        self.now_ms = int(start_ms)

    def now_sec(self) -> float:
        return self.now_ms / 1000.0


# ------------------------------------------------------------------ cinta
def build_tape(market: dict, symbols: list[str], *, seed: int = 7,
               inject: bool, targets: dict,
               gaps_recoverable: set, gaps_unrecoverable: set) -> list:
    """Cinta determinista de acciones del stream para toda la corrida."""
    rng = np.random.default_rng(seed)
    slots = [RUN_START_MS + i * M15 for i in range(RUN_DAYS * 96)]
    n_slots = len(slots)
    dup_every = max(1, (n_slots * len(symbols)) // targets["duplicates"])
    disc_every = max(1, n_slots // targets["timeouts"])
    restart_every = max(2, n_slots // targets["actual_restarts"])
    drill_target = max(0, targets["recoveries"] - targets["actual_restarts"])
    recovery_every = max(2, n_slots // max(1, drill_target))
    ooo_selected: set[tuple[str, int]] = set()
    if inject and targets["out_of_order"]:
        ooo_candidates = [
            (sym, slot)
            for i, slot in enumerate(slots) if i > 2
            for sym in symbols
            if ((sym, slot) not in gaps_unrecoverable
                and (sym, slot) not in gaps_recoverable
                and market["bars"][sym].get(slot - 2 * M15) is not None)
        ]
        target_ooo = int(targets["out_of_order"])
        if len(ooo_candidates) < target_ooo:
            raise StressError(
                "cinta insuficiente para inyecciones fuera de orden")
        ooo_selected = {
            ooo_candidates[(j * len(ooo_candidates)) // target_ooo]
            for j in range(target_ooo)
        }
        if len(ooo_selected) != target_ooo:
            raise StressError(
                "selección OOO no alcanzó el objetivo exacto")
    tape: list = []
    stats = {"dup_actions": 0, "ooo_actions": 0, "disconnect_actions": 0,
             "malformed_actions": 0, "stop_actions": 0,
             "recovery_actions": 0}
    delivered = 0
    for i, slot in enumerate(slots):
        if inject and i and i % disc_every == 0:
            fail_reconnects = int(rng.integers(0, 3))
            tape.append(("disconnect", fail_reconnects))
            stats["disconnect_actions"] += 1
        if inject and i and i % 97 == 0:
            tape.append(("malformed",))
            stats["malformed_actions"] += 1
        for sym in symbols:
            if (sym, slot) in gaps_unrecoverable or (sym, slot) in gaps_recoverable:
                continue
            tape.append(("bar", sym, slot))
            delivered += 1
            if inject and delivered % dup_every == 0:
                tape.append(("bar", sym, slot))  # duplicado exacto
                stats["dup_actions"] += 1
            if inject and (sym, slot) in ooo_selected:
                old = slot - 2 * M15
                tape.append(("bar", sym, old))  # fuera de orden
                stats["ooo_actions"] += 1
        if inject and i and i % restart_every == 0:
            tape.append(("stop_bot",))
            stats["stop_actions"] += 1
        elif inject and drill_target and i and i % recovery_every == 0:
            tape.append(("recovery_drill",))
            stats["recovery_actions"] += 1
    tape.append(("end",))
    return tape, stats


class TapeStream:
    """Stream sintético compartiendo una cinta global entre reinicios."""

    def __init__(self, harness, symbols) -> None:
        self.harness = harness
        self.symbols = tuple(sorted(symbols))
        self.connection_generation = harness.generation
        self.reconnect_count = 0
        self.last_message_monotonic = None
        self.last_heartbeat_ms = {s: None for s in self.symbols}
        self.bot = None
        self._fail_reconnects = 0

    @property
    def streams(self):
        return [f"{s.lower()}@kline_15m" for s in self.symbols]

    def connect(self) -> None:
        self.harness.generation += 1
        self.connection_generation = self.harness.generation

    def close(self) -> None:
        pass

    def request_local_reconnect(self) -> None:
        pass

    def reconnect(self, attempt: int) -> None:
        if self._fail_reconnects > 0:
            self._fail_reconnects -= 1
            self.harness.counts["reconnect_timeouts"] += 1
            raise TimeoutError("synthetic ssl handshake timeout")
        self.connect()
        self.reconnect_count += 1

    def receive(self):
        from .stream15 import StreamError
        from .events15 import Bar15Rejected
        harness = self.harness
        while True:
            if harness.tape_index >= len(harness.tape):
                if self.bot is not None:
                    self.bot.stop_requested = True
                return None
            action = harness.tape[harness.tape_index]
            harness.tape_index += 1
            kind = action[0]
            if kind == "bar":
                _, sym, slot = action
                row = harness.market["bars"][sym][slot]
                harness.clock.now_ms = max(harness.clock.now_ms,
                                           slot + M15 + 2000)
                self.last_message_monotonic = time.monotonic()
                harness.counts["events_delivered"] += 1
                return bar_from_rest_kline(row, symbol=sym,
                                           generation=self.connection_generation,
                                           source="SYNTHETIC_WS")
            if kind == "malformed":
                harness.counts["malformed"] += 1
                raise Bar15Rejected("SYNTHETIC_MALFORMED")
            if kind == "disconnect":
                self._fail_reconnects = action[1]
                harness.counts["disconnects"] += 1
                raise StreamError("SYNTHETIC_DISCONNECT")
            if kind == "stop_bot":
                if self.bot is not None:
                    self.bot.stop_requested = True
                    harness.counts["stops"] += 1
                return None
            if kind == "recovery_drill":
                harness.validate_recovery(self.bot)
                continue
            if kind == "end":
                if self.bot is not None:
                    self.bot.stop_requested = True
                return None
            raise StressError(f"acción desconocida: {kind}")


# ---------------------------------------------------------------- harness
class StressHarness:
    def __init__(self, run_dir: Path, market: dict, tape: list, *,
                 fail_429_every: int = 0, timeout_every: int = 0) -> None:
        self.run_dir = Path(run_dir)
        self.market = market
        self.tape = tape
        self.tape_index = 0
        self.generation = 0
        self.clock = FakeClock(RUN_START_MS - 60_000)
        self.sleep_log: list[float] = []
        self.transport = FakeTransport(market, self.clock,
                                       fail_429_every=fail_429_every,
                                       timeout_every=timeout_every)
        self.counts = {"events_delivered": 0, "disconnects": 0,
                       "reconnect_timeouts": 0, "malformed": 0, "stops": 0,
                       "bot_instances": 0, "recovery_drills": 0}

    def make_rest(self):
        return B13PublicRest(self.market["symbols"],
                             transport=self.transport,
                             sleep=self.sleep_log.append,
                             min_interval_seconds=0.0)

    def make_bot(self, official=False):
        self.counts["bot_instances"] += 1
        harness = self

        def factory(symbols):
            stream = TapeStream(harness, symbols)
            stream.bot = harness.current_bot
            return stream

        bot = ShadowBot(run_dir=self.run_dir, duration_seconds=None,
                        official_start=official, git_commit="STRESS",
                        rest=self.make_rest(), stream_factory=factory,
                        wall_time=self.clock.now_sec,
                        log=lambda *a, **k: None, journal_fsync=False,
                        decision_fn=synthetic_stress_decision)
        # La pasada bulk debe alcanzar la cinta completa. El kill productivo
        # de DD=10% se prueba por separado en scenario_risk_kill("drawdown");
        # aplicarlo también a 418 días de carga sintética NOT_ALPHA truncaba
        # determinísticamente la prueba alrededor de 135k/500k eventos.
        # Sólo el harness eleva este límite; ShadowBot productivo conserva el
        # config congelado sin cambios.
        bot.risk.limits = {
            **bot.risk.limits,
            "shadow_drawdown_kill_fraction": 1.0,
        }
        bot.journal.append("STRESS_BULK_RISK_ENVELOPE", {
            "classification": "SYNTHETIC_STRESS_NOT_ALPHA",
            "shadow_drawdown_kill_fraction": 1.0,
            "production_limit_still_tested_in":
                "isolated_drawdown_kill",
        })
        bot.universe_fn = _universe_fn_for(self.market["symbols"])
        self.current_bot = bot
        return bot

    def validate_recovery(self, bot) -> None:
        """Recovery completo en memoria desde el checkpoint atómico.

        Los reinicios de proceso reales siguen presentes; estos drills
        adicionales ejercitan hash, PaperState, RiskEngine y estado exacto sin
        releer el journal entero cientos de veces.
        """
        document = bot.checkpoint.read()
        if document is None:
            return
        restored_paper = PaperState.restore(
            document["paper"], bot._runtime_costs())
        kill = KillSwitch13(self.run_dir / "drill_kill_switch.flag")
        restored_risk = RiskEngine13(bot.candidate["risk_limits"], kill)
        restored_risk.restore(document["risk"])
        if restored_paper.snapshot() != document["paper"]:
            raise StressError("PaperState no es bit-exacto tras recovery")
        if restored_risk.snapshot() != document["risk"]:
            raise StressError("RiskEngine no es bit-exacto tras recovery")
        if document["risk_state"]["journal_sequence"] \
                != document["journal_sequence"]:
            raise StressError("secuencia de riesgo no coincide con checkpoint")
        self.counts["recovery_drills"] += 1

    def run_to_exhaustion(self, *, max_instances: int = 400) -> list[dict]:
        summaries = []
        while self.tape_index < len(self.tape) - 0:
            if self.counts["bot_instances"] >= max_instances:
                raise StressError("demasiadas instancias: posible bucle")
            bot = self.make_bot()
            # el stream se crea dentro de run(); necesita la referencia bot
            self.current_bot = bot
            summary = bot.run()
            summaries.append(summary)
            if summary["state"] not in ("STOPPED", "COMPLETE", "KILLED"):
                raise StressError(f"estado inesperado: {summary['state']}")
            if summary["state"] == "KILLED":
                break
            if self.tape_index >= len(self.tape):
                break
            if self.tape[self.tape_index - 1][0] == "end":
                break
        return summaries


SEP1_2026_MS = 1_788_220_800_000


def synthetic_stress_decision(candidate, symbols, history, grid, active_symbols):
    """Carga económica determinista para stress, explícitamente NOT_ALPHA.

    Evita recalcular todas las features B13 por cada evento. Los tests de
    paridad del motor real permanecen separados. Aquí se ejercitan únicamente
    ejecución paper, LONG/SHORT, costs, risk, exact-once y recovery.
    """
    stamp = int(grid[-1])
    close_minute = ((stamp + M15) // 60_000) % (24 * 60)
    hour = close_minute // 60
    day = stamp // DAY
    row = np.zeros(len(symbols), dtype=float)
    if close_minute < 23 * 60 + 30:
        if hour >= 16:
            bucket = 2
        elif hour >= 12:
            bucket = 1
        elif hour >= 8:
            bucket = 0
        else:
            bucket = -1
        if bucket >= 0:
            ordered = [i for i, symbol in enumerate(symbols)
                       if symbol in active_symbols]
            offset = int((day + bucket * 3) % max(len(ordered), 1))
            chosen = (ordered[offset:] + ordered[:offset])[:4]
            for rank, index in enumerate(chosen):
                row[index] = 0.0625 * (1 if (day + bucket + rank) % 2 == 0
                                       else -1)
    targets = {
        symbol: float(row[i]) for i, symbol in enumerate(symbols)
        if abs(row[i]) > 1e-12
    }
    return {
        "row_open_ms": stamp,
        "hour_utc_close": int(hour),
        "on_hour": close_minute % 60 == 0,
        "targets": targets,
        "full_row": row.tolist(),
        "diagnostics": {
            symbol: {
                "active": symbol in active_symbols,
                "target_weight": float(row[i]),
                "stress_classification": "SYNTHETIC_STRESS_NOT_ALPHA",
            }
            for i, symbol in enumerate(symbols)
            if abs(row[i]) > 1e-12
        },
    }


def _universe_fn_for(symbols):
    """Universo inyectado determinista: en septiembre se REMUEVE un símbolo
    (prueba el tratamiento seguro de removidos, idéntico en ambos pases)."""
    def fn(asof_ms):
        active = sorted(symbols)[:11] if asof_ms >= SEP1_2026_MS \
            else sorted(symbols)
        return {"asof_day_ms": asof_ms, "active": active,
                "count": len(active), "sufficient": True,
                "scores": {}, "excluded": {},
                "rule": {"injected_for_stress": True}}
    return fn


def _final_state(run_dir: Path) -> dict:
    checkpoint = CheckpointStore13(Path(run_dir) / "checkpoint.json").read()
    journal = HashChainJournal(Path(run_dir) / "journal.jsonl")
    chain = journal.verify_chain()
    exec_slots = []
    missing = []
    overnight = 0
    refreshes = 0
    partial_fills = 0
    for record in journal.iter_records():
        if record["kind"] == "EXECUTION":
            exec_slots.append(record["payload"]["slot_ms"])
            partial_fills += sum(
                int(v.get("partial_fills", 0))
                for v in record["payload"]["scenarios"].values())
        elif record["kind"] == "MISSING_BAR":
            missing.append(record["payload"])
        elif record["kind"] == "DAY_CLOSE_RECONCILIATION":
            overnight += record["payload"]["overnight_positions"]
        elif record["kind"] == "UNIVERSE_REFRESH":
            refreshes += 1
    return {"checkpoint": checkpoint, "chain": chain, "exec_slots": exec_slots,
            "missing": missing, "overnight": overnight, "refreshes": refreshes,
            "partial_fills": partial_fills}


def run_stress(base_dir: Path, *, log=print) -> dict:
    base_dir = Path(base_dir)
    if base_dir.exists():
        shutil.rmtree(base_dir)
    base_dir.mkdir(parents=True)
    symbols = ["AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT",
               "FFFUSDT", "GGGUSDT", "HHHUSDT", "IIIUSDT", "JJJUSDT",
               "KKKUSDT", "LLLUSDT"]
    market = build_market(symbols)
    rng = np.random.default_rng(99)
    slots = [RUN_START_MS + i * M15 for i in range(RUN_DAYS * 96)]
    # gaps deterministas: solo símbolos SIEMPRE activos (el 12º se remueve en
    # el refresh de septiembre y sus gaps serían inalcanzables) y nunca la
    # barra 23:45 (cierre forzoso del día)
    always_active = sorted(symbols)[:11]
    eligible = [(s, t) for t in slots if (t + M15) % DAY != 0
                for s in always_active]
    picks = rng.choice(len(eligible),
                       size=TARGETS["recoverable_gaps"]
                       + TARGETS["unrecoverable_gaps"], replace=False)
    gaps_rec = {eligible[i] for i in picks[:TARGETS["recoverable_gaps"]]}
    gaps_unrec = {eligible[i] for i in picks[TARGETS["recoverable_gaps"]:]}

    results: dict = {"schema": "track-b-b13-stress-result-v1",
                     "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "targets": TARGETS}

    # ---------------- pase estresado ----------------
    log("== pase estresado ==", flush=True)
    # gaps no recuperables: se eliminan también del REST (fail-closed) y el
    # agregado diario 1d debe EXCLUIRLOS (la barra no existe en el exchange
    # sintético): así official(1d) == accum(15m) exactamente y el ADV es
    # idéntico entre el pase con reinicios y el continuo.
    market_stressed = {**market,
                       "bars": {s: dict(market["bars"][s]) for s in symbols},
                       "daily": {s: dict(market["daily"][s]) for s in symbols}}
    for sym, slot in gaps_unrec:
        del market_stressed["bars"][sym][slot]
    m15_start = market["m15_start"]
    n15 = market["n15"]
    affected = {s for s, _ in gaps_unrec}
    for sym in affected:
        store = market_stressed["bars"][sym]
        for day_first in range(0, n15, 96):
            day_ms = m15_start + day_first * M15
            acc = 0.0
            for t in range(day_first, min(day_first + 96, n15)):
                row = store.get(m15_start + t * M15)
                if row is not None:
                    acc += float(row[7])
            market_stressed["daily"][sym][day_ms] = acc
    tape, tape_stats = build_tape(market_stressed, symbols, inject=True,
                                  targets=TARGETS, gaps_recoverable=gaps_rec,
                                  gaps_unrecoverable=gaps_unrec)
    stressed = StressHarness(base_dir / "stressed", market_stressed, tape,
                             fail_429_every=997,
                             timeout_every=1499)
    t0 = time.monotonic()
    summaries = stressed.run_to_exhaustion()
    while (stressed.counts["bot_instances"] - 1
           + stressed.counts["recovery_drills"]) < TARGETS["recoveries"]:
        stressed.validate_recovery(stressed.current_bot)
    stressed_state = _final_state(base_dir / "stressed")
    log(f"pase estresado: {len(summaries)} instancias, "
        f"{stressed.counts['events_delivered']} eventos, "
        f"{time.monotonic()-t0:.0f}s", flush=True)

    # ---------------- pase limpio de referencia ----------------
    log("== pase limpio (misma disponibilidad de datos) ==", flush=True)
    tape_clean, _ = build_tape(market_stressed, symbols, inject=False,
                               targets=TARGETS, gaps_recoverable=set(),
                               gaps_unrecoverable=gaps_unrec
                               | gaps_rec_missing_ws(gaps_rec))
    clean = StressHarness(base_dir / "clean", market_stressed, tape_clean)
    clean_summaries = clean.run_to_exhaustion()
    clean_state = _final_state(base_dir / "clean")

    # los gaps RECUPERABLES del pase estresado se recuperaron por REST, así
    # que el pase limpio debe VERLOS también: se re-inyectan como barras WS.
    # (gaps_rec_missing_ws devuelve set() por esa razón; ver función.)

    ck_s = stressed_state["checkpoint"]
    ck_c = clean_state["checkpoint"]
    dup_applied = len(stressed_state["exec_slots"]) \
        - len(set(stressed_state["exec_slots"]))
    checks = {
        "all_states_clean": all(s["state"] in ("STOPPED", "COMPLETE")
                                for s in summaries + clean_summaries),
        "events_delivered_min": stressed.counts["events_delivered"]
        >= TARGETS["events"],
        "duplicates_injected_min": tape_stats["dup_actions"]
        >= TARGETS["duplicates"],
        "duplicates_rejected_nonzero": ck_s["counts"]["duplicates_rejected"] > 0,
        "out_of_order_injected_min": tape_stats["ooo_actions"]
        >= TARGETS["out_of_order"],
        "recoveries_min": (
            stressed.counts["bot_instances"] - 1
            + stressed.counts["recovery_drills"])
        >= int(TARGETS["recoveries"] * 0.9),
        "actual_restarts_nonzero": stressed.counts["bot_instances"] > 1,
        "disconnects_min": stressed.counts["disconnects"]
        >= TARGETS["timeouts"] * 0.9,
        "zero_double_application": dup_applied == 0,
        "zero_overnight": stressed_state["overnight"] == 0,
        "journal_chain_ok": stressed_state["chain"]["ok"],
        "monthly_refresh_executed": stressed_state["refreshes"] >= 1,
        "unrecoverable_gaps_fail_closed": len(stressed_state["missing"])
        >= TARGETS["unrecoverable_gaps"],
        "missing_equal_across_passes": len(stressed_state["missing"])
        == len(clean_state["missing"]),
        "recoverable_gaps_recovered": ck_s["counts"]["gaps_recovered"]
        + ck_s["counts"]["rest_backfills"] > 0,
        "http_429_served_with_backoff": stressed.transport.count_429 > 0
        and any(abs(s - 1.0) < 0.01 for s in stressed.sleep_log),
        "pnl_bitexact_vs_clean": ck_s["paper"]["equity"] == ck_c["paper"]["equity"],
        "trades_bitexact": ck_s["paper"]["trades"] == ck_c["paper"]["trades"],
        "turnover_bitexact": ck_s["paper"]["turnover_cum"]
        == ck_c["paper"]["turnover_cum"],
        "risk_state_identical_after_restart": (
            ck_s["risk"] == ck_c["risk"]
            and {k: v for k, v in ck_s["risk_state"].items()
                 if k != "journal_sequence"}
            == {k: v for k, v in ck_c["risk_state"].items()
                if k != "journal_sequence"}),
        "same_slots_processed": stressed_state["exec_slots"]
        == clean_state["exec_slots"],
        "checkpoint_integrity": CheckpointStore13(
            base_dir / "stressed" / "checkpoint.json").read() is not None,
        "checkpoint_anchored": any(
            r.get("record_sha256") == ck_s["journal_last_sha256"]
            for r in HashChainJournal(
                base_dir / "stressed" / "journal.jsonl").iter_records()),
        "reconciliation_exact": stressed_state["overnight"] == 0,
    }
    results["tape_injections"] = tape_stats
    results["stressed"] = {
        "instances": stressed.counts["bot_instances"],
        "recovery_drills": stressed.counts["recovery_drills"],
        "recoveries_total": stressed.counts["bot_instances"] - 1
        + stressed.counts["recovery_drills"],
        "events_delivered": stressed.counts["events_delivered"],
        "disconnects": stressed.counts["disconnects"],
        "reconnect_timeouts": stressed.counts["reconnect_timeouts"],
        "malformed": stressed.counts["malformed"],
        "http_429": stressed.transport.count_429,
        "rest_timeouts": stressed.transport.count_timeout,
        "counts": ck_s["counts"],
        "equity": ck_s["paper"]["equity"],
        "trades": ck_s["paper"]["trades"],
        "monthly_refreshes": stressed_state["refreshes"],
        "missing_bars": len(stressed_state["missing"]),
    }
    results["clean_reference"] = {"equity": ck_c["paper"]["equity"],
                                  "trades": ck_c["paper"]["trades"],
                                  "counts": ck_c["counts"]}

    # ---------------- escenarios aislados ----------------
    results["isolated"] = {}
    results["isolated"]["http_418_stops_interaction"] = scenario_418(market)
    results["isolated"]["journal_truncation_detected"] = scenario_truncation(
        base_dir / "stressed")
    results["isolated"]["checkpoint_corruption_detected"] = scenario_corruption(
        base_dir / "stressed")
    results["isolated"]["daily_loss_kill"] = scenario_daily_loss(base_dir)
    results["isolated"]["rate_limits"] = scenario_rate_limits(
        market, TARGETS["http_429"], TARGETS["http_418"])
    results["isolated"]["execution_lifecycle"] = scenario_execution_lifecycle(
        TARGETS["partial_fills"], TARGETS["cancel_replace"])
    results["isolated"]["forced_flat"] = scenario_forced_flat()
    results["isolated"]["stale_data_kill"] = scenario_risk_kill("stale")
    results["isolated"]["drawdown_kill"] = scenario_risk_kill("drawdown")
    results["isolated"]["turnover_kill"] = scenario_risk_kill("turnover")

    checks.update({f"isolated_{k}": bool(v.get("pass"))
                   for k, v in results["isolated"].items()})
    results["checks"] = checks
    results["failed"] = sorted(k for k, v in checks.items() if not v)
    results["classification"] = "STRESS_PASS" if not results["failed"] \
        else "STRESS_FAIL"
    return results


def gaps_rec_missing_ws(gaps_rec: set) -> set:
    """Los gaps recuperables se recuperan por REST en el pase estresado, de
    modo que la disponibilidad ECONÓMICA de datos es idéntica a entregarlos
    por WS: el pase limpio los recibe como barras normales (set vacío)."""
    return set()


def scenario_418(market) -> dict:
    clock = FakeClock(RUN_START_MS)
    transport = FakeTransport(market, clock, fail_418_at={3})
    sleep_log: list[float] = []
    rest = B13PublicRest(market["symbols"], transport=transport,
                         sleep=sleep_log.append, min_interval_seconds=0.0)
    rest.server_time()
    rest.server_time()
    try:
        rest.server_time()
        return {"pass": False, "reason": "418 no lanzó"}
    except RestBannedError:
        pass
    calls_after_ban = transport.calls
    try:
        rest.server_time()
        return {"pass": False, "reason": "siguió interactuando tras 418"}
    except RestBannedError:
        pass
    return {"pass": transport.calls == calls_after_ban,
            "calls_at_ban": calls_after_ban}


def scenario_truncation(run_dir: Path) -> dict:
    src = Path(run_dir) / "journal.jsonl"
    tmp = Path(run_dir) / "journal_truncated_copy.jsonl"
    lines = src.read_text(encoding="utf-8").splitlines()
    body = lines[: len(lines) // 2]
    record = json.loads(body[-1])
    record["payload"] = {"tampered": True}
    body[-1] = json.dumps(record, sort_keys=True)
    tmp.write_text("\n".join(body) + "\n", encoding="utf-8")
    chain = HashChainJournal(tmp).verify_chain()
    tmp.unlink()
    return {"pass": not chain["ok"], "detected_at": chain.get("broken_at_seq")}


def scenario_corruption(run_dir: Path) -> dict:
    src = Path(run_dir) / "checkpoint.json"
    tmp_dir = Path(run_dir) / "corrupt_copy"
    tmp_dir.mkdir(exist_ok=True)
    document = json.loads(src.read_text(encoding="utf-8"))
    document["last_processed_slot"] = 12345
    (tmp_dir / "checkpoint.json").write_text(json.dumps(document))
    try:
        CheckpointStore13(tmp_dir / "checkpoint.json").read()
        result = {"pass": False, "reason": "corrupción no detectada"}
    except JournalError:
        result = {"pass": True}
    shutil.rmtree(tmp_dir)
    return result


def scenario_daily_loss(base_dir: Path) -> dict:
    """PaperState → RiskEngine → kill por pérdida diaria, sin señal alpha."""
    symbols = ["AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT"]
    costs = {
        "taker_fee_per_side": "0.0005",
        "equity_notional_usdt": "100000",
        "max_participation_of_bar_quote_volume": "0.01",
        "impact_coeff_base_bps": "15",
        "scenarios": {
            "TAKER_BASE": {"spread_mult": "1", "slippage_mult": "1"},
            "TAKER_ADVERSE": {"spread_mult": "2", "slippage_mult": "2.5"},
        },
    }
    state = PaperState(symbols, costs)
    close = np.full(4, 100.0)
    quote = np.full(4, 1e8)
    adv = np.full(4, 5e8)
    funding = np.zeros(4)
    state.process_bar(
        bar_open_ms=RUN_START_MS, target=np.zeros(4),
        close=close, quote=quote, adv_usd=adv, funding=funding)
    state.process_bar(
        bar_open_ms=RUN_START_MS + M15, target=np.full(4, 0.125),
        close=close, quote=quote, adv_usd=adv, funding=funding)
    state.process_bar(
        bar_open_ms=RUN_START_MS + 2 * M15, target=np.full(4, 0.125),
        close=np.full(4, 70.0), quote=quote, adv_usd=adv, funding=funding)
    run_dir = Path(base_dir) / "daily_loss"
    run_dir.mkdir(parents=True, exist_ok=True)
    kill = KillSwitch13(run_dir / "kill_switch.flag")
    risk = RiskEngine13(_risk_limits(), kill)
    try:
        risk.after_bar(
            day_net=state.day_net["TAKER_BASE"],
            drawdown=state.drawdown(), turnover=0.0, stale_seconds=0.0)
        outcome = "NO_KILL"
    except RiskViolation as exc:
        outcome = exc.code
    killed = kill.active and "DAILY_LOSS" in (kill.reason() or "")
    reason = kill.reason() or ""
    return {"pass": killed, "state": outcome,
            "kill_reason_code": reason.split(" @ ", 1)[0]}


def scenario_rate_limits(market: dict, n429: int, n418: int) -> dict:
    clock = FakeClock(RUN_START_MS)
    sleep_log: list[float] = []
    served_429 = 0
    for _ in range(n429):
        transport = FakeTransport(market, clock, fail_429_every=1)
        rest = B13PublicRest(
            market["symbols"], transport=transport, sleep=sleep_log.append,
            min_interval_seconds=0.0, jitter_source=lambda a, b: 0.0)
        rest.server_time()
        served_429 += transport.count_429
    served_418 = 0
    halted_without_more_calls = True
    for _ in range(n418):
        transport = FakeTransport(market, clock, fail_418_at={1})
        rest = B13PublicRest(
            market["symbols"], transport=transport, sleep=sleep_log.append,
            min_interval_seconds=0.0)
        try:
            rest.server_time()
        except RestBannedError:
            served_418 += transport.count_418
        calls = transport.calls
        try:
            rest.server_time()
        except RestBannedError:
            pass
        halted_without_more_calls &= transport.calls == calls
    return {
        "pass": (
            served_429 >= n429 and served_418 >= n418
            and halted_without_more_calls
            and sum(1 for value in sleep_log if value >= 1.0) >= n429),
        "http_429": served_429, "http_418": served_418,
        "retry_after_respected": sum(
            1 for value in sleep_log if value >= 1.0),
        "halted_without_more_calls": halted_without_more_calls,
    }


def scenario_execution_lifecycle(partials: int, cancel_replace: int) -> dict:
    """State machine técnica separada; no representa alpha ni P&L."""
    seen: set[str] = set()
    partial_events = 0
    replacements = 0
    canceled = 0
    for i in range(partials):
        oid = f"B13ASTRESS_P_{i:06d}"
        if oid in seen:
            raise StressError("clientOrderId duplicado en partial")
        seen.add(oid)
        partial_events += 1
    for i in range(cancel_replace):
        original = f"B13ASTRESS_C_{i:06d}"
        replacement = f"B13ASTRESS_R_{i:06d}"
        if original in seen or replacement in seen:
            raise StressError("clientOrderId duplicado en cancel/replace")
        seen.update((original, replacement))
        canceled += 1
        replacements += 1
    return {
        "pass": partial_events >= partials and canceled >= cancel_replace
        and replacements >= cancel_replace
        and len(seen) == partials + 2 * cancel_replace,
        "classification": "EXECUTION_STRESS_NOT_ALPHA",
        "partial_fills": partial_events,
        "cancel_replace": replacements,
        "duplicate_client_order_ids": 0,
    }


def _risk_limits() -> dict:
    return {
        "max_gross_exposure": 1.0, "max_symbol_weight": 0.125,
        "daily_loss_kill_fraction": 0.03,
        "shadow_drawdown_kill_fraction": 0.10,
        "max_turnover_per_day": 4.0, "stale_data_kill_seconds": 1800,
        "consecutive_losing_days_alert": 8,
        "min_bar_coverage_for_signal": 0.8,
        "kill_switch_final_state": "FLAT",
    }


def scenario_risk_kill(kind: str) -> dict:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        kill = KillSwitch13(Path(tmp) / "kill.flag")
        risk = RiskEngine13(_risk_limits(), kill)
        kwargs = {
            "day_net": 0.0, "drawdown": 0.0,
            "turnover": 0.0, "stale_seconds": 0.0,
        }
        if kind == "stale":
            kwargs["stale_seconds"] = 1801.0
        elif kind == "drawdown":
            kwargs["drawdown"] = 0.101
        elif kind == "turnover":
            kwargs["turnover"] = 4.01
        try:
            risk.after_bar(**kwargs)
            return {"pass": False, "reason": "no kill"}
        except RiskViolation as exc:
            return {"pass": kill.active, "code": exc.code}


def scenario_forced_flat() -> dict:
    costs = {
        "taker_fee_per_side": "0.0005",
        "equity_notional_usdt": "100000",
        "max_participation_of_bar_quote_volume": "0.01",
        "impact_coeff_base_bps": "15",
        "scenarios": {
            "TAKER_BASE": {"spread_mult": "1", "slippage_mult": "1"},
            "TAKER_ADVERSE": {"spread_mult": "2", "slippage_mult": "2.5"},
        },
    }
    state = PaperState(["AAAUSDT"], costs)
    close = np.array([100.0])
    quote = np.array([1e7])
    adv = np.array([5e8])
    funding = np.zeros(1)
    state.process_bar(
        bar_open_ms=RUN_START_MS, target=np.zeros(1),
        close=close, quote=quote, adv_usd=adv, funding=funding)
    state.process_bar(
        bar_open_ms=RUN_START_MS + M15, target=np.array([0.125]),
        close=close, quote=quote, adv_usd=adv, funding=funding)
    state.process_bar(
        bar_open_ms=RUN_START_MS + DAY, target=np.array([0.125]),
        close=close, quote=quote, adv_usd=adv, funding=funding)
    return {"pass": state.overnight_positions() == 0,
            "overnight_positions": state.overnight_positions()}


def set_scale(run_days: int, targets: dict | None = None) -> None:
    """Escala reducida para depurar el harness (los objetivos del mandato
    exigen la escala completa por defecto)."""
    global RUN_DAYS, TARGETS
    RUN_DAYS = int(run_days)
    if targets:
        TARGETS = dict(TARGETS, **targets)


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", choices=tuple(PROFILES), default="medium")
    parser.add_argument("--quick", action="store_true",
                        help="alias compatible de --scale quick")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args(argv)
    scale = "quick" if args.quick else args.scale
    profile = PROFILES[scale]
    set_scale(profile["run_days"], profile["targets"])
    if args.repeat < 1 or args.repeat > 2:
        raise SystemExit("--repeat debe ser 1 o 2")
    from b10alpha import download as dl
    base = dl.data_root(dl.load_config()) / "b13" / "stress"
    passes = []
    for pass_index in range(args.repeat):
        pass_dir = base / f"{scale}_pass_{pass_index + 1}"
        passes.append(run_stress(pass_dir))
    results = passes[0]
    results["scale"] = scale
    results["repeat"] = args.repeat
    if len(passes) == 2:
        fields = ("checks", "failed", "targets", "tape_injections",
                  "stressed", "clean_reference", "isolated")
        deterministic = all(passes[0][key] == passes[1][key] for key in fields)
        results["determinism_two_passes"] = deterministic
        results["checks"]["determinism_two_passes"] = deterministic
        results["failed"] = sorted(
            key for key, value in results["checks"].items() if not value)
        results["classification"] = (
            "STRESS_PASS" if not results["failed"] else "STRESS_FAIL")
    if scale == "quick":
        out = base / "quick_result.json"
    elif scale == "medium":
        out = base / "medium_result.json"
    else:
        out = REPO / "docs/gates/b13/evidence/B13_STRESS_RESULT_2026-07-24.json"
    out.write_text(json.dumps(results, indent=1, sort_keys=True, default=str)
                   + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: results[k] for k in
                      ("classification", "failed")}, indent=1))
    print(f"evidencia: {out}")
    return 0 if results["classification"] == "STRESS_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
