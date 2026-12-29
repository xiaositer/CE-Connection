"""Deterministic Qt -> AOA session -> virtual USB regression. No device discovery."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

os.environ["QT_QPA_PLATFORM"]="offscreen"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop'))
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from ce_connection_v3.aoa.session import AoaSession, SessionOptions
from ce_connection_v3.aoa.usb import DeviceSelector
from ce_connection_v3.aoa.hid import HidDevices
from ce_connection_v3.ui.window import AoaWindow
from ce_connection_v3.ui.monitor import safe_fields
from hid_summary import summary


class VirtualUSB:
    protocol_version=2
    def __init__(self):
        self.calls=[]

    def hid_request(self,request,hid,index=0,data=b'',**kwargs):
        self.calls.append((request,hid,data))
        return len(data)


class VirtualSession(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        self.view=v=AoaWindow()
        v.timer.stop()
        v.keepalive.stop()
        v.session=s=AoaSession(SessionOptions(Path('unused'),Path('unused'),DeviceSelector(1,2,1,(1,))))
        s._peer=SimpleNamespace(session_id='offline')
        s._granted=True
        s._stop_requested=False
        s._state='streaming'
        s._control_caps=['aoa_mouse','aoa_keyboard']
        s._send=Mock()
        self.usb=VirtualUSB()
        s._hid=HidDevices(self.usb)
        v.capabilities=frozenset(s._control_caps)
        v.update_controls()
        d=v.display
        d.resize(200,100)
        image=QImage(200,100,QImage.Format.Format_RGB888)
        image.fill(Qt.GlobalColor.black)
        d.present(image)
        d.show()
        d.activateWindow()
        d.setFocus()
        self.app.processEvents()
        v.control.setChecked(True)
        s._control_tick()
        s._send.assert_called_once_with(15,dict(session_id='offline',enabled=True,control_id=1,hid_auto_v=2))
        s._control_state(dict(enabled=True,control_id=2,reason='user'))
        self.assertFalse(self.usb.calls)
        s._control_state(dict(enabled=True,control_id=1,reason='user'))
        for event in s.drain_events():v.handle_event(event)
        self.assertTrue(d.input_enabled)
        self.assertEqual([r for r,_,_ in self.usb.calls],[54,56,54,56])

    def tearDown(self):
        self.view.session=None
        self.view.close_ready=True
        self.view.close()


class OfflineHid(VirtualSession):
    def test_virtual_usb(self):
        d,s=self.view.display,self.view.session
        left=Qt.MouseButton.LeftButton
        a,b=QPoint(199,99),QPoint(100,50)
        QTest.mouseClick(d,left,pos=a)
        QTest.mouseDClick(d,left,pos=a)
        QTest.mouseRelease(d,left,pos=a)
        QTest.mousePress(d,left,pos=a)
        QTest.mouseMove(d,b)
        QTest.mouseRelease(d,left,pos=b)
        self.app.sendEvent(d,QWheelEvent(QPointF(a),QPointF(a),QPoint(),QPoint(0,120),
            Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False))
        QTest.keyClick(d,Qt.Key.Key_Shift)
        for _ in range(2):s._control_tick()
        pressed=bytes([1,0,0,0])
        released=bytes(4)
        mouse=[data for r,hid,data in self.usb.calls if r==57 and hid==2]
        self.assertEqual(mouse,[pressed,released]*2+[pressed,bytes.fromhex('01 9d cf 00'),
            released,bytes([0,0,0,1])])
        keyboard=[data for r,hid,data in self.usb.calls if r==57 and hid==1]
        self.assertEqual(keyboard,[bytes([2])+bytes(7),bytes(8)])
        QTest.keyPress(d,Qt.Key.Key_Shift)
        s._control_tick()
        QTest.keyClick(d,Qt.Key.Key_F8)
        s._control_tick()
        self.assertEqual(self.usb.calls[-4:],[(57,1,bytes(8)),(55,1,b''),(57,2,released),(55,2,b'')])
        self.assertFalse(s._hid.registered)

    def run_auto(self, skips=(0,0,0,0,0)):
        s=self.view.session
        nonce=0
        for step,skip in enumerate(skips):
            before=len(self.usb.calls)
            for phase in (1,2):
                signal=dict(v=2,id=1,step=step,seq=2*step+phase,nonce=nonce,skip=skip)
                s._control_state(dict(enabled=True,reason='user',control_id=1,hid_auto=signal))
                if phase==1:
                    nonce=s._send.call_args.args[1]['hid_auto_nonce']
                    for event in s.drain_events():self.view.handle_event(event)
                s._control_tick()
            self.assertTrue(s._auto.sent)
            if skip:
                self.assertEqual(len(self.usb.calls),before)

    def test_result_binding(self):
        self.run_auto()
        s=self.view.session
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=2,steps=5,result=1,cause=0,items=[0]*5,ms=[100]*5)))
        event=s.drain_events()[-1]
        self.assertEqual(event.metadata.get('hid_result'),1)
        self.assertFalse(s._hid.registered)
        s._control_state(dict(enabled=True,reason='user',control_id=1))
        self.assertFalse(s._hid.registered)

    def test_partial_result(self):
        self.run_auto((0,0,14,15,0))
        s=self.view.session
        items=[0,8,14,15,0]
        times=[60,4000,30,50,90]
        test=dict(v=2,steps=2,result=3,cause=8,items=items,ms=times)
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=test))
        event=s.drain_events()[-1]
        self.assertEqual(event.metadata.get('hid_steps'),2)
        self.assertEqual(list(event.metadata['hid_items']),items)
        self.assertEqual(list(event.metadata['hid_ms']),times)
        record=dict(kind='hid_test',t_ms=100,**safe_fields(event.metadata))
        stop=dict(kind='stopped',t_ms=150,run_ms=100,control_wait_count=2,
                  control_wait_total_ms=9,control_wait_max_ms=8,control_merged=5,
                  control_depth_peak=3,keyboard_wait_count=1,keyboard_wait_max_ms=8)
        report=summary(map(json.dumps,[record,stop]))
        for expected in ('通过 2/5','4000 ms','未见安全指针','靠近边缘','4.5 ms','合并 5 次','键盘 1 条'):
            self.assertIn(expected,report)
        legacy=dict(kind='stopped',t_ms=150,run_ms=100,control_wait_ms=20)
        self.assertIn('旧版',summary([json.dumps(legacy)]))
        legacy.update(keyboard_wait_count=0,keyboard_wait_max_ms=0)
        self.assertIn('无排队样本',summary([json.dumps(legacy)]))
        record['hid_ms']=[0]*4
        self.assertIn('格式异常',summary(map(json.dumps,[record,stop])))

    def test_expired_result(self):
        self.run_auto()
        s=self.view.session
        s._input_deadline=0
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=2,steps=5,result=1,cause=0,items=[0]*5,ms=[100]*5)))
        result=s.drain_events()[-1].metadata
        self.assertEqual((result['hid_result'],result['hid_cause'],result['hid_steps']),(2,3,0))
        self.assertNotIn('hid_items',result)
        self.assertFalse(s._hid.registered)

    def test_revoked_result(self):
        self.run_auto()
        s=self.view.session
        s.release_inputs()
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=2,steps=5,result=1,cause=0,items=[0]*5,ms=[100]*5)))
        result=s.drain_events()[-1].metadata
        self.assertEqual((result['hid_result'],result['hid_cause'],result['hid_steps']),(2,3,0))
        self.assertNotIn('hid_items',result)
        self.assertFalse(s._hid.registered)


if __name__=='__main__':
    print("OFFLINE ONLY - simulated Qt and virtual USB, no phone verdict")
    unittest.main(verbosity=2)
