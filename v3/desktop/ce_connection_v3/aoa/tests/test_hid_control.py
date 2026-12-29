from pathlib import Path
import unittest
from unittest.mock import Mock
from ce_connection_v3.aoa.session import AoaSession,SessionOptions
from ce_connection_v3.aoa.usb import DeviceSelector
from ce_connection_v3.aoa.hid import mouse_bytes


class ControlQueue(unittest.TestCase):
    def setUp(self):
        self.s=s=AoaSession(SessionOptions(Path('unused'),Path('unused'),DeviceSelector(1,2,1,(1,))))
        s._granted=True
        s._state='streaming'
        s._peer=Mock(session_id='test')
        s._control_caps=['aoa_keyboard','aoa_mouse']
        s._hid=Mock(registered={1,2})
        s._hid.disable.return_value=()
        s._send=Mock()
        self.assertEqual(s.set_control_enabled(True),1)
        s._control_tick()
        s._send.assert_called_with(15,dict(session_id='test',enabled=True,control_id=1))
        s._remote_control=True
        s._input_deadline=float('inf')

    def test_motion_burst(self):
        s=self.s
        s.mouse_report(1,1,1)
        for x in range(2,1002):s.mouse_report(x,1,1)
        s.keyboard_report(1,(4,))
        s.mouse_report(1002,1,1)
        s.mouse_report(1003,1,1,1)
        s.mouse_report(1004,1,0)
        s.mouse_report(1005,1,0)
        s._control_tick()
        self.assertEqual([c.args[0] for c in s._hid.mouse.call_args_list],
                         [mouse_bytes(i,1,int(i<1004),int(i==1003)) for i in (1,1001,1002,1003,1004,1005)])
        self.assertEqual(s._hid.method_calls[2][0],'keyboard')

    def test_release_preempts_pending(self):
        s=self.s
        s.mouse_report(1,1,1)
        s.release_inputs()
        s._control_tick()
        s._hid.mouse.assert_not_called()
        s._hid.disable.assert_called_once()
        self.assertEqual(s.set_control_enabled(True),2)
