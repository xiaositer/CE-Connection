"""Interactive, advisory Windows driver checks. No driver actions."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'desktop'))
from ce_connection_v3.aoa import metadata

PORT = 'PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(1)'
OEM = '22D9:2764'
AOA = '18D1:2D00'
PIN = '4ECAA95DF3DA3621486A043AEF8B3050B8BAFE7C901402871E816229EF82039B'
TARGET = re.compile(r'USB\\VID_(22D9&PID_2764|18D1&PID_2D00)\\([A-Z0-9_-]{4,128})')
BASE = ROOT / '.runtime' / 'driver-wizard'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot():
    rows = metadata._collect()
    matches = []
    for row in rows:
        instance = row['instance'].upper()
        if instance.startswith(('USB\\VID_22D9&PID_2764', 'USB\\VID_18D1&PID_2D00')):
            match = TARGET.fullmatch(instance)
            require(match, '检测到非目标接口，停止。')
            matches.append((row, match))
    require(len(matches) == 1, '快照不可用、设备未找到或目标不唯一。请仅连接目标手机。')
    row, match = matches[0]
    paths = [p.upper() for p in row['paths']]
    require([p for p in paths if not p.startswith('ACPI(')] == [PORT], '原端口不匹配。')
    target = match[1].replace('&PID_', ':')
    digest = hashlib.sha256(match[2].encode('ascii')).hexdigest()
    problem = row.get('problem')
    service = (row.get('service') or '').lower()
    inf = (row.get('inf') or '').lower()
    require(type(problem) is int and row.get('class') != 'USBHub', '设备状态未知。')
    if problem == 0 and target == OEM and service == 'wudfwpdmtp' and inf == 'wpdmtp.inf' and row.get('class') == 'WPD':
        state = 'MTP'
    elif problem == 28 and target == AOA and not inf and not service:
        state = '缺少驱动'
    elif problem == 0 and service == 'winusb' and re.fullmatch(r'oem[0-9]+\.inf', inf):
        state = 'WinUSB'
    elif (target == OEM and problem == 0 and service == 'libusbk'
          and re.fullmatch(r'oem[0-9]+\.inf', inf)):
        state = 'libusbK'
    else:
        raise ValueError('非预期驱动或问题码，停止。')
    return dict(target=target, fingerprint=digest, port=PORT, state=state,
                service=service, inf=inf, problem=problem)


def identify(current):
    for path in (BASE.parent, BASE):
        require(not path.is_symlink() and not path.is_junction(), '拒绝重定向的基线目录。')
    BASE.mkdir(exist_ok=True, parents=True)
    pin = BASE / 'phone.sha256'
    require(not pin.is_symlink(), '拒绝重定向的身份文件。')
    if not pin.exists():
        serial = getpass.getpass('首次使用，请从事先核实的一加 10 Pro 记录输入完整 USB 序号（不回显）：')
        digest = hashlib.sha256(serial.strip().upper().encode('ascii')).hexdigest()
        require(digest == current['fingerprint'], '序号不匹配，停止。')
        with pin.open('x', encoding='ascii') as out:
            out.write(digest)
    require(pin.read_text('ascii') == current['fingerprint'], '与首次确认的手机不匹配。')


def baseline(current, save=False):
    path = BASE / (current['target'].replace(':', '-') + '.json')
    require(not path.is_symlink(), '基线路径无效。')
    if save and not path.exists():
        with path.open('x', encoding='utf8') as out:
            json.dump(current, out, ensure_ascii=False)
    if not path.exists():
        return False
    expected = dict(current, state='MTP', service='wudfwpdmtp', inf='wpdmtp.inf', problem=0)
    if current['target'] == AOA:
        expected.update(state='缺少驱动', service='', inf='', problem=28)
    require(json.loads(path.read_text('utf8')) == expected, '历史基线异常，请人工核对。')
    return True


# A single read handle denies edits or deletion until Start-Process returns.
VERIFY = r"""
$ErrorActionPreference='Stop'
$p=$env:CE_ZADIG
$f=[System.IO.File]::Open($p,'Open','Read','Read')
try {
    if ((Get-FileHash -InputStream $f -Algorithm SHA256).Hash -ne $env:CE_ZADIG_PIN) {exit 2}
    $s=Get-AuthenticodeSignature -LiteralPath $p
    if ($s.Status -ne 'Valid' -or $s.SignerCertificate.GetNameInfo('SimpleName',$false) -cne 'Akeo Consulting') {exit 3}
    Start-Process -FilePath $p -Verb RunAs -WorkingDirectory $env:SystemRoot
} finally { $f.Dispose() }
"""


def open_zadig(name):
    path = Path(name)
    require(path.is_absolute() and re.fullmatch('[A-Za-z]:', path.drive)
            and '..' not in path.parts and ':' not in name[2:] and path.suffix.lower() == '.exe'
            and path.resolve(strict=True) == path and path.is_file(), '仅接受本机绝对 EXE 路径。')
    ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([str(ps), '-NoProfile', '-NonInteractive', '-Command', VERIFY],
                            env=dict(os.environ, CE_ZADIG=str(path), CE_ZADIG_PIN=PIN),
                            capture_output=True, timeout=90)
    require(result.returncode == 0, '文件校验、签名或 UAC 未通过，未确认工具启动。')


def run(mode, zadig=None):
    current = snapshot()
    target = current['target']
    print(target, PORT, current['state'])
    identify(current)
    if current['state'] == 'libusbK':
        require(mode in ('check', 'restore'), 'libusbK 仅支持检查和手动恢复。')
        print('检测到 libusbK，可能优先于 MTP。请使用 restore 核对临时包及所有使用者。')
    known = baseline(current)
    print('本机已有该身份原始基线。' if known else '缺少该身份历史基线，无法证明已恢复。')
    if mode == 'check':
        return
    if mode == 'verify':
        require(target == OEM and current['state'] == 'MTP', '未验证原生 MTP。')
        print('当前为 Microsoft MTP。仍需确认资源管理器可浏览，并核对离线设备与驱动包。')
        require(known, '无基线，仅确认当前状态。')
        return
    if mode == 'restore':
        print('先结束投屏和手机共享，保持其他同 ID 设备断开。按实例和端口核实所有使用者及包来源。')
        print('在设备管理器核对原手机 22D9:2764，更新驱动程序 → 浏览我的电脑 → 从列表选择 Microsoft MTP USB 设备。')
        print('不要按历史编号删除或强制卸载。临时包和配件驱动须单独人工核对；有疑问停止。')
        print('重新选择文件传输后运行 -Mode verify，确认可浏览文件。')
        require(target == OEM, '当前仍为配件。断开投屏后重新插拔回文件传输，再运行恢复向导。')
    else:
        require(mode == 'install' and zadig and current['state'] in ('MTP', '缺少驱动'), '已绑定或缺少 Zadig 路径，不启动。')
        print('仅使用 https://zadig.akeo.ie/ 的官方 Zadig 2.9。关闭投屏，断开其他同 ID 手机。')
        print('Options → List All Devices，仅选',target,'无 MI 的根设备，选择 WinUSB，',
              'Replace Driver（临时中断文件传输）' if target == OEM else 'Install Driver')
        print('严禁 WCID、MIDI 及其他设备；若 ID 或端口变化立即停止。完成后运行 -Mode check。')
    require(input(f'输入 {target} 确认仅打开工具：').strip().upper() == target, '已取消。')
    require(snapshot() == current, '设备或驱动发生变化，停止。')
    if mode == 'install':
        baseline(current, save=True)
        open_zadig(zadig)
    else:
        system = Path(os.environ['SystemRoot']) / 'System32'
        subprocess.Popen([str(system / 'mmc.exe'), str(system / 'devmgmt.msc')])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['check','install','verify','restore'])
    parser.add_argument('--zadig')
    args = parser.parse_args()
    try:
        run(args.mode, args.zadig)
    except ValueError as exc:
        print(exc if type(exc) is ValueError else '记录无效。', file=sys.stderr)
        sys.exit(1)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, AttributeError, EOFError):
        sys.exit('检查失败，无法确认当前设备或本地文件。')
