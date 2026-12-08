"""Wire-independent primitives; no listeners, certificate generation or phone I/O."""
import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import re
import secrets
import threading
import time


def certificate_sha256(der: bytes) -> str:
    if not isinstance(der, bytes) or not 1 <= len(der) <= 65536:
        raise ValueError("Expected bounded DER certificate bytes")
    return hashlib.sha256(der).hexdigest()


def verify_certificate_pin(der: bytes, expected: str) -> bool:
    """Compare full DER SHA256. Does not validate X509 validity or TLS by itself."""
    if not isinstance(expected, str):
        return False
    normalized = expected.replace(":", "").lower()
    if re.fullmatch(r"[0-9a-f]{64}", normalized) is None:
        return False
    return hmac.compare_digest(certificate_sha256(der), normalized)


@dataclass(frozen=True)
class PairingSecret:
    token: str = field(repr=False)
    expires_in_seconds: float


class OneTimeToken:
    """One outstanding random token, atomic consumption, bounded failed guesses."""

    def __init__(self, *, ttl: float = 120.0, max_failures: int = 5, clock=time.monotonic):
        if isinstance(ttl, bool) or not isinstance(ttl, (int, float)) or not 0 < ttl <= 600:
            raise ValueError("ttl must be finite and within (0, 600]")
        if type(max_failures) is not int or not 1 <= max_failures <= 10:
            raise ValueError("max_failures must be within [1, 10]")
        self._ttl, self._max_failures, self._clock = ttl, max_failures, clock
        self._lock = threading.Lock()
        self._digest = None
        self._deadline = 0.0
        self._failures = 0

    def issue(self) -> PairingSecret:
        token = base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")
        with self._lock:
            self._digest = hashlib.sha256(token.encode("ascii")).digest()
            self._deadline = self._clock() + self._ttl
            self._failures = 0
        return PairingSecret(token, self._ttl)

    def revoke(self) -> None:
        with self._lock:
            self._digest = None

    def consume(self, candidate: str) -> bool:
        with self._lock:
            if self._digest is None:
                return False
            if self._clock() >= self._deadline:
                self._digest = None
                return False
            valid_shape = (isinstance(candidate, str) and len(candidate) == 26
                           and re.fullmatch(r"[A-Z2-7]{26}", candidate) is not None)
            data = candidate.encode("ascii") if valid_shape else b""
            match = hmac.compare_digest(hashlib.sha256(data).digest(), self._digest)
            if valid_shape and match:
                self._digest = None
                return True
            self._failures += 1
            if self._failures >= self._max_failures:
                self._digest = None
            return False
