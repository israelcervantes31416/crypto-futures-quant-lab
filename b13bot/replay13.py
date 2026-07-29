"""Paridad offline/realtime B13: reconstruye las decisiones journaladas.

Rejecuta el MISMO motor de señal sobre la historia pública inmutable (REST) y
compara contra los registros DECISION del journal. Las klines cerradas de
Binance son historia inmutable: la réplica es determinista.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .engine import decision_row
from .events15 import bar_from_rest_kline
from .journal13 import HashChainJournal
from .restpub import B13PublicRest
from .runner13 import SymbolHistory, load_candidate

M15_MS = 900_000
DAY_MS = 86_400_000


def replay_run(run_dir: Path, *, rest: B13PublicRest | None = None,
               log=print) -> dict:
    candidate, config_sha = load_candidate()
    journal = HashChainJournal(Path(run_dir) / "journal.jsonl")
    records = list(journal.iter_records())
    chain = journal.verify_chain()
    boot = [r["payload"] for r in records if r["kind"] in ("BOOTSTRAP", "RESUME")]
    decisions = [r["payload"] for r in records if r["kind"] == "DECISION"]
    if not boot or not decisions:
        return {"status": "NO_DATA", "chain": chain}
    uni = [r["payload"] for r in records
           if r["kind"] in ("UNIVERSE_INITIAL", "UNIVERSE_REFRESH")]
    symbols = sorted(uni[-1]["active"]) if uni else \
        sorted(candidate["universe"]["initial_active"])
    rest = rest or B13PublicRest(candidate["universe"]["pool"])
    warmup = int(candidate["features"]["warmup_bars_min"])
    slots = sorted({d["slot_ms"] for d in decisions})
    grid_start = slots[0] - warmup * M15_MS
    grid_end = slots[-1] + M15_MS
    history = SymbolHistory(warmup + len(slots) + 8)
    history.grid_start = grid_start
    import time as _time
    today = (int(_time.time() * 1000) // DAY_MS) * DAY_MS
    for symbol in symbols:
        history.ensure_symbol(symbol)
        drows = rest.klines_range(symbol, interval="1d",
                                  start_time=grid_start - 45 * DAY_MS,
                                  end_time=grid_end)
        for r in drows:
            day = (int(r[0]) // DAY_MS) * DAY_MS
            if day >= today:
                continue  # vela diaria en curso incompleta
            history.daily_quote[symbol][day] = float(r[7])
        rows = rest.klines_range(symbol, interval="15m",
                                 start_time=grid_start, end_time=grid_end)
        for r in rows:
            bar = bar_from_rest_kline(r, symbol=symbol, generation=0,
                                      source="REPLAY_REST")
            slot = (bar.open_ms - grid_start) // M15_MS
            if slot < 0:
                continue
            day = (bar.open_ms // DAY_MS) * DAY_MS
            adv = history.adv_for_day(symbol, day)
            history.set_bar(symbol, int(slot), bar, adv)
    compared = 0
    mismatches = []
    for d in decisions:
        slot = d["slot_ms"]
        grid = np.arange(grid_start, slot + M15_MS, M15_MS, dtype=np.int64)
        matrices = history.matrices(symbols, grid)
        replayed = decision_row(candidate, symbols, matrices, grid, set(symbols))
        compared += 1
        a = {k: round(v, 9) for k, v in d["targets"].items()}
        b = {k: round(v, 9) for k, v in replayed["targets"].items()}
        if a != b:
            mismatches.append({"slot_ms": slot, "journal": a, "replay": b})
    parity = 1.0 - (len(mismatches) / compared if compared else 0.0)
    result = {
        "schema": "track-b-b13-replay-parity-v1",
        "status": "PASS" if not mismatches and chain["ok"] else "FAIL",
        "chain_ok": chain["ok"],
        "decisions_compared": compared,
        "mismatches": mismatches[:10],
        "mismatch_count": len(mismatches),
        "parity_fraction": round(parity, 6),
        "config_sha256": config_sha,
    }
    out = Path(run_dir) / "replay_parity.json"
    out.write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n",
                   encoding="utf-8", newline="\n")
    log(f"replay parity: {result['status']} "
        f"({compared} decisiones, {len(mismatches)} mismatches)", flush=True)
    return result
