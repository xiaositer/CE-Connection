"""Deterministic Qt -> AOA session -> virtual USB regression. No device discovery."""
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
        s._send.assert_called_once_with(15,dict(session_id='offline',enabled=True,control_id=1,hid_auto_v=1))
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
        pressed=bytes.fromhex('01 ff7f ff7f 00')
        released=bytes.fromhex('00 ff7f ff7f 00')
        center=bytes.fromhex('51 40 a4 40')
        mouse=[data for r,hid,data in self.usb.calls if r==57 and hid==2]
        self.assertEqual(mouse,[pressed,released]*2+[pressed,b'\1'+center+b'\0',b'\0'+center+b'\0',
            bytes.fromhex('00 ff7f ff7f 01')])
        keyboard=[data for r,hid,data in self.usb.calls if r==57 and hid==1]
        self.assertEqual(keyboard,[bytes([2])+bytes(7),bytes(8)])
        QTest.keyPress(d,Qt.Key.Key_Shift)
        s._control_tick()
        QTest.keyClick(d,Qt.Key.Key_F8)
        s._control_tick()
        self.assertEqual(self.usb.calls[-4:],[(57,1,bytes(8)),(55,1,b''),(57,2,released),(55,2,b'')])
        self.assertFalse(s._hid.registered)

    def test_result_binding(self):
        s=self.view.session
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=1,steps=5,result=1)))
        event=s.drain_events()[-1]
        self.assertEqual(event.metadata.get('hid_result'),1)
        self.assertFalse(s._hid.registered)
        s._control_state(dict(enabled=True,reason='user',control_id=1))
        self.assertFalse(s._hid.registered)

    def test_expired_result(self):
        s=self.view.session
        s._input_deadline=0
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=1,steps=5,result=1)))
        self.assertNotIn('hid_result',s.drain_events()[-1].metadata)
        self.assertFalse(s._hid.registered)

    def test_revoked_result(self):
        s=self.view.session
        s.release_inputs()
        s._control_state(dict(enabled=False,reason='user',control_id=1,hid_test=dict(v=1,steps=5,result=1)))
        self.assertNotIn('hid_result',s.drain_events()[-1].metadata)
        self.assertFalse(s._hid.registered)


if __name__=='__main__':
    print("OFFLINE ONLY - simulated Qt and virtual USB, no phone verdict")
    unittest.main(verbosity=2)
