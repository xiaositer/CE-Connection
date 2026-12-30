from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import socket
import threading
import time
from ce_connection_v3.aoa.tls import CipherReader, ControlWake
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
        s._send.assert_called_with(15,dict(session_id='test',enabled=True,control_id=1,hid_auto_v=2))
        s._remote_control=True
        s._input_deadline=float('inf')

    def test_motion_burst(self):
        s=self.s
        s.mouse_report(0,0,1)
        with patch('time.perf_counter_ns',return_value=time.perf_counter_ns()):
            for _ in range(1000):s.mouse_report(1,0,1)
        s._control_tick()
        s.keyboard_report(1,(4,))
        s.mouse_report(-3,1,1)
        s.mouse_report(3,1,1)
        s.mouse_report(0,0,1,1)
        s.mouse_report(0,0,0)
        s.mouse_report(1,0,0)
        s._control_tick()
        self.assertEqual([c.args[0] for c in s._hid.mouse.call_args_list],
                         [mouse_bytes(0,0,1)]+[mouse_bytes(127,0,1)]*7+[mouse_bytes(111,0,1),
                         mouse_bytes(-3,1,1),mouse_bytes(3,1,1),mouse_bytes(0,0,1,1),
                         mouse_bytes(0,0),mouse_bytes(1,0)])
        self.assertEqual(s._hid.method_calls[9][0],'keyboard')
        m=s._io_metrics
        self.assertEqual(m['control_wait_count'],15)
        self.assertEqual(m['control_merged'],992)
        self.assertEqual(m['keyboard_wait_count'],1)
        self.assertEqual(m['control_depth_peak'],9)
        self.assertGreaterEqual(m['control_wait_max_ms'],m['keyboard_wait_max_ms'])

    def test_regrant_ignores_old_disable_and_status(self):
        s=self.s
        s.release_inputs()
        s._control_tick()
        self.assertEqual(s.set_control_enabled(True),2)
        s._control_tick()
        s._event('status',state='streaming',user_control_enabled=False,projection_granted=True)
        s._control_state(dict(enabled=True,control_id=2,reason='user'))
        s._control_state(dict(enabled=False,control_id=1,reason='user'))
        self.assertTrue(s._remote_control)
        self.assertEqual(s._io_metrics['control_stale'],1)
        status=s.drain_events()[-1].metadata
        self.assertNotIn('user_control_enabled',status)
        self.assertTrue(status['projection_granted'])
        s._control_state(dict(enabled=False,control_id=2,reason='user'))
        self.assertFalse(s._remote_control)

    def test_release_preempts_pending(self):
        s=self.s
        s.mouse_report(1,1,1)
        s.release_inputs()
        s._control_tick()
        s._hid.mouse.assert_not_called()
        s._hid.disable.assert_called_once()
        self.assertEqual(s.set_control_enabled(True),2)

    def test_receive_wake_preserves_cipher_and_release(self):
        done=threading.Event()
        def read(timeout):
            done.wait(timeout)
            raise socket.timeout()
        reader=CipherReader(Mock(read=read),0)
        self.s._socket=Mock(reader=reader)
        try:
            self.s.mouse_report(3,0)
            with reader.cv:
                reader.queue.append(b'abc')
                reader.used+=3
            self.assertEqual(reader.take(time.monotonic()+1),b'abc')
            with self.assertRaises(socket.timeout) as error:
                reader.take(time.monotonic(),interruptible=False)
            self.assertNotIsInstance(error.exception,ControlWake)
            with self.assertRaises(ControlWake):reader.take(time.monotonic())
            self.s.release_inputs()
            with self.assertRaises(ControlWake):reader.take(time.monotonic())
            self.s._control_tick()
            self.s._hid.mouse.assert_not_called()
        finally:
            reader.close()
            done.set()

    def test_timed_merge_and_send_gaps(self):
        s=self.s
        with patch('time.perf_counter_ns',side_effect=[0,500000,2200000,3000000,3100000,3200000,3300000]):
            for _ in range(3):s.mouse_report(1,0)
            s._control_tick()
        self.assertEqual([c.args[0] for c in s._hid.mouse.call_args_list],
                         [mouse_bytes(2,0),mouse_bytes(1,0)])
        m=s._io_metrics
        self.assertEqual((m['move_sent'],m['move_gap_count'],m['move_gap_total_us']),(2,1,200))
        self.assertEqual((m['control_wait_total_us'],m['control_wait_max_us']),(4000,3000))

    def signal(self,step,seq,nonce=0,**extra):
        data=dict(v=2,id=1,step=step,seq=seq,nonce=nonce,skip=0)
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
                         [mouse_bytes(x,0,b,w) for x,b,w in
                          [(30,0,0),(0,1,0),(0,0,0),(0,1,0),(32,1,0),(0,0,0),(0,0,1)]])
        cancelled=dict(v=2,steps=5,result=2,cause=1,items=[0]*5,ms=[21]*5)
        self.assertEqual(s._auto.summary(cancelled)['hid_steps'],5)
        s._control_state(dict(enabled=False,reason='user',control_id=1,
                              hid_test=dict(v=2,steps=5,result=1,cause=0,items=[0]*5,ms=[21]*5)))
        self.assertEqual(s.drain_events()[-1].metadata['hid_result'],1)
        self.assertFalse(s._remote_control)

    def test_auto_partial_skips_without_clicks(self):
        s=self.s
        nonce=0
        for step in range(5):
            skip=14 if step>=2 else 0
            self.signal(step,2*step+1,nonce,skip=skip)
            nonce=s._auto.nonce
            if not skip:s.confirm_hid_focus(1,step)
            self.signal(step,2*step+2,nonce,skip=skip)
            s._control_tick()
        s._hid.mouse.assert_called_once_with(mouse_bytes(30,0))
        test=dict(v=2,steps=1,result=3,cause=6,items=[0,6,14,14,14],ms=[10,2500,150,150,150])
        for wrong in (dict(items=[0,6,0,14,14],steps=2),dict(items=[0]*5),dict(ms=[True]*5),
                      dict(v=1),dict(steps=5),dict(cause=13),dict(items=[0])):
            self.assertEqual(s._auto.summary(dict(test,**wrong)),{})
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=test))
        out=s.drain_events()[-1].metadata
        self.assertEqual(out['hid_steps'],1)
        self.assertEqual(out['hid_ms'],tuple(test['ms']))
        self.assertEqual(out['hid_items'],tuple(test['items']))

    def test_skip_cannot_change_midstep(self):
        self.signal(0,1)
        self.signal(0,2,self.s._auto.nonce,skip=14)
        self.assertFalse(self.s._remote_control)
        self.s._hid.keyboard.assert_not_called()

    def test_cancel_before_first_pulse(self):
        s=self.s
        test=dict(v=2,steps=0,result=2,cause=2,items=[2,13,13,13,13],ms=[5,0,0,0,0])
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=test))
        self.assertEqual(s.drain_events()[-1].metadata['hid_cause'],2)
        s._hid.keyboard.assert_not_called()

    def test_reject_unbound_completion(self):
        s=self.s
        for test in (dict(v=1,result=1,steps=5),dict(v=2,result=1,steps=5,cause=0,items=[0]*5,ms=[1]*5)):
            s._remote_control=s._control_requested=True
            s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=test))
            self.assertNotIn('hid_result',s.drain_events()[-1].metadata)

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
