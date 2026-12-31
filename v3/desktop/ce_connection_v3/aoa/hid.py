"""AOA2 HID descriptors and bounded reports; used only by the authenticated worker."""
import struct
from ..protocol.wire import NetworkError

KEYBOARD = bytes.fromhex(
    '05010906a101050719e029e715002501750195088102950175088101'
    '95067508150026e7000507190029e78100c0')
# Standard three buttons, five padding bits and signed relative X/Y/wheel.
MOUSE = bytes.fromhex(
    '05010902a1010901a10005091901290315002501950375018102950175058101'
    '05010930093109381581257f750895038106c0c0')


# Digitizers / Touch Screen / Finger. Tip switch, seven padding bits, absolute X/Y.
TOUCH = bytes.fromhex(
    '050d0904a1010922a102094215002501750195018102750795018103'
    '05010930093116000026ff7f751095028102c0c0')


# One contact per serial frame. Contact Count counts records, including lift.
TOUCH_MT = bytes.fromhex(
    '050d0904a1010922a102094215002501750195018102750795018103'
    '0951257f750895018102'  # Contact Identifier
    '05010930093126ff7f751095028102c0'  # absolute X, Y
    '050d09542501750895018102c0')  # Contact Count outside Finger


def touch_bytes(x,y,down):
    if type(down) is not bool or any(type(n) is not int or not 0<=n<=32767 for n in (x,y)):
        raise NetworkError('bad_input')
    return struct.pack('<BHH',int(down),x,y)


def keyboard_bytes(modifiers, keys):
    if (type(modifiers) is not int or not 0<=modifiers<=255 or not isinstance(keys,tuple)
            or len(keys)>6 or any(type(k) is not int or not 4<=k<=231 for k in keys)
            or len(set(keys))!=len(keys)):
        raise NetworkError('bad_input')
    return bytes((modifiers,0,*keys,*([0]*(6-len(keys)))))


def mouse_bytes(x,y,buttons=0,wheel=0):
    if (any(type(v) is not int for v in (x,y,buttons,wheel)) or not 0<=buttons<=7
            or any(not -127<=v<=127 for v in (x,y,wheel))):
        raise NetworkError('bad_input')
    return struct.pack('<Bbbb',buttons,x,y,wheel)


class HidDevices:
    def __init__(self, bulk):
        self.bulk = bulk
        self.registered = set()
        self.mt = False
        self.contact = None

    def enable(self, caps, *, touch=False, mt=False):
        if self.bulk.protocol_version<2:
            raise NetworkError('unsupported')
        try:
            if 3 not in self.registered:
                self.mt = touch and mt
            for hid_id,descriptor in ((1,KEYBOARD),(3,TOUCH_MT if self.mt else TOUCH) if touch else (2,MOUSE)):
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
        if self.bulk.hid_request(57,2,data=data)!=4:
            raise NetworkError('usb_disconnected')

    def touch(self,data):
        if 3 not in self.registered:
            raise NetworkError('control_disabled')
        if self.mt:
            # Fixed ID 0, count 1. Lift at the last delivered position.
            data = data[:1] + b'\x00' + data[1:] + b'\x01' if data[0] else self.contact
            if data is None:
                return
        if data[0]:
            # Keep a release available even when the ACK of the press is lost.
            self.contact=bytes(1)+data[1:]
        elif self.contact is None:
            return
        if self.bulk.hid_request(57,3,data=data)!=len(data):
            raise NetworkError('usb_control')
        if not data[0]:self.contact=None

    def disable(self):
        errors = []
        for hid_id in tuple(self.registered):
            try:
                zero = b'\0'*8 if hid_id==1 else mouse_bytes(0,0)
                if hid_id==3:zero=self.contact
                if zero is not None and self.bulk.hid_request(57,hid_id,data=zero,cleanup=True)!=len(zero):
                    errors.append('hid_release_failed')
            except Exception:
                errors.append('hid_release_failed')
            try:
                if self.bulk.hid_request(55,hid_id,cleanup=True) != 0:
                    errors.append("hid_unregister_failed")
            except Exception:
                errors.append('hid_unregister_failed')
            self.registered.discard(hid_id)
        self.contact=None
        return tuple(errors)
