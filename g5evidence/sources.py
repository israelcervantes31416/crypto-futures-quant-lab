"""Clasificación de fuentes y allowlist oficial (solo lectura, GET, https).

Autoridades admitidas como evidencia primaria: dominios oficiales de Binance y
el bucket S3 que sirve data.binance.vision. Los repositorios GitHub SOLO
cuentan como oficiales si pertenecen a la organización `binance`. Internet
Archive es evidencia SECUNDARIA (copia archivada de tercero) y nunca puede ser
la única base de una decisión crítica. Todo lo demás es tercero: inutilizable
como evidencia.
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from .errors import SourceNotAllowed

OFFICIAL = "OFFICIAL"
OFFICIAL_BUCKET = "OFFICIAL_BUCKET"
OFFICIAL_GITHUB = "OFFICIAL_GITHUB"
ARCHIVED_COPY = "ARCHIVED_COPY_SECONDARY"
THIRD_PARTY = "THIRD_PARTY_REJECTED"

OFFICIAL_HOSTS = {
    "www.binance.com", "binance.com", "developers.binance.com",
    "data.binance.vision",
}
BUCKET_HOSTS = {"s3-ap-northeast-1.amazonaws.com"}
GITHUB_HOSTS = {"github.com", "raw.githubusercontent.com",
                "objects.githubusercontent.com"}
ARCHIVE_HOSTS = {"web.archive.org"}

# Ningún endpoint privado/de órdenes es adquirible como evidencia.
FORBIDDEN_URL_TOKENS = (
    "listenkey", "signature", "apikey", "api_key", "recvwindow",
    "/order", "/account", "/balance", "/positionrisk", "/leverage",
    "/withdraw", "/userdatastream", "/private/", "batchorders",
    "commissionrate",   # /fapi/v1/commissionRate es SIGNED: prohibido
)
_GITHUB_BINANCE = re.compile(r"^/(binance|binance-exchange)(/|$)", re.IGNORECASE)


def classify_url(url: str) -> str:
    """Clasifica una URL; lanza SourceNotAllowed ante esquemas/tokens prohibidos."""
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise SourceNotAllowed(f"only https is allowed: {url[:80]}")
    low = unquote(url).lower()
    for token in FORBIDDEN_URL_TOKENS:
        if token in low:
            raise SourceNotAllowed(f"forbidden private/order token in URL: {token}")
    host = (parsed.hostname or "").lower()
    if host in OFFICIAL_HOSTS:
        return OFFICIAL
    if host in BUCKET_HOSTS:
        # Solo el bucket oficial que respalda data.binance.vision.
        path = parsed.path.lstrip("/")
        if path.startswith("data.binance.vision"):
            return OFFICIAL_BUCKET
        raise SourceNotAllowed("bucket path outside data.binance.vision")
    if host in GITHUB_HOSTS:
        if _GITHUB_BINANCE.match(parsed.path):
            return OFFICIAL_GITHUB
        raise SourceNotAllowed("github source outside the binance organization")
    if host in ARCHIVE_HOSTS:
        return ARCHIVED_COPY
    return THIRD_PARTY


def require_evidence_grade(url: str, *, allow_archived: bool = False) -> str:
    """Grado admisible como evidencia; terceros SIEMPRE rechazados."""
    grade = classify_url(url)
    if grade == THIRD_PARTY:
        raise SourceNotAllowed(f"third-party source rejected as evidence: {url[:80]}")
    if grade == ARCHIVED_COPY and not allow_archived:
        raise SourceNotAllowed(
            "archived copy is secondary evidence only; explicit opt-in required")
    return grade


def sanitize_url(url: str) -> str:
    """URL sin fragmentos; los query params se conservan (son parte del listing)."""
    parsed = urlsplit(url)
    rebuilt = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    if parsed.query:
        rebuilt += f"?{parsed.query}"
    return rebuilt
