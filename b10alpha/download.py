"""Descarga pública B10: reanudable, idempotente, paginada, con journal y hashes.

Sólo GET públicos a https://fapi.binance.com (sin API keys, sin credenciales,
sin headers de cuenta). Cada página verificada se guarda una vez con SHA-256 en
un journal JSONL; las páginas ya registradas nunca se re-descargan ni se
reconstruyen en silencio.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PUBLIC_BASE = "https://fapi.binance.com"
ALLOWED_PATHS = frozenset({
    "/fapi/v1/exchangeInfo", "/fapi/v1/klines", "/fapi/v1/markPriceKlines",
    "/fapi/v1/indexPriceKlines", "/fapi/v1/premiumIndexKlines",
    "/fapi/v1/fundingRate", "/fapi/v1/time",
})
DAY_MS = 86_400_000
M15_MS = 900_000
PANEL_15M_START_MS = 1733011200000  # 2024-12-01: warm-up >= 672 barras antes del económico


class B10DownloadError(RuntimeError):
    pass


def load_config():
    import b2data.artifacts as art
    repo = Path(__file__).resolve().parents[1]
    config = json.loads((repo / "configs/track_b/b10_systematic_multiasset_v1.0.json").read_text(encoding="utf-8"))
    schema = json.loads((repo / "schemas/track_b_b10_systematic_multiasset.schema.json").read_text(encoding="utf-8"))
    errors = art.validate_json_schema(config, schema)
    if errors:
        raise B10DownloadError(f"B10 config/schema mismatch: {errors[:3]}")
    return config


def data_root(config) -> Path:
    return Path(config["data"]["data_root"])


_thread_local = threading.local()


def _connection():
    """Conexión HTTPS persistente por thread (keep-alive; sólo host público)."""
    import http.client
    conn = getattr(_thread_local, "conn", None)
    if conn is None:
        conn = http.client.HTTPSConnection("fapi.binance.com", timeout=30)
        _thread_local.conn = conn
    return conn


def _reset_connection():
    conn = getattr(_thread_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _thread_local.conn = None


def _public_get(path: str, params: dict | None = None, *, timeout=30, retries=6):
    if path not in ALLOWED_PATHS:
        raise B10DownloadError(f"path no allowlisted: {path}")
    query = urllib.parse.urlencode(params or {})
    target = path + ("?" + query if query else "")
    last = None
    for attempt in range(retries):
        try:
            conn = _connection()
            conn.request("GET", target, headers={"User-Agent": "b10-public/1.0"})
            response = conn.getresponse()
            body = response.read()
            if response.status == 429 or response.status == 418:
                _reset_connection()
                time.sleep(min(10.0 * (attempt + 1), 60.0))  # respetar rate limit
                continue
            if response.status != 200:
                raise B10DownloadError(f"HTTP {response.status}")
            return json.loads(body.decode("utf-8")), body
        except B10DownloadError:
            raise
        except Exception as exc:  # backoff exponencial; conexión fresca
            last = exc
            _reset_connection()
            time.sleep(min(2.0 ** attempt, 30.0))
    raise B10DownloadError(f"public GET failed after retries: {type(last).__name__}")


class PageJournal:
    """Journal append-only de páginas verificadas (idempotencia real, thread-safe)."""

    def __init__(self, root: Path):
        self.path = root / "journal.jsonl"
        self.entries: dict[str, dict] = {}
        self._lock = threading.Lock()
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    record = json.loads(line)
                    self.entries[record["key"]] = record

    def has(self, key: str, root: Path) -> bool:
        record = self.entries.get(key)
        if record is None:
            return False
        target = root / record["relative_path"]
        if not target.is_file():
            return False
        return hashlib.sha256(target.read_bytes()).hexdigest() == record["sha256"]

    def add(self, key: str, relative_path: str, body: bytes, root: Path, meta: dict) -> None:
        target = root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(body)
        record = {"key": key, "relative_path": relative_path,
                  "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "bytes": target.stat().st_size, **meta}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
            self.entries[key] = record


def snapshot_exchange_info(root: Path, journal: PageJournal) -> dict:
    key = "exchangeInfo"
    if journal.has(key, root):
        return json.loads((root / journal.entries[key]["relative_path"]).read_text(encoding="utf-8"))
    value, body = _public_get("/fapi/v1/exchangeInfo")
    journal.add(key, "raw/exchangeInfo.json", body, root, {"kind": "exchangeInfo"})
    return value


def perpetual_candidates(info: dict, config) -> list[dict]:
    u = config["universe"]
    excluded = set(u["stablecoin_bases_excluded"])
    out = []
    for s in info.get("symbols", []):
        if (s.get("contractType") != "PERPETUAL" or s.get("marginAsset") != "USDT"
                or s.get("quoteAsset") != "USDT" or s.get("status") != "TRADING"):
            continue
        base = s.get("baseAsset", "")
        if base in excluded:
            continue
        if base.endswith("UP") or base.endswith("DOWN") or base.endswith("BULL") or base.endswith("BEAR"):
            continue
        onboard = s.get("onboardDate")
        if not isinstance(onboard, int):
            continue
        out.append({"symbol": s["symbol"], "base": base, "onboard_ms": onboard,
                    "filters": {f["filterType"]: f for f in s.get("filters", [])}})
    return sorted(out, key=lambda item: item["symbol"])


def download_daily_all(root: Path, journal: PageJournal, candidates, config, *, sleep_s=0.12, log=print) -> None:
    """1 request por candidato: klines 1d de toda la ventana (limit 1000)."""
    start = config["window"]["data_buffer_start_ms"]
    end = config["window"]["economic_end_ms_exclusive"]
    for i, cand in enumerate(candidates):
        symbol = cand["symbol"]
        key = f"daily:{symbol}"
        if journal.has(key, root):
            continue
        value, body = _public_get("/fapi/v1/klines", {
            "symbol": symbol, "interval": "1d", "startTime": start,
            "endTime": end - 1, "limit": 1000})
        journal.add(key, f"raw/daily/{symbol}.json", body, root,
                    {"kind": "daily", "symbol": symbol, "rows": len(value)})
        if i % 50 == 0:
            log(f"daily {i+1}/{len(candidates)} {symbol} rows={len(value)}", flush=True)
        time.sleep(sleep_s)


def _paged_klines(root: Path, journal: PageJournal, path: str, series: str,
                  symbol: str, start_ms: int, end_ms: int, *, pair_mode=False,
                  sleep_s=0.9) -> None:
    cursor = start_ms
    while cursor < end_ms:
        page_end = min(cursor + 1000 * M15_MS, end_ms)
        key = f"{series}:{symbol}:{cursor}"
        if journal.has(key, root):
            cursor = page_end
            continue
        params = {"interval": "15m", "startTime": cursor,
                  "endTime": page_end - 1, "limit": 1000}
        if pair_mode:
            params["pair"] = symbol
        else:
            params["symbol"] = symbol
        value, body = _public_get(path, params)
        journal.add(key, f"raw/{series}/{symbol}/{cursor}.json", body, root,
                    {"kind": series, "symbol": symbol, "start_ms": cursor,
                     "end_ms": page_end, "rows": len(value)})
        cursor = page_end
        time.sleep(sleep_s)


def download_panel_symbol(root: Path, journal: PageJournal, symbol: str, config, *, log=print) -> None:
    end = config["window"]["economic_end_ms_exclusive"]
    start = PANEL_15M_START_MS
    _paged_klines(root, journal, "/fapi/v1/klines", "k15", symbol, start, end)
    _paged_klines(root, journal, "/fapi/v1/markPriceKlines", "mark15", symbol, start, end)
    _paged_klines(root, journal, "/fapi/v1/indexPriceKlines", "index15", symbol, start, end, pair_mode=True)
    _paged_klines(root, journal, "/fapi/v1/premiumIndexKlines", "prem15", symbol, start, end)
    # funding liquidado (episódico)
    cursor = start
    while cursor < end:
        key = f"funding:{symbol}:{cursor}"
        if journal.has(key, root):
            record = journal.entries[key]
            cursor = record["next_ms"]
            continue
        value, body = _public_get("/fapi/v1/fundingRate", {
            "symbol": symbol, "startTime": cursor, "endTime": end - 1, "limit": 1000})
        if value:
            next_ms = int(value[-1]["fundingTime"]) + 1
        else:
            next_ms = end
        if next_ms <= cursor:
            next_ms = end
        journal.add(key, f"raw/funding/{symbol}/{cursor}.json", body, root,
                    {"kind": "funding", "symbol": symbol, "start_ms": cursor,
                     "next_ms": next_ms, "rows": len(value)})
        cursor = next_ms
        time.sleep(0.15)
    log(f"panel {symbol} COMPLETE", flush=True)


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="python -m b10alpha.download")
    parser.add_argument("--phase", choices=["daily", "panel"], required=True)
    parser.add_argument("--symbols", default=None, help="coma-separado (fase panel)")
    args = parser.parse_args(argv)
    config = load_config()
    root = data_root(config)
    root.mkdir(parents=True, exist_ok=True)
    journal = PageJournal(root)
    info = snapshot_exchange_info(root, journal)
    candidates = perpetual_candidates(info, config)
    print(f"candidatos PERPETUAL/USDT elegibles: {len(candidates)}", flush=True)
    if args.phase == "daily":
        download_daily_all(root, journal, candidates, config)
        print("DAILY_DOWNLOAD_COMPLETE", flush=True)
        return 0
    symbols = [s.strip() for s in (args.symbols or "").split(",") if s.strip()]
    if not symbols:
        raise SystemExit("fase panel requiere --symbols")
    known = {c["symbol"] for c in candidates}
    for symbol in symbols:
        if symbol not in known:
            raise SystemExit(f"simbolo fuera de candidatos: {symbol}")
    # paralelismo por símbolo (I/O bound); pacing agregado seguro bajo el rate limit
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(download_panel_symbol, root, journal, s, config) for s in symbols]
        for f in futures:
            f.result()
    print("PANEL_DOWNLOAD_COMPLETE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
