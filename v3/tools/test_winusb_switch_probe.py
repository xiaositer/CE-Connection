import unittest
from unittest.mock import Mock, patch

import winusb_switch_probe as probe


class SwitchTest(unittest.TestCase):
    def setUp(self):
        self.device = Mock(serial_number="s", bus=1, port_numbers=(1,),
                           bDeviceClass=0, idVendor=0x18d1, idProduct=0x2d00)

    def simulate(self, request, code):
        def transfer(direction, req, value, index, data, timeout):
            if req == request:
                raise probe.USBError("simulated", code)
            return b"\x02\0" if req == 51 else len(data)
        self.device.ctrl_transfer.side_effect = transfer
        return probe.handshake(self.device, "s", True)

    def test_hub(self):
        self.device.bDeviceClass = 9
        with self.assertRaises(ValueError):
            probe.select([self.device], probe.AOA)

    def test_no_retry(self):
        lost = self.simulate(53, -4)
        self.assertIsInstance(lost, probe.USBError)
        probe.confirm(lambda: [self.device], probe.time.monotonic()+10, lost)
        self.assertEqual([c.args[1] for c in self.device.ctrl_transfer.call_args_list],
                         [51] + [52]*6 + [53])

    def test_deadline(self):
        lost = self.simulate(53, -4)
        with patch.object(probe.time, "monotonic", return_value=10):
            with self.assertRaises(probe.USBError) as result:
                probe.confirm(lambda: [], 10, lost)
        self.assertIs(result.exception, lost)

    def test_other_errors(self):
        for req, code in [(51, -4), (52, -4), (53, -3), (53, -7)]:
            with self.assertRaises(probe.USBError):
                self.simulate(req, code)
