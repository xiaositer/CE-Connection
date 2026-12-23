"""Pure device display policy. Identity remains the core physical selector."""
from dataclasses import dataclass
from collections import Counter
import unicodedata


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
        if target:
            if not not_hub:label='USB 集线器'
            elif device.pid==0x2765:
                label=name if confidence=='pnp_topology' and name!='未知设备' else '待核实手机'
            elif identified and kind=='portable_candidate':label='便携设备候选'
            elif tentative or identified:label='待核实手机候选'
            else:label='未识别 USB 设备（谨慎）'
            if selector is None and not ambiguous:label+='（不可连接）'
        elif not not_hub:label='USB 集线器（不可连接）'
        elif identified:
            label=name
            if kind=='android_accessory':label='Android 配件'
            elif kind=='portable_candidate':label+=' · 便携设备候选'
            if driver_missing:label+='（AOA数据接口驱动未准备）'
            elif selector is None:label+='（数据接口不可用，请核对驱动）'
        elif eligible:label=name + ' · 未识别 USB 设备（谨慎）'
        else:label=name + ' · 不可连接'
        if ambiguous:label+='（同 ID 设备不唯一，连接已禁用）'
        tooltip='未取得可连接的物理路径。'
        if physical is not None:
            tooltip=f'USB {physical.vid:04x}:{physical.pid:04x} · 总线 {physical.bus} · 端口 '+'.'.join(map(str,physical.ports))
            tooltip+='；名称只用于显示，连接仍按唯一物理路径核验。'
        entries.append(DeviceEntry(label,selector,tooltip,identified and not target and kind!='portable_candidate'))
    counts=Counter(entry.label for entry in entries)
    occurrences=Counter()
    result=[]
    for entry in entries:
        label=entry.label
        if counts[label]>1:
            occurrences[label]+=1
            label+=f'（设备 {occurrences[entry.label]}）'
        result.append(DeviceEntry(label,entry.selector,entry.tooltip,entry.trusted))
    return tuple(result)
