"""Drivers de adquisición de evidencia oficial (GET read-only, con snapshots).

Cada driver toma URLs objetivo (descubiertas en la investigación y registradas
en el search log) y produce snapshots inmutables. Ninguna descarga ocurre en
imports; la suite offline usa openers falsos.
"""
from __future__ import annotations

from pathlib import Path

from .httpsafe import EvidenceHttpClient
from .s3listing import listing_url, parse_listing
from .snapshots import EvidenceStore, SnapshotRecord

FUTURES_UM_PREFIX = "data/futures/um/"


def acquire_url(client: EvidenceHttpClient, store: EvidenceStore, *,
                blocker_id: str, url: str, slug: str, retrieved_at_utc: str,
                published_at: str | None = None,
                effective_from: str | None = None,
                effective_to: str | None = None, notes: str = "",
                allow_archived: bool = False,
                confidence: str = "OFFICIAL_DIRECT") -> SnapshotRecord:
    result = client.get(url, allow_archived=allow_archived)
    return store.store_fetch(result, blocker_id=blocker_id, slug=slug,
                             retrieved_at_utc=retrieved_at_utc,
                             published_at=published_at,
                             effective_from=effective_from,
                             effective_to=effective_to, notes=notes,
                             confidence=confidence)


def acquire_s3_listing(client: EvidenceHttpClient, store: EvidenceStore, *,
                       blocker_id: str, prefix: str, slug: str,
                       retrieved_at_utc: str, marker: str = "",
                       max_keys: int = 1000, notes: str = "") -> tuple[SnapshotRecord, object]:
    url = listing_url(prefix, marker=marker, max_keys=max_keys)
    result = client.get(url)
    record = store.store_fetch(result, blocker_id=blocker_id, slug=slug,
                               retrieved_at_utc=retrieved_at_utc, notes=notes,
                               confidence="OFFICIAL_BUCKET_LISTING")
    return record, parse_listing(result.body)


def dataset_types(client: EvidenceHttpClient, store: EvidenceStore, *,
                  cadence: str, retrieved_at_utc: str) -> tuple[SnapshotRecord, tuple[str, ...]]:
    prefix = f"{FUTURES_UM_PREFIX}{cadence}/"
    record, listing = acquire_s3_listing(
        client, store, blocker_id="G5-BLK-002", prefix=prefix,
        slug=f"listing-um-{cadence}-datasets", retrieved_at_utc=retrieved_at_utc,
        notes=f"tipos de dataset {cadence} futures um")
    names = tuple(p.removeprefix(prefix).strip("/") for p in listing.common_prefixes)
    return record, names


def first_keys(client: EvidenceHttpClient, store: EvidenceStore, *,
               dataset: str, symbol: str, cadence: str, retrieved_at_utc: str,
               blocker_id: str = "G5-BLK-002", max_keys: int = 8,
               extra: str = "") -> tuple[SnapshotRecord, tuple[tuple[str, int], ...]]:
    prefix = f"{FUTURES_UM_PREFIX}{cadence}/{dataset}/{symbol}/{extra}"
    record, listing = acquire_s3_listing(
        client, store, blocker_id=blocker_id, prefix=prefix,
        slug=f"first-{cadence}-{dataset}-{symbol}",
        retrieved_at_utc=retrieved_at_utc, max_keys=max_keys,
        notes=f"primeros keys lexicográficos = archivos más antiguos de {dataset}/{symbol}")
    return record, listing.keys
