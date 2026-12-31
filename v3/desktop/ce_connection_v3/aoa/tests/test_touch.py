"""Offline digitizer transport and challenge tests."""
import struct
import unittest
from unittest.mock import Mock, patch
from ce_connection_v3.aoa.touch_diagnostics import PHONE_LIMITS
from ce_connection_v3.aoa.tests import test_hid_control
from ce_connection_v3.aoa.hid import HidDevices, NetworkError, TOUCH, TOUCH_MT, touch_bytes


class Touch(unittest.TestCase):
    def setUp(self):
        fixture=test_hid_control.ControlQueue()
        fixture.setUp()
        self.s=s=fixture.s
        s.release_inputs()
        s._control_tick()
        s.drain_events()
        self.bulk=Mock(protocol_version=2)
        self.bulk.hid_request.side_effect=lambda request,hid,index=0,data=b'',**kw:len(data)
        s._hid=HidDevices(self.bulk)
        self.assertEqual(s.set_control_enabled(True,touch=True),2)
        s._control_tick()
        self.assertEqual(s._send.call_args.args[1]['touch_v'],1)

    def grant(self):
        self.s._control_state(dict(enabled=True,reason='user',control_id=2,touch_v=1))

    def reports(self):
        return [c.kwargs['data'] for c in self.bulk.hid_request.call_args_list if c.args[:2]==(57,3)]

    def test_mt_release_and_revoke(self):
        s=self.s
        s.release_inputs()
        s._control_tick()
        cid=s.set_control_enabled(True,touch=True,mt=True)
        s._control_tick()
        self.assertNotIn('mt',s._send.call_args.args[1])
        s._control_state(dict(enabled=True,reason='user',control_id=cid,touch_v=1))
        self.bulk.hid_request.assert_any_call(56,3,0,TOUCH_MT)
        with self.assertRaises(NetworkError):
            s.set_control_enabled(True,touch=True)
        s.touch_report(50,60,True)
        s.touch_report(80,100,True)
        s.touch_report(90,110,False)
        s.touch_report(0,32767,True)
        s._control_tick()
        s.release_inputs()
        s._control_tick()
        self.assertEqual(self.reports(),[struct.pack('<BBHHB',tip,0,x,y,1)
                            for tip,x,y in [(1,50,60),(1,80,100),(0,80,100),
                                            (1,0,32767),(0,0,32767)]])

    def test_descriptor_and_release(self):
        self.grant()
        s=self.s
        self.assertEqual(s._hid.registered,{1,3})
        self.bulk.hid_request.assert_any_call(56,3,0,TOUCH)
        self.assertTrue(TOUCH.startswith(bytes.fromhex('050d0904a1010922')))
        self.assertEqual(touch_bytes(32767,0,True),bytes.fromhex('01ff7f0000'))
        s.touch_report(100,100,False)
        s.touch_report(100,200,True)
        s.touch_report(777,999,True)
        s._control_tick()
        s.touch_report(900,1000,True)
        s.release_inputs()
        s._control_tick()
        self.assertEqual(self.reports(),[touch_bytes(100,200,True),touch_bytes(777,999,True),
                                          touch_bytes(777,999,False)])
        self.assertFalse(s._hid.registered)
        self.assertEqual(s._io_metrics['touch_sent'],2)
        self.assertEqual(s._io_metrics['touch_wait_count'],2)

    def test_boundaries(self):
        self.grant()
        for args in ((-1,3,True),(1,32768,True),(True,0,True),(1,0,1)):
            with self.assertRaises(NetworkError):self.s.touch_report(*args)
        with self.assertRaises(NetworkError):self.s.mouse_report(1,2)
        for down in (True,False,False,True,False):
            self.s.touch_report(1,2,down)
        self.s._control_tick()
        self.assertEqual([r[0] for r in self.reports()],[1,0,1,0])

    def test_old_phone(self):
        self.s._control_state(dict(enabled=True,reason='user',control_id=2))
        self.bulk.hid_request.assert_not_called()
        self.assertEqual(self.s.drain_events()[-1].metadata['reason'],'touch_unavailable')
        self.assertEqual(self.s.state,'streaming')

    def test_registration_fails_without_stopping_video(self):
        self.bulk.hid_request.side_effect=lambda req,hid,index=0,data=b'',**kw:(
            0 if (req,hid)==(56,3) else len(data))
        self.grant()
        self.assertFalse(self.s._hid.registered)
        self.assertEqual(self.s.state,'streaming')
        self.assertEqual(self.s._io_metrics['touch_failed'],1)
        self.assertEqual(self.s.set_control_enabled(True),3)
        self.s._control_tick()
        self.assertNotIn('touch_v',self.s._send.call_args.args[1])

    def test_five_fixed_points(self):
        self.grant()
        s=self.s
        nonce=0
        expected=[]
        for step,(x,y) in enumerate(((16384,16384),(9830,9830),(22937,9830),(9830,22937),(22937,22937))):
            for n in (1,2):
                signal=dict(v=2,id=2,seq=step*2+n,step=step,nonce=nonce,skip=0)
                s._control_state(dict(enabled=True,reason='user',control_id=2,touch_v=1,hid_auto=signal))
                self.assertEqual(s._send.call_args.args[1]['touch_v'],1)
                nonce=s._send.call_args.args[1]['hid_auto_nonce']
                s._control_tick()
                self.assertEqual(self.reports(),expected)
            s.confirm_hid_focus(2,step)
            s._control_tick()
            expected.extend(struct.pack('<BHH',b,x,y) for b in (1,0))
            self.assertEqual(self.reports(),expected)
        test=dict(v=2,steps=5,result=1,cause=0,items=[0]*5,ms=[35]*5,error_bp=[5]*5)
        for bad in ([-1]*5,[301]*5,[True]*5,[1]*4):
            self.assertFalse(s._auto.summary(dict(test,error_bp=bad)))
        s._control_state(dict(enabled=False,reason='user',control_id=2,touch_v=1,hid_test=test))
        summary=s.drain_events()[-1].metadata
        self.assertEqual(summary['touch_v'],1)
        self.assertEqual(summary['hid_error_bp'],(5,)*5)
        self.assertEqual(summary['hid_result'],1)
        self.assertEqual(self.reports(),expected)

    def test_cross_mode_heartbeat(self):
        self.grant()
        signal=dict(v=2,id=2,seq=1,step=0,nonce=0,skip=0)
        self.s._control_state(dict(enabled=True,reason='user',control_id=2,hid_auto=signal))
        self.assertFalse(self.s._remote_control)
        self.assertEqual(self.reports(),[])

    def test_contact_cannot_cross_into_auto(self):
        self.grant()
        self.s.touch_report(100,500,True)
        self.s._control_tick()
        signal=dict(v=2,id=2,seq=1,step=0,nonce=0,skip=0)
        self.s._control_state(dict(enabled=True,reason='user',control_id=2,touch_v=1,hid_auto=signal))
        self.assertFalse(self.s._remote_control)
        self.assertEqual(self.reports(),[touch_bytes(100,500,True),touch_bytes(100,500,False)])

    def test_failed_press_attempts_cleanup(self):
        self.grant()
        self.bulk.hid_request.side_effect=lambda req,hid,index=0,data=b'',**kw:(
            0 if (req,hid)==(57,3) and data[0] else len(data))
        self.s.touch_report(123,321,True)
        self.s._control_tick()
        self.assertFalse(self.s._remote_control)
        self.assertEqual(self.s.state,'streaming')
        self.assertEqual(self.reports(),[touch_bytes(123,321,True),touch_bytes(123,321,False)])

    def marker(self,**fields):
        self.s._control_state(dict(dict(enabled=True,reason='user',control_id=2,
                                        touch_v=1,touch_diag_start=1),**fields))

    def finish_diag(self,**fields):
        diag=dict.fromkeys(PHONE_LIMITS,0)
        diag.update(v=1,manual=1,max_bp=-1)
        diag.update(fields)
        self.s._control_state(dict(enabled=False,reason='user',control_id=2,touch_v=1,touch_diag=diag))

    def test_observation_never_grants_or_injects(self):
        self.marker()
        self.assertFalse(self.s._remote_control)
        self.bulk.hid_request.assert_not_called()
        self.grant()
        self.s.drain_events()
        deadline=self.s._input_deadline
        self.marker(control_id=1)
        self.marker(touch_diag_start=True)
        self.marker(hid_auto=dict(v=2))
        self.assertFalse(self.s.drain_events())
        self.assertEqual(self.s._input_deadline,deadline)
        self.assertIsNone(self.s._auto)
        self.assertTrue(self.s._remote_control)
        self.assertFalse(self.reports())

    def test_window_counts_include_merged_input(self):
        self.grant()
        s=self.s
        s.touch_report(100,200,True)
        s.touch_report(100,200,False)
        s._control_tick()
        s.drain_events()
        self.marker()
        self.marker()
        start,=s.drain_events()
        self.assertEqual(start.kind,'touch_diag_start')
        with patch('time.perf_counter_ns',return_value=1000000):
            for x,down in ((0,True),(10,True),(20,True),(20,False)):
                s.touch_report(x,200,down)
        s._control_tick()
        self.finish_diag(down=1,move=1,up=1)
        end,control=s.drain_events()
        self.assertEqual(end.kind,'touch_diag')
        self.assertEqual(end.metadata['touch_diag_pair'],1)
        self.assertEqual(end.metadata['touch_diag']['move'],1)
        self.assertNotIn('hid_result',control.metadata)
        self.assertNotIn('control_id',end.metadata)
        for name,n in dict(down_queued=1,down_sent=1,move_queued=2,move_sent=1,
                           move_merged=1,up_queued=1,up_sent=1).items():
            key='touch_'+name
            self.assertEqual(end.metadata[key]-start.metadata[key],n)
        self.assertEqual(self.reports()[-3:],[touch_bytes(0,200,True),touch_bytes(20,200,True),
                                              touch_bytes(20,200,False)])

    def test_resume_only_for_matching_manual_diagnostic(self):
        self.s.scan_control=True
        self.grant()
        self.marker()
        self.finish_diag(manual=0)
        self.assertFalse(self.s.drain_events()[-1].metadata.get('test_finished'))

    def test_resume_manual_diagnostic(self):
        self.s.scan_control=True
        self.grant()
        self.marker()
        self.finish_diag()
        self.assertTrue(self.s.drain_events()[-1].metadata['test_finished'])

    def test_invalid_diag_cannot_block_revoke(self):
        self.grant()
        self.s.drain_events()
        self.finish_diag(x=42)
        self.assertFalse(self.s._remote_control)
        self.assertEqual([e.kind for e in self.s.drain_events()],['control'])

    def test_cancelled_diag_still_observable_once(self):
        self.grant()
        self.marker()
        self.s.release_inputs()
        self.s._control_tick()
        self.s.drain_events()
        self.finish_diag(cancel=1)
        self.finish_diag(cancel=1)
        event,=self.s.drain_events()
        self.assertEqual(event.kind,'touch_diag')
        self.assertFalse(self.s._remote_control)
