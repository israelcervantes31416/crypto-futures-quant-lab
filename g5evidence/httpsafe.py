"""Cliente HTTP read-only para evidencia: GET, allowlist, sin credenciales.

Mismas garantías que el cliente G3: https-only, hosts oficiales, tokens
privados bloqueados, backoff determinista sin jitter, detección de truncado
por Content-Length, tope de bytes y validación de redirecciones (solo dentro
de la allowlist). No se usa durante imports ni en la suite offline.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .errors import EvidenceError, SourceNotAllowed
from .sources import require_evidence_grade, sanitize_url

MAX_BYTES = 64 * 1024 * 1024
MAX_REDIRECTS = 3
RETRY_STATUSES = {429, 500, 502, 503, 504}
BACKOFF_BASE_S = 1.0
USER_AGENT = "g5evidence-research/1.0 (read-only; official-evidence)"


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str
    status: int
    headers: dict[str, str]
    body: bytes
    source_grade: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802
        return None


class EvidenceHttpClient:
    """GET verificado; cada redirección se revalida contra la allowlist."""

    def __init__(self, *, min_interval_s: float = 0.5, max_retries: int = 3,
                 timeout_s: float = 30.0, sleeper=time.sleep,
                 opener=None) -> None:
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.timeout_s = timeout_s
        self._sleep = sleeper
        self._last_request = 0.0
        self._opener = opener or urllib.request.build_opener(_NoRedirect())

    def _throttle(self) -> None:
        now = time.monotonic()
        wait = self.min_interval_s - (now - self._last_request)
        if wait > 0:
            self._sleep(wait)
        self._last_request = time.monotonic()

    def get(self, url: str, *, allow_archived: bool = False,
            accept: str = "*/*") -> FetchResult:
        current = sanitize_url(url)
        grade = require_evidence_grade(current, allow_archived=allow_archived)
        redirects = 0
        attempt = 0
        while True:
            self._throttle()
            request = urllib.request.Request(current, method="GET", headers={
                "User-Agent": USER_AGENT, "Accept": accept,
                "Accept-Encoding": "identity",
            })
            try:
                with self._opener.open(request, timeout=self.timeout_s) as resp:
                    status = resp.status
                    headers = {k.lower(): v for k, v in resp.headers.items()}
                    body = resp.read(MAX_BYTES + 1)
            except urllib.error.HTTPError as exc:
                status = exc.code
                headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
                if status in (301, 302, 303, 307, 308):
                    location = headers.get("location")
                    if not location:
                        raise EvidenceError(f"redirect without location: {current}")
                    redirects += 1
                    if redirects > MAX_REDIRECTS:
                        raise EvidenceError("too many redirects")
                    if location.startswith("/"):
                        from urllib.parse import urlsplit
                        parts = urlsplit(current)
                        location = f"{parts.scheme}://{parts.netloc}{location}"
                    current = sanitize_url(location)
                    grade = require_evidence_grade(current, allow_archived=allow_archived)
                    continue
                if status in RETRY_STATUSES and attempt < self.max_retries:
                    attempt += 1
                    self._sleep(BACKOFF_BASE_S * (2 ** (attempt - 1)))
                    continue
                body = exc.read() if hasattr(exc, "read") else b""
                return FetchResult(sanitize_url(url), current, status, headers,
                                   body[:MAX_BYTES], grade)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    attempt += 1
                    self._sleep(BACKOFF_BASE_S * (2 ** (attempt - 1)))
                    continue
                raise EvidenceError(f"fetch failed after retries: {current}: {exc}")
            if len(body) > MAX_BYTES:
                raise EvidenceError(f"payload exceeds byte cap: {current}")
            declared = headers.get("content-length")
            if declared is not None and declared.isdigit() and int(declared) != len(body):
                if attempt < self.max_retries:
                    attempt += 1
                    self._sleep(BACKOFF_BASE_S * (2 ** (attempt - 1)))
                    continue
                raise EvidenceError(f"truncated response: {current}")
            if status in RETRY_STATUSES and attempt < self.max_retries:
                attempt += 1
                self._sleep(BACKOFF_BASE_S * (2 ** (attempt - 1)))
                continue
            return FetchResult(sanitize_url(url), current, status, headers, body, grade)


__all__ = ["EvidenceHttpClient", "FetchResult", "SourceNotAllowed", "MAX_BYTES"]
