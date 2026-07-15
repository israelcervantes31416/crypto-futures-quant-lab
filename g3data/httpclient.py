"""HTTP read-only con allowlist, rate limit, retries deterministas y límites.

Propiedades: solo GET; hosts oficiales en allowlist; patrones privados/live
bloqueados; sin headers de autenticación; timeout; backoff exponencial
determinista (sin jitter aleatorio: reproducibilidad); tope de bytes;
detección de respuesta truncada por Content-Length.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

ALLOWED_HOSTS = frozenset({
    "data.binance.vision",
    "fapi.binance.com",
    "www.binance.com",
    "www.okx.com",
})

# Endpoints/parámetros que implican autenticación, órdenes o flujo privado.
FORBIDDEN_URL_TOKENS = (
    "listenkey", "signature", "apikey", "api_key", "timestamp=", "recvwindow",
    "/order", "/account", "/balance", "/positionrisk", "/leverage", "/withdraw",
    "/userdatastream", "/private/", "batchorders",
)
FORBIDDEN_HEADERS = ("x-mbx-apikey", "ok-access-key", "authorization", "cookie")

USER_AGENT = "g3data-research/0.1 (read-only; official-sources-only)"


class ForbiddenRequestError(RuntimeError):
    pass


class TruncatedResponseError(RuntimeError):
    pass


@dataclass
class HttpResponse:
    url: str
    status: int
    body: bytes
    headers: dict
    retrieved_at_ms: int
    attempts: int


def validate_public_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ForbiddenRequestError(f"only https allowed: {url}")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ForbiddenRequestError(f"host not in allowlist: {parsed.hostname}")
    low = urllib.parse.unquote(url).lower()
    for token in FORBIDDEN_URL_TOKENS:
        if token in low:
            raise ForbiddenRequestError(f"forbidden token {token!r} in url")


class ReadOnlyHttpClient:
    def __init__(self, *, min_interval_ms: int = 350, timeout_s: int = 30,
                 max_retries: int = 5, max_bytes: int = 64 * 1024 * 1024,
                 opener=None, sleep=time.sleep, now_ms=None):
        self.min_interval_ms = min_interval_ms
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.max_bytes = max_bytes
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep
        self._now_ms = now_ms or (lambda: int(time.time() * 1000))
        self._last_request_ms = 0

    def _throttle(self) -> None:
        elapsed = self._now_ms() - self._last_request_ms
        wait_ms = self.min_interval_ms - elapsed
        if wait_ms > 0:
            self._sleep(wait_ms / 1000)

    def get(self, url: str, *, extra_headers: dict | None = None) -> HttpResponse:
        validate_public_url(url)
        headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
        for key, value in (extra_headers or {}).items():
            if key.lower() in FORBIDDEN_HEADERS:
                raise ForbiddenRequestError(f"forbidden header: {key}")
            headers[key] = value
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            self._last_request_ms = self._now_ms()
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:
                    status = getattr(resp, "status", resp.getcode())
                    final_url = resp.geturl() if hasattr(resp, "geturl") else url
                    validate_public_url(final_url)
                    body = resp.read(self.max_bytes + 1)
                    if len(body) > self.max_bytes:
                        raise TruncatedResponseError(f"response exceeds max_bytes for {url}")
                    resp_headers = {k.lower(): v for k, v in resp.headers.items()} if resp.headers else {}
                    declared = resp_headers.get("content-length")
                    if declared is not None and int(declared) != len(body):
                        raise TruncatedResponseError(
                            f"truncated response: declared {declared} got {len(body)} for {url}")
                    if status == 429 or status >= 500:
                        raise urllib.error.HTTPError(url, status, "retryable", None, None)
                    if not 200 <= status < 300:
                        raise urllib.error.HTTPError(url, status, "non-success", None, None)
                    return HttpResponse(url=final_url, status=status, body=body,
                                        headers=resp_headers,
                                        retrieved_at_ms=self._now_ms(), attempts=attempt)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
                    TruncatedResponseError, ConnectionError, OSError) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    code = exc.code
                    exc.close()
                    if code == 404:
                        raise  # 404 no es reintentable: significa "no existe"
                last_error = exc
                if attempt < self.max_retries:
                    self._sleep(min(2 ** (attempt - 1), 30))  # backoff determinista acotado
        raise RuntimeError(f"GET failed after {self.max_retries} attempts: {url}: {last_error}")
