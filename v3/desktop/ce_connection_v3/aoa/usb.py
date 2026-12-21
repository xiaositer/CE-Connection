"""Explicit-device PyUSB AOA bulk transport. No driver installation or discovery on import."""
from dataclasses import dataclass
import errno
import hashlib
import socket
import threading
import time

from ..protocol.wire import NetworkError


@dataclass(frozen=True)
class DeviceSelector:
    vid: int
    pid: int
    bus: int
    ports: tuple[int, ...]

    def __post_init__(self):
        if (any(type(v) is not int for v in (self.vid,self.pid,self.bus))
                or not 0 <= self.vid <= 65535 or not 0 <= self.pid <= 65535
                or self.bus < 0 or not isinstance(self.ports,tuple) or not self.ports
                or any(type(p) is not int or not 1 <= p <= 255 for p in self.ports)):
            raise NetworkError('usb_topology')


@dataclass(frozen=True, repr=False)
class AccessoryIdentity:
    selector: DeviceSelector
    address: int
    digest: bytes
    protocol_version: int

    @classmethod
    def read(cls, device, channel, protocol_version):
        try:
            serial, address = device.serial_number, device.address
            if (type(serial) is not str or not serial.strip() or len(serial)>255
                    or type(address) is not int or address <= 0):
                return None
            selector = DeviceSelector(device.idVendor, device.idProduct, device.bus, tuple(device.port_numbers))
            digest = hashlib.sha256(channel.encode('ascii') + serial.encode('utf-8')).digest()
            return cls(selector, address, digest, protocol_version)
        except Exception:
            return None


@dataclass(frozen=True)
class DeviceInfo:
    vid: int
    pid: int
    bus: int | None
    ports: tuple[int, ...]
    device_class: int
    eligible: bool
    eligibility_reason: str
    display_name: str = '未知设备'
    device_kind: str = 'unknown'
    identification_confidence: str = 'unknown'
    driver_status: str = 'unknown'


def descriptor_eligibility(device_class):
    if type(device_class) is not int or not 0<=device_class<=255:
        return False,'usb_descriptor'
    if device_class==9:
        return False,'usb_hub'
    return True,'protocol_probe_required'


def _library():
    try:
        import usb.core
        import usb.util
        return usb.core,usb.util
    except ImportError:
        raise NetworkError('usb_unavailable') from None


def enumerate_devices(*, wait_for_metadata=False):
    core,_ = _library()
    try:
        devices = tuple(DeviceInfo(d.idVendor,d.idProduct,d.bus,tuple(d.port_numbers or ()),
                                d.bDeviceClass,*descriptor_eligibility(d.bDeviceClass))
                     for d in core.find(find_all=True) if d.bDeviceClass!=9)
        from .metadata import enrich_devices
        try:
            return enrich_devices(devices,wait=wait_for_metadata)
        except Exception:
            return devices
    except Exception:
        raise NetworkError('usb_unavailable') from None


