"""Read-only present-device hints. Never include PnP values in output."""
import re

from . import metadata


_UNAVAILABLE = ('当前 PnP 快照不可用。',)
ABSENT = '未发现在线根设备'
AMBIGUOUS = '多个同 ID 在线根设备，有歧义'
MISSING = '问题码 28，未安装驱动'
WINUSB = '已绑定 WinUSB'
MTP = '原生 MTP'
UNKNOWN = '其他驱动或状态未知'
TARGETS = ('22d9:2764', '18d1:2d00')
_ROOT = re.compile(r'USB\\VID_([0-9A-F]{4})&PID_([0-9A-F]{4})\\[^\\]+', re.I | re.ASCII)


def _status(target, matches):
    if not matches:
        return ABSENT
    if len(matches) != 1:
        return AMBIGUOUS
    row = matches[0]
    problem = row.get('problem')
    service = row.get('service')
    inf = row.get('inf')
    if type(problem) is int and problem == 28 and not service and not inf:
        return MISSING
    if (type(problem) is int and problem == 0 and isinstance(service, str)
            and isinstance(inf, str) and inf.strip()):
        if service.lower() == 'winusb':
            return WINUSB
        if (target == '22d9:2764' and row.get('class') == 'WPD'
                and service.lower() == 'wudfwpdmtp' and inf.lower() == 'wpdmtp.inf'):
            return MTP
    return UNKNOWN


def summarize_drivers(rows) -> tuple[str, ...]:
    """Classify only exact USB roots from a present-only PnP snapshot."""
    if not isinstance(rows, (list, tuple)) or not rows:
        return _UNAVAILABLE
    groups = {target: [] for target in TARGETS}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('instance'), str):
            return _UNAVAILABLE
        match = _ROOT.fullmatch(row['instance'])
        if match:
            target = ':'.join(match.groups()).lower()
            if target in groups:
                groups[target].append(row)
    return tuple(f'{target} · {_status(target, matches)}' for target, matches in groups.items())


def collect_driver_summary() -> tuple[str, ...]:
    """Call from a worker thread. Empty snapshots also signal collector failure."""
    try:
        return summarize_drivers(metadata._collect())
    except Exception:
        return _UNAVAILABLE
