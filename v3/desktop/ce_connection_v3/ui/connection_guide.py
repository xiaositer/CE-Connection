"""First-connection guidance. No discovery, device operations or raw text echo."""


def _global_hint(summary):
    # Keep the initial UI independent of the optional core until diagnostics run.
    from ..aoa import driver_diagnostics as d

    unknown = '驱动状态未知，请核对原端口。'
    if not isinstance(summary, tuple) or len(summary) != 2:
        return False, unknown
    states = []
    for target, line in zip(d.TARGETS, summary):
        allowed = (d.ABSENT, d.AMBIGUOUS, d.MISSING, d.WINUSB, d.UNKNOWN)
        if target == '22d9:2764':
            allowed += (d.MTP,)
        labels = {f'{target} · {state}': state for state in allowed}
        if type(line) is not str or line not in labels:
            return False, unknown
        states.append(labels[line])
    oem, accessory = states
    if d.AMBIGUOUS in states:
        return True, '同 ID 设备不唯一，请只保留目标手机后刷新。'
    if d.MISSING in states:
        return True, '发现缺驱动的设备，请先在设备管理器核对原端口。'
    if accessory != d.ABSENT:
        binding = '（WinUSB）' if accessory == d.WINUSB else '（驱动状态未知）'
        return True, f'已有 Android 配件{binding}，首次连接前请确认目标并重新插拔。'
    if oem == d.MTP:
        return False, '原生 MTP 可传文件，不保证能切换到 AOA。'
    if oem == d.WINUSB:
        return False, '发现 WinUSB 绑定，仍需验证 AOA 握手。'
    if oem == d.ABSENT:
        return False, '未发现这两种在线设备，请核对连接。'
    return False, unknown


def connection_hint(*, ready: bool, has_candidates: bool, summary: tuple[str, ...] = ()) -> str:
    if ready:
        action = '核对端口后建议选“稳定回退”，点击“连接所选设备”，在手机上授权配件并扫码确认。'
    elif has_candidates:
        action = '请核对总线和端口，手动选择目标手机。'
    else:
        action = '暂无候选，请打开“高级配置与安全诊断”，点击“只读检查在线驱动”。'
    if not summary:
        return action
    pause, hint = _global_hint(summary)
    notice = '全局检查（不代表所选设备） · ' + hint
    if pause and ready:
        return notice
    return notice + '\n' + action
