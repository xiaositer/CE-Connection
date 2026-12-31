"""Offscreen reauthorization lifecycle. No device discovery."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
import unittest
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from .window import AoaWindow
from ..aoa.tests import test_hid_control


class Regrant(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        fixture=test_hid_control.ControlQueue()
        fixture.setUp()
        self.s=fixture.s
        self.v=v=AoaWindow(monitor=Mock())
        v.touch_option.setChecked(False)
        v.timer.stop()
        v.keepalive.stop()
        v.session=self.s
        v.capabilities=frozenset(self.s._control_caps)
        v.display.show()
        v.display.activateWindow()
        v.display.setFocus()
        self.app.processEvents()
        v.update_controls()
        v.control.setChecked(True)
        v.control_allowed=True
        v.disable_control()
        v.control.setChecked(True)
        self.assertTrue(v.retry_until)
        self.assertFalse(v.last_error)

    def tearDown(self):
        self.v.session=None
        self.v.close_ready=True
        self.v.close()
        self.app.processEvents()

    def drain(self):
        for event in self.s.drain_events():self.v.handle_event(event)
        self.v.check_control_request()

    def test_quick_regrant(self):
        self.s._control_tick()
        self.drain()
        self.assertEqual(self.v.control_id,2)
        self.assertFalse(self.v.control_allowed)
        self.s._control_tick()
        self.s._control_state(dict(enabled=True,reason='user',control_id=2))
        self.drain()
        self.assertTrue(self.v.control_allowed)
        self.assertFalse(self.v.grant_until)

    def test_f7_request_and_focus_cancel(self):
        v=self.v
        v.disable_control()
        self.s._control_tick()
        self.drain()
        v.update_controls()
        v.touch_option.setChecked(True)
        QTest.keyClick(v.display,Qt.Key.Key_F7)
        self.assertTrue(v.control.isChecked())
        self.assertTrue(v.display.grant_pending)
        self.assertEqual(v.active_profile,2)
        original=v.control_id
        QTest.keyClick(v.display,Qt.Key.Key_F7)
        self.assertEqual(v.control_id,original)
        v.display.clearFocus()
        self.assertFalse(v.control.isChecked())
        self.assertFalse(v.display.grant_pending)
        v.display.setFocus()
        self.assertFalse(v.control.isChecked())

    def test_f7_active_forward(self):
        self.test_quick_regrant()
        v=self.v
        v.display._anchor=object()
        reports=[]
        v.display.keyboard_report.connect(lambda m,k: reports.append(k))
        QTest.keyClick(v.display,Qt.Key.Key_F7)
        self.assertEqual(reports,[(0x40,),()])

    def test_loss_cancels_retry(self):
        self.v.application_state(Qt.ApplicationState.ApplicationInactive)
        self.s._control_tick()
        self.drain()
        self.assertFalse(self.v.control.isChecked())
        self.assertEqual(self.s._control_id,1)

    def test_timeout_revokes_and_prompts(self):
        self.s._control_tick()
        self.drain()
        self.s._control_tick()
        self.v.grant_until=1
        self.drain()
        self.assertTrue(self.s._input_release.is_set())
        self.assertIn('手机 v3 主界面',self.v.status.text())

    def test_scan_grant_pause_resume_stop(self):
        s,v=self.s,self.v
        v.disable_control()
        s._control_tick()
        self.drain()
        v.update_controls()
        v.control_attempted=False
        v.accepting=True
        v.presented=1
        v.maybe_request_control()
        self.assertFalse(v.control.isChecked())
        s.scan_control=True
        v.presented=0
        v.maybe_request_control()
        self.assertFalse(v.control.isChecked())
        v.presented=1
        v.maybe_request_control()
        s._control_tick()
        self.assertEqual(s._send.call_args.args[1]['scan_control_v'],1)
        number=v.control_id
        s._control_state(dict(enabled=True,reason='user',control_id=number))
        self.drain()
        self.assertTrue(v.control_allowed)
        s._control_tick()
        s._hid.reset_mock()
        s.mouse_report(12,5,1)
        s.keyboard_report(2,())
        v.display.clearFocus()
        self.assertTrue(v.display.paused)
        self.assertFalse(v.control_allowed)
        s._control_tick()
        s._hid.mouse.assert_called_once_with(bytes(4))
        s._hid.keyboard.assert_called_once_with(bytes(8))
        s._hid.disable.assert_not_called()
        self.assertTrue(s._remote_control)
        v.display.setFocus()
        self.assertTrue(v.control_allowed)
        self.assertEqual(number,v.control_id)
        QTest.keyClick(v.display,Qt.Key.Key_F8)
        self.assertFalse(v.control.isChecked())
        v.maybe_request_control()
        self.assertFalse(v.control.isChecked())
