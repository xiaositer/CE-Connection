"""AOA2 HID descriptors and bounded reports; used only by the authenticated worker."""
import struct
from ..protocol.wire import NetworkError

KEYBOARD = bytes.fromhex(
    '05010906a101050719e029e715002501750195088102950175088101'
    '95067508150026e7000507190029e78100c0')
# Eight buttons, absolute 16-bit X/Y (logical 0..32767), signed relative wheel.
MOUSE = bytes.fromhex(
    '05010902a1010901a10005091901290815002501750195088102'
    '05010930093116000026ff7f75109502810209381581257f750895018106c0c0')


def keyboard_bytes(modifiers, keys):
    if (type(modifiers) is not int or not 0<=modifiers<=255 or not isinstance(keys,tuple)
            or len(keys)>6 or any(type(k) is not int or not 4<=k<=231 for k in keys)
            or len(set(keys))!=len(keys)):
        raise NetworkError('bad_input')
    return bytes((modifiers,0,*keys,*([0]*(6-len(keys)))))


def mouse_bytes(x,y,buttons=0,wheel=0):
    if (any(type(v) is not int for v in (x,y,buttons,wheel)) or not 0<=x<=32767
            or not 0<=y<=32767 or not 0<=buttons<=255 or not -127<=wheel<=127):
        raise NetworkError('bad_input')
    return struct.pack('<BHHb',buttons,x,y,wheel)


class HidDevices:
    def __init__(self, bulk):
        self.bulk = bulk
        self.registered = set()
        self.position = (0,0)

    def enable(self, caps):
        if self.bulk.protocol_version<2:
            raise NetworkError('unsupported')
        try:
            for hid_id,descriptor in ((1,KEYBOARD),(2,MOUSE)):
                if ('aoa_keyboard' if hid_id==1 else 'aoa_mouse') not in caps:
                    continue
                if hid_id in self.registered:
                    continue
                result = self.bulk.hid_request(54,hid_id,len(descriptor))
                self.registered.add(hid_id)
                if result != 0:
                    raise NetworkError("usb_descriptor")
                if self.bulk.hid_request(56,hid_id,0,descriptor)!=len(descriptor):
                    raise NetworkError('usb_descriptor')
        except Exception:
            if self.disable():
                raise NetworkError('hid_release_failed') from None
            raise

    def keyboard(self, data):
        if 1 not in self.registered:
            raise NetworkError('control_disabled')
        if self.bulk.hid_request(57,1,data=data)!=8:
            raise NetworkError('usb_disconnected')

    def mouse(self, data):
        if 2 not in self.registered:
            raise NetworkError('control_disabled')
        if self.bulk.hid_request(57,2,data=data)!=6:
            raise NetworkError('usb_disconnected')
        self.position = struct.unpack('<BHHb',data)[1:3]

    def disable(self):
        errors = []
        for hid_id in tuple(self.registered):
            try:
                zero = b'\0'*8 if hid_id==1 else mouse_bytes(*self.position)
                if self.bulk.hid_request(57,hid_id,data=zero,cleanup=True)!=len(zero):
                    errors.append('hid_release_failed')
            except Exception:
                errors.append('hid_release_failed')
            try:
                if self.bulk.hid_request(55,hid_id,cleanup=True) != 0:
                    errors.append("hid_unregister_failed")
            except Exception:
                errors.append('hid_unregister_failed')
            self.registered.discard(hid_id)
        return tuple(errors)
