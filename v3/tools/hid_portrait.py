"""Offline portrait diagnostics. No device access or system-wide input."""
import os
import struct
import unittest
from unittest.mock import patch


os.environ["QT_SCALE_FACTOR"] = "1.25"
from hid_benchmark import VirtualSession
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QImage, QWheelEvent, QMouseEvent, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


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
        for _ in range(4):
            self.view.session._control_tick()
        result = [struct.unpack({1: "8B", 2: "<Bbbb"}[hid], data)
                  for request, hid, data in self.usb.calls if request == 57]
        self.usb.calls.clear()
        return result

    def move(self, x, y, buttons=Qt.MouseButton.NoButton):
        pos = QPointF(x, y)
        self.app.sendEvent(self.display, QMouseEvent(
            QEvent.Type.MouseMove, pos, self.display.mapToGlobal(pos),
            Qt.MouseButton.NoButton, buttons, Qt.KeyboardModifier.NoModifier))

    def test_01_move(self):
        """相对移动：首次只建锚，连续位移累加，负向长距离拆分"""
        self.move(140, 100)
        self.assertEqual(self.reports(), [])
        for i in range(1, 201):
            self.move(140 + i, 100 + i * .5)
        reports = self.reports()
        self.assertEqual(sum(r[1] for r in reports), 200)
        self.assertEqual(sum(r[2] for r in reports), 100)
        self.assertTrue(all(b == wheel == 0 and 0 <= x <= 127 and 0 <= y <= 127
                            for b, x, y, wheel in reports))
        self.move(140, 100)
        self.assertEqual(self.reports(), [(0, -100, -50, 0)] * 2)

    def test_02_click(self):
        """单击：黑边不发送，按下与释放均不移动"""
        for x in (120, 479):
            QTest.mouseClick(self.display, self.left, pos=QPoint(x, 400))
        self.assertEqual(self.reports(), [])
        QTest.mouseClick(self.display, self.left, pos=self.center)
        press, release = self.reports()
        self.assertEqual(press, (1, 0, 0, 0))
        self.assertEqual(release, (0, *press[1:3], 0))

    def test_03_drag(self):
        """拖动：持续按住左键向右移动，终点释放"""
        d = self.display
        QTest.mousePress(d, self.left, pos=QPoint(150, 400))
        self.move(300, 400, self.left)
        QTest.mouseRelease(d, self.left, pos=self.center)
        self.assertEqual(self.reports(), [(1, 0, 0, 0), (1, 75, 0, 0),
                                         (1, 75, 0, 0), (0, 0, 0, 0)])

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


    def test_07_fast_keys(self):
        """快速输入：连续 12 键按下与松开均按序出队"""
        expected = []
        for i in range(12):
            QTest.keyClick(self.display, Qt.Key(Qt.Key.Key_A.value + i))
            expected.extend([(0, 0, 4+i) + (0,) * 5, (0,) * 8])
        self.assertEqual(self.reports(), expected)

    def test_08_hold(self):
        """长按：主机自动重复不触发额外报告，最终松开归零"""
        d = self.display
        QTest.keyPress(d, Qt.Key.Key_A)
        for kind in (QEvent.Type.KeyRelease, QEvent.Type.KeyPress):
            self.app.sendEvent(d, QKeyEvent(kind, Qt.Key.Key_A.value,
                              Qt.KeyboardModifier.NoModifier, "a", True))
        self.assertEqual(self.reports(), [(0, 0, 4) + (0,) * 5])
        QTest.keyRelease(d, Qt.Key.Key_A)
        self.assertEqual(self.reports(), [(0,) * 8])


    def test_09_windows_speed_and_return(self):
        """Windows 物理位移：慢移快移往返，125% 缩放无累计偏差"""
        d = self.display
        with patch.object(QApplication, 'platformName', return_value='windows'), \
                patch.object(d, '_native_position') as position, \
                patch.object(d, '_native_warp') as warp:
            position.return_value = QPointF(275, 500)
            self.move(220, 400)
            for stride in (1, 20, 100):
                for start, sign in ((275, 1), (475, -1)):
                    for delta in range(stride, 201, stride):
                        position.return_value = QPointF(start + sign*delta, 500)
                        self.move(round(position.return_value.x()/1.25), 400)
                    reports = self.reports()
                    self.assertEqual(sum(r[1] for r in reports), sign*200)
                    self.assertTrue(all(r[0] == r[2] == r[3] == 0 for r in reports))
            warp.assert_not_called()


    def test_10_windows_late_edge_and_overshoot(self):
        """Windows 回中：迟到边缘事件不重复发送，越过黑边保留末段"""
        d = self.display
        for edge, queued in ((466, [470, 300]), (490, [300])):
            d.release_all()
            samples = [QPointF(375, 500), QPointF(round(edge*1.25), 500),
                       QPointF(375, 500)] + [QPointF(375, 500)]*len(queued) + [QPointF(368, 500)]
            with patch.object(QApplication, 'platformName', return_value='windows'), \
                    patch.object(d, '_native_position', side_effect=samples), \
                    patch.object(d, '_native_warp', return_value=True) as warp:
                for x in (300, edge, *queued, 294):
                    self.move(x, 400)
                    if x == edge:
                        forward = self.reports()
                        self.assertEqual(sum(r[1] for r in forward), round(edge*1.25)-375)
                self.assertEqual(self.reports(), [(0, -7, 0, 0)])
                warp.assert_called_once()


if __name__ == "__main__":
    print("离线自动测试 | Qt → AOA 控制队列 → 虚拟 USB | 不验证手机接收或响应时间", flush=True)
    unittest.main(verbosity=2)
