"""Credenciales y firmado exclusivos de Binance Demo, sin exposición accidental."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
from pathlib import Path
from urllib.parse import urlencode

from .config import repo_root

DEFAULT_DEMO_ENV_PATH = Path.home().joinpath("TradingSecrets", "crypto-futures-quant-lab", "binance-demo.env")
DEMO_KEY_NAME = "BINANCE_DEMO_API_KEY"
DEMO_SECRET_NAME = "BINANCE_DEMO_API_SECRET"
AMBIGUOUS_NAMES = frozenset({"BINANCE_API_KEY", "BINANCE_API_SECRET"})
CONFIRMATION_NAME = "DEMO_ORDER_CONFIRMATION"
CONFIRMATION_VALUE = "TESTNET_ONLY_NO_REAL_MONEY"


class DemoCredentialError(RuntimeError):
    pass


@dataclass(frozen=True, repr=False)
class DemoCredentials:
    api_key: str
    api_secret: str

    def __repr__(self) -> str:
        return "DemoCredentials(api_key=[REDACTED], api_secret=[REDACTED])"

    __str__ = __repr__


def canonical_query(params: dict) -> str:
    normalized = []
    for key, value in sorted(params.items(), key=lambda item: item[0]):
        if value is None:
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        normalized.append((str(key), str(value)))
    return urlencode(normalized, doseq=False, safe="")


def sign_query(query: str, secret: str) -> str:
    if not isinstance(query, str) or not isinstance(secret, str) or not secret:
        raise DemoCredentialError("invalid signing inputs")
    return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()


class EnvFileCredentialProvider:
    """Lee solo el archivo dedicado Demo fuera del repo/OneDrive."""
    def __init__(self, path: Path = DEFAULT_DEMO_ENV_PATH) -> None:
        self.path = Path(path)

    def available(self) -> bool:
        return self.path.is_file()

    def _assert_location(self) -> Path:
        resolved = self.path.resolve()
        root = repo_root().resolve()
        if resolved == root or root in resolved.parents:
            raise DemoCredentialError("Demo credential file must remain outside repository")
        if "onedrive" in str(resolved).casefold():
            raise DemoCredentialError("Demo credential file must remain outside OneDrive")
        return resolved

    def load(self) -> DemoCredentials:
        path = self._assert_location()
        if not path.is_file():
            raise DemoCredentialError("Demo credential file is not available")
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            raise DemoCredentialError("Demo credential file cannot be read") from None
        parsed = {}
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise DemoCredentialError("Demo credential file contains an invalid line")
            name, value = (part.strip() for part in line.split("=", 1))
            if name in AMBIGUOUS_NAMES:
                raise DemoCredentialError("ambiguous credential name is prohibited")
            if name not in {DEMO_KEY_NAME, DEMO_SECRET_NAME}:
                raise DemoCredentialError("unexpected variable in Demo credential file")
            if name in parsed or not value:
                raise DemoCredentialError("missing or duplicate Demo credential value")
            parsed[name] = value
        if set(parsed) != {DEMO_KEY_NAME, DEMO_SECRET_NAME}:
            raise DemoCredentialError("both explicit Demo credentials are required")
        return DemoCredentials(parsed[DEMO_KEY_NAME], parsed[DEMO_SECRET_NAME])


def canary_confirmation_present() -> bool:
    return os.environ.get(CONFIRMATION_NAME) == CONFIRMATION_VALUE
