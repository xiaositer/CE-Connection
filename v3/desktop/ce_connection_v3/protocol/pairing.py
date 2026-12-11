"""Strict local-only QR envelope. Authentication is still performed by TLS and AUTH."""
from dataclasses import dataclass, field
import json
import re
import uuid

from .wire import decode_json, NetworkError


@dataclass(frozen=True)
class QrPairingInfo:
    channel_id: str
    certificate_sha256: str
    token: str = field(repr=False)
    expires_at_unix_ms: int = 0


def parse_pairing_payload(payload):
    try:
        data = payload.encode('utf-8') if isinstance(payload,str) else payload
        if not isinstance(data,bytes) or not 1<=len(data)<=1024:
            raise ValueError()
        obj = decode_json(data)
        if set(obj)!={'type','version','channel_id','certificate_sha256','token','expires_at_unix_ms'}:
            raise ValueError()
        if obj['type']!='ce-connection-aoa-pairing' or type(obj['version']) is not int or obj['version']!=3:
            raise ValueError()
        channel = obj['channel_id']
        if not isinstance(channel,str) or str(uuid.UUID(channel))!=channel:
            raise ValueError()
        if not isinstance(obj['certificate_sha256'],str) or re.fullmatch('[0-9a-f]{64}',obj['certificate_sha256']) is None:
            raise ValueError()
        if not isinstance(obj['token'],str) or re.fullmatch('[A-Z2-7]{26}',obj['token']) is None:
            raise ValueError()
        expiry = obj['expires_at_unix_ms']
        if type(expiry) is not int or not 1<=expiry<=2**53-1:
            raise ValueError()
        return QrPairingInfo(channel,obj['certificate_sha256'],obj['token'],expiry)
    except (ValueError,TypeError,KeyError,NetworkError,UnicodeError):
        raise ValueError('invalid_pairing_qr') from None


def build_pairing_payload(info, *, expires_at_unix_ms):
    # The caller must compute this once per freshly issued token, never extend it.
    obj = dict(type='ce-connection-aoa-pairing',version=3,channel_id=info.channel_id,
               certificate_sha256=info.certificate_sha256,token=info.token,
               expires_at_unix_ms=expires_at_unix_ms)
    data = json.dumps(obj,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    parse_pairing_payload(data)
    return data
