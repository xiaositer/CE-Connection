import unittest
from unittest.mock import Mock
import mtp_winusb_probe as p

ID = r"USB\VID_22D9&PID_2764\TEST"


class Tests(unittest.TestCase):
    def test_target(self):
        base = "PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(1)"
        p.validate(ID, "WPD", "WUDFWpdMtp", [base])
        for path in (base + "#USB(1)", base[:-2] + "2)", ""):
            with self.assertRaises(ValueError):
                p.validate(ID, "WPD", "WUDFWpdMtp", [path])
        with self.assertRaises(ValueError):
            p.run(Mock(), ID.replace("2764", "2765"))

    def test_default(self):
        api = Mock()
        self.assertTrue(p.run(api, ID))
        self.assertEqual(api.free.call_count, 4)
        self.assertEqual(api.close.call_count, 4)
        api.transfer.assert_not_called()

    def test_read(self):
        api = Mock()
        def send(interface, setup, data, length, count, overlap):
            self.assertEqual(bytes(setup), bytes.fromhex("c033000000000200"))
            data[0] = 2
            count._obj.value = 2
            return True
        api.transfer.side_effect = send
        self.assertTrue(p.run(api, ID, get_protocol=True))
        api.transfer.assert_called_once()
        api.free.assert_called_once()
        api.close.assert_called_once()

    def test_failed_init(self):
        api = Mock()
        api.init.return_value = False
        self.assertFalse(p.run(api, ID, get_protocol=True))
        api.transfer.assert_not_called()
        api.free.assert_not_called()
        self.assertEqual(api.close.call_count, 4)

    def test_acpi_alias_requires_one_real_usb_path(self):
        alias = "ACPI(_SB_)#ACPI(PC00)#ACPI(XHCI)#ACPI(RHUB)#ACPI(HS01)"
        base = "PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(1)"
        p.validate(ID, "WPD", "WUDFWpdMtp", [base, alias])
        for paths in ([alias], [base, base], [base, base.replace("1400", "1500")],
                      [base, alias.replace("HS01", "HS02")], [base, base[:-2] + "2)"]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                p.validate(ID, "WPD", "WUDFWpdMtp", paths)
