"""v2.0-M1 bounded envelope and strict JSON. No transport side effects."""
import json
import re
import struct
import math

HEADER = struct.Struct('!4sBBHIQI')
MAX_JSON = 16384
MAX_VIDEO = 4194304


class NetworkError(Exception):
    pass


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise NetworkError('bad_frame')
        result[key] = value
    return result


def decode_json(data):
    try:
        obj = json.loads(data.decode('utf-8'), object_pairs_hook=_pairs,
                         parse_constant=lambda _: (_ for _ in ()).throw(NetworkError('bad_frame')))
        def check(value, depth=1, key=''):
            if isinstance(value, float) and not math.isfinite(value):
                raise NetworkError('bad_frame')
            if depth > 8:
                raise NetworkError('limit')
            if isinstance(value, str) and len(value) > (8192 if key == 'csd_base64' else 256):
                raise NetworkError('limit')
            if isinstance(value, list):
                if len(value) > 16:
                    raise NetworkError('limit')
                for item in value:
                    check(item, depth + 1)
            if isinstance(value, dict):
                for k, v in value.items():
                    check(k, depth + 1)
                    check(v, depth + 1, k)
        if not isinstance(obj, dict):
            raise NetworkError('bad_frame')
        check(obj)
        return obj
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise NetworkError('bad_frame') from exc


def encode(kind, sequence, payload, generation=0):
    if isinstance(payload, dict):
        payload = json.dumps(payload, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    validate_header(HEADER.pack(b'CEV2', 2, kind, 0, generation, sequence, len(payload)), sequence)
    return HEADER.pack(b'CEV2', 2, kind, 0, generation, sequence, len(payload)) + payload


def validate_header(data, expected_sequence):
    magic, major, kind, flags, generation, sequence, length = HEADER.unpack(data)
    if magic != b'CEV2' or major != 2 or flags or not 1 <= kind <= 16 or sequence != expected_sequence:
        raise NetworkError('bad_frame')
    if kind not in (7, 8, 9, 15, 16) and generation:
        raise NetworkError('bad_frame')
    if length > (MAX_VIDEO if kind == 8 else MAX_JSON) or length == 0:
        raise NetworkError('limit')
    return kind, generation, length


def integer(obj, key, low, high):
    value = obj.get(key)
    if type(value) is not int or not low <= value <= high:
        raise NetworkError('bad_frame')
    return value


def nal_types(data):
    units = re.split(b'\x00\x00(?:\x00)?\x01', data)
    if units[0] or len(units) < 2 or any(not unit for unit in units[1:]):
        raise NetworkError('bad_frame')
    return {unit[0] & 31 for unit in units[1:]}