class IoStats:
    def __init__(self):
        self.state = ('idle', 0, 0, None, None)

    def measure(self, call, *args):
        _, last, peak, ok, _ = self.state
        start = time.monotonic_ns()
        self.state = ('busy', last, peak, ok, start)
        status = 'error'
        try:
            result = call(*args)
            status = 'empty' if result == b'' else 'ok'
            return result
        except socket.timeout:
            status = 'poll'
            raise
        except NetworkError as exc:
            if str(exc) == 'usb_timeout':
                status = 'timeout'
            raise
        finally:
            end = time.monotonic_ns()
            last = (end-start)//1000
            self.state = (status, last, max(last, peak), end if status == 'ok' else ok, None)

    def snapshot(self, prefix):
        status, last, peak, ok, start = self.state
        now = time.monotonic_ns()
        fields = dict(status=status, last_us=last, peak_us=peak,
                      busy_ms=0 if start is None else (now-start)//1000000)
        if ok is not None:
            fields['ok_age_ms'] = (now-ok)//1000000
        return {prefix+k:v for k,v in fields.items()}


class BulkTransport:
    def __init__(self, selector, cancel):
        self.reads, self.writes = IoStats(), IoStats()
        self.selector,self.cancel = selector,cancel
        self.core,self.util = _library()
        self.device = None
        self.claimed = False
        self.protocol_version = 0

    def _find(self, accessory=False):
        try:
            inventory = tuple(self.core.find(find_all=True))
            if accessory:
                self._accessories = tuple(
                    DeviceInfo(d.idVendor,d.idProduct,d.bus,tuple(d.port_numbers or ()),
                               d.bDeviceClass,*descriptor_eligibility(d.bDeviceClass))
                    for d in inventory if d.idVendor==0x18d1 and d.idProduct in (0x2d00,0x2d01))
            devices = [d for d in inventory
                       if d.bus == self.selector.bus and tuple(d.port_numbers or ()) == self.selector.ports
                       and ((d.idVendor == 0x18d1 and d.idProduct in (0x2d00,0x2d01)) if accessory
                            else (d.idVendor == self.selector.vid and d.idProduct == self.selector.pid))]
        except Exception:
            raise NetworkError('usb_unavailable') from None
        if len(devices)>1:
            raise NetworkError('usb_ambiguous')
        return devices[0] if devices else None

    def _ctrl(self, direction, request, value=0, index=0, data=None, allow_cancel=False):
        if self.cancel.is_set() and not allow_cancel:
            raise NetworkError('usb_cancelled')
        try:
            return self.device.ctrl_transfer(direction,request,value,index,data,timeout=100)
        except self.core.USBTimeoutError:
            raise NetworkError('usb_timeout') from None
        except self.core.USBError as exc:
            backend = getattr(exc,'backend_error_code',None)
            if backend == -4 or exc.errno == errno.ENODEV:
                raise NetworkError('usb_disconnected') from None
            if backend == -3 or exc.errno in (errno.EPERM,errno.EACCES):
                raise NetworkError('usb_permission') from None
            raise NetworkError('usb_control') from None

    def open(self, channel_id, expected=None):
        self.accessory_identity = None
        self.device = self._find()
        if self.device is None:
            raise NetworkError('usb_replug_required' if expected is not None else 'usb_disconnected')
        eligible,reason = descriptor_eligibility(self.device.bDeviceClass)
        if not eligible:
            raise NetworkError(reason)
        already_accessory = self.device.idVendor==0x18d1 and self.device.idProduct in (0x2d00,0x2d01)
        if already_accessory or expected is not None:
            if (not already_accessory or not isinstance(expected, AccessoryIdentity)
                    or expected.selector != self.selector
                    or expected.protocol_version not in (1,2)
                    or AccessoryIdentity.read(self.device, channel_id, expected.protocol_version) != expected):
                raise NetworkError('usb_replug_required')
            self.protocol_version = expected.protocol_version
        else:
            data = self._ctrl(0xc0,51,data=2)
            if len(data)!=2 or int.from_bytes(bytes(data),'little') not in (1,2):
                raise NetworkError('unsupported')
            self.protocol_version = int.from_bytes(bytes(data),'little')
            strings = ('CE-Connection','CE-Connection-v3','AOA screen sharing','3.0','',channel_id)
            for index,value in enumerate(strings):
                data = value.encode('utf-8')+b'\0'
                if len(data)>256 or self._ctrl(0x40,52,index=index,data=data)!=len(data):
                    raise NetworkError('usb_descriptor')
            lost_handle = False
            try:
                self._ctrl(0x40,53,data=b'')
            except NetworkError as exc:
                if str(exc) != 'usb_disconnected':
                    raise
                lost_handle = True
            old, self.device = self.device, None
            try:
                self.util.dispose_resources(old)
            except self.core.USBError as exc:
                if getattr(exc,'backend_error_code',None) != -4 and exc.errno != errno.ENODEV:
                    raise NetworkError('usb_control') from None
                lost_handle = True
            deadline = time.monotonic()+10
            while not self.cancel.is_set() and time.monotonic()<deadline:
                self.device = self._find(accessory=True)
                if self.device is not None:
                    break
                self.cancel.wait(.1)
            if self.device is None:
                if self.cancel.is_set():
                    raise NetworkError('usb_cancelled')
                raise NetworkError('usb_disconnected' if lost_handle else 'usb_timeout')
            eligible, reason = descriptor_eligibility(self.device.bDeviceClass)
            if not eligible:
                raise NetworkError(reason)
            from .metadata import fresh_accessory_hints
            hints = fresh_accessory_hints(self._accessories, self.cancel)
            if self.cancel.is_set():
                raise NetworkError('usb_cancelled')
            if any(d.bus == self.selector.bus and d.ports == self.selector.ports
                   and d.driver_status == 'missing' for d in hints):
                raise NetworkError('usb_driver_missing')
        try:
            configuration = self.device.get_active_configuration()
            interface = configuration[(0,0)]
            if (interface.bInterfaceClass,interface.bInterfaceSubClass,interface.bInterfaceProtocol)!=(255,255,0):
                raise NetworkError('usb_descriptor')
            endpoints = list(interface)
            inputs = [e.bEndpointAddress for e in endpoints if e.bmAttributes & 3 == 2 and e.bEndpointAddress & 0x80]
            outputs = [e.bEndpointAddress for e in endpoints if e.bmAttributes & 3 == 2 and not e.bEndpointAddress & 0x80]
            if len(endpoints)!=2 or len(inputs)!=1 or len(outputs)!=1:
                raise NetworkError('usb_descriptor')
            self.util.claim_interface(self.device,0)
            self.claimed = True
            alt = self._ctrl(0x81,10,data=1)
            if bytes(alt)!=b'\0':
                raise NetworkError('usb_descriptor')
            self.ep_in,self.ep_out = inputs[0],outputs[0]
            self.accessory_identity = AccessoryIdentity.read(self.device, channel_id, self.protocol_version)
            return self
        except NetworkError:
            raise
        except Exception:
            raise NetworkError('usb_permission') from None

    def read(self, size=16384, timeout=.1):
        return self.reads.measure(self._read, size, timeout)

    def _read(self, size, timeout):
        if self.cancel.is_set() or self.device is None:
            raise NetworkError('usb_cancelled')
        try:
            return bytes(self.device.read(self.ep_in,min(size,16384),timeout=max(1,min(100,int(timeout*1000)))))
        except self.core.USBTimeoutError:
            raise socket.timeout() from None
        except self.core.USBError:
            raise NetworkError('usb_disconnected') from None

    def write(self, data, deadline):
        return self.writes.measure(self._write, data, deadline)

    def _write(self, data, deadline):
        offset = 0
        deadline = min(deadline, time.monotonic()+2)
        while offset<len(data):
            if self.cancel.is_set():
                raise NetworkError('usb_cancelled')
            # Unlike a read poll, an OUT timeout cannot safely be retried.
            # Never pass 0 to libusb: that means an unbounded wait.
            remaining_ms = int((deadline-time.monotonic())*1000)
            if remaining_ms < 1:
                raise NetworkError('usb_timeout')
            chunk = data[offset:offset+16384]
            try:
                n = self.device.write(self.ep_out,chunk,timeout=remaining_ms)
            except self.core.USBTimeoutError:
                # PyUSB does not expose a reliable partial transferred count here.
                # Replaying the slice could duplicate TLS ciphertext. Fail closed.
                raise NetworkError('usb_timeout') from None
            except self.core.USBError:
                raise NetworkError('usb_disconnected') from None
            if type(n) is not int or not 0 < n <= len(chunk):
                raise NetworkError('usb_disconnected')
            if time.monotonic() >= deadline:
                raise NetworkError('usb_timeout')
            offset += n

    def hid_request(self, request, hid_id, value=0, data=b'',cleanup=False):
        return self._ctrl(0x40,request,value=hid_id,index=value,data=data,allow_cancel=cleanup)

    def close(self):
        if self.device is not None:
            try:
                if self.claimed:
                    self.util.release_interface(self.device,0)
            finally:
                self.util.dispose_resources(self.device)
                self.device = None
                self.claimed = False
