"""Manual wheel input tests, isolated from physical devices."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from types import SimpleNamespace as NS
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from .window import AoaWindow
from .monitor import safe_fields
from .video_display import WHEEL_FIELDS


class Wheel(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        v = self.view = AoaWindow()
        v.timer.stop()
        v.keepalive.stop()
        d = self.d = v.display
        d.hasFocus = lambda: True
        d.resize(500, 500)
        img = QImage(200,400,QImage.Format.Format_RGB888)
        img.fill(Qt.GlobalColor.black)
        d.present(img)
        d.touch_mode = d.touch_wheel = True
        d.enable_input(True)
        self.reports = []
        d.touch_report.connect(lambda *r: self.reports.append(r))

    def tearDown(self):
        self.view.close_ready = True
        self.view.close()

    def event(self, x=250, y=250, delta=120):
        return NS(position=lambda: QPointF(x,y), angleDelta=lambda: QPoint(0,delta),
                  button=lambda: Qt.MouseButton.LeftButton, buttons=lambda: Qt.MouseButton.NoButton,
                  modifiers=lambda: Qt.KeyboardModifier.NoModifier, accept=lambda:None, ignore=lambda:None)

    def finish(self):
        for _ in range(40):
            self.d._wheel_tick()
        self.assertFalse(self.d._wheel_timer.isActive())

    def test_default(self):
        self.assertIsNone(self.view.control_id)
        self.assertTrue(self.view.display.touch_mode)
        self.assertEqual(self.view.active_profile,2)
        for name in ('control','touch_option','touch_profile'):
            self.assertFalse(hasattr(self.view,name))

    def test_edges(self):
        for e in [self.event(1), self.event(128), self.event(y=450), self.event(y=49,delta=-120)]:
            self.d.wheelEvent(e)
        self.assertFalse(self.reports)
        self.assertEqual(self.d.wheel_metrics["wheel_edge_skip"],3)

    def test_reverse_and_limit(self):
        d = self.d
        d.wheelEvent(self.event(delta=60))
        self.assertFalse(self.reports)
        d.wheelEvent(self.event(delta=60))
        self.assertGreater(self.reports[1][1],self.reports[0][1])
        d.wheelEvent(self.event(delta=-2400))
        self.assertEqual(self.reports[2][2],False)
        self.finish()
        self.assertEqual([d.wheel_metrics[k] for k in WHEEL_FIELDS],[4,3,1,0,1,0,0,0,17,0,21])
        self.assertEqual(safe_fields(dict(d.wheel_metrics)),dict(d.wheel_metrics))

    def test_click_preempts_and_drag_blocks(self):
        d = self.d
        d.wheelEvent(self.event())
        d.mouse_button(self.event(x=235), True)
        d.wheelEvent(self.event())
        d.mouse_button(self.event(x=235), False)
        self.finish()
        self.assertEqual([r[2] for r in self.reports],[True,True,False,True,False])
        self.assertEqual(self.reports[-2][:2],self.reports[-1][:2])

    def test_interruptions(self):
        d = self.d
        for stop in [lambda:d.leaveEvent(QEvent(QEvent.Type.Leave)),
                     lambda:d.mouseMoveEvent(self.event(x=0)),
                     lambda:d.mouseMoveEvent(self.event(x=180)),
                     lambda:d.set_pixel_view(True),
                     lambda:d.enable_input(False)]:
            self.reports.clear()
            d.wheelEvent(self.event(delta=360))
            stop()
            self.finish()
            self.assertEqual([r[2] for r in self.reports],[True,True,False])
            self.assertEqual(self.reports[-1][:2],self.reports[-2][:2])

    def test_inactive_modes(self):
        d = self.d
        d.automatic=True
        d.wheelEvent(self.event())
        d.automatic=False
        d.touch_wheel=False
        d.wheelEvent(self.event())
        self.assertFalse(self.reports)

    def test_drift_preserves_three_steps(self):
        d=self.d
        d.wheelEvent(self.event(delta=360))
        d.mouseMoveEvent(self.event(x=265))
        self.finish()
        self.assertEqual(d.wheel_metrics['wheel_completed'],3)
        self.assertEqual(sum(not r[2] for r in self.reports),3)
        self.assertEqual(len({r[0] for r in self.reports}),1)
        self.assertFalse(d.wheel_metrics['wheel_steps_limited'])

    def test_reverse_and_queue(self):
        d=self.d
        d.wheelEvent(self.event(delta=240))
        d.wheelEvent(self.event(x=264,delta=360))
        d.wheelEvent(self.event(x=264,delta=-120))
        self.finish()
        self.assertEqual(d.wheel_metrics['wheel_steps_requested'],6)
        self.assertEqual(d.wheel_metrics['wheel_steps_limited'],2)
        self.assertEqual(d.wheel_metrics['wheel_steps_discarded'],2)
        self.assertEqual(d.wheel_metrics['wheel_cancel_reverse'],1)
        self.assertEqual(d.wheel_metrics['wheel_completed'],1)
        self.assertLess(self.reports[-1][1], self.reports[3][1])

    def test_queue_deadline_and_cancel_reasons(self):
        d=self.d
        d.wheelEvent(self.event(delta=360))
        d._expire_wheel(float("inf"))
        self.finish()
        self.assertEqual(d.wheel_metrics['wheel_completed'],1)
        self.assertEqual(d.wheel_metrics['wheel_steps_discarded'],2)
        d.wheelEvent(self.event())
        d.mouseMoveEvent(self.event(x=180))
        d.wheelEvent(self.event())
        d.leaveEvent(QEvent(QEvent.Type.Leave))
        d.wheelEvent(self.event())
        d.mouse_button(self.event(),True)
        d.mouse_button(self.event(),False)
        self.finish()
        for reason in ('pointer','release','input'):
            self.assertEqual(d.wheel_metrics['wheel_cancel_'+reason],1)
        self.assertEqual(d.wheel_metrics['wheel_cancelled'],3)
