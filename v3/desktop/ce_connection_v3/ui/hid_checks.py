"""Offscreen only. No physical input, devices, identities or real sessions."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from PySide6.QtCore import Qt, QPointF, QPoint, QEvent
from PySide6.QtGui import QPixmap, QFocusEvent, QImage
from PySide6.QtWidgets import QApplication

from .window import AoaWindow
from ..aoa.hid import HidDevices, NetworkError, mouse_bytes, keyboard_bytes


class HidChecks(unittest.TestCase):
    def test_registration_and_release(self):
        bulk = Mock(protocol_version=2)
        bulk.hid_request.side_effect = lambda req, hid, index=0, data=b'', **kw: len(data)
        devices = HidDevices(bulk)
        devices.enable(['aoa_keyboard', 'aoa_mouse'])
        devices.keyboard(keyboard_bytes(2, (4,)))
        devices.mouse(mouse_bytes(2, 3, 1))
        self.assertEqual(devices.disable(), ())
        calls = bulk.hid_request.call_args_list
        self.assertEqual([c.args[0] for c in calls], [54,56,54,56,57,57,57,55,57,55])
        self.assertIn(mouse_bytes(0, 0),[c.kwargs.get('data') for c in calls[-4:]])
        self.assertFalse(devices.registered)

    def test_failed_register_rolls_back(self):
        bulk = Mock(protocol_version=2)
        bulk.hid_request.side_effect = [1,8,0]
        devices = HidDevices(bulk)
        with self.assertRaises(NetworkError):
            devices.enable(['aoa_keyboard'])
        self.assertFalse(devices.registered)
        self.assertEqual([c.args[0] for c in bulk.hid_request.call_args_list],[54,57,55])
        from ..aoa.hid import KEYBOARD
        bulk.hid_request.side_effect = [0,len(KEYBOARD),8,1]
        devices.enable(['aoa_keyboard'])
        self.assertEqual(devices.disable(), ('hid_unregister_failed',))


class InputChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = AoaWindow()
        self.view.display.touch_mode=False
        self.view.display.touch_wheel=False
        self.view.timer.stop()
        self.view.keepalive.stop()
        self.view.session = Mock(state='streaming',scan_control=True)
        self.view.capabilities = {'aoa_mouse','aoa_keyboard'}
        self.view.update_controls()
        self.display = self.view.display
        self.display.resize(200,100)
        image = QPixmap(200, 200)
        image.setDevicePixelRatio(2)
        self.display.setPixmap(image)
        self.display.hasFocus = lambda: True

    def tearDown(self):
        self.view.session = None
        self.view.close_ready = True
        self.view.close()

    def event(self, x, y):
        return NS(position=lambda:QPointF(x,y), button=lambda:Qt.MouseButton.LeftButton,
                  angleDelta=lambda:QPoint(0,60),accept=lambda:None,ignore=lambda:None)

    def test_touch_fit_pan_and_exit(self):
        d=self.display
        d.touch_mode=True
        d.enable_input(True)
        d.devicePixelRatioF=lambda:1.25
        source=QImage(400,400,QImage.Format.Format_RGB888)
        source.fill(Qt.GlobalColor.red)
        d.present(source)
        reports=[]
        d.touch_report.connect(lambda *args:reports.append(args))
        d.mouseMoveEvent(self.event(100,50))
        d.wheelEvent(self.event(100,50))
        d.mouse_button(self.event(0,0),True)
        self.assertFalse(reports)
        d.mouse_button(self.event(62/1.25,0),True)
        d.mouseMoveEvent(self.event(186/1.25,124/1.25))
        d.mouseMoveEvent(self.event(175,99))
        self.assertEqual(reports,[(0,0,True),(32767,32767,True),(32767,32767,False)])
        d.set_pixel_view(True)
        d._offset=(75,138)
        d._clamp()
        d.mouse_button(self.event(0,0),True)
        self.assertEqual(reports[-1],(0,0,True))
        d.release_all()
        self.assertEqual(reports[-1],(0,0,False))
        d._offset=(0,0)
        d.mouse_button(self.event(0,0),True)
        self.assertEqual(reports[-1],(round(75*32767/399),round(138*32767/399),True))
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertFalse(reports[-1][2])

    def test_physical_scaling_resize_and_hid(self):
        d=self.display
        source=QImage(400,400,QImage.Format.Format_RGB888)
        source.fill(Qt.GlobalColor.red)
        for ratio in (1,1.25,1.5,2):
            d.devicePixelRatioF=lambda:ratio
            d.present(source)
            p=d.pixmap()
            self.assertEqual((p.width(),p.height()),(100*ratio,100*ratio))
            self.assertEqual(p.devicePixelRatio(),ratio)
            # An odd physical letterbox leaves one extra pixel on the right.
            left=(round(200*ratio)-p.width())//2/ratio
            self.assertIsNone(d.mapped_point(self.event(left-1/ratio,0)))
            self.assertEqual(d.mapped_point(self.event(left,0)),(0,0))
            self.assertEqual(d.mapped_point(self.event(left+99,99)),(99,99))
            self.assertIsNone(d.mapped_point(self.event(left+100,99)))
        d.show()
        d.resize(200,200)
        self.app.processEvents()
        self.assertEqual(d.pixmap().width(),400)
        d.devicePixelRatioF=lambda:1.5
        self.app.sendEvent(d,QEvent(QEvent.Type.DevicePixelRatioChange))
        self.assertEqual(d.pixmap().width(),300)
        d.clear()
        d.resize(300,300)
        self.assertTrue(d.pixmap().isNull())

    def test_pixel_view_pan_and_reset(self):
        d=self.display
        d.enable_input(True)
        reports=[]
        d.mouse_report.connect(lambda *args: reports.append(args))
        d.keyboard_report.connect(lambda *args: reports.append(args))
        d.devicePixelRatioF=lambda:1.25
        source=QImage(401,401,QImage.Format.Format_RGB888)
        source.fill(Qt.GlobalColor.red)
        d.present(source)
        key=NS(key=lambda:Qt.Key.Key_F9.value,isAutoRepeat=lambda:False,accept=lambda:None)
        d.keyPressEvent(key)
        d.keyReleaseEvent(key)
        self.assertEqual(d.pixmap().size(),source.size())
        self.assertEqual(d.view_metrics(),dict(pixel_view=1,crop_x=76,crop_y=138))
        middle=self.event(100,50)
        middle.button=lambda:Qt.MouseButton.MiddleButton
        d.mousePressEvent(middle)
        d.keyPressEvent(NS(key=lambda:ord('A'),isAutoRepeat=lambda:False,accept=lambda:None))
        d.mouseMoveEvent(self.event(-500,-500))
        self.assertEqual(d.view_metrics(),dict(pixel_view=1,crop_x=151,crop_y=276))
        d.wheelEvent(middle)
        self.assertIsNone(d.mapped_point(self.event(-1,1)))
        d.mouseMoveEvent(self.event(500,500))
        d.mouseReleaseEvent(middle)
        self.assertEqual(d.mapped_point(self.event(0,0)),(0,0))
        self.assertEqual(reports,[])
        d.devicePixelRatioF=lambda:1.5
        d.resize(203,163)
        d.mousePressEvent(middle)
        self.app.sendEvent(d,QEvent(QEvent.Type.DevicePixelRatioChange))
        self.assertEqual(d.pixmap().size(),source.size())
        d.mouseMoveEvent(self.event(50,50))
        d.keyPressEvent(key)
        d.mouseMoveEvent(self.event(50,50))
        d.mouseReleaseEvent(middle)
        self.assertEqual(reports,[])
        self.assertEqual(d.pixmap().width(),245)
        d.keyPressEvent(key)
        d.clear()
        d.present(source)
        self.assertEqual(d.view_metrics(),dict(pixel_view=0,crop_x=0,crop_y=0))

    def test_pending_and_late_grant(self):
        v = self.view
        v.request_scan_control()
        v.session.set_control_enabled.assert_called_once_with(True,touch=True,mt=True)
        v.handle_event(NS(kind='status',metadata=dict(state='streaming',
                       projection_granted=True,user_control_enabled=False)))
        self.assertIsNotNone(v.control_id)
        self.display.mouse_button(self.event(60,10),True)
        v.session.mouse_report.assert_not_called()
        v.disable_control()
        v.session.release_inputs.reset_mock()
        v.handle_event(NS(kind='control',metadata=dict(enabled=True)))
        self.assertFalse(self.display.input_enabled)
        v.session.release_inputs.assert_called_once()

    def test_grant_number_and_activation_click(self):
        v=self.view
        d=self.display
        v.session.set_control_enabled.side_effect=[1,2]
        v.request_scan_control()
        v.disable_control()
        v.request_scan_control()
        v.handle_event(NS(kind='control',metadata=dict(enabled=True,control_id=1)))
        self.assertFalse(d.input_enabled)
        self.assertEqual(v.control_id,2)
        self.assertIsNotNone(v.control_id)
        d.paused=True
        d.isVisible=lambda:True
        d.isActiveWindow=lambda:True
        d.focusInEvent(QFocusEvent(QEvent.Type.FocusIn,Qt.FocusReason.MouseFocusReason))
        self.assertTrue(d.input_enabled)
        d.mousePressEvent(self.event(80,10))
        d.mouseReleaseEvent(self.event(80,10))
        v.session.mouse_report.assert_not_called()
        d.mousePressEvent(self.event(80,10))
        v.session.mouse_report.assert_called_once()
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertFalse(v.control_allowed)
        self.assertFalse(d.buttons)

    def test_auto_focus_and_exit(self):
        v=self.view
        d=v.display
        v.session.set_control_enabled.return_value=1
        v.request_scan_control()
        d.show()
        d.activateWindow()
        self.app.processEvents()
        d.paused=True
        d.isVisible=lambda:True
        v.focus_control()
        v.handle_event(NS(kind='hid_progress',metadata=dict(control_id=1,hid_step=0)))
        v.session.confirm_hid_focus.assert_called_once_with(1,0)
        v.mouse(100,100,1,0)
        v.keyboard(1,(4,))
        v.session.mouse_report.assert_not_called()
        v.session.keyboard_report.assert_not_called()
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertIsNone(v.auto_step)
        self.assertFalse(v.control_allowed)
        v.session.release_inputs.assert_called_once()

    def test_auto_requires_focus(self):
        v=self.view
        v.session.set_control_enabled.return_value=1
        v.request_scan_control()
        v.control_allowed=True
        v.display.hasFocus=lambda:False
        v.handle_event(NS(kind='hid_progress',metadata=dict(control_id=1,hid_step=0)))
        v.session.confirm_hid_focus.assert_not_called()
        v.session.release_inputs.assert_called_once()

    def test_combo_repeat(self):
        d=self.display
        d.enable_input(True)
        d.mouseMoveEvent(self.event(100,50))
        self.view.control_allowed=True
        for k,down,repeat in [(Qt.Key.Key_Control.value,True,False),(65,True,False),
                              (65,True,True),(65,False,False),(Qt.Key.Key_Control.value,False,False)]:
            d.key_event(NS(key=lambda:k,isAutoRepeat=lambda:repeat,accept=lambda:None),down)
        self.assertEqual([c.args for c in self.view.session.keyboard_report.call_args_list],
                         [(1,()),(1,(4,)),(1,()),(0,())])

    def test_real_activation_click(self):
        from PySide6.QtTest import QTest
        d=self.display
        del d.hasFocus
        d.show()
        d.activateWindow()
        self.app.processEvents()
        d.clearFocus()
        self.view.request_scan_control()
        d.paused=True
        d.isVisible=lambda:True
        QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(70,45))
        self.assertTrue(d.input_enabled)
        self.view.session.mouse_report.assert_not_called()
        QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(70,45))
        self.assertEqual(self.view.session.mouse_report.call_count,2)

    def test_native_activation_click(self):
        d=self.display
        self.view.request_scan_control()
        d.paused=True
        d.isVisible=lambda:True
        d.isActiveWindow=lambda:True
        d.focusInEvent(QFocusEvent(QEvent.Type.FocusIn,Qt.FocusReason.ActiveWindowFocusReason))
        d.mousePressEvent(self.event(80,10))
        d.mouseReleaseEvent(self.event(80,10))
        self.view.session.mouse_report.assert_not_called()
        d.mousePressEvent(self.event(80,10))
        self.view.session.mouse_report.assert_called_once()

    def test_drag_letterbox_wheel_and_focus(self):
        d = self.display
        self.view.control_allowed = True
        d.enable_input(True)
        report = self.view.session.mouse_report
        d.mouse_button(self.event(50,0),True)
        report.assert_called_with(0,0,buttons=1,wheel=0)
        d.mouseMoveEvent(self.event(149,99))
        report.assert_called_with(99,99,buttons=1,wheel=0)
        d.mouseMoveEvent(self.event(150,99))
        report.assert_called_with(0,0,buttons=0,wheel=0)
        d.wheelEvent(self.event(50,0))
        d.wheelEvent(self.event(50,0))
        report.assert_called_with(0,0,buttons=0,wheel=1)
        d.mouseDoubleClickEvent(self.event(50,0))
        d.leaveEvent(QEvent(QEvent.Type.Leave))
        report.assert_called_with(0,0,buttons=0,wheel=0)
        self.assertTrue(d.input_enabled)
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertFalse(d.input_enabled)
        self.view.session.pause_inputs.assert_called_with(True)

    def test_relative_fractional_motion_and_reverse(self):
        d=self.display
        d.enable_input(True)
        reports=[]
        d.mouse_report.connect(lambda *args:reports.append(args))
        d.resize(600,200)
        d.setPixmap(QPixmap(600,200))
        for x in (50,50.25,50.5,50.75,51,351,51):
            d.mouseMoveEvent(self.event(x,50))
        self.assertEqual([r[0] for r in reports],[1,100,100,100,-100,-100,-100])
        d.release_all()
        d.mouseMoveEvent(self.event(301,50))
        self.assertEqual(len(reports),7)

    def test_pause_and_resume_at_image_edges(self):
        d=self.display
        d.enable_input(True)
        reports=[]
        keys=[]
        d.mouse_report.connect(lambda *args:reports.append(args))
        d.keyboard_report.connect(lambda *args:keys.append(args))
        key=NS(key=lambda:65,isAutoRepeat=lambda:False,accept=lambda:None)
        d.keyPressEvent(key)
        self.assertFalse(keys)
        d.mouseMoveEvent(self.event(60,50))
        d.keyPressEvent(key)
        d.mouse_button(self.event(60,50),True)
        d.mouseMoveEvent(self.event(150,50))
        d.keyPressEvent(key)
        d.mouseMoveEvent(self.event(149,50))
        d.mouse_button(self.event(149,50),False)
        d.mouseMoveEvent(self.event(147,50))
        self.assertEqual(reports,[(0,0,1,0),(0,0,0,0),(-2,0,0,0)])
        self.assertEqual(keys,[(0,(4,)),(0,())])
        d.keyPressEvent(key)
        d.leaveEvent(QEvent(QEvent.Type.Leave))
        d.keyPressEvent(key)
        self.assertEqual(keys,[(0,(4,)),(0,())]*2)
        self.assertTrue(d.input_enabled)
        self.assertIsNone(d._anchor)

    def test_f8_while_paused(self):
        d=self.display
        d.enable_input(True)
        self.view.control_allowed=True
        d.leaveEvent(QEvent(QEvent.Type.Leave))
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertFalse(d.input_enabled)
        self.view.session.pause_inputs.assert_called_with(True)

    def test_physical_combo_shift_release_and_duplicate(self):
        d=self.display
        d.enable_input(True)
        d.mouseMoveEvent(self.event(100,50))
        reports=[]
        d.keyboard_report.connect(lambda *args:reports.append(args))
        def key(code,scan,down):
            d.key_event(NS(key=lambda:code,nativeScanCode=lambda:scan,
                           isAutoRepeat=lambda:False,accept=lambda:None),down)
        shift=Qt.Key.Key_Shift.value
        key(shift,42,True)
        key(shift,54,True)
        key(ord('!'),2,True)
        key(ord('!'),2,True)
        key(shift,42,False)
        key(shift,54,False)
        key(ord('1'),2,False)
        self.assertEqual(reports,[(2,()),(34,()),(34,(30,)),(32,(30,)),(0,(30,)),(0,())])
        key(ord('A'),30,True)
        d.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
        self.assertFalse(d.usages)
        self.assertFalse(d._pressed)

    def test_keyboard_and_leave(self):
        d = self.display
        self.view.control_allowed = True
        d.enable_input(True)
        d.mouseMoveEvent(self.event(100,50))
        report = self.view.session.keyboard_report
        for key in (Qt.Key.Key_Shift.value, ord('!')):
            d.key_event(NS(key=lambda:key,isAutoRepeat=lambda:False,accept=lambda:None),True)
        report.assert_called_with(2,(30,))
        d.leaveEvent(QEvent(QEvent.Type.Leave))
        report.assert_called_with(0,())

    def test_right_modifiers_held_with_repeat(self):
        d=self.display
        d.enable_input(True)
        d.mouseMoveEvent(self.event(100,50))
        reports=[]
        d.keyboard_report.connect(lambda *r: reports.append(r))
        def key(k,scan,down,repeat=False):
            d.key_event(NS(key=lambda:int(k),nativeScanCode=lambda:scan,
                           isAutoRepeat=lambda:repeat,accept=lambda:None),down)
        for k,left,right,mask in [(Qt.Key.Key_Control,29,0x11d,1),
                                  (Qt.Key.Key_Shift,42,54,2),
                                  (Qt.Key.Key_Alt,56,0x138,4),
                                  (Qt.Key.Key_Meta,0x15b,0x15c,8)]:
            reports.clear()
            key(k,left,True)
            key(k,right,True)
            key(k,left,False)
            key(65,30,True)
            for _ in range(20):
                key(65,30,False,True)
                key(65,30,True,True)
            key(65,30,False)
            key(k,right,False)
            self.assertEqual(reports,[(mask,()),(mask*17,()),(mask*16,()),
                                      (mask*16,(4,)),(mask*16,()),(0,())])
