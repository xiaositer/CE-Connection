"""Offscreen reauthorization lifecycle. No device discovery."""
import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
import unittest
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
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
