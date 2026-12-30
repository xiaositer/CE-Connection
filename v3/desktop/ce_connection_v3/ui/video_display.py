"""Qt input intent collection. USB HID report encoding belongs to the core."""
import time
import ctypes
from ctypes import wintypes
from PySide6.QtCore import Qt, Signal, QEvent, QPointF, QSize
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QLabel
from .quality import physical_size


class VideoDisplay(QLabel):
    dismissed = Signal()
    keyboard_report = Signal(int, object)
    mouse_report = Signal(int, int, int, int)
    input_error = Signal()
    release_requested = Signal()
    focused = Signal()

    def __init__(self):
        super().__init__('等待已认证的手机屏幕画面')
        self._source = self._rendered = None
        self.input_enabled = False
        self.pixel_view = False
        self._pan_held = False
        self._activation_press = False
        self._activation_until = 0
        self._offset = (0,0)
        self._drag = None
        self.modifiers = 0
        self.usages = set()
        self.buttons = 0
        self.wheel_delta = 0
        self._anchor = None
        self._remainder = QPointF()
        self._pressed = {}
        self.automatic = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title()
        self.resize(600, 800)

    def _title(self):
        control = '相对鼠标 · 看手机指针 · F8 退出' if self.input_enabled else '只投屏'
        view = '1:1 · 中键拖动 · F9 适应窗口' if self.pixel_view else '适应窗口 · F9 原像素 1:1'
        self.setWindowTitle(f'{view} · {control} · CE-Connection AOA v3')

    def set_pixel_view(self, enabled):
        self.release_all()
        self.pixel_view = bool(enabled)
        self._offset = (0,0)
        self._drag = None
        self._title()
        self._rescale()

    def present(self, image):
        self._source = image
        self._rescale()

    def _rescale(self):
        if self._source is None:return
        rect = self.contentsRect()
        dpr = self.devicePixelRatioF()
        physical = QSize(max(1,physical_size(rect.width(),dpr)),max(1,physical_size(rect.height(),dpr)))
        target = self._source.size()
        if not self.pixel_view:
            target = target.scaled(physical,Qt.AspectRatioMode.KeepAspectRatio)
        target = target.expandedTo(QSize(1,1))
        image = self._source
        if image.size()!=target:
            image = image.scaled(target,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        self._rendered = QPixmap.fromImage(image)
        self._rendered.setDevicePixelRatio(dpr)
        self._clamp()
        self.update()

    def clear(self):
        self._source = self._rendered = None
        self._pan_held = False
        self.set_pixel_view(False)
        super().clear()
        self.update()

    def pixmap(self):
        return self._rendered if self._rendered is not None else super().pixmap()

    def resizeEvent(self,event):
        if self.input_enabled:self.release_all()
        super().resizeEvent(event)
        self._drag = None
        self._rescale()

    def event(self,event):
        result=super().event(event)
        if event.type()==QEvent.Type.DevicePixelRatioChange:
            if self.input_enabled:self.release_all()
            self._drag = None
            self._rescale()
        return result

    def _center(self,pixmap):
        dpr=pixmap.devicePixelRatio()
        rect=self.contentsRect()
        x=(physical_size(rect.width(),dpr)-pixmap.width())//2
        y=(physical_size(rect.height(),dpr)-pixmap.height())//2
        return x,y

    def _clamp(self):
        p=self._rendered
        if p is None:return
        dpr=p.devicePixelRatio()
        rect=self.contentsRect()
        def clamp(space,offset):
            if space>=0:return 0
            center=space//2
            return max(space-center,min(-center,offset))
        self._offset=(clamp(physical_size(rect.width(),dpr)-p.width(),self._offset[0]),
                      clamp(physical_size(rect.height(),dpr)-p.height(),self._offset[1]))

    def _physical_origin(self,pixmap):
        x,y=self._center(pixmap)
        return x+self._offset[0],y+self._offset[1]

    def view_metrics(self):
        x,y=self._physical_origin(self.pixmap())
        return dict(pixel_view=int(self.pixel_view),crop_x=max(0,-x),crop_y=max(0,-y))

    def _origin(self,pixmap):
        x,y=self._physical_origin(pixmap)
        rect=self.contentsRect()
        dpr=pixmap.devicePixelRatio()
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
            self.automatic = False
            self._activation_press = False
            self._activation_until = 0
            self.release_all()
        self.input_enabled = bool(enabled)
        self._title()

    def release_all(self):
        self._anchor = None
        self._remainder = QPointF()
        self._pressed.clear()
        self.unsetCursor()
        had_keys = bool(self.modifiers or self.usages)
        had_mouse = bool(self.buttons)
        self.modifiers = 0
        self.usages.clear()
        self.buttons = 0
        self.wheel_delta = 0
        if had_keys:
            self.keyboard_report.emit(0, ())
        if had_mouse:
            self.mouse_report.emit(0, 0, 0, 0)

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
                Qt.Key.Key_Insert.value:0x49, Qt.Key.Key_Home.value:0x4a, Qt.Key.Key_End.value:0x4d,
                Qt.Key.Key_PageUp.value:0x4b, Qt.Key.Key_PageDown.value:0x4e}.get(key)

    def key_event(self, event, pressed):
        if event.key()==Qt.Key.Key_F8.value:
            if pressed and not event.isAutoRepeat():self.release_requested.emit()
            event.accept()
            return
        if self.automatic:
            event.accept()
            return
        if event.key()==Qt.Key.Key_F9.value:
            if pressed and not event.isAutoRepeat() and self._source is not None:
                self.set_pixel_view(not self.pixel_view)
            event.accept()
            return
        if self._pan_held:
            event.accept()
            return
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
        usage = None if modifier else self.usage(key)
        scan = getattr(event,'nativeScanCode',lambda:0)()
        # A release may have a different Qt symbol after Shift was released.
        token = ('scan',scan) if scan else ('usage',modifier,usage)
        before=(self.modifiers,tuple(sorted(self.usages)))
        if pressed:
            if not modifier and usage is None:
                event.ignore()
                return
            if usage and len(self.usages)>=6 and usage not in self.usages:
                self.input_error.emit()
                event.accept()
                return
            self._pressed.setdefault(token,(modifier,usage))
        else:
            self._pressed.pop(token,None)
        self.modifiers=0
        self.usages.clear()
        for mask,code in self._pressed.values():
            if mask:self.modifiers |= mask
            if code:self.usages.add(code)
        after=(self.modifiers,tuple(sorted(self.usages)))
        if before!=after:self.keyboard_report.emit(*after)
        event.accept()

    def focusNextPrevChild(self, next):
        return False if self.input_enabled else super().focusNextPrevChild(next)

    def keyPressEvent(self, event):
        self.key_event(event, True)

    def keyReleaseEvent(self, event):
        self.key_event(event, False)

    def mouse_button(self, event, pressed):
        if self.automatic:
            event.accept()
            return
        if (self.pixel_view or self._pan_held) and event.button()==Qt.MouseButton.MiddleButton:
            self.release_all()
            self._pan_held = pressed
            self._drag = (event.position(),self._offset) if pressed else None
            event.accept()
            return
        if self._pan_held:
            event.accept()
            return
        if not self.input_enabled or not self.hasFocus():
            event.ignore()
            return
        point = self.mapped_point(event)
        if point is None:
            self.release_all()
            return
        self._button_anchor(event)
        bit = {Qt.MouseButton.LeftButton:1, Qt.MouseButton.RightButton:2,
               Qt.MouseButton.MiddleButton:4}.get(event.button())
        if bit:
            if not pressed and not self.buttons & bit:
                event.accept()
                return
            self.buttons = self.buttons | bit if pressed else self.buttons & ~bit
            self.mouse_report.emit(0, 0, self.buttons, 0)
        event.accept()

    def mousePressEvent(self, event):
        was_enabled=self.input_enabled
        self.setFocus()
        if self._activation_press or time.monotonic()<self._activation_until or (not was_enabled and self.input_enabled):
            self._activation_press=False
            self._activation_until=0
            event.accept()
            return
        self.mouse_button(event, True)

    def mouseDoubleClickEvent(self, event):
        self.mouse_button(event, True)

    def mouseReleaseEvent(self, event):
        self.mouse_button(event, False)

    def mapped_point(self, event):
        rect=self.contentsRect()
        pos=event.position()
        if not (rect.x()<=pos.x()<rect.x()+rect.width() and rect.y()<=pos.y()<rect.y()+rect.height()):
            return None
        pixmap = self.pixmap()
        if pixmap.isNull():
            return None
        size = pixmap.deviceIndependentSize()
        point = event.position()-self._origin(pixmap)
        x,y = point.x(),point.y()
        if not (0 <= x < size.width() and 0 <= y < size.height()):
            return None
        return x,y

    def _relative_move(self,pos):
        if self._anchor is not None:
            total=pos-self._anchor+self._remainder
            dx,dy=round(total.x()),round(total.y())
            self._remainder=total-QPointF(dx,dy)
            count=(max(abs(dx),abs(dy))+126)//127
            last_x=last_y=0
            for i in range(1,count+1):
                if not self.input_enabled or self.automatic or not self.hasFocus():return
                x,y=round(dx*i/count),round(dy*i/count)
                self.mouse_report.emit(x-last_x,y-last_y,self.buttons,0)
                last_x,last_y=x,y
        self._anchor=pos

    def _windows_ready(self):
        return (QApplication.platformName() == 'windows' and self.input_enabled
                and not self.automatic and self.hasFocus() and self.isActiveWindow()
                and self.isVisible())

    def _native_position(self):
        # Per-monitor DPI aware Qt window. Sample the current Windows cursor,
        # never the potentially stale coordinates from a queued WM_MOUSEMOVE.
        point = wintypes.POINT()
        api = ctypes.windll.user32
        hwnd = wintypes.HWND(int(self.winId()))
        if not api.GetCursorPos(ctypes.byref(point)) or not api.ScreenToClient(hwnd, ctypes.byref(point)):
            return None
        return QPointF(point.x, point.y)

    def _native_warp(self, center):
        point = wintypes.POINT(center.x(), center.y())
        api = ctypes.windll.user32
        hwnd = wintypes.HWND(int(self.winId()))
        # A native window can lose foreground before Qt dispatches focusOut.
        foreground = ctypes.WINFUNCTYPE(wintypes.HWND)(("GetForegroundWindow", api))
        return (foreground() == hwnd.value and api.ClientToScreen(hwnd, ctypes.byref(point))
                and api.SetCursorPos(point.x, point.y))

    def _button_anchor(self, event):
        if QApplication.platformName() != 'windows':
            self._anchor = event.position()
        elif self._windows_ready() and self._anchor is None:
            self._anchor = self._native_position()

    def _windows_move(self):
        if not self._windows_ready():
            self.release_all()
            return
        pos = self._native_position()
        p = self.pixmap()
        if pos is None or p.isNull():
            self.release_all()
            return
        dpr = self.devicePixelRatioF()
        rect = self.contentsRect()
        origin = self._origin(p) * dpr
        left = max(rect.x()*dpr, origin.x())
        top = max(rect.y()*dpr, origin.y())
        right = min((rect.x()+rect.width())*dpr, origin.x()+p.deviceIndependentSize().width()*dpr)
        bottom = min((rect.y()+rect.height())*dpr, origin.y()+p.deviceIndependentSize().height()*dpr)
        inside = left <= pos.x() < right and top <= pos.y() < bottom
        in_window = 0 <= pos.x() < self.width()*dpr and 0 <= pos.y() < self.height()*dpr
        if not inside and (self._anchor is None or (not in_window and not self.buttons)):
            self.release_all()
            return
        # Preserve the final delta when an anchored cursor overshoots into a
        # letterbox or crosses an edge under Qt implicit drag capture.
        self._relative_move(pos)
        if not self._windows_ready() or min(right-left, bottom-top) < 64*dpr:
            return
        self.setCursor(Qt.CursorShape.BlankCursor)
        if min(pos.x()-left,pos.y()-top,right-pos.x(),bottom-pos.y()) < 24*dpr:
            center = QPointF((left+right)/2, (top+bottom)/2).toPoint()
            if not self._native_warp(center):
                self.release_all()
                return
            self._anchor = self._native_position()
            if self._anchor is None or (self._anchor-QPointF(center)).manhattanLength() > 8*dpr:
                self.release_all()

    def mouseMoveEvent(self, event):
        if self.automatic:
            event.accept()
            return
        if self._drag is not None:
            start,(x,y)=self._drag
            delta=(event.position()-start)*self.devicePixelRatioF()
            self._offset=(x+round(delta.x()),y+round(delta.y()))
            self._clamp()
            self.update()
            event.accept()
            return
        # Resize, DPR changes or F9 can interrupt a drag before release.
        if self._pan_held:
            event.accept()
            return
        if self.input_enabled and QApplication.platformName() == 'windows':
            self._windows_move()
            event.accept()
            return
        point = self.mapped_point(event)
        if self.input_enabled and point is None:
            self.release_all()
        elif self.input_enabled and self.hasFocus():
            self._relative_move(event.position())
        event.accept()

    def wheelEvent(self, event):
        if self.automatic:
            event.accept()
            return
        if self._pan_held:
            event.accept()
            return
        if self.input_enabled and self.hasFocus():
            point = self.mapped_point(event)
            if point is None:
                self.release_all()
                event.accept()
                return
            self._button_anchor(event)
            self.wheel_delta += event.angleDelta().y()
            steps = int(self.wheel_delta / 120)
            self.wheel_delta -= steps * 120
            wheel = max(-127, min(127, steps))
            if wheel:
                self.mouse_report.emit(0, 0, self.buttons, wheel)
            event.accept()
        else:
            event.ignore()

    def focusInEvent(self,event):
        super().focusInEvent(event)
        before=self.input_enabled
        self.focused.emit()
        self._activation_press=(not before and self.input_enabled and
                                event.reason()==Qt.FocusReason.MouseFocusReason)
        if not before and self.input_enabled and event.reason()==Qt.FocusReason.ActiveWindowFocusReason:
            # Native activation may precede the triggering press on Windows.
            self._activation_until=time.monotonic()+.15

    def focusOutEvent(self, event):
        self._drag = None
        self._pan_held = False
        if self.input_enabled:
            self.release_requested.emit()
        self.release_all()
        super().focusOutEvent(event)

    def leaveEvent(self, event):
        # Windows supplies an implicit grab during a drag; focus loss still revokes.
        if not (self.buttons and self._windows_ready() and QApplication.mouseButtons()):
            self.release_all()
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.release_all()
        self.clear()
        self.dismissed.emit()
        event.accept()
