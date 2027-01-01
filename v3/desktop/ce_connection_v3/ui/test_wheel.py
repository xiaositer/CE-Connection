"""Manual wheel input tests, isolated from physical devices."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from unittest.mock import patch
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
        self.assertEqual([d.wheel_metrics[k] for k in WHEEL_FIELDS[:12]],[3,2,1,0,1,0,0,0,14,0,21,4])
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
        self.assertEqual(d.wheel_metrics['wheel_completed'],1)
        self.assertEqual(d.wheel_metrics['wheel_steps_merged'],2)
        self.assertEqual(sum(not r[2] for r in self.reports),1)
        self.assertAlmostEqual(d.wheel_metrics['wheel_effective_milli'],3000,delta=10)
        self.assertEqual(len({r[0] for r in self.reports}),1)
        self.assertFalse(d.wheel_metrics['wheel_steps_limited'])

    def test_reverse_and_queue(self):
        d=self.d
        d.wheelEvent(self.event(delta=240))
        d.wheelEvent(self.event(x=264,delta=360))
        d.wheelEvent(self.event(x=264,delta=-120))
        self.finish()
        self.assertEqual(d.wheel_metrics['wheel_steps_requested'],6)
        self.assertEqual(d.wheel_metrics['wheel_steps_limited'],0)
        self.assertEqual(d.wheel_metrics['wheel_steps_merged'],2)
        self.assertEqual(d.wheel_metrics['wheel_steps_discarded'],2)
        self.assertEqual(d.wheel_metrics['wheel_cancel_reverse'],1)
        self.assertEqual(d.wheel_metrics['wheel_completed'],1)
        self.assertLess(self.reports[-1][1], self.reports[3][1])

    def test_queue_deadline_and_cancel_reasons(self):
        d=self.d
        d.wheelEvent(self.event(delta=600))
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

    def check_sequence(self,count,period,expected,tail_ms):
        d = self.d
        with patch('ce_connection_v3.ui.video_display.time.monotonic') as clock:
            for t in range(200):
                clock.return_value = t*.016
                if t:
                    d._wheel_tick()
                if period==0 and t==0:
                    d.wheelEvent(self.event(delta=120*count))
                if period and t%period==0 and t//period<count:
                    d.wheelEvent(self.event())
                if not d._wheel_timer.isActive() and t>=(count-1)*period:
                    break
        reports=self.reports
        moves=[y-prev for (_,prev,held),(_,y,on) in zip(reports,reports[1:]) if held and on]
        self.assertGreater(min(moves),0)
        self.assertLessEqual(max(moves),.081*32767)
        distance=sum(moves)/32767
        metrics=d.wheel_metrics
        self.assertAlmostEqual(distance/.12,expected,delta=.003*expected)
        self.assertAlmostEqual(metrics['wheel_effective_milli'],distance*1000/.12,delta=.5*metrics["wheel_started"])
        self.assertAlmostEqual(metrics['wheel_distance_milli'],distance*1000,delta=.5*metrics["wheel_started"])
        self.assertEqual((t-(count-1)*period)*16,tail_ms)
        self.assertEqual(metrics['wheel_steps_requested'],count)
        self.assertEqual(metrics['wheel_steps_limited'],count-expected)
        self.assertEqual(metrics['wheel_started']+metrics['wheel_steps_merged'],expected)
        self.assertFalse(reports[-1][2])

    def test_one_notch(self):
        self.check_sequence(1,1,1,96)

    def test_three_notches(self):
        self.check_sequence(3,0,3,96)

    def test_fast_16ms(self):
        self.check_sequence(12,1,9,128)

    def test_fast_32ms(self):
        self.check_sequence(20,2,20,96)

    def test_burst(self):
        self.check_sequence(30,0,6,192)

    def test_short_space_disables_extension(self):
        self.d.wheelEvent(self.event(y=400,delta=360))
        self.finish()
        self.assertEqual(self.d.wheel_metrics['wheel_steps_merged'],0)
        self.assertEqual(self.d.wheel_metrics['wheel_completed'],3)
        self.assertLess(max(y for _,y,_ in self.reports),.925*32767)

    def test_timer_stall_releases_without_replay(self):
        d=self.d
        d.wheelEvent(self.event(delta=600))
        d._wheel_began-=1
        self.finish()
        self.assertEqual([r[2] for r in self.reports],[True,True,False])
        self.assertEqual(d.wheel_metrics['wheel_steps_discarded'],2)
        self.assertEqual(d.wheel_metrics['wheel_cancel_release'],1)
        self.assertLess(d.wheel_metrics['wheel_effective_milli'],1000)

    def test_six_burst(self):
        self.check_sequence(6,0,6,192)

    def test_six_individual(self):
        self.check_sequence(6,1,6,128)

    def test_sustained_32ms(self):
        self.check_sequence(69,2,69,80)

    def test_sustained_16ms(self):
        self.check_sequence(69,1,38,160)

    def test_edge_keeps_two_pending(self):
        self.d.wheelEvent(self.event(y=400,delta=720))
        self.assertEqual(len(self.d._wheel_pending),2)
        self.finish()
        self.assertEqual(self.d.wheel_metrics['wheel_steps_limited'],3)
        self.assertEqual(self.d.wheel_metrics['wheel_completed'],3)

    def test_expire_third_step_group(self):
        d=self.d
        d.wheelEvent(self.event(delta=720))
        d._expire_wheel(float('inf'))
        self.finish()
        self.assertEqual(d.wheel_metrics['wheel_steps_discarded'],3)
        self.assertEqual(d.wheel_metrics['wheel_completed'],1)
