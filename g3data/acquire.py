"""Orquestación de adquisición controlada G3 (un venue activo por corrida).

Flujo: preflight → cutoff determinista → snapshots raw inmutables → normalize
→ quality → coverage/lineage. Idempotente y reanudable: reingesta idéntica
reutiliza snapshots; normalized existente se verifica en lugar de reescribirse.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import __version__
from .canonical import sha256_bytes
from .config import G3Config, REPO_ROOT
from .httpclient import ReadOnlyHttpClient
from .normalize import (finalize_dataset, normalize_binance_funding,
                        normalize_binance_klines, normalize_binance_specs,
                        normalize_okx_specs, write_normalized)
from .quality import (check_bars, check_funding, check_specs, coverage_metrics,
                      eligibility_inputs_4h, find_bar_gaps, observed_funding_schedule)
from .rawstore import RawStore, snapshot_ref_dict
from .runmanifest import RunManifest, make_run_id
from .schemas import SCHEMA_VERSIONS, record_id
from .timeutil import (DAY_MS, deterministic_cutoff, interval_ms, is_aligned,
                       iso_utc, month_range_utc, utc_now_ms)
from .venues import binance, okx

FUNDING_HISTORY_PROBE_START_MS = 1_567_296_000_000  # 2019-09-01T00:00:00Z: inicio de sondeo, no un hecho de listing


def git_head() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


class G3Acquisition:
    def __init__(self, cfg: G3Config, http: ReadOnlyHttpClient | None = None, clock=None):
        self.cfg = cfg
        self.clock = clock
        self.http = http or ReadOnlyHttpClient(
            min_interval_ms=cfg.http_min_interval_ms, timeout_s=cfg.http_timeout_s,
            max_retries=cfg.http_max_retries, max_bytes=cfg.max_response_bytes)
        self.store = RawStore(cfg.data_root_path)
        self.binance = binance.BinanceUsdmAdapter(self.http)
        self.okx = okx.OkxSwapAdapter(self.http)

    # ---------- preflight ----------
    def preflight(self) -> dict:
        report = {
            "active_venue": self.cfg.active_venue,
            "symbols": list(self.cfg.symbols),
            "intervals": list(self.cfg.intervals),
            "data_root": str(self.cfg.data_root_path),
            "config_hash": self.cfg.config_hash,
            "estimated_storage_mb": self._storage_budget_mb(),
            "git_data_root_ignored": self._data_root_ignored(),
            "active_venue_supported": self.cfg.active_venue == binance.VENUE,
        }
        if not report["active_venue_supported"]:
            report["blocking_reason"] = (
                "OKX está materializado solo como evidencia aislada de mapping; "
                "una adquisición histórica completa no puede sustituirse silenciosamente")
        report["ok"] = bool(report["git_data_root_ignored"] and report["active_venue_supported"])
        return report

    def _storage_budget_mb(self) -> dict:
        # Presupuesto documentado antes de descargar (aprox superior por dataset).
        years = 7
        bars_4h = int(years * 365.25 * 6) + 10
        bars_1d = int(years * 365.25) + 10
        funding = int(years * 365.25 * 3) + 10
        per_sym = {"bars_4h_rows": bars_4h, "bars_1d_rows": bars_1d, "funding_rows": funding}
        raw_mb = round((bars_4h * 120 + bars_1d * 120 + funding * 90) * len(self.cfg.symbols) / 1e6 * 2.2, 1)
        return {"per_symbol_upper_bound": per_sym, "estimated_total_mb_upper_bound": raw_mb,
                "l1_sample_mb_upper_bound": 5}

    def _data_root_ignored(self) -> bool:
        try:
            rel = self.cfg.data_root_path.relative_to(REPO_ROOT)
        except ValueError:
            return False
        probe = str(rel).replace("\\", "/") + "/raw/probe"
        result = subprocess.run(["git", "check-ignore", probe], capture_output=True,
                                text=True, cwd=REPO_ROOT)
        return result.returncode == 0

    # ---------- corrida ----------
    def start_run(self, cutoff_ms: int | None = None) -> tuple[RunManifest, dict]:
        started = utc_now_ms(self.clock)
        cutoff = cutoff_ms if cutoff_ms is not None else deterministic_cutoff(
            started, "4h", self.cfg.publication_latency_ms)
        latest_allowed = deterministic_cutoff(started, "4h", self.cfg.publication_latency_ms)
        if not is_aligned(cutoff, "4h"):
            raise ValueError("data cutoff must be aligned to the 4h UTC grid")
        if cutoff > latest_allowed:
            raise ValueError(
                f"data cutoff {iso_utc(cutoff)} exceeds last available close {iso_utc(latest_allowed)}")
        run_id = make_run_id(started, self.cfg.active_venue, self.cfg.config_hash)
        manifest = RunManifest(self.cfg.data_root_path, run_id)
        data = manifest.create(
            run_started_at_ms=started, data_cutoff_ms=cutoff,
            active_venue=self.cfg.active_venue, symbols=list(self.cfg.symbols),
            intervals=list(self.cfg.intervals), config_path=self.cfg.config_path,
            config_hash=self.cfg.config_hash,
            adapter_versions={"g3data": __version__, "binance": binance.ADAPTER_VERSION,
                              "okx": okx.ADAPTER_VERSION},
            git_head=git_head())
        return manifest, data

    # ---------- adquisición Binance (primario) ----------
    def acquire_binance_klines(self, run: RunManifest, symbol: str, interval: str,
                               cutoff_ms: int) -> list[dict]:
        """Archivo mensual oficial (+CHECKSUM) para historia; REST solo para el borde."""
        ingested = utc_now_ms(self.clock)
        cutoff_month_str = iso_utc(cutoff_ms)[:7]
        probe_candidates = [m for m in month_range_utc(FUNDING_HISTORY_PROBE_START_MS, cutoff_ms)
                            if m < cutoff_month_str]
        first_month, probe_evidence = self.binance.probe_first_monthly_archive(
            symbol, interval, probe_candidates)
        if first_month is None:
            raise RuntimeError(f"no official monthly archive found for {symbol} {interval}")
        run.add_warning(f"listing-archive-probe {symbol} {interval}: first={first_month} (inference)")
        months = [m for m in month_range_utc(FUNDING_HISTORY_PROBE_START_MS, cutoff_ms)
                  if m >= first_month]
        cutoff_month = iso_utc(cutoff_ms)[:7]
        native_rows: list[list[str]] = []
        snapshot_ids: list[str] = []
        source_versions: list[str] = []
        for month in months:
            if month >= cutoff_month:
                break  # el mes del cutoff se cubre por REST (el zip mensual aún no es final)
            resp, rows, checksum = self.binance.fetch_monthly_klines(symbol, interval, month)
            ref = self.store.write_snapshot(
                venue=binance.VENUE, dataset_type=f"klines_{interval}", symbol=symbol,
                discriminator=f"month-{month}", payload=resp.body,
                payload_name=f"{symbol}-{interval}-{month}.zip",
                source_url=resp.url, request_params={"month": month},
                http_status=resp.status, retrieved_at_ms=resp.retrieved_at_ms,
                run_id=run.run_id,
                requested_start=None, requested_end=None,
                actual_min_time=int(rows[0][0]) if rows else None,
                actual_max_time=int(rows[-1][0]) if rows else None,
                record_count=len(rows), schema_version="binance.klines.csv.v1",
                adapter_version=binance.ADAPTER_VERSION,
                extra={"official_checksum_sha256": checksum})
            run.add_snapshot(snapshot_ref_dict(ref))
            for row in rows:
                native_rows.append(row)
            snapshot_ids.append(ref.snapshot_id)
            source_versions.append(resp.url)
        # borde REST: desde el fin del último mes archivado hasta el cutoff
        edge_start = (int(native_rows[-1][0]) + interval_ms(interval)) if native_rows else FUNDING_HISTORY_PROBE_START_MS
        rest_records: list[dict] = []
        if edge_start < cutoff_ms:
            pages = self.binance.fetch_rest_klines(symbol, interval, edge_start, cutoff_ms)
            for idx, (resp, source_rows) in enumerate(pages):
                rows = [r for r in source_rows
                        if int(r[0]) + interval_ms(interval) <= cutoff_ms]
                if not rows:
                    continue
                ref = self.store.write_snapshot(
                    venue=binance.VENUE, dataset_type=f"klines_{interval}", symbol=symbol,
                    discriminator=f"rest-edge-{edge_start}-{idx}", payload=resp.body,
                    payload_name=f"{symbol}-{interval}-edge-{idx}.json",
                    source_url=resp.url, request_params={"page": idx},
                    http_status=resp.status, retrieved_at_ms=resp.retrieved_at_ms,
                    run_id=run.run_id, requested_start=edge_start, requested_end=cutoff_ms,
                    actual_min_time=int(source_rows[0][0]),
                    actual_max_time=int(source_rows[-1][0]),
                    record_count=len(source_rows), schema_version="binance.klines.rest.v1",
                    adapter_version=binance.ADAPTER_VERSION,
                    extra={"normalized_eligible_record_count": len(rows),
                           "excluded_partial_records": len(source_rows) - len(rows)})
                run.add_snapshot(snapshot_ref_dict(ref))
                rest_records.extend(normalize_binance_klines(
                    symbol, interval, rows, ref.snapshot_id, resp.url,
                    self.cfg.publication_latency_ms, ingested))
        # normalizar por snapshot para conservar provenance exacta
        archive_records: list[dict] = []
        offset = 0
        for m_idx, month in enumerate([m for m in months if m < cutoff_month]):
            sid = snapshot_ids[m_idx]
            sver = source_versions[m_idx]
            manifest = next(m for m in self.store.iter_manifests(binance.VENUE)
                            if m["snapshot_id"] == sid)
            count = manifest["record_count"]
            rows = native_rows[offset:offset + count]
            offset += count
            rows = [r for r in rows if int(r[0]) + interval_ms(interval) <= cutoff_ms]
            archive_records.extend(normalize_binance_klines(
                symbol, interval, rows, sid, sver,
                self.cfg.publication_latency_ms, ingested))
        result = finalize_dataset("bars", archive_records + rest_records)
        manifest = write_normalized(self.cfg.data_root_path, result, run.run_id)
        run.add_normalized(manifest)
        return result.records

    def acquire_binance_funding(self, run: RunManifest, symbol: str, cutoff_ms: int) -> list[dict]:
        ingested = utc_now_ms(self.clock)
        pages = self.binance.fetch_funding_history(symbol, FUNDING_HISTORY_PROBE_START_MS, cutoff_ms)
        records: list[dict] = []
        for idx, (resp, data) in enumerate(pages):
            data = [d for d in data if int(d["fundingTime"]) <= cutoff_ms]
            if not data:
                continue
            ref = self.store.write_snapshot(
                venue=binance.VENUE, dataset_type="funding_settlement", symbol=symbol,
                discriminator=f"page-{idx}-{int(data[0]['fundingTime'])}", payload=resp.body,
                payload_name=f"{symbol}-funding-{idx}.json", source_url=resp.url,
                request_params={"page": idx}, http_status=resp.status,
                retrieved_at_ms=resp.retrieved_at_ms, run_id=run.run_id,
                requested_start=FUNDING_HISTORY_PROBE_START_MS, requested_end=cutoff_ms,
                actual_min_time=int(data[0]["fundingTime"]),
                actual_max_time=int(data[-1]["fundingTime"]),
                record_count=len(data), schema_version="binance.fundingRate.rest.v1",
                adapter_version=binance.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(ref))
            records.extend(normalize_binance_funding(symbol, data, ref.snapshot_id,
                                                     resp.url, ingested))
        result = finalize_dataset("funding_settlement", records)
        manifest = write_normalized(self.cfg.data_root_path, result, run.run_id)
        run.add_normalized(manifest)
        return result.records

    def acquire_binance_specs_and_listing(self, run: RunManifest) -> dict:
        ingested = utc_now_ms(self.clock)
        resp, info = self.binance.fetch_exchange_info()
        observed = resp.retrieved_at_ms
        out = {}
        ref = self.store.write_snapshot(
            venue=binance.VENUE, dataset_type="exchange_info", symbol="ALL",
            discriminator=f"asof-{observed}", payload=resp.body,
            payload_name="exchangeInfo.json", source_url=resp.url, request_params={},
            http_status=resp.status, retrieved_at_ms=observed, run_id=run.run_id,
            requested_start=None, requested_end=None, actual_min_time=None,
            actual_max_time=None, record_count=len(info.get("symbols", [])),
            schema_version="binance.exchangeInfo.v1", adapter_version=binance.ADAPTER_VERSION)
        run.add_snapshot(snapshot_ref_dict(ref))
        for symbol in self.cfg.symbols:
            specs = normalize_binance_specs(info, symbol, ref.snapshot_id, resp.url,
                                            observed, ingested)
            spec_errors = check_specs(specs)
            if not specs or spec_errors:
                raise ValueError(f"invalid Binance specs for {symbol}: {spec_errors or ['missing symbol']}")
            result = finalize_dataset("instrument_specs", specs)
            manifest = write_normalized(self.cfg.data_root_path, result, run.run_id)
            run.add_normalized(manifest)
            onboard = specs[0].get("onboard_date") if specs else None
            listing = {
                "venue": binance.VENUE,
                "instrument_id": f"binance_usdm:{symbol}:perp",
                "symbol": symbol,
                "event_time": onboard if onboard else observed,
                "observed_at": observed,
                "available_time": observed,
                "evidence_kind": "exchangeInfo.onboardDate (inference: snapshot actual, no historial oficial)",
                "status": specs[0]["status"] if specs else "UNKNOWN",
                "source_snapshot_id": ref.snapshot_id,
                "source_version": resp.url,
                "ingested_at": ingested,
                "schema_version": SCHEMA_VERSIONS["listing_evidence"],
            }
            listing["record_id"] = record_id("listing_evidence", listing["venue"],
                                             listing["instrument_id"], observed)
            lres = finalize_dataset("listing_evidence", [listing])
            run.add_normalized(write_normalized(self.cfg.data_root_path, lres, run.run_id))
            out[symbol] = {"onboard_date": onboard, "status": listing["status"]}
        return out

    def acquire_binance_fees(self, run: RunManifest) -> dict:
        """Evidencia documental oficial de tarifas (HTML). El endpoint de comisión
        por cuenta es privado y está prohibido; si la página no entrega la tabla,
        se registra la limitación (estructura CONSERVATIVE_FEE_BACKFILL queda lista)."""
        try:
            resp = self.binance.fetch_fee_page()
        except Exception as exc:
            run.add_warning(f"fee-page-unavailable: {exc}")
            return {"status": "UNAVAILABLE", "error": str(exc)}
        if resp.status != 200 or not resp.body:
            message = f"fee-page-unusable-response: status={resp.status} bytes={len(resp.body)}"
            run.add_warning(message)
            return {"status": "UNAVAILABLE", "error": message}
        ref = self.store.write_snapshot(
            venue=binance.VENUE, dataset_type="fee_page", symbol="ALL",
            discriminator=f"asof-{resp.retrieved_at_ms}", payload=resp.body,
            payload_name="fee_page.html", source_url=resp.url, request_params={},
            http_status=resp.status, retrieved_at_ms=resp.retrieved_at_ms,
            run_id=run.run_id, requested_start=None, requested_end=None,
            actual_min_time=None, actual_max_time=None, record_count=None,
            schema_version="binance.fee_page.html.v1",
            adapter_version=binance.ADAPTER_VERSION,
            warnings=["fee table requires human verification of rendered content"])
        run.add_snapshot(snapshot_ref_dict(ref))
        body_low = resp.body.lower()
        detected = b"0.0500" in body_low or b"0.05%" in body_low
        if not detected:
            run.add_warning(
                "fee-page-content-not-verified: snapshot conservado, no es evidencia histórica point-in-time")
        return {"status": "SNAPSHOT_STORED", "snapshot_id": ref.snapshot_id,
                "taker_rate_detected_in_html": bool(detected),
                "note": "verificacion humana del contenido renderizado pendiente"}

    def acquire_binance_l1_sample(self, run: RunManifest) -> dict:
        policy = self.cfg.l1_sample_policy or {"book_ticker_samples": 12, "agg_trades_limit": 1000}
        out = {}
        for symbol in self.cfg.symbols:
            ticks = []
            for i in range(int(policy.get("book_ticker_samples", 12))):
                resp, data = self.binance.fetch_book_ticker(symbol)
                ticks.append((resp, data))
            payload = json.dumps([d for _, d in ticks], sort_keys=True).encode("ascii")
            ref = self.store.write_snapshot(
                venue=binance.VENUE, dataset_type="l1_sample", symbol=symbol,
                discriminator=f"bookticker-{ticks[0][0].retrieved_at_ms}", payload=payload,
                payload_name=f"{symbol}-bookTicker-sample.json",
                source_url=ticks[0][0].url, request_params=dict(policy),
                http_status=200, retrieved_at_ms=ticks[-1][0].retrieved_at_ms,
                run_id=run.run_id, requested_start=None, requested_end=None,
                actual_min_time=None, actual_max_time=None, record_count=len(ticks),
                schema_version="binance.bookTicker.v1", adapter_version=binance.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(ref))
            resp, trades = self.binance.fetch_agg_trades(symbol, int(policy.get("agg_trades_limit", 1000)))
            tref = self.store.write_snapshot(
                venue=binance.VENUE, dataset_type="trades_sample", symbol=symbol,
                discriminator=f"aggtrades-{resp.retrieved_at_ms}", payload=resp.body,
                payload_name=f"{symbol}-aggTrades-sample.json", source_url=resp.url,
                request_params={"limit": policy.get("agg_trades_limit", 1000)},
                http_status=resp.status, retrieved_at_ms=resp.retrieved_at_ms,
                run_id=run.run_id, requested_start=None, requested_end=None,
                actual_min_time=int(trades[0]["T"]) if trades else None,
                actual_max_time=int(trades[-1]["T"]) if trades else None,
                record_count=len(trades), schema_version="binance.aggTrades.v1",
                adapter_version=binance.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(tref))
            out[symbol] = {"book_ticker_samples": len(ticks), "agg_trades": len(trades)}
        return out

    # ---------- OKX fallback: specs + muestra de mapping ----------
    def acquire_okx_mapping_evidence(self, run: RunManifest) -> dict:
        ingested = utc_now_ms(self.clock)
        out = {}
        for symbol in self.cfg.symbols:
            inst = okx.SYMBOL_MAPPING[symbol]
            resp, instruments = self.okx.fetch_instruments(inst)
            ref = self.store.write_snapshot(
                venue=okx.VENUE, dataset_type="instrument_specs_raw", symbol=inst,
                discriminator=f"asof-{resp.retrieved_at_ms}", payload=resp.body,
                payload_name=f"{inst}-instruments.json", source_url=resp.url,
                request_params={"instId": inst}, http_status=resp.status,
                retrieved_at_ms=resp.retrieved_at_ms, run_id=run.run_id,
                requested_start=None, requested_end=None, actual_min_time=None,
                actual_max_time=None, record_count=len(instruments),
                schema_version="okx.instruments.v1", adapter_version=okx.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(ref))
            specs = normalize_okx_specs(instruments, inst, ref.snapshot_id, resp.url,
                                        resp.retrieved_at_ms, ingested)
            spec_errors = check_specs(specs)
            if not specs or spec_errors:
                raise ValueError(f"invalid OKX specs for {inst}: {spec_errors or ['missing instrument']}")
            result = finalize_dataset("instrument_specs", specs)
            run.add_normalized(write_normalized(self.cfg.data_root_path, result, run.run_id))
            cresp, candles = self.okx.fetch_candles_sample(inst, okx.BAR_MAPPING["4h"], 100)
            cref = self.store.write_snapshot(
                venue=okx.VENUE, dataset_type="klines_4h_sample", symbol=inst,
                discriminator=f"sample-{cresp.retrieved_at_ms}", payload=cresp.body,
                payload_name=f"{inst}-4h-sample.json", source_url=cresp.url,
                request_params={"bar": "4H", "limit": 100}, http_status=cresp.status,
                retrieved_at_ms=cresp.retrieved_at_ms, run_id=run.run_id,
                requested_start=None, requested_end=None,
                actual_min_time=int(candles[-1][0]) if candles else None,
                actual_max_time=int(candles[0][0]) if candles else None,
                record_count=len(candles), schema_version="okx.candles.v1",
                adapter_version=okx.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(cref))
            fresp, funding = self.okx.fetch_funding_history_sample(inst, 100)
            fref = self.store.write_snapshot(
                venue=okx.VENUE, dataset_type="funding_sample", symbol=inst,
                discriminator=f"sample-{fresp.retrieved_at_ms}", payload=fresp.body,
                payload_name=f"{inst}-funding-sample.json", source_url=fresp.url,
                request_params={"limit": 100}, http_status=fresp.status,
                retrieved_at_ms=fresp.retrieved_at_ms, run_id=run.run_id,
                requested_start=None, requested_end=None,
                actual_min_time=int(funding[-1]["fundingTime"]) if funding else None,
                actual_max_time=int(funding[0]["fundingTime"]) if funding else None,
                record_count=len(funding), schema_version="okx.fundingHistory.v1",
                adapter_version=okx.ADAPTER_VERSION)
            run.add_snapshot(snapshot_ref_dict(fref))
            out[symbol] = {"okx_inst_id": inst, "specs": len(specs),
                           "candles_sample": len(candles), "funding_sample": len(funding)}
        return out

    # ---------- calidad + cobertura ----------
    def quality_and_coverage(self, run: RunManifest, bars: dict, funding: dict,
                             listing: dict, cutoff_ms: int) -> dict:
        report = {"cutoff": cutoff_ms, "cutoff_iso": iso_utc(cutoff_ms), "datasets": {}}
        errors_total = []
        for (symbol, interval), records in bars.items():
            errs = check_bars(records, interval, cutoff_ms)
            onboard = listing.get(symbol, {}).get("onboard_date")
            gaps = find_bar_gaps(records, interval, onboard, cutoff_ms)
            cov = coverage_metrics(records, interval, cutoff_ms)
            entry = {"quality_errors": errs, "gaps": len(gaps),
                     "gap_classes": {}, "coverage": cov,
                     "listing_hint_ms": onboard,
                     "listing_note": (
                         "onboardDate es inferencia observada en snapshot actual; "
                         "la primera barra no se trata como listing oficial")}
            for g in gaps:
                entry["gap_classes"][g["classification"]] = entry["gap_classes"].get(g["classification"], 0) + 1
            if interval == "4h":
                entry["eligibility_inputs_at_cutoff"] = eligibility_inputs_4h(records, cutoff_ms)
            report["datasets"][f"bars.{symbol}.{interval}"] = entry
            errors_total.extend(errs)
            if any(g["classification"] in ("unknown", "acquisition_error", "source_conflict")
                   for g in gaps):
                errors_total.append(f"unresolved bar gaps: {symbol} {interval}")
        for symbol, records in funding.items():
            errs = check_funding(records, cutoff_ms)
            report["datasets"][f"funding.{symbol}"] = {
                "quality_errors": errs,
                "schedule_observed": observed_funding_schedule(records),
                "rows": len(records),
            }
            errors_total.extend(errs)
        report["quality_errors_total"] = len(errors_total)
        report["ok"] = not errors_total
        return report
