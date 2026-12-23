"""Pure device display policy. Identity remains the core physical selector."""
from dataclasses import dataclass
from collections import Counter
import unicodedata
import re


@dataclass(frozen=True)
class DeviceEntry:
    label: str
    selector: object
    tooltip: str
    trusted: bool


def clean_name(value):
    if type(value) is not str:return '未知设备'
    value=''.join(' ' if unicodedata.category(char).startswith('C') else char for char in value)
    return ' '.join(value.split()).replace('<','‹').replace('>','›')[:80] or '未知设备'


def phone_model(device):
    if (device.identification_confidence!='pnp_topology' or device.device_kind=='android_accessory'
            or (device.vid,device.pid)==(0x22d9,0x2764)):
        return None
    name=clean_name(device.display_name)
    if name.casefold() in ('未知设备','android','android phone','android device','android 手机',
                           'usb composite device','usb 复合设备','mtp','mtp usb device','mtp usb 设备',
                           'android accessory','android accessory interface','usb device','便携设备'):
        return None
    if re.search(r'(?i)serial|(?:^|[ _-])s/?n[:=_ ]|vid_|pid_|[\\/]|序列号',name):
        return None
    return name


def device_entries(devices, selector_type, include_unknown=False):
    devices=tuple(devices)
    counts_by_id=Counter((d.vid,d.pid) for d in devices)
    entries=[]
    for device in devices:
        not_hub=getattr(device,'device_class',None)!=9
        kind=getattr(device,'device_kind','unknown')
        confidence=getattr(device,'identification_confidence','unknown')
        driver_missing=kind=='android_accessory' and getattr(device,'driver_status','unknown')=='missing'
        eligible=getattr(device,'eligible',False) is True and not_hub and not driver_missing
        identified=not_hub and ((kind=='android_accessory' and confidence in ('usb_descriptor','pnp_topology'))
                             or (kind in ('phone_candidate','portable_candidate') and confidence=='pnp_topology'))
        target=device.vid==0x22d9 and device.pid in (0x2764,0x2765)
        tentative=target and eligible and (device.pid==0x2765 or (kind=='unknown' and confidence=='pnp_topology'))
        ambiguous=target and counts_by_id[(device.vid,device.pid)]>1
        if not identified and not tentative and not include_unknown:continue
        try:physical=selector_type(device.vid,device.pid,device.bus,tuple(device.ports))
        except Exception:physical=None
        selector=physical if eligible and not ambiguous else None
        if physical is None and not include_unknown:continue
        name=clean_name(getattr(device,'display_name','未知设备'))
        if not not_hub:label='USB 集线器（不可连接）'
        elif tentative or (identified and (target or kind!='portable_candidate')):
            label=phone_model(device) or 'Android 手机'
        elif identified:label=name+' · 便携设备候选'
        elif eligible:label=name + ' · 未识别 USB 设备（谨慎）'
        else:label=name + ' · 不可连接'
        tooltip='未取得可连接的物理路径。'
        if physical is not None:
            tooltip=f'USB {physical.vid:04x}:{physical.pid:04x} · 总线 {physical.bus} · 端口 '+'.'.join(map(str,physical.ports))
            tooltip+='；名称只用于显示，连接仍按唯一物理路径核验。'
        if ambiguous:tooltip+='同 ID 设备不唯一，连接已禁用。'
        if driver_missing:tooltip+='AOA数据接口驱动未准备。'
        if selector is None:tooltip+='不可连接。'
        if kind=='portable_candidate':tooltip+='便携设备候选，可能是相机。'
        entries.append(DeviceEntry(label,selector,tooltip,identified and not target and kind!='portable_candidate'))
    return tuple(entries)
