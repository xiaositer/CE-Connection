"""Qt input intent collection. USB HID report encoding belongs to the core."""
import time
from math import ceil
from collections import Counter
from PySide6.QtCore import Qt, Signal, QEvent, QPointF, QSize, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QLabel
from .quality import physical_size


WHEEL_FIELDS = ('wheel_started','wheel_completed','wheel_cancelled','wheel_edge_skip',
                'wheel_cancel_reverse','wheel_cancel_pointer','wheel_cancel_input','wheel_cancel_release',
                'wheel_steps_limited','wheel_steps_discarded','wheel_steps_requested',
                'wheel_steps_merged','wheel_distance_milli','wheel_effective_milli')


class VideoDisplay(QLabel):
    dismissed = Signal()
    keyboard_report = Signal(int, object)
    touch_report = Signal(int, int, bool)
    mouse_report = Signal(int, int, int, int)
    input_error = Signal()
    focus_lost = Signal()
    paused = False
    grant_pending = False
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
        self.touch_mode = False
        self.touch_wheel = False
        self.wheel_metrics = Counter()
        self._wheel_timer = QTimer(self)
        self._wheel_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._wheel_timer.setInterval(16)
        self._wheel_timer.timeout.connect(self._wheel_tick)
        self._wheel_path = []
        self._wheel_pending = []
        self._wheel_direction = 0
        self._wheel_origin = None
        self._contact = None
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
        mode = ('MT 触控 · 滚轮滑动' if self.touch_wheel else '旧单点') if self.touch_mode else '相对鼠标'
        control = f'画面内控制 · 移出暂停 · {mode}' if self.input_enabled else '只投屏'
        view = '1:1 · 中键拖动 · F9 适应窗口' if self.pixel_view else '适应窗口 · F9 原像素 1:1'
        if not self.input_enabled:
            control = '控制暂停 · 聚焦恢复' if self.paused else ('等待控制' if self.grant_pending else '只投屏')
        self.setWindowTitle(f'{control} · {view} · CE-Connection AOA v3')

    def pending_control(self, pending):
        self.grant_pending = pending
        self._title()

    def set_pixel_view(self, enabled):
        self.release_all()
        self.pixel_view = bool(enabled)
        self._offset = (0,0)
        self._drag = None
        self._title()
        self._rescale()

    def present(self, image):
        if self.input_enabled and self._source is not None and self._source.size() != image.size():
            self.release_all()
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
        self._stop_wheel()
        self._anchor = None
        self._remainder = QPointF()
        self._pressed.clear()
        had_keys = bool(self.modifiers or self.usages)
        had_mouse = bool(self.buttons)
        self.modifiers = 0
        self.usages.clear()
        self.buttons = 0
        self.wheel_delta = 0
        if had_keys:
            self.keyboard_report.emit(0, ())
        if self._contact is not None:
            point, self._contact = self._contact, None
            self.touch_report.emit(*point, False)
        elif had_mouse:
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
        if pressed:self._stop_wheel(reason='input')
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
        # Only an in-image pointer sample can resume manual keyboard forwarding.
        if self._anchor is None:
            event.accept()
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
        # Windows Qt exposes extended scan codes with an extra flag.
        right = {1:(0x11d,0xe01d),2:(0x36,),4:(0x138,0xe038),8:(0x15c,0xe05c,0x5c)}
        vk = getattr(event,'nativeVirtualKey',lambda:0)()
        if modifier in right and (scan in right[modifier] or vk in (0xa1,0xa3,0xa5,0x5c)):
            modifier <<= 4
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
        if pressed:self._stop_wheel(reason='input')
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
        self._anchor = event.position() * self.devicePixelRatioF()
        if self.touch_mode:
            if event.button() == Qt.MouseButton.LeftButton and pressed != bool(self.buttons):
                self._touch(point, pressed)
            event.accept()
            return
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

    def _touch(self, point, down):
        # mapped_point already subtracts the actual origin including 1:1 pan.
        pixmap = self.pixmap()
        def axis(value, pixels):
            physical = value * pixmap.devicePixelRatio()
            return min(32767, round(32767 * physical / max(1, pixels-1)))
        xy = axis(point[0], pixmap.width()), axis(point[1], pixmap.height())
        if down and self._contact == xy:
            return
        if down and self._wheel_timer.isActive() and self._contact is not None:
            previous = self._wheel_travel
            self._wheel_travel += abs(xy[1]-self._contact[1])
            for field,scale in (('wheel_distance_milli',32767),('wheel_effective_milli',32767*.12)):
                self.wheel_metrics[field] += round(self._wheel_travel*1000/scale)-round(previous*1000/scale)
        self.buttons = int(down)
        self._contact = xy if down else None
        self.touch_report.emit(*xy, down)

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
        point = self.mapped_point(event)
        if self.input_enabled and point is None:
            self.release_all()
        elif self.input_enabled and self.hasFocus():
            if self.touch_mode:
                self._anchor = event.position() * self.devicePixelRatioF()
                if self._wheel_timer.isActive():
                    if self._wheel_moved(point):
                        self._stop_wheel(reason='pointer')
                elif self._contact is not None:
                    self._touch(point, True)
            else:
                self._relative_move(event.position() * self.devicePixelRatioF())
        event.accept()

    def _stop_wheel(self, completed=False, reason='release'):
        if not completed:
            self.wheel_metrics['wheel_steps_discarded'] += len(self._wheel_pending)
            self._wheel_pending.clear()
        self._wheel_origin = None
        self._wheel_path.clear()
        self.wheel_delta = 0
        if not self._wheel_timer.isActive():
            return
        self._wheel_timer.stop()
        if not completed:
            self.wheel_metrics['wheel_cancel_'+reason] += 1
        self.wheel_metrics['wheel_completed' if completed else 'wheel_cancelled'] += 1
        self.buttons = 0
        if self._contact is not None:
            point, self._contact = self._contact, None
            self.touch_report.emit(*point, False)

    def _wheel_ready(self):
        return (self.input_enabled and self.touch_mode and self.touch_wheel and self.hasFocus()
                and not self.automatic and not self._pan_held and not self._pressed)

    def _wheel_length(self, point, direction, steps=1):
        p = self.pixmap()
        size, origin, rect = p.deviceIndependentSize(), self._origin(p), self.contentsRect()
        x, y = point
        width, height = size.width(), size.height()
        top = max(.08*height, rect.y()-origin.y())
        bottom = min(.92*height, rect.y()+rect.height()-origin.y()-1)
        space = bottom-y if direction > 0 else y-top
        length = min(.12*height*steps, space)
        if (not .05*width <= x <= .95*width or not top <= y <= bottom
                or length < max(.06*height, 4)):
            return 0
        return length

    def _wheel_start(self, point):
        if not self._wheel_ready() or self._contact is not None:
            self.wheel_metrics['wheel_steps_discarded'] += 1+len(self._wheel_pending)
            self._wheel_pending.clear()
            return
        x,y = point
        direction = self._wheel_direction
        length = self._wheel_length(point,direction)
        if not length:
            self.wheel_metrics['wheel_steps_discarded'] += 1+len(self._wheel_pending)
            self._wheel_pending.clear()
            self.wheel_metrics['wheel_edge_skip'] += 1
            return
        # One bounded swipe, then settle before lifting to reduce fling.
        self._wheel_path = [(x,y+direction*length*f) for f in (.24,.49,.71,.87,.96,1)]
        self._wheel_origin = self._wheel_position = point
        self._wheel_segments = self._wheel_travel = 0
        self._wheel_steps = 1
        self._wheel_began = time.monotonic()
        self._extend_wheel()
        self.wheel_metrics['wheel_started'] += 1
        self._wheel_timer.start()
        self._touch(point,True)
        if self._wheel_timer.isActive():
            self._wheel_tick()

    def _extend_wheel(self):
        # Replan from the last sample, keeping the same touch and a bounded lift time.
        x,y = self._wheel_origin
        height = self.pixmap().deviceIndependentSize().height()
        for total in range(min(3,self._wheel_steps+len(self._wheel_pending)),self._wheel_steps,-1):
            length = .12*height*total
            if self._wheel_length(self._wheel_origin,self._wheel_direction,total) < length:
                continue
            start = self._wheel_position[1]
            delta = y+self._wheel_direction*length-start
            segments = max(3,3+total-self._wheel_segments,ceil(1.32*abs(delta)/(.08*height)))
            if segments+self._wheel_segments > 10:
                continue
            self._wheel_path = [(x,start+delta*(1-(1-i/segments)**1.32)) for i in range(1,segments+1)]
            merged = total-self._wheel_steps
            del self._wheel_pending[:merged]
            self.wheel_metrics['wheel_steps_merged'] += merged
            self._wheel_steps = total
            break

    def _wheel_tick(self):
        if not self._wheel_timer.isActive():
            return
        now = time.monotonic()
        if not self._wheel_ready() or self._contact is None or now-self._wheel_began > .240:
            self._stop_wheel()
        elif self._wheel_path:
            self._wheel_segments += 1
            self._wheel_position = self._wheel_path.pop(0)
            self._touch(self._wheel_position,True)
        else:
            remainder = self.wheel_delta
            self._stop_wheel(completed=True)
            self.wheel_delta = remainder
            self._expire_wheel(time.monotonic())
            if self._wheel_pending:
                _,point = self._wheel_pending.pop(0)
                self._wheel_start(point)

    def _expire_wheel(self, now):
        while self._wheel_pending and self._wheel_pending[0][0] < now:
            self._wheel_pending.pop(0)
            self.wheel_metrics['wheel_steps_discarded'] += 1

    def _wheel_moved(self, point):
        size = self.pixmap().deviceIndependentSize()
        radius = max(24, min(56, .08*min(size.width(), size.height())))
        x,y = self._wheel_origin
        return ((point[0]-x)**2+(point[1]-y)**2 > radius**2
                or not self._wheel_length(point,self._wheel_direction))

    def _scroll_touch(self, event, point):
        active = self._wheel_timer.isActive()
        if (not self._wheel_ready() or (self._contact is not None and not active)
                or event.buttons() or event.modifiers()):
            self._stop_wheel(reason='input')
            return
        delta = event.angleDelta().y()
        if active and self._wheel_direction*delta < 0:
            self._stop_wheel(reason='reverse')
        elif active and self._wheel_moved(point):
            self._stop_wheel(reason='pointer')
        if not delta:return
        if self.wheel_delta*delta < 0:
            self.wheel_delta = 0
        self.wheel_delta += delta
        steps = int(self.wheel_delta/120)
        self.wheel_delta -= steps*120
        if not steps:return
        self._wheel_direction = 1 if steps>0 else -1
        self.wheel_metrics['wheel_steps_requested'] += abs(steps)
        now = time.monotonic()
        self._expire_wheel(now)
        if self._wheel_timer.isActive() and now-self._wheel_began > .240:
            self._stop_wheel()
        active = self._wheel_timer.isActive()
        queued = abs(steps) - int(not active)
        # Two extra steps can extend this swipe, up to three can share the next.
        overflow = max(0,len(self._wheel_pending)+queued-5)
        self._wheel_pending.extend([(now+.240,point)]*min(5,queued))
        del self._wheel_pending[:-5]
        self.wheel_metrics['wheel_steps_limited'] += overflow
        if active:
            self._extend_wheel()
        else:
            self._wheel_start(point)
        if len(self._wheel_pending)>2:
            # Only retain a third step when the next swipe can absorb it.
            anchor = self._wheel_pending[-3][1]
            height = self.pixmap().deviceIndependentSize().height()
            capacity = 3 if self._wheel_length(anchor,self._wheel_direction,3) >= .12*height*3 else 2
            self.wheel_metrics['wheel_steps_limited'] += len(self._wheel_pending)-capacity
            del self._wheel_pending[:-capacity]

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
            self._anchor = event.position() * self.devicePixelRatioF()
            if self.touch_mode:
                if self.touch_wheel:self._scroll_touch(event,point)
                event.accept()
                return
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
        if self.input_enabled or self.grant_pending:
            self.focus_lost.emit()
        self.release_all()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._stop_wheel()
        super().hideEvent(event)

    def leaveEvent(self, event):
        self.release_all()
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.release_all()
        self.clear()
        self.dismissed.emit()
        event.accept()
