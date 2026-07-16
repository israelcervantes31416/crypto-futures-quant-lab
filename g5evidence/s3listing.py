"""Listado del bucket oficial que sirve data.binance.vision (XML S3, GET).

El índice web https://data.binance.vision/?prefix=... se alimenta del bucket
`data.binance.vision` en s3-ap-northeast-1.amazonaws.com; listar el bucket es
una operación pública read-only y produce evidencia de COBERTURA (keys, bytes,
fechas) sin descargar payloads de mercado.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .errors import EvidenceError

BUCKET_BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


def listing_url(prefix: str, *, delimiter: str = "/", marker: str = "",
                max_keys: int = 1000) -> str:
    from urllib.parse import quote
    url = (f"{BUCKET_BASE}?delimiter={quote(delimiter)}"
           f"&prefix={quote(prefix, safe='/')}" f"&max-keys={max_keys}")
    if marker:
        url += f"&marker={quote(marker, safe='/')}"
    return url


@dataclass(frozen=True)
class S3Listing:
    prefix: str
    common_prefixes: tuple[str, ...]
    keys: tuple[tuple[str, int], ...]   # (key, size_bytes)
    truncated: bool
    next_marker: str | None


def parse_listing(xml_bytes: bytes) -> S3Listing:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise EvidenceError(f"invalid S3 listing XML: {exc}")
    prefix = root.findtext(f"{_NS}Prefix", default="")
    truncated = (root.findtext(f"{_NS}IsTruncated", default="false") == "true")
    prefixes = tuple(p.findtext(f"{_NS}Prefix", default="")
                     for p in root.findall(f"{_NS}CommonPrefixes"))
    keys = []
    last_key = None
    for content in root.findall(f"{_NS}Contents"):
        key = content.findtext(f"{_NS}Key", default="")
        size = int(content.findtext(f"{_NS}Size", default="0"))
        keys.append((key, size))
        last_key = key
    next_marker = root.findtext(f"{_NS}NextMarker", default=None)
    if truncated and next_marker is None:
        next_marker = last_key
    return S3Listing(prefix=prefix, common_prefixes=prefixes,
                     keys=tuple(keys), truncated=truncated,
                     next_marker=next_marker)
