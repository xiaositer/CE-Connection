"""Offline portrait diagnostics. No device access or system-wide input."""
import os
import struct
import unittest


os.environ["QT_SCALE_FACTOR"] = "1.25"
from hid_benchmark import VirtualSession
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QImage, QWheelEvent, QMouseEvent, QKeyEvent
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
        self.assertEqual(sum(r[1] for r in reports), 250)
        self.assertEqual(sum(r[2] for r in reports), 125)
        self.assertTrue(all(b == wheel == 0 and 0 <= x <= 127 and 0 <= y <= 127
                            for b, x, y, wheel in reports))
        self.move(140, 100)
        self.assertEqual(self.reports(), [(0, -125, -62, 0), (0, -125, -63, 0)])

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
        self.assertEqual(self.reports(), [(1, 0, 0, 0), (1, 94, 0, 0),
                                         (1, 94, 0, 0), (0, 0, 0, 0)])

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
        self.move(300,400)
        QTest.keyClick(self.display, Qt.Key.Key_Shift)
        self.assertEqual(self.reports(), [(2,) + (0,) * 7, (0,) * 8])

    def test_06_chord(self):
        """组合键：Ctrl+A 依次按下并逆序释放"""
        self.move(300,400)
        QTest.keyClick(self.display, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        ctrl = (1,) + (0,) * 7
        self.assertEqual(self.reports(), [ctrl, (1, 0, 4) + (0,) * 5, ctrl, (0,) * 8])


    def test_07_fast_keys(self):
        """快速输入：连续 12 键按下与松开均按序出队"""
        self.move(300,400)
        expected = []
        for i in range(12):
            QTest.keyClick(self.display, Qt.Key(Qt.Key.Key_A.value + i))
            expected.extend([(0, 0, 4+i) + (0,) * 5, (0,) * 8])
        self.assertEqual(self.reports(), expected)

    def test_08_hold(self):
        """长按：主机自动重复不触发额外报告，最终松开归零"""
        self.move(300,400)
        d = self.display
        QTest.keyPress(d, Qt.Key.Key_A)
        for kind in (QEvent.Type.KeyRelease, QEvent.Type.KeyPress):
            self.app.sendEvent(d, QKeyEvent(kind, Qt.Key.Key_A.value,
                              Qt.KeyboardModifier.NoModifier, "a", True))
        self.assertEqual(self.reports(), [(0, 0, 4) + (0,) * 5])
        QTest.keyRelease(d, Qt.Key.Key_A)
        self.assertEqual(self.reports(), [(0,) * 8])


    def test_09_speed_and_return(self):
        """慢移快移往返，125% 缩放无累计偏差"""
        self.move(220, 400)
        for stride in (1, 20, 80):
            for start, sign in ((220, 1), (380, -1)):
                for delta in range(stride, 161, stride):
                    self.move(start + sign*delta, 400)
                reports = self.reports()
                self.assertEqual(sum(r[1] for r in reports), sign*200)
                self.assertTrue(all(r[0] == r[2] == r[3] == 0 for r in reports))

    def test_10_pause_and_resume(self):
        """拖出黑边释放并暂停键鼠，跨边移入不跳变"""
        d = self.display
        self.move(300, 400)
        QTest.mousePress(d, self.left, pos=self.center)
        QTest.keyPress(d, Qt.Key.Key_Shift)
        self.move(490, 400, self.left)
        self.assertEqual(self.reports(), [(1,0,0,0),(2,)+(0,)*7,(0,)*8,(0,)*4])
        QTest.keyClick(d, Qt.Key.Key_A)
        self.move(100, 400)
        self.move(130, 400, self.left)
        QTest.mouseRelease(d, self.left, pos=QPoint(130,400))
        self.assertEqual(self.reports(), [])
        self.move(134, 400)
        QTest.keyClick(d, Qt.Key.Key_Shift)
        self.assertEqual(self.reports(), [(0,5,0,0),(2,)+(0,)*7,(0,)*8])


class AbsoluteWindow(VirtualSession):
    """真实 Qt 事件到虚拟 USB 单触点，误差按实际绘制像素反算。"""
    touch = True
    left = Qt.MouseButton.LeftButton
    middle = Qt.MouseButton.MiddleButton

    def setUp(self):
        super().setUp()
        self.d = self.view.display
        self.assertEqual(self.view.active_profile, 2)
        self.assertEqual(self.d.devicePixelRatioF(), 1.25)
        self.frame(600, 800, 858, 1918)

    def frame(self, width, height, image_w, image_h):
        self.d.resize(width, height)
        image = QImage(image_w, image_h, QImage.Format.Format_RGB888)
        image.fill(Qt.GlobalColor.black)
        self.d.present(image)
        self.app.processEvents()

    def drain(self):
        self.view.session._control_tick()
        samples = []
        for req, hid, data in self.usb.calls:
            if req == 57:
                self.assertEqual(hid, 3)
                tip, contact, x, y, count = struct.unpack("<BBHHB", data)
                self.assertEqual((contact, count), (0, 1))
                self.assertTrue(x <= 32767 and y <= 32767)
                samples.append((tip, x, y))
        self.usb.calls.clear()
        return samples

    def move(self, pos, button):
        p = QPointF(pos)
        self.app.sendEvent(self.d, QMouseEvent(
            QEvent.Type.MouseMove, p, self.d.mapToGlobal(p),
            Qt.MouseButton.NoButton, button, Qt.KeyboardModifier.NoModifier))

    def verify_point(self, pos, box):
        # Fixed test geometry, independent of production mapped_point().
        ox, oy, w, h = box
        QTest.mouseClick(self.d, self.left, pos=pos)
        start, end = self.drain()
        tip, x, y = start
        self.assertEqual(tip, 1)
        self.assertEqual(end, (0, x, y))
        self.assertAlmostEqual(ox + x * (w - 1) / 32767, pos.x() * 1.25, delta=1)
        self.assertAlmostEqual(oy + y * (h - 1) / 32767, pos.y() * 1.25, delta=1)

    def test_fit(self):
        """横竖屏与窗口缩放：九宫格落点偏差不超过一个绘制像素，黑边零触点"""
        for geometry, box, margin in [
            ((600,800,858,1918), (151,0,447,1000), QPoint(120,400)),
            ((800,600,1918,858), (0,151,1000,447), QPoint(400,120)),
            ((400,400,600,1200), (125,0,250,500), QPoint(300,200)),
        ]:
            self.frame(*geometry)
            ox, oy, w, h = box
            self.assertEqual(self.d.pixmap().size().toTuple(), (w,h))
            QTest.mouseClick(self.d,self.left,pos=margin)
            self.assertEqual(self.drain(), [])
            for x in (.01,.5,.99):
                for y in (.01,.5,.99):
                    self.verify_point(QPoint(round((ox+x*w)/1.25), round((oy+y*h)/1.25)), box)

    def test_pan(self):
        """1:1 双轴平移后验证裁剪偏移，中键不发送触点"""
        self.d.set_pixel_view(True)
        QTest.mousePress(self.d,self.middle,pos=QPoint(300,400))
        self.move(QPoint(320,360),self.middle)
        QTest.mouseRelease(self.d,self.middle,pos=QPoint(320,360))
        self.assertEqual(self.drain(), [])
        for pos in (QPoint(5,5), QPoint(300,400), QPoint(595,795)):
            self.verify_point(pos, (-29,-509,858,1918))

    def test_burst(self):
        """快速点击一百次，四次点击后轮询队列，逐对校验按下和抬起"""
        for _ in range(25):
            for x in (180,240,300,360):
                QTest.mouseClick(self.d,self.left,pos=QPoint(x,400))
            reports = self.drain()
            self.assertEqual([r[0] for r in reports], [1,0]*4)
            self.assertEqual(len({r[1] for r in reports}),4)
            for start,end in zip(reports[::2],reports[1::2]):
                self.assertEqual(start[1:],end[1:])

    def test_drag(self):
        """连续二十轮往返拖动，验证移动顺序及每轮末点释放"""
        for _ in range(20):
            QTest.mousePress(self.d,self.left,pos=QPoint(180,400))
            reports = self.drain()
            for x in (220,280,340,390,340,280,220,180):
                self.move(QPoint(x,400),self.left)
                reports.extend(self.drain())
            QTest.mouseRelease(self.d,self.left,pos=QPoint(180,400))
            reports.extend(self.drain())
            self.assertEqual([p[0] for p in reports],[1]*9+[0])
            xs = [p[1] for p in reports]
            self.assertEqual(xs[:5],sorted(set(xs)))
            self.assertEqual(xs[4:9],xs[:5][::-1])
            self.assertEqual(reports[-1][1:],reports[0][1:])

    def test_wheel(self):
        """滚轮向下上推，向上下拉，均为完整的单指滑动"""
        p = QPointF(300,400)
        for delta in (-120,120):
            self.app.sendEvent(self.d,QWheelEvent(
                p,self.d.mapToGlobal(p),QPoint(),QPoint(0,delta),
                Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False))
            reports = self.drain()
            for _ in range(80):
                if reports and reports[-1][0]==0:
                    break
                QTest.qWait(10)
                reports.extend(self.drain())
            self.assertGreaterEqual(len(reports),3)
            self.assertEqual([r[0] for r in reports],[1]*(len(reports)-1)+[0])
            self.assertEqual(len({r[1] for r in reports}),1)
            ys = [r[2] for r in reports]
            self.assertEqual(ys,sorted(ys,reverse=delta<0))
            self.assertGreater((ys[-1]-ys[0])*delta,0)


if __name__ == "__main__":
    print("离线自动测试 | Qt → AOA 控制队列 → 虚拟 USB | 不验证手机接收或响应时间", flush=True)
    unittest.main(verbosity=2)
