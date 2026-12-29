"""Offline portrait diagnostics. No device access or system-wide input."""
import os
import struct
import unittest

os.environ["QT_SCALE_FACTOR"] = "1.25"
from hid_benchmark import VirtualSession
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QImage, QWheelEvent, QMouseEvent
from PySide6.QtTest import QTest


class Portrait(VirtualSession):
    left = Qt.MouseButton.LeftButton
    center = QPoint(300, 400)

    def setUp(self):
        super().setUp()
        self.display = d = self.view.display
        d.resize(600, 800)
        image = QImage(858, 1918, QImage.Format.Format_RGB888)
        image.fill(Qt.GlobalColor.black)
        d.present(image)
        self.app.processEvents()
        self.assertEqual(d.devicePixelRatioF(), 1.25)
        self.assertEqual(d.pixmap().size().toTuple(), (447, 1000))

    def reports(self):
        self.view.session._control_tick()
        result = [struct.unpack({1: "8B", 2: "<BHHb"}[hid], data)
                  for request, hid, data in self.usb.calls if request == 57]
        self.usb.calls.clear()
        return result

    def test_01_move(self):
        """移动定位：左上、中央、右下，误差不超过一个绘制像素"""
        # QTest.mouseMove rounds global coordinates through the offscreen screen.
        # Send exact local positions at fractional DPR, including both edges.
        for x, y in [(0, 0), (224, 500), (446, 999)]:
            p = QPointF((151 + x) / 1.25, y / 1.25)
            self.app.sendEvent(self.display, QMouseEvent(
                QEvent.Type.MouseMove, p, self.display.mapToGlobal(p),
                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier))
            (buttons, hx, hy, wheel), = self.reports()
            self.assertEqual((buttons, wheel), (0, 0))
            self.assertAlmostEqual(hx * 446 / 32767, x, delta=1)
            self.assertAlmostEqual(hy * 999 / 32767, y, delta=1)

    def test_02_click(self):
        """单击：黑边不发送，中央按下与释放坐标相同"""
        for x in (120, 479):
            QTest.mouseClick(self.display, self.left, pos=QPoint(x, 400))
        self.assertEqual(self.reports(), [])
        QTest.mouseClick(self.display, self.left, pos=self.center)
        press, release = self.reports()
        self.assertEqual(press[0], 1)
        self.assertEqual(release, (0, *press[1:3], 0))

    def test_03_drag(self):
        """拖动：持续按住左键向右移动，终点释放"""
        d = self.display
        QTest.mousePress(d, self.left, pos=QPoint(150, 400))
        QTest.mouseMove(d, self.center)
        QTest.mouseRelease(d, self.left, pos=self.center)
        start, move, end = self.reports()
        self.assertEqual((start[0], move[0], end[0]), (1, 1, 0))
        self.assertLess(start[1], move[1])
        self.assertEqual(start[2], move[2])
        self.assertEqual(move[1:], end[1:])

    def test_04_scroll(self):
        """滚轮：两次半格合并，反向一格"""
        p = QPointF(self.center)
        for delta in (60, 60, -120):
            self.app.sendEvent(self.display, QWheelEvent(
                p, p, QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        up, down = self.reports()
        self.assertEqual((up[0], up[3], down[3]), (0, 1, -1))
        self.assertEqual(up[:3], down[:3])

    def test_05_shift(self):
        """左 Shift：修饰位按下后归零"""
        QTest.keyClick(self.display, Qt.Key.Key_Shift)
        self.assertEqual(self.reports(), [(2,) + (0,) * 7, (0,) * 8])

    def test_06_chord(self):
        """组合键：Ctrl+A 依次按下并逆序释放"""
        QTest.keyClick(self.display, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        ctrl = (1,) + (0,) * 7
        self.assertEqual(self.reports(), [ctrl, (1, 0, 4) + (0,) * 5, ctrl, (0,) * 8])


if __name__ == "__main__":
    print("离线自动测试 | Qt → AOA 控制队列 → 虚拟 USB | 不验证手机接收或响应时间", flush=True)
    unittest.main(verbosity=2)
