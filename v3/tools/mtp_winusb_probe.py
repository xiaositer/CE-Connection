"""Windows only. Target one present MTP instance. No mode switching."""
import argparse
import ctypes as c
import re
import uuid

CLASSES = (
    "a5dcbf10-6530-11d2-901f-00c04fb951ed",
    "6ac27878-a6fa-4155-ba85-f98f491d4f33",
    "6bdd1fc6-810f-11d0-bec7-08002be2092f",
    "f33fdc04-d1ac-4e8e-9a30-19bbd4b108ae",
)
P, U, S = c.c_void_p, c.c_uint32, c.c_wchar_p


class Setup(c.Structure):
    _pack_ = 1
    _fields_ = [("type", c.c_uint8), ("request", c.c_uint8),
                ("value", c.c_uint16), ("index", c.c_uint16), ("length", c.c_uint16)]


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


def check(code):
    if code:
        raise ValueError(f"CM error {code}")


def validate_instance(instance):
    if not re.fullmatch(r"USB\\VID_22D9&PID_2764\\[A-Z0-9_.&-]+", instance, re.I | re.ASCII):
        raise ValueError("instance mismatch")


def validate(instance, category, service, paths):
    validate_instance(instance)
    alias = "ACPI(_SB_)#ACPI(PC00)#ACPI(XHCI)#ACPI(RHUB)#ACPI(HS01)"
    physical = [path for path in paths if path.upper() != alias]
    if not (category.upper() == "WPD" and service.upper() == "WUDFWPDMTP"
            and len(physical) == 1
            and re.fullmatch(r"PCIROOT\([0-9A-F]+\)(?:#PCI\([0-9A-F]+\))*#USBROOT\(\d+\)#USB\(1\)",
                             physical[0], re.I)):
        raise ValueError("target mismatch")


class Native:
    def __init__(self):
        cm, kernel, usb = (c.WinDLL(name, use_last_error=True, winmode=0x800)
                           for name in ("cfgmgr32.dll", "kernel32.dll", "winusb.dll"))
        self.locate = bind(cm, "CM_Locate_DevNodeW", U, P, S, U)
        self.prop = bind(cm, "CM_Get_DevNode_PropertyW", U, U, P, P, P, P, U)
        self.paths = bind(cm, "CM_Get_Device_Interface_ListW", U, P, S, P, U, U)
        self.open = bind(kernel, "CreateFileW", P, S, U, U, P, U, U, P)
        self.close = bind(kernel, "CloseHandle", U, P)
        self.init = bind(usb, "WinUsb_Initialize", U, P, P)
        self.free = bind(usb, "WinUsb_Free", U, P)
        self.transfer = bind(usb, "WinUsb_ControlTransfer", U, P, Setup, P, U, P, P)

    def path(self, instance, guid):
        dev = U()
        check(self.locate(c.byref(dev), instance, 0))

        def read(pid):
            key = uuid.UUID("a45c254e-df1c-4efd-8020-67d146a850e0").bytes_le + pid.to_bytes(4, "little")
            buf = c.create_unicode_buffer(8192)
            size, kind = U(c.sizeof(buf)), U()
            check(self.prop(dev, key, c.byref(kind), buf, c.byref(size), 0))
            return buf[:].rstrip("\0")

        validate(instance, read(9), read(6), read(37).split("\0"))
        buf = c.create_unicode_buffer(16384)
        check(self.paths(uuid.UUID(guid).bytes_le, instance, buf, len(buf), 0))
        path = buf[:].rstrip("\0")
        if "\0" in path:
            raise ValueError("ambiguous interface")
        return path


def run(api, instance, classes=CLASSES, get_protocol=False):
    validate_instance(instance)
    success = False
    for guid in classes:
        if guid not in CLASSES:
            raise ValueError("unknown class")
        path = api.path(instance, guid)
        if not path:
            print(guid, "absent")
            continue
        handle = api.open(path, 0xc0000000, 3, None, 3, 0x40000000, None)
        if handle in (None, P(-1).value):
            print(guid, "open error", c.get_last_error())
            continue
        try:
            interface = P()
            if not api.init(handle, c.byref(interface)):
                print(guid, "init error", c.get_last_error())
                continue
            try:
                print(guid, "initialized", flush=True)
                success = True
                if get_protocol:
                    data, count = (c.c_ubyte * 2)(), U()
                    if not api.transfer(interface, Setup(0xc0, 51, 0, 0, 2), data, 2,
                                        c.byref(count), None):
                        print(guid, "51 error", c.get_last_error())
                        return False
                    version = int.from_bytes(data, "little")
                    print(guid, "51 bytes", count.value, "valid version",
                          version if count.value == 2 and version in (1, 2) else None)
                    return count.value == 2 and version in (1, 2)
            finally:
                api.free(interface)
        finally:
            api.close(handle)
    return success


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--guid", choices=CLASSES)
    parser.add_argument("--get-protocol", action="store_true")
    args = parser.parse_args()
    try:
        ok = run(Native(), args.instance, [args.guid] if args.guid else CLASSES, args.get_protocol)
    except ValueError as err:
        parser.exit(1, str(err) + "\n")
    raise SystemExit(0 if ok else 1)
