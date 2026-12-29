from pathlib import Path
import unittest
from unittest.mock import Mock
from ce_connection_v3.aoa.session import AoaSession,SessionOptions
from ce_connection_v3.aoa.usb import DeviceSelector
from ce_connection_v3.aoa.hid import mouse_bytes, keyboard_bytes


class ControlQueue(unittest.TestCase):
    def setUp(self):
        self.s=s=AoaSession(SessionOptions(Path('unused'),Path('unused'),DeviceSelector(1,2,1,(1,))))
        s._granted=True
        s._stop_requested=False
        s._state='streaming'
        s._peer=Mock(session_id='test')
        s._control_caps=['aoa_keyboard','aoa_mouse']
        s._hid=Mock(registered={1,2})
        s._hid.disable.return_value=()
        s._send=Mock()
        self.assertEqual(s.set_control_enabled(True),1)
        s._control_tick()
        s._send.assert_called_with(15,dict(session_id='test',enabled=True,control_id=1,hid_auto_v=1))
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

    def signal(self,step,seq,nonce=0,**extra):
        data=dict(v=1,id=1,step=step,seq=seq,nonce=nonce)
        data.update(extra)
        self.s._control_state(dict(enabled=True,reason='user',control_id=1,hid_auto=data))

    def test_auto_complete_exact_reports(self):
        s=self.s
        nonce=0
        for step in range(5):
            self.signal(step,4*step+1,nonce)
            self.assertEqual(s.drain_events()[-1].metadata['hid_step'],step)
            s.confirm_hid_focus(1,step)
            self.signal(step,4*step+2,nonce)
            nonce=s._send.call_args.args[1]['hid_auto_nonce']
            self.signal(step,4*step+3,nonce)
            s._control_tick()
            self.signal(step,4*step+4,nonce)
            s._control_tick()
        self.assertEqual([c.args[0] for c in s._hid.keyboard.call_args_list],
                         [keyboard_bytes(2,()),keyboard_bytes(0,())])
        self.assertEqual([c.args[0] for c in s._hid.mouse.call_args_list],
                         [mouse_bytes(x,16384,b,w) for x,b,w in
                          [(13762,0,0),(16384,0,0),(16384,1,0),(16384,0,0),
                           (16384,1,0),(21299,1,0),(21299,0,0),(16384,0,1)]])
        s._control_state(dict(enabled=False,reason='user',control_id=1,
                              hid_test=dict(v=1,steps=5,result=1,cause=0)))
        self.assertEqual(s.drain_events()[-1].metadata['hid_result'],1)
        self.assertFalse(s._remote_control)

    def test_auto_no_focus_no_input(self):
        s=self.s
        self.signal(0,1)
        self.signal(0,2,s._auto.nonce)
        s.confirm_hid_focus(2,0)
        s.confirm_hid_focus(1,1)
        s.mouse_report(1,2)
        s.keyboard_report(1,(4,))
        s._control_tick()
        s._hid.keyboard.assert_not_called()
        s._hid.mouse.assert_not_called()
        s._auto.deadline=0
        s._control_tick()
        self.assertEqual(s.drain_events()[-1].metadata['hid_cause'],4)

    def test_auto_f8_preempts_echo(self):
        s=self.s
        self.signal(0,1)
        s.confirm_hid_focus(1,0)
        self.signal(0,2,s._auto.nonce)
        s.release_inputs()
        s._control_tick()
        s._hid.keyboard.assert_not_called()
        self.assertFalse(s._remote_control)

    def test_auto_replay(self):
        self.signal(0,1)
        self.signal(0,1)
        self.assertFalse(self.s._remote_control)
        self.s._hid.keyboard.assert_not_called()

    def test_auto_skip(self):
        self.signal(0,1)
        self.signal(1,2,self.s._auto.nonce)
        self.assertFalse(self.s._remote_control)
        self.s._hid.mouse.assert_not_called()

    def test_auto_missing_heartbeat(self):
        self.signal(0,1)
        self.s._auto.pulse=0
        self.s._control_tick()
        self.assertEqual(self.s.drain_events()[-1].metadata['hid_cause'],12)

    def test_auto_invalid_success(self):
        self.signal(0,1)
        self.s._control_state(dict(enabled=False,reason='user',control_id=1,
                                  hid_test=dict(v=1,steps=5,result=1,cause=0)))
        self.assertNotEqual(self.s.drain_events()[-1].metadata['hid_result'],1)

    def test_auto_rejects_boolean(self):
        self.signal(0,1,id=True)
        self.assertFalse(self.s._remote_control)

    def test_auto_cannot_grant_control(self):
        self.s._remote_control=False
        self.signal(0,1)
        self.assertFalse(self.s._remote_control)
        self.assertIsNone(self.s._auto)
