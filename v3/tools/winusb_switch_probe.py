"""One-shot diagnostic for the temporary OnePlus WinUSB binding."""
import argparse
import errno
from usb.core import USBError
import json
from pathlib import Path
import subprocess
import time
import uuid

OEM = (0x22D9, 0x2764)
AOA = (0x18D1, 0x2D00)
PORT = "PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(1)"
PNP = r"""
$ErrorActionPreference='Stop'
$d=@(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\VID_22D9&PID_2764*' })
if ($d.Count -ne 1) {throw 'ambiguous'}
$p=Get-PnpDeviceProperty -InstanceId $d[0].InstanceId
@{id=$d[0].InstanceId; status=$d[0].Status
 service=($p | Where-Object KeyName -eq DEVPKEY_Device_Service).Data
 paths=@(($p | Where-Object KeyName -eq DEVPKEY_Device_LocationPaths).Data)
} | ConvertTo-Json -Compress
"""


def verify(p, serial):
    expected = "USB\\VID_22D9&PID_2764\\" + serial.upper()
    if (not serial or p["id"].upper() != expected or p["status"] != "OK"
            or p["service"].upper() != "WINUSB"
            or [s.upper() for s in p["paths"] if not s.upper().startswith("ACPI(")] != [PORT]):
        raise ValueError("PnP mismatch")


def select(devices, target):
    matches = [d for d in devices if (d.idVendor, d.idProduct) == target]
    if len(matches) != 1 or matches[0].bus != 1 or tuple(matches[0].port_numbers or ()) != (1,):
        raise ValueError("USB target absent, ambiguous or wrong port")
    if matches[0].bDeviceClass == 9:
        raise ValueError("USB hub")
    return matches[0]


def handshake(d, serial, switch):
    if d.serial_number.upper() != serial.upper():
        raise ValueError("serial mismatch")
    data = bytes(d.ctrl_transfer(0xc0, 51, 0, 0, 2, timeout=100))
    if data not in (b"\x01\0", b"\x02\0"):
        raise ValueError("invalid protocol")
    print("51 protocol", data[0], flush=True)
    if not switch:
        return
    for i, value in enumerate(("CE-Connection", "CE-Connection-v3", "AOA screen sharing",
                               "3.0", "", str(uuid.uuid4()))):
        payload = value.encode() + b"\0"
        if d.ctrl_transfer(0x40, 52, 0, i, payload, timeout=100) != len(payload):
            raise ValueError(f"52 short write at {i}")
        print("52 complete", i, flush=True)
    print("sending 53", flush=True)
    try:
        result = d.ctrl_transfer(0x40, 53, 0, 0, b"", timeout=100)
    except USBError as exc:
        if not no_device(exc):
            raise
        print("53 NO_DEVICE, checking re-enumeration", flush=True)
        return exc
    if result != 0:
        raise ValueError("53 unexpected result")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--switch", action="store_true")
    args = parser.parse_args()
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PNP],
                            capture_output=True, check=True, timeout=30)
    verify(json.loads(result.stdout), args.serial)
    import usb.backend.libusb1
    import usb.core
    import usb.util
    dll = Path(__file__).resolve().parents[1] / ".runtime/libusb/libusb-1.0.dll"
    backend = usb.backend.libusb1.get_backend(find_library=lambda _: str(dll.resolve(strict=True)))
    if backend is None:
        raise RuntimeError("local libusb unavailable")

    def inventory():
        return list(usb.core.find(find_all=True, backend=backend))

    before = inventory()
    if any((d.idVendor, d.idProduct) == AOA for d in before):
        raise ValueError("existing accessory")
    device = select(before, OEM)
    lost = None
    completed = False
    try:
        lost = handshake(device, args.serial, args.switch)
        completed = args.switch
        deadline = time.monotonic() + 10
    finally:
        try:
            usb.util.dispose_resources(device)
        except USBError as exc:
            if not completed or not no_device(exc):
                raise
            lost = lost or exc
    if args.switch:
        confirm(inventory, deadline, lost)


def no_device(exc):
    return exc.backend_error_code == -4 or (
        exc.backend_error_code is None and exc.errno == errno.ENODEV)


def confirm(inventory, deadline, lost):
    while time.monotonic() < deadline:
        after = inventory()
        if any((d.idVendor, d.idProduct) == AOA for d in after):
            select(after, AOA)
            print("18d1:2d00 bus 1 ports (1,)")
            return
        time.sleep(.2)
    if lost is not None:
        raise lost
    raise TimeoutError("unconfirmed re-enumeration")


if __name__ == "__main__":
    main()
