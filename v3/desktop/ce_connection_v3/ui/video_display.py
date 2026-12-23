"""Qt input intent collection. USB HID report encoding belongs to the core."""
from PySide6.QtCore import Qt, Signal, QEvent, QPointF, QSize
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QLabel


class VideoDisplay(QLabel):
    dismissed = Signal()
    keyboard_report = Signal(int, object)
    mouse_report = Signal(int, int, int, int)
    input_error = Signal()
    release_requested = Signal()

    def __init__(self):
        super().__init__('等待已认证的手机屏幕画面')
        self._source = self._rendered = None
        self.input_enabled = False
        self.modifiers = 0
        self.usages = set()
        self.buttons = 0
        self.wheel_delta = 0
        self.hid_position = (16384, 16384)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWindowTitle('CE-Connection AOA v3 · 只投屏')
        self.resize(600, 800)

    def present(self, image):
        self._source = image
        self._rescale()

    def _rescale(self):
        if self._source is None:return
        rect = self.contentsRect()
        dpr = self.devicePixelRatioF()
        physical = QSize(max(1,round(rect.width()*dpr)),max(1,round(rect.height()*dpr)))
        target = self._source.size().scaled(physical,Qt.AspectRatioMode.KeepAspectRatio)
        target = target.expandedTo(QSize(1,1))
        image = self._source
        if image.size()!=target:
            image = image.scaled(target,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        self._rendered = QPixmap.fromImage(image)
        self._rendered.setDevicePixelRatio(dpr)
        self.update()

    def clear(self):
        self._source = self._rendered = None
        super().clear()
        self.update()

    def pixmap(self):
        return self._rendered if self._rendered is not None else super().pixmap()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._rescale()

    def event(self,event):
        result=super().event(event)
        if event.type()==QEvent.Type.DevicePixelRatioChange:
            self._rescale()
        return result

    def _origin(self,pixmap):
        dpr=pixmap.devicePixelRatio()
        rect=self.contentsRect()
        x=(round(rect.width()*dpr)-pixmap.width())//2
        y=(round(rect.height()*dpr)-pixmap.height())//2
        return QPointF(rect.x()+x/dpr,rect.y()+y/dpr)

    def paintEvent(self,event):
        if self._rendered is None:
            super().paintEvent(event)
            return
        painter=QPainter(self)
        try:
            painter.drawPixmap(self._origin(self._rendered),self._rendered)
        finally:
            painter.end()

    def enable_input(self, enabled):
        if not enabled:
            self.release_all()
        self.input_enabled = bool(enabled)
        self.setWindowTitle('CE-Connection AOA v3 · 绝对 HID 游标/键盘（精度未验证）' if enabled else 'CE-Connection AOA v3 · 只投屏')

    def release_all(self):
        had_keys = bool(self.modifiers or self.usages)
        had_mouse = bool(self.buttons)
        self.modifiers = 0
        self.usages.clear()
        self.buttons = 0
        self.wheel_delta = 0
        if had_keys:
            self.keyboard_report.emit(0, ())
        if had_mouse:
            self.mouse_report.emit(*self.hid_position, 0, 0)

    @staticmethod
    def usage(key):
        # Qt may deliver punctuation as a shifted symbol on US layouts.
        shifted = '!@#$%^&*()_+{}|:"~<>?'
        if key in map(ord, shifted):
            return (0x1e,0x1f,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,
                    0x2d,0x2e,0x2f,0x30,0x31,0x33,0x34,0x35,0x36,0x37,0x38)[shifted.index(chr(key))]
        if Qt.Key.Key_A.value <= key <= Qt.Key.Key_Z.value:
            return 4 + key - Qt.Key.Key_A.value
        if Qt.Key.Key_1.value <= key <= Qt.Key.Key_9.value:
            return 0x1e + key - Qt.Key.Key_1.value
        if Qt.Key.Key_F1.value <= key <= Qt.Key.Key_F12.value:
            return 0x3a + key - Qt.Key.Key_F1.value
        return {Qt.Key.Key_0.value:0x27, Qt.Key.Key_Return.value:0x28,
                Qt.Key.Key_Enter.value:0x28, Qt.Key.Key_Escape.value:0x29,
                Qt.Key.Key_Backspace.value:0x2a, Qt.Key.Key_Tab.value:0x2b, Qt.Key.Key_Backtab.value:0x2b,
                Qt.Key.Key_Space.value:0x2c, Qt.Key.Key_Right.value:0x4f,
                Qt.Key.Key_Left.value:0x50, Qt.Key.Key_Down.value:0x51,
                Qt.Key.Key_Up.value:0x52, Qt.Key.Key_Delete.value:0x4c,
                Qt.Key.Key_Minus.value:0x2d, Qt.Key.Key_Equal.value:0x2e,
                Qt.Key.Key_BracketLeft.value:0x2f, Qt.Key.Key_BracketRight.value:0x30,
                Qt.Key.Key_Backslash.value:0x31, Qt.Key.Key_Semicolon.value:0x33,
                Qt.Key.Key_Apostrophe.value:0x34, Qt.Key.Key_QuoteLeft.value:0x35,
                Qt.Key.Key_Comma.value:0x36, Qt.Key.Key_Period.value:0x37,
                Qt.Key.Key_Slash.value:0x38, Qt.Key.Key_CapsLock.value:0x39,
                Qt.Key.Key_Home.value:0x4a, Qt.Key.Key_End.value:0x4d,
                Qt.Key.Key_PageUp.value:0x4b, Qt.Key.Key_PageDown.value:0x4e}.get(key)

    def key_event(self, event, pressed):
        if not self.input_enabled or not self.hasFocus():
            event.ignore()
            return
        if event.isAutoRepeat():
            event.accept()
            return
        key = event.key()
        modifier = {Qt.Key.Key_Control.value:1, Qt.Key.Key_Shift.value:2,
                    Qt.Key.Key_Alt.value:4, Qt.Key.Key_Meta.value:8,
                    Qt.Key.Key_AltGr.value:64}.get(key)
        if modifier is not None:
            self.modifiers = (self.modifiers | modifier) if pressed else (self.modifiers & ~modifier)
        else:
            usage = self.usage(key)
            if usage is None:
                event.ignore()
                return
            if pressed:
                if len(self.usages) >= 6 and usage not in self.usages:
                    self.input_error.emit()
                    event.accept()
                    return
                self.usages.add(usage)
            else:
                self.usages.discard(usage)
        self.keyboard_report.emit(self.modifiers, tuple(sorted(self.usages)))
        event.accept()

    def focusNextPrevChild(self, next):
        return False if self.input_enabled else super().focusNextPrevChild(next)

    def keyPressEvent(self, event):
        self.key_event(event, True)

    def keyReleaseEvent(self, event):
        self.key_event(event, False)

    def mouse_button(self, event, pressed):
        if not self.input_enabled or not self.hasFocus():
            event.ignore()
            return
        point = self.mapped_point(event)
        if point is None:
            self.release_all()
            return
        self.hid_position = point
        bit = {Qt.MouseButton.LeftButton:1, Qt.MouseButton.RightButton:2,
               Qt.MouseButton.MiddleButton:4}.get(event.button())
        if bit:
            self.buttons = self.buttons | bit if pressed else self.buttons & ~bit
            self.mouse_report.emit(*self.hid_position, self.buttons, 0)
        event.accept()

    def mousePressEvent(self, event):
        self.setFocus()
        self.mouse_button(event, True)

    def mouseDoubleClickEvent(self, event):
        self.mouse_button(event, True)

    def mouseReleaseEvent(self, event):
        self.mouse_button(event, False)

    def mapped_point(self, event):
        pixmap = self.pixmap()
        if pixmap.isNull():
            return None
        size = pixmap.deviceIndependentSize()
        point = event.position()-self._origin(pixmap)
        x,y = point.x(),point.y()
        if not (0 <= x < size.width() and 0 <= y < size.height()):
            return None
        return (min(32767, int(x * 32767 / max(1, size.width() - 1))),
                min(32767, int(y * 32767 / max(1, size.height() - 1))))

    def mouseMoveEvent(self, event):
        point = self.mapped_point(event)
        if self.input_enabled and point is None:
            self.release_all()
        elif self.input_enabled and self.hasFocus():
            self.hid_position = point
            self.mouse_report.emit(*point, self.buttons, 0)
        event.accept()

    def wheelEvent(self, event):
        if self.input_enabled and self.hasFocus():
            point = self.mapped_point(event)
            if point is None:
                self.release_all()
                event.accept()
                return
            self.hid_position = point
            self.wheel_delta += event.angleDelta().y()
            steps = int(self.wheel_delta / 120)
            self.wheel_delta -= steps * 120
            wheel = max(-127, min(127, steps))
            if wheel:
                self.mouse_report.emit(*self.hid_position, self.buttons, wheel)
            event.accept()
        else:
            event.ignore()

    def focusOutEvent(self, event):
        if self.input_enabled:
            self.release_requested.emit()
        self.release_all()
        super().focusOutEvent(event)

    def leaveEvent(self, event):
        # Pointer exit releases held inputs. Actual focus loss revokes control.
        self.release_all()
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.release_all()
        self.clear()
        self.dismissed.emit()
        event.accept()
