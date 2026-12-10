"""QR input envelope only. Never opens URLs, sockets, cameras or files."""
from dataclasses import dataclass, field
import ipaddress
import json
import re

MAX_PAYLOAD_BYTES = 1024
FIELDS = {'type', 'version', 'host', 'port', 'certificate_sha256', 'token', 'expires_at_unix_ms'}
LOCAL_NETWORKS = tuple(ipaddress.IPv4Network(n) for n in
                       ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16'))


@dataclass(frozen=True)
class QrPairingInfo:
    host: str
    port: int
    certificate_sha256: str
    token: str = field(repr=False)
    expires_at_unix_ms: int


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Invalid pairing QR')
        result[key] = value
    return result


def parse_pairing_payload(payload: str | bytes) -> QrPairingInfo:
    try:
        raw = payload.encode('utf-8') if isinstance(payload, str) else payload
        if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_PAYLOAD_BYTES:
            raise ValueError()
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if not isinstance(obj, dict) or set(obj) != FIELDS:
            raise ValueError()
        if obj['type'] != 'ce-connection-pairing' or type(obj['version']) is not int or obj['version'] != 1:
            raise ValueError()
        host = obj['host']
        if not isinstance(host, str) or not 7 <= len(host) <= 15:
            raise ValueError()
        address = ipaddress.IPv4Address(host)
        if str(address) != host or not any(address in net for net in LOCAL_NETWORKS):
            raise ValueError()
        if type(obj['port']) is not int or not 1024 <= obj['port'] <= 65535:
            raise ValueError()
        pin, token = obj['certificate_sha256'], obj['token']
        if not isinstance(pin, str) or re.fullmatch('[0-9a-f]{64}', pin) is None:
            raise ValueError()
        if not isinstance(token, str) or re.fullmatch('[A-Z2-7]{26}', token) is None:
            raise ValueError()
        expiry = obj['expires_at_unix_ms']
        if type(expiry) is not int or not 1 <= expiry <= 9007199254740991:
            raise ValueError()
        # Expiry is an advisory wall-clock hint, never permission to bypass server TTL.
        return QrPairingInfo(host, obj['port'], pin, token, expiry)
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
        raise ValueError('Invalid pairing QR') from None


def build_pairing_payload(info, *, expires_at_unix_ms: int) -> str:
    """Call only for the current freshly issued PairingInfo; never logs the result."""
    obj = dict(type='ce-connection-pairing', version=1, host=info.address, port=info.port,
               certificate_sha256=info.certificate_sha256, token=info.token,
               expires_at_unix_ms=expires_at_unix_ms)
    text = json.dumps(obj, ensure_ascii=True, separators=(',', ':'), allow_nan=False)
    parse_pairing_payload(text)
    return text
