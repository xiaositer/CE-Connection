"""Bounded, cached Windows present-PnP display hints; never opens a USB device."""
from collections import Counter
from dataclasses import replace
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

_lock = threading.Lock()
_rows = ()
_due = 0.0
_running = False
_ready = threading.Event()
_status = 'unavailable'


def clean_name(value):
    if not isinstance(value,str):
        return ''
    value = ''.join(c for c in value[:512] if not unicodedata.category(c).startswith('C'))
    return ' '.join(value.split())[:80]


def _reader_python():
    # GUI runs pythonw, whose stdout can be None. Use its same-environment
    # console sibling with CREATE_NO_WINDOW, never a global Python fallback.
    executable=Path(sys.executable)
    if executable.name.lower()=='pythonw.exe':
        executable=executable.with_name('python.exe')
        if not executable.is_file():
            raise OSError('pnp_reader_unavailable')
    return str(executable)


def _collect():
    # One isolated native snapshot, not one PowerShell/CIM request per device.
    proc = subprocess.run([_reader_python(),os.path.abspath(__file__),'--pnp-snapshot'],
                          capture_output=True,timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode or len(proc.stdout)>2*1024*1024:
        return ()
    values = json.loads(proc.stdout.decode('utf-8-sig'))
    if not isinstance(values,list) or len(values)>1024:
        return ()
    return tuple(r for r in values if isinstance(r,dict))


def _native_snapshot():
    """Read the present device information set only; no USB handle or mutation APIs."""
    import ctypes as C
    from ctypes import wintypes as W
    import uuid
    class Guid(C.Structure):
        _fields_=[('raw',C.c_ubyte*16)]
    class Device(C.Structure):
        _fields_=[('size',W.DWORD),('guid',Guid),('devinst',W.DWORD),('reserved',C.c_size_t)]
    class Key(C.Structure):
        _fields_=[('guid',Guid),('pid',W.DWORD)]
    api=C.WinDLL('setupapi',use_last_error=True)
    api.SetupDiGetClassDevsW.argtypes=[C.c_void_p,W.LPCWSTR,W.HWND,W.DWORD]
    api.SetupDiGetClassDevsW.restype=C.c_void_p
    api.SetupDiEnumDeviceInfo.argtypes=[C.c_void_p,W.DWORD,C.POINTER(Device)]
    api.SetupDiEnumDeviceInfo.restype=W.BOOL
    api.SetupDiGetDeviceInstanceIdW.argtypes=[C.c_void_p,C.POINTER(Device),W.LPWSTR,W.DWORD,C.POINTER(W.DWORD)]
    api.SetupDiGetDeviceInstanceIdW.restype=W.BOOL
    api.SetupDiGetDevicePropertyW.argtypes=[C.c_void_p,C.POINTER(Device),C.POINTER(Key),C.POINTER(W.DWORD),C.c_void_p,W.DWORD,C.POINTER(W.DWORD),W.DWORD]
    api.SetupDiGetDevicePropertyW.restype=W.BOOL
    api.SetupDiDestroyDeviceInfoList.argtypes=[C.c_void_p]
    api.SetupDiDestroyDeviceInfoList.restype=W.BOOL
    common='a45c254e-df1c-4efd-8020-67d146a850e0'
    relation='4340a6c5-93fa-4706-972c-7b648008a5a7'
    handle=api.SetupDiGetClassDevsW(None,None,None,6)  # DIGCF_PRESENT|ALLCLASSES
    if handle in (None,C.c_void_p(-1).value):
        raise OSError('pnp_snapshot_unavailable')
    def prop(dev,pid,guid=common):
        key=Key(Guid((C.c_ubyte*16).from_buffer_copy(uuid.UUID(guid).bytes_le)),pid)
        kind,needed=W.DWORD(),W.DWORD()
        buffer=C.create_string_buffer(8192)
        if not api.SetupDiGetDevicePropertyW(handle,C.byref(dev),C.byref(key),C.byref(kind),buffer,len(buffer),C.byref(needed),0):
            return None
        if needed.value>len(buffer):
            return None
        raw=buffer.raw[:needed.value]
        if kind.value==7 and len(raw)==4:
            return int.from_bytes(raw,'little')
        if kind.value in (18,0x2012):
            text=raw.decode('utf-16-le').rstrip('\0')
            return text.split('\0')[:4] if kind.value==0x2012 else text[:4096]
        return None
    rows=[]
    try:
        for index in range(4096):
            dev=Device();dev.size=C.sizeof(dev)
            if not api.SetupDiEnumDeviceInfo(handle,index,C.byref(dev)):
                if C.get_last_error()!=259:
                    raise OSError('pnp_snapshot_unavailable')
                return rows
            identity=C.create_unicode_buffer(4096)
            if not api.SetupDiGetDeviceInstanceIdW(handle,C.byref(dev),identity,len(identity),None):
                continue
            instance=identity.value
            category=prop(dev,9)
            if not instance.upper().startswith('USB\\') and category!='WPD':
                continue
            rows.append(dict(instance=instance,name=prop(dev,14) or prop(dev,2),**{'class':category},
                             parent=prop(dev,8,relation),hardware=prop(dev,3) or [],paths=prop(dev,37) or [],
                             problem=prop(dev,3,relation),service=prop(dev,6),
                             inf=prop(dev,5,'a8b865dd-2e3d-4094-ad97-e593a70c75d6')))
            if len(rows)>1024:
                raise OSError('pnp_snapshot_limit')
        raise OSError('pnp_snapshot_limit')
    finally:
        api.SetupDiDestroyDeviceInfoList(handle)


def _refresh(ready):
    global _rows,_due,_running,_status
    try:
        values = _collect()
    except Exception:
        values = ()
    finally:
        with _lock:
            if ready is not _ready:
                ready.set()
                return
            _rows = values
            _due = time.monotonic()+30
            _running = False
            _status = 'ready' if values else 'unavailable'
            ready.set()


def _start_locked(name):
    """A distinct completion event identifies the owner of each snapshot."""
    global _ready, _running, _status, _due, _rows
    _ready.set()
    _ready = threading.Event()
    _rows, _due = (), 0
    _running, _status = True, 'pending'
    threading.Thread(target=_refresh,args=(_ready,),daemon=True,name=name).start()
    return _ready


def _discard_locked(ready):
    global _ready, _running, _status, _due, _rows
    if ready is _ready:
        _running, _status = False, 'unavailable'
        _due, _rows = 0, ()
        _ready = threading.Event()
        ready.set()


def _snapshot():
    global _running,_status
    if os.name!='nt':
        return ()
    with _lock:
        if time.monotonic()>=_due and not _running:
            _start_locked('ce-v3-pnp-display')
        return _rows if time.monotonic()<_due else ()


def fresh_accessory_hints(devices, cancel):
    """Wait for a post-switch snapshot only, never reuse a prior OEM result."""
    if os.name != 'nt' or cancel.is_set():
        return ()
    deadline = time.monotonic() + 2
    ready = threading.Event()
    rows = ()
    def read_accessory():
        nonlocal rows
        try:
            if not cancel.is_set():
                rows = _collect()
        except Exception:
            rows = ()
        finally:
            ready.set()
    threading.Thread(target=read_accessory,daemon=True,name='ce-v3-pnp-switch').start()
    while not cancel.is_set() and time.monotonic() < deadline:
        if ready.wait(.05):
            if cancel.is_set() or time.monotonic()>=deadline:
                return ()
            return match_hints(devices, rows)
    return ()


def _signature(row):
    instance = row.get('instance','')
    if not isinstance(instance,str) or not instance.upper().startswith('USB\\') or '&MI_' in instance.upper():
        return None
    match = re.match(r'USB\\VID_([0-9A-F]{4})&PID_([0-9A-F]{4})(?:[&\\])',instance.upper())
    paths = row.get('paths',[])
    if not match or not isinstance(paths,list):
        return None
    chains = set()
    for path in paths:
        if isinstance(path,str) and 'USBROOT(' in path.upper():
            ports=tuple(int(p) for p in re.findall(r'#USB\((\d+)\)',path.upper()))
            if ports and all(1<=p<=255 for p in ports):
                chains.add(ports)
    if len(chains)!=1:
        return None
    return int(match[1],16),int(match[2],16),next(iter(chains))


def match_hints(devices, rows):
    """Only a unique bijection of descriptor VID/PID/port-chain may yield a name."""
    groups = {}
    valid = [r for r in rows if isinstance(r,dict) and isinstance(r.get('instance'),str)]
    by_id={r['instance'].upper():r for r in valid}
    for row in valid:
        signature=_signature(row)
        if signature:
            groups.setdefault(signature,[]).append(row)
    counts=Counter((d.vid,d.pid,d.ports) for d in devices)
    output=[]
    for d in devices:
        accessory=d.vid==0x18d1 and d.pid in (0x2d00,0x2d01)
        if accessory:
            d=replace(d,display_name='Android Accessory',device_kind='android_accessory',identification_confidence='usb_descriptor')
        key=(d.vid,d.pid,d.ports)
        roots=groups.get(key,[])
        if counts[key]!=1 or len(roots)!=1 or d.bus is None or not d.ports:
            output.append(d)
            continue
        root=roots[0]
        if accessory:
            # Non-composite 2d00 exposes the data driver on the root itself.
            if d.pid==0x2d00 and not any(
                    isinstance(r.get('parent'),str) and r['parent'].upper()==root['instance'].upper()
                    and '&MI_' in r['instance'].upper() for r in valid):
                problem,service,inf=root.get('problem'),root.get('service'),root.get('inf')
                if type(problem) is int and problem==28 and not service and not inf:
                    driver='missing'
                elif (type(problem) is int and problem==0 and isinstance(service,str)
                      and service.upper()=='WINUSB' and isinstance(inf,str) and inf.strip()):
                    driver='bound'
                else:
                    driver='unknown'
                output.append(replace(d,identification_confidence='pnp_topology',driver_status=driver))
                continue
            # Composite data path is MI_00 only.
            data_rows=[r for r in valid if isinstance(r.get('parent'),str)
                       and r['parent'].upper()==root['instance'].upper()
                       and re.search(r'&MI_00(?:\\|&)',r['instance'].upper())]
            if len(data_rows)==1:
                data=data_rows[0]
                driver='missing' if type(data.get('problem')) is int and data['problem']==28 and not data.get('inf') and not data.get('service') else 'bound' if type(data.get('problem')) is int and data['problem']==0 and data.get('inf') and data.get('service') else 'unknown'
                d=replace(d,display_name=clean_name(data.get('name')) or 'Android Accessory',
                          identification_confidence='pnp_topology',driver_status=driver)
            output.append(d)
            continue
        candidates=[]
        if root.get('class')=='WPD':
            candidates.append((True,clean_name(root.get('name'))))
        for child in valid:
            current=child
            for _ in range(8):
                parent=current.get('parent','')
                if not isinstance(parent,str):
                    break
                if parent.upper()==root['instance'].upper():
                    name=clean_name(child.get('name'))
                    if child.get('class')=='WPD' or re.search(r'\bandroid\b',name,re.I):
                        candidates.append((child.get('class')=='WPD',name))
                    break
                current=by_id.get(parent.upper())
                if current is None:
                    break
        names=sorted(candidates,reverse=True)
        preferred={n for wpd,n in names if n and (wpd or not any(w for w,_ in names))}
        name=next(iter(preferred)) if len(preferred)==1 else clean_name(root.get('name'))
        output.append(replace(d,display_name=name or '未知设备',device_kind='portable_candidate' if any(w for w,_ in candidates) else 'phone_candidate' if candidates else 'unknown',
                              identification_confidence='pnp_topology'))
    return tuple(output)


def metadata_status():
    """In-memory status only; no discovery/subprocess is triggered."""
    with _lock:
        return _status


def enrich_devices(devices, wait=False):
    if wait and os.name=='nt':
        with _lock:
            ready = _start_locked('ce-v3-pnp-display')
        completed = ready.wait(8)
        with _lock:
            if not completed:
                _discard_locked(ready)
            rows = _rows if completed and ready is _ready and time.monotonic()<_due else ()
    else:
        rows=_snapshot()
    return match_hints(devices,rows)


if __name__=='__main__' and sys.argv[1:]==['--pnp-snapshot']:
    sys.stdout.buffer.write(json.dumps(_native_snapshot(),ensure_ascii=False,separators=(',',':')).encode('utf-8'))
