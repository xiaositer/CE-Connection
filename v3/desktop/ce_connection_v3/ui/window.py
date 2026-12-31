"""AOA v3 Qt manager. All transport and report serialization belong to core."""
from pathlib import Path
from collections import Counter
import queue
import threading
import time
from PySide6.QtCore import QObject, QTimer, Signal, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QFormLayout, QComboBox, QPushButton, QLabel, QLineEdit,
    QCheckBox, QGroupBox, QPlainTextEdit)
from .decoder import Decoder
from .performance import StreamSettings, RateWindow, NetworkRateWindow
from .qr_image import qr_image
from .video_display import VideoDisplay, WHEEL_FIELDS
from .devices import device_entries, phone_model
from .connection_guide import connection_hint, _global_hint


ERRORS = {
    'identity_files':'身份文件不完整，请检查专属目录。',
    'identity_permissions':'身份目录权限不安全；不会放宽ACL，请使用新的安全专属目录。',
    'identity_id':'本机身份标识无效。', 'identity_certificate':'本机证书或私钥预检失败。',
    'tls_context':'安全上下文预检失败，尚未开始手机TLS握手。',
    'usb_hub':'USB集线器不能作为手机连接；请选择手机物理路径。',
    'usb_control':'USB 控制传输失败。请核对所选接口的驱动和占用情况，MTP 可用不代表能发送 AOA 请求。程序不会自动替换驱动。',
    'usb_driver_missing':'手机已进入 Android 配件模式，Windows 缺少 AOA 数据接口驱动。请断开后检查 Android Accessory Interface。',
    'usb_internal':'USB初始化阶段失败。',
    'usb_replug_required':'无法核实旧配件。点击断开，重新插拔数据线，手机选“传输文件”，刷新后核对手机再连接。',
    'usb_unavailable':'USB 后端不可用；请准备项目本地 libusb/依赖，不会自动安装驱动。',
    'usb_permission':'无法访问所选 USB 接口；请核对兼容驱动和占用，本程序不会替换驱动。',
    'usb_ambiguous':'设备拓扑不唯一，请断开无关设备后明确选择。',
    'usb_topology':'设备物理端口信息不足，拒绝自动猜选。',
    'usb_disconnected':'所选 USB 连接已中断。若正在切换，请在设备管理器检查原端口的 Android 配件及其驱动，再刷新和配对。',
    'usb_descriptor':'USB 接口或端点描述不符合合同，已拒绝连接。',
    'usb_timeout':'USB 切换或传输超时。若正在切换，请在设备管理器检查原端口是否出现 Android 配件及其驱动状态。', 'usb_cancelled':'USB 操作已取消。', 'tls':'TLS握手失败 [tls]；请核对手机扫码确认与安全连接状态。',
    'qr_payload':'配对资料不符合二维码合同；请断开后重试。', 'qr_render':'本机二维码渲染失败；请检查界面组件后重试。',
    'auth':'配对未通过，请刷新当前二维码。', 'expired':'配对已过期，请刷新。',
    'version':'手机与电脑协议版本不匹配。', 'timeout':'会话超时，已停止输入。',
    'close_timeout':'后台尚未释放；请保留窗口，再次断开重试。',
    'busy':'当前操作忙或队列已满。', 'bad_state':'当前会话状态不允许此操作。',
    'bad_frame':'数据不符合协议。', 'limit':'数据或队列超过安全限制。',
    'unsupported':'设备不支持请求的能力。', 'codec':'手机编码失败。',
    'queue_limit':'解码队列超过限制。', 'idr_missing':'码流缺少有效关键帧。',
    'dimension_mismatch':'解码尺寸与配置不一致。', 'decode_error':'画面解码失败。',
    'decoder_init':'本地解码组件不可用。', 'control_disabled':'HID 未获有效授权或设备不支持。', 'hid_release_failed':'HID 释放未确认；请断开并保留错误信息。', 'bad_input':'输入报告不符合受控范围。', 'internal':'操作失败；请检查组件及专属身份目录的安全权限。',
}


from .monitor import Monitor, safe_fields
from .quality import Quality, SCENES, geometry
from ..aoa.phone_quality import PHONE_FIELDS


def diagnostic_fields(data):
    return ' '.join(f'{k}={v}' for k,v in safe_fields(data).items())


class Notices(QObject):
    frame = Signal(object)


class AoaWindow(QMainWindow):
    def __init__(self, backend=None, protocol=None, monitor=None):
        super().__init__()
        self.monitor = monitor
        self.quality = None
        self.api, self.protocol = backend, protocol
        self.session = self.decoder = self.worker = None
        self.reconnect = None
        self.pending_reconnect_qr = False
        self.results = queue.Queue(maxsize=1)
        self.closing = self.close_ready = self.stop_pending = False
        self.accepting = self.control_allowed = False
        self.auto_step=None
        self._diag_start=None
        self.control_id=None
        self.retry_until=self.grant_until=0
        self.control_note=False
        self.focus_deadline=0
        self.capabilities = frozenset()
        self.capture_queued = False
        self.auto_start_attempted = False
        self.control_attempted = False
        self.capture_retry = False
        self.device_cache = ()
        self.device_change_due = None
        self.require_selection = False
        self.worker_kind = None
        self.history_name = None
        self.connection_name = None
        self.generation = None
        self.token = None
        self.deadline = self.metrics_due = 0
        self.settings = None
        self.presented = self.present_ns = 0
        self.actual_size = None
        self.last_error = None
        self.rates, self.transport_rates = RateWindow(), NetworkRateWindow()
        self.notice = Notices(self)
        self.notice.frame.connect(self.frame_ready, Qt.ConnectionType.QueuedConnection)
        self.setWindowTitle('CE-Connection · AOA v3（开发版，未测试）')
        self.resize(820, 780)
        root = QWidget()
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.setCentralWidget(scroll)
        layout = QVBoxLayout(root)
        scroll.setWidget(root)
        intro = QLabel('AOA v3 · 无 IP / 无 ADB · 手机仍须允许配件访问与屏幕共享。\n需要可访问的兼容 USB 接口；本程序不会安装/替换驱动。')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        row = QHBoxLayout()
        self.devices = QComboBox()
        self.refresh = QPushButton('刷新 USB 设备')
        row.addWidget(self.devices, 1); row.addWidget(self.refresh)
        layout.addLayout(row)
        self.show_other = QCheckBox('显示其他 USB 设备（未识别，谨慎选择）')
        self.show_other.toggled.connect(self.rebuild_devices)
        layout.addWidget(self.show_other)
        self.device_hint = QLabel('请刷新手机列表；连接操作始终由你确认，不会自动发起。')
        self.device_hint.setWordWrap(True)
        self.device_hint.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.device_hint)
        self.driver_summary = ()
        self.guide = QLabel()
        self.guide.setWordWrap(True)
        self.guide.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.guide)
        self.preset = QComboBox()
        self.preset.addItem('最长边1920 / 60fps / 8Mbps（请求目标）', StreamSettings(1920,60,8_000_000))
        self.preset.addItem('稳定回退：最长边1280 / 30fps / 4Mbps', StreamSettings(1280,30,4_000_000))
        self.preset.addItem('自定义请求 · 不稳定时断开后选择稳定回退')
        layout.addWidget(self.preset)
        targets = QHBoxLayout()
        self.edge, self.fps, self.mbps = QComboBox(), QComboBox(), QComboBox()
        for selector,label,values in ((self.edge,'最长边',(1280,1600,1920)),
                                      (self.fps,'帧率 fps',(30,60)),
                                      (self.mbps,'码率 Mbps',(4,8,12,16,20))):
            targets.addWidget(QLabel(label))
            for value in values:selector.addItem(str(value),value)
            selector.setAccessibleName(label)
            targets.addWidget(selector)
            selector.currentIndexChanged.connect(self.custom_target)
        layout.addLayout(targets)
        self.preset.currentIndexChanged.connect(self.apply_preset)
        self.preset.setCurrentIndex(1)
        row = QHBoxLayout()
        self.connect_button = QPushButton('连接所选设备')
        self.disconnect_button = QPushButton('断开')
        self.renew = QPushButton('刷新配对二维码')
        self.capture = QPushButton('手动重试投屏请求')
        for button in (self.connect_button,self.disconnect_button,self.renew,self.capture):row.addWidget(button)
        layout.addLayout(row)
        self.qr = QLabel('连接设备后在本机内存生成配对二维码')
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.qr)
        layout.addWidget(QLabel('扫码即授权本次投屏反控。失焦暂停，聚焦恢复，按 F8 停止。'))
        self.control = QCheckBox('申请 AOA2 HID 键鼠控制')
        self.touch_option = QCheckBox('绝对触控 · 左键点击和拖动，MT 支持滚轮滑动')
        self.touch_option.setToolTip('默认 MT 单触点，取消勾选改为相对鼠标。先停止控制再切换。旧单点无滚轮。')
        self.touch_profile = QComboBox()
        self.touch_profile.addItem('MT 单触点（默认）',2)
        self.touch_profile.addItem('旧单点（对照）',1)
        self.touch_profile.setEnabled(False)
        self.touch_option.toggled.connect(lambda value: self.touch_profile.setEnabled(value and self.touch_option.isEnabled()))
        self.touch_option.setChecked(True)
        touch_row = QHBoxLayout()
        touch_row.addWidget(self.touch_option)
        touch_row.addWidget(self.touch_profile)
        layout.addLayout(touch_row)
        self.active_profile = 0
        layout.addWidget(self.control)
        semantics = QLabel('手机允许屏幕共享后，在投屏窗口操作。旧版手机须手动申请并确认。\n电脑指针可自由进出画面，仅画面内转发键鼠，相对模式请看手机指针，MT 滚轮请避开边缘。')
        semantics.setWordWrap(True);layout.addWidget(semantics)
        self.status = QLabel('未连接；请点击刷新，明确选择设备。')
        self.status.setWordWrap(True);self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.metrics = QLabel('实际尺寸 — · 接收 — · 解码 — · 呈现调用 — fps')
        layout.addWidget(self.metrics)
        self.quality_text=QLabel()
        self.quality_text.setWordWrap(True)
        layout.addWidget(self.quality_text)
        self.scene=QComboBox()
        self.scene.addItems(['测试场景 · '+name for name in SCENES])
        self.scene.currentIndexChanged.connect(self.change_scene)
        layout.addWidget(self.scene)
        self.log_location=QLabel('本机监控日志 · v3/.runtime/monitor/aoa.jsonl')
        self.log_location.setWordWrap(True)
        self.log_location.setVisible(monitor is not None)
        layout.addWidget(self.log_location)
        toggle = QCheckBox('高级配置与安全诊断')
        advanced = QGroupBox('本机身份 / 手动配对兜底')
        advanced.setVisible(False);toggle.toggled.connect(advanced.setVisible)
        form = QFormLayout(advanced)
        self.driver_check = QPushButton('只读检查在线驱动')
        self.driver_check.clicked.connect(self.check_drivers)
        self.driver_result = QLabel()
        self.driver_result.setTextFormat(Qt.TextFormat.PlainText)
        self.driver_result.setWordWrap(True)
        form.addRow(self.driver_check, self.driver_result)
        self.identity = QLineEdit(str(Path(__file__).resolve().parents[3] / '.runtime' / 'aoa-v3-identity'))
        form.addRow('专属身份目录',self.identity)
        self.manual = QPlainTextEdit();self.manual.setReadOnly(True);self.manual.setMaximumHeight(110)
        form.addRow('完整指纹与当前配对材料',self.manual)
        self.logs = QPlainTextEdit();self.logs.setReadOnly(True);self.logs.setMaximumBlockCount(200);self.logs.setMaximumHeight(90)
        form.addRow('固定安全代码',self.logs)
        self.stages = QLabel('统计预热中');self.stages.setWordWrap(True);form.addRow(self.stages)
        layout.addWidget(toggle);layout.addWidget(advanced)
        self.display = VideoDisplay()
        self.display.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose,False)
        self.display.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        self.display.dismissed.connect(self.disconnect_session)
        self.display.keyboard_report.connect(self.keyboard)
        self.display.touch_report.connect(self.touch)
        self.display.mouse_report.connect(self.mouse)
        self.display.input_error.connect(self.input_limit)
        self.display.release_requested.connect(self.display_release)
        self.display.grant_requested.connect(self.request_from_display)
        self.display.focused.connect(self.focus_control)
        self.display.focus_lost.connect(self.pause_control)
        self.refresh.clicked.connect(self.refresh_devices)
        self.devices.currentIndexChanged.connect(self.selection_changed)
        self.connect_button.clicked.connect(self.connect_device)
        self.disconnect_button.clicked.connect(self.disconnect_session)
        self.renew.clicked.connect(self.renew_pairing)
        self.capture.clicked.connect(self.start_capture)
        self.control.toggled.connect(self.toggle_control)
        self.timer = QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(50)
        self.keepalive = QTimer(self);self.keepalive.timeout.connect(self.input_keepalive);self.keepalive.start(250)
        self.update_controls()

    def custom_target(self):
        self.preset.setCurrentIndex(2)

    def apply_preset(self):
        target=self.preset.currentData()
        if target is None:return
        for selector,value in ((self.edge,target.max_size),(self.fps,target.max_fps),
                               (self.mbps,target.bit_rate//1_000_000)):
            previous=selector.blockSignals(True)
            selector.setCurrentIndex(selector.findData(value))
            selector.blockSignals(previous)

    def load_core(self):
        if self.api is None:
            from ce_connection_v3 import aoa, protocol
            self.api, self.protocol = aoa, protocol

    def fail(self, code, operation=None):
        safe = code if type(code) is str and code in ERRORS else 'internal'
        if self.last_error and self.session is not None:return
        self.last_error = safe
        operations={'usb_open':'USB打开','reconnect_drain':'清理旧配件数据','awaiting_app':'等待手机配件应用','tls_handshake':'TLS握手','protocol':'协议会话'}
        operation=operation if type(operation) is str and operation in operations else None
        self.logs.appendPlainText(safe + (f' operation={operation}' if operation else ''))
        self.status.setText(ERRORS[safe] + (f'（阶段：{operations[operation]}）' if operation else ''))

    def job(self, kind, operation):
        if self.worker is not None:return
        self.worker_kind = kind
        def work():
            try:self.results.put((kind,operation(),None))
            except Exception as exc:
                code = getattr(exc,'code',None)
                if type(code) is not str or code not in ERRORS:
                    code = exc.args[0] if exc.args and type(exc.args[0]) is str and exc.args[0] in ERRORS else 'internal'
                self.results.put((kind,None,code))
        self.worker=threading.Thread(target=work,daemon=True,name='ce-aoa-ui')
        self.worker.start();self.update_controls()

    def selection_changed(self,*_):
        self.driver_summary=()
        self.driver_result.clear()
        self.update_controls()

    def update_controls(self,*_):
        idle=self.worker is None and not self.closing
        state=self.session.state if self.session else 'stopped'
        available=idle and self.session is None
        self.guide.setVisible(available)
        target=self.devices.currentData()
        accessory=target and target.vid==0x18d1 and target.pid in (0x2d00,0x2d01)
        known=self.reconnect is not None and target==self.reconnect.identity.selector
        if available:
            selectable=any(self.devices.itemData(i) is not None for i in range(self.devices.count()))
            if accessory and not (self.driver_summary and _global_hint(self.driver_summary)[0]):
                hint=('连接时会核验设备。请用原手机重新扫码并授权，核验失败请重新插拔。'
                      if known else '无法核实旧配件。请重新插拔数据线，手机选“传输文件”，刷新并核对原手机后再连接。')
            else:
                hint=connection_hint(ready=target is not None,has_candidates=selectable,
                                     summary=self.driver_summary)
            self.guide.setText(hint)
        self.driver_check.setEnabled(available)
        self.refresh.setEnabled(idle and self.session is None)
        self.devices.setEnabled(idle and self.session is None)
        for selector in (self.preset,self.edge,self.fps,self.mbps):
            selector.setEnabled(idle and self.session is None)
        self.identity.setEnabled(idle and self.session is None)
        self.show_other.setEnabled(idle and self.session is None)
        self.connect_button.setEnabled(idle and self.session is None and target is not None and (not accessory or known))
        self.disconnect_button.setEnabled(idle and self.session is not None)
        self.renew.setEnabled(idle and self.session is not None and not self.stop_pending and not self.pending_reconnect_qr and state in ('connecting','awaiting_app','awaiting_tls'))
        self.capture.setEnabled(idle and not self.capture_queued and not self.stop_pending and state=='paired')
        self.touch_option.setEnabled(not self.control.isChecked() and self.control_id is None
                                     and not self.control_allowed and not self.retry_until)
        self.touch_profile.setEnabled(self.touch_option.isEnabled() and self.touch_option.isChecked())
        self.control.setEnabled(idle and state=='streaming' and bool(self.capabilities))
        self.control.setToolTip('扫码投屏后自动启用。按 F8 停止，按 F7 手动申请。')
        if self.session and state=='streaming' and not self.capabilities:
            self.control.setText('AOA2 HID 不可用（设备/手机未协商键鼠能力）')
        else:
            self.control.setText(('单指触控 · F8 退出' if self.display.touch_mode else '相对鼠标 · 请看手机指针 · F8 退出') if self.control_allowed else
                                 '控制已暂停，聚焦投屏窗口恢复' if self.display.paused else
                                 '已允许，请在 8 秒内聚焦投屏窗口' if self.focus_deadline else
                                 '正在释放上次控制，随后重新申请' if self.retry_until else
                                 '正在启用本次扫码控制' if self.control.isChecked() and self.scan_enabled() else
                                 '等待确认，请在手机前台的 v3 应用中允许本次控制' if self.control.isChecked() else
                                 '手动申请 AOA2 HID 键鼠控制（投屏窗口按 F7）')

    def check_drivers(self):
        if self.closing or self.session is not None or self.worker is not None:return
        def collect():
            from ..aoa.driver_diagnostics import collect_driver_summary
            return collect_driver_summary()
        self.driver_result.setText('正在读取在线驱动快照…')
        self.job('drivers',collect)

    def nativeEvent(self,event_type,message):
        if bytes(event_type)==b'windows_generic_MSG' and self.isVisible():
            from ctypes.wintypes import MSG
            msg=MSG.from_address(int(message))
            # WM_DEVICECHANGE: node-tree change, arrival or removal complete.
            if msg.message==0x219 and msg.wParam in (7,0x8000,0x8004):
                self.device_changed()
        return super().nativeEvent(event_type,message)

    def device_changed(self):
        if (self.session is not None or self.closing or
                self.worker_kind not in (None,'refresh','auto_refresh','drivers')):
            return
        self.device_change_due=time.monotonic()+.6
        self.require_selection=True
        self.history_name=None
        self.device_cache=()
        self.devices.clear()
        self.driver_summary=()
        self.driver_result.clear()
        self.device_hint.setText('设备已变化，正在更新手机列表…')
        if not self.last_error:self.status.setText('请等待设备列表更新。')
        self.update_controls()

    def refresh_devices(self):
        if self.session or self.worker:return
        self.device_change_due=None
        self.driver_summary=()
        self.driver_result.clear()
        self.clear_pairing();self.devices.clear();self.device_cache=()
        self.devices.addItem('正在识别手机/配件…',None)
        self.device_hint.setText('正在识别手机/配件，最多等待8秒；无需再次刷新。')
        if not self.last_error:self.status.setText('正在识别手机/配件…')
        try:
            self.load_core()
            self.job('refresh',lambda:self.api.enumerate_devices(wait_for_metadata=True))
        except Exception:
            self.device_hint.setText('设备识别不可用；请查看下方固定错误提示，不会自动重试。')
            if not self.last_error:self.fail('usb_unavailable')

    def rebuild_devices(self,*_):
        if self.session is not None:return
        entries=device_entries(self.device_cache,self.api.DeviceSelector,self.show_other.isChecked()) if self.api else ()
        self.devices.clear()
        self.devices.addItem('请选择要连接的手机',None)
        selected=0
        trusted=[]
        matched_index=0
        manual_phone=False
        known=self.reconnect.identity.selector if self.reconnect else None
        labels=[self.history_name if self.history_name and known and e.selector==known else e.label
                for e in entries]
        counts,seen=Counter(labels),Counter()
        for entry,label in zip(entries,labels):
            matched=known is not None and entry.selector==known
            if counts[label]>1:
                seen[label]+=1
                label+=f'（设备 {seen[label]}）'
            self.devices.addItem(label,entry.selector)
            index=self.devices.count()-1
            tooltip=entry.tooltip
            if matched:
                if self.history_name:tooltip+='名称来自上次连接。'
                tooltip+='仅原端口匹配，连接时重新核验。'
            self.devices.setItemData(index,tooltip,Qt.ItemDataRole.ToolTipRole)
            if matched:matched_index=index
            if entry.selector and (entry.selector.vid,entry.selector.pid)==(0x22d9,0x2765):manual_phone=True
            if entry.trusted:trusted.append(index)
        if not self.require_selection and len(trusted)==1 and len(entries)==1 and (matched_index or (not self.reconnect and not self.stop_pending)):
            selected=trusted[0]
        self.devices.setCurrentIndex(selected)
        if matched_index:
            self.device_hint.setText('请核对手机后重连。')
        elif any('同 ID 设备不唯一' in entry.tooltip for entry in entries):
            self.device_hint.setText('同 ID 设备不唯一，请只保留目标手机并刷新。')
        elif manual_phone:
            self.device_hint.setText('请核对名称后手动选择手机。将鼠标悬停在列表项上可查看端口。')
        elif len(trusted)==1 and selected==trusted[0]:
            if self.devices.itemData(trusted[0]) is None:
                self.device_hint.setText('已识别手机/Android配件，但AOA数据接口驱动未准备或不可用，连接已禁用。请检查配件数据接口驱动；本程序不会自动安装或替换驱动。')
            else:
                self.device_hint.setText('已预选手机或 Android 配件候选，请核对名称和端口。名称不代替扫码配对。')
        elif trusted and len(entries)==1:
            self.device_hint.setText('设备已变化，请核对后手动选择。')
        elif trusted:
            self.device_hint.setText('找到多个手机/配件候选，请明确选择；同名项可在提示中核对物理路径，不会自动连接。')
        elif any('便携设备候选' in entry.tooltip for entry in entries):
            self.device_hint.setText('发现便携设备候选（也可能是相机），尚未确认Android或AOA支持；请核对名称并明确选择。')
        elif any(e.selector and (e.selector.vid,e.selector.pid)==(0x22d9,0x2764) for e in entries):
            self.device_hint.setText('请悬停查看端口，核对后手动选择。此设备的投屏支持尚未确认。')
        else:
            self.device_hint.setText('未能识别手机。解锁后选择“传输文件”并刷新，或勾选上方“显示其他 USB 设备”，仅选择已核实的手机。')
        if self.reconnect and not matched_index:
            self.device_hint.setText(self.device_hint.text()+' 未找到上次配件，稍后请点击“刷新 USB 设备”重试。')
        self.update_controls()

    def connect_device(self):
        device=self.devices.currentData()
        if device is None or self.session or self.worker:return
        resume = self.reconnect
        if device.vid==0x18d1 and device.pid in (0x2d00,0x2d01):
            if resume is None or device!=resume.identity.selector:return
        else:
            resume=None
        self.connection_name=self.history_name if resume else None
        if not resume:
            for d in self.device_cache:
                if ((d.vid,d.pid,d.bus,tuple(d.ports))==(device.vid,device.pid,device.bus,device.ports)
                        and (d.device_kind=='phone_candidate' or (d.vid,d.pid)==(0x22d9,0x2765))):
                    self.connection_name=phone_model(d)
        self.history_name=None
        self.require_selection=False
        self.reconnect=None
        self.pending_reconnect_qr=False
        self.clear_pairing('正在核验旧配件并清理残留数据…' if resume else '正在连接…')
        self.driver_summary=()
        self.driver_result.clear()
        self.settings=StreamSettings(self.edge.currentData(),self.fps.currentData(),
                                     self.mbps.currentData()*1_000_000).validate()
        directory=Path(self.identity.text())
        self.stop_pending=False;self.last_error=None;self.capture_queued=False
        self.auto_start_attempted=False
        self.capture_retry=False
        def connect():
            from ce_connection_v3.protocol.certificates import ensure_identity
            cert,key,_=ensure_identity(directory)
            options=self.api.SessionOptions(certificate=cert,private_key=key,selector=device,reconnect=resume)
            self.session=self.api.AoaSession(options)
            return self.session.start()
        self.job('connect',connect)

    def clear_pairing(self, message='当前没有有效配对二维码'):
        self.qr.clear();self.qr.setText(message)
        self.manual.clear();self.deadline=0

    def clear_frame(self, reset=True):
        self.sample_geometry()
        self.accepting=False;self.generation=None
        self.display.clear();self.display.setText('无有效画面' if not self.last_error else ERRORS[self.last_error])
        if reset and self.decoder:self.decoder.reset()

    def display_release(self):
        self.control_attempted=True
        self.control_mark(10 if self.display.hasFocus() else 11)
        self.disable_control()

    def control_notice(self,text):
        self.control_note=True
        self.status.setText(text)

    def control_mark(self,stage):
        if self.monitor:self.monitor.record('hid_control',dict(control_stage=stage,touch_v=int(self.display.touch_mode),touch_profile=self.active_profile))

    def disable_control(self, notify_core=True):
        self.display.paused=False
        if self.control_allowed or self.control_id is not None or self.retry_until:
            self.control_mark(5 if notify_core else 6)
        if self.control_allowed or self.grant_until or self.retry_until:
            self.control_notice('控制已停止。聚焦投屏窗口按 F7 或重新勾选即可申请。')
        self.display.pending_control(False)
        self.retry_until=self.grant_until=0
        if self.auto_step is not None:
            self.hid_summary(2,0,2 if not self.display.hasFocus() else 3)
            self.auto_step=None
        self.control_id=None
        self.focus_deadline=0
        self.control_allowed=False
        self.display.enable_input(False)
        self.touch_option.setEnabled(True)
        self.touch_profile.setEnabled(self.touch_option.isChecked())
        self.control.blockSignals(True);self.control.setChecked(False);self.control.blockSignals(False)
        if notify_core and self.session:
            try:self.session.release_inputs()
            except Exception:self.fail('usb_disconnected')

    def disconnect_session(self):
        self.pending_reconnect_qr=False
        self.device_cache=()
        self.devices.clear()
        self.driver_summary=()
        self.driver_result.clear()
        self.device_hint.setText('正在断开…')
        self.stop_pending=True;self.token=None
        self.disable_control();self.clear_pairing('连接已停止，配对二维码已失效');self.clear_frame()
        if self.decoder:self.decoder.suspend()
        if self.session is None or self.worker is not None:return
        session,decoder=self.session,self.decoder
        def close():
            session.close(timeout=3.0)
            if decoder and not decoder.close(timeout=.5):raise RuntimeError('close_timeout')
        self.job('disconnect',close)

    def renew_pairing(self):
        if self.worker or not self.session or not self.renew.isEnabled():return
        self.clear_pairing('正在刷新二维码，旧码已失效');self.job('pairing',self.session.renew_pairing)

    def start_capture(self):
        if self.closing or not self.session or self.worker or self.capture_queued or self.stop_pending or self.session.state!='paired':return
        self.auto_start_attempted=True
        settings=self.settings.validate()
        self.job('capture',lambda:self.session.request_start(max_size=settings.max_size,max_fps=settings.max_fps,bit_rate=settings.bit_rate))

    def request_from_display(self):
        d=self.display
        if (d.hasFocus() and d.isActiveWindow() and d.isVisible()
                and QApplication.applicationState()==Qt.ApplicationState.ApplicationActive
                and self.session and self.session.state=='streaming' and self.capabilities
                and not self.stop_pending and not self.closing and not self.control_allowed
                and self.control.isEnabled() and not self.control.isChecked()):
            self.control.setChecked(True)

    def maybe_request_control(self):
        # Reset only on a fresh connection, never on status/config changes.
        if (self.control_attempted or not self.session or self.session.state!='streaming'
                or not self.presented or not self.accepting or not self.display.isVisible()
                or self.display.isMinimized() or self.stop_pending or self.closing or self.last_error
                or not self.capabilities or not self.control.isEnabled() or not self.scan_enabled()
                or self.control.isChecked() or self.control_allowed or self.control_id is not None
                or QApplication.applicationState()!=Qt.ApplicationState.ApplicationActive
                or not (self.isActiveWindow() or self.display.isActiveWindow())):
            return
        self.control_attempted=True
        self.control.setChecked(True)

    def toggle_control(self, enabled):
        if not self.session:return
        self.control_attempted=True
        if not enabled:
            self.disable_control()
            self.update_controls()
            return
        try:
            self.display.pending_control(True)
            self.touch_option.setEnabled(False)
            self.touch_profile.setEnabled(False)
            self.display.touch_mode = self.touch_option.isChecked()
            self.active_profile = self.touch_profile.currentData() if self.display.touch_mode else 0
            self.display.touch_wheel = self.active_profile == 2
            self.control_id = (self.session.set_control_enabled(True, touch=True, mt=self.active_profile==2)
                               if self.display.touch_mode else self.session.set_control_enabled(True))
            self.retry_until=0
            self.grant_until=time.monotonic()+30
            self._diag_start=None
            self.control_mark(1)
            self.control_notice('已扫码，等待本次投屏控制就绪。' if self.scan_enabled() else '请在 25 秒内返回手机 v3 主界面确认，无需重复勾选。')
            self.update_controls()
        except Exception as exc:
            if str(exc)=='busy':
                if not self.retry_until:
                    self.retry_until=time.monotonic()+2
                    self.control_mark(2)
                self.update_controls()
                return
            self.disable_control()
            self.control_notice('控制暂不可用，请先回手机 v3 主界面再重新勾选。')

    def check_control_request(self):
        if not (self.retry_until or self.grant_until):return
        if (not self.control.isChecked() or not self.session or self.session.state!='streaming'
                or self.stop_pending or self.closing or
                (not self.scan_enabled() and QApplication.applicationState()!=Qt.ApplicationState.ApplicationActive)):
            self.disable_control()
        elif time.monotonic()>=(self.retry_until or self.grant_until):
            self.control_mark(7)
            self.disable_control()
            self.control_notice('控制申请超时，请先回手机 v3 主界面再重新勾选。')
        elif self.retry_until:
            self.toggle_control(True)

    def input_limit(self):
        self.disable_control()
        self.fail('limit')

    def keyboard(self, modifiers, keys):
        if self.auto_step is not None:return
        if not self.session or not self.control_allowed or 'aoa_keyboard' not in self.capabilities:return
        try:self.session.keyboard_report(modifiers,keys)
        except Exception:self.disable_control();self.fail('limit')

    def touch(self, x, y, down):
        if self.auto_step is not None or not self.display.touch_mode:return
        if not self.session or not self.control_allowed:return
        try:self.session.touch_report(x,y,down)
        except Exception:self.disable_control();self.fail('limit')

    def mouse(self, x, y, buttons, wheel):
        if self.display.touch_mode:return
        if self.auto_step is not None:return
        if not self.session or not self.control_allowed or 'aoa_mouse' not in self.capabilities:return
        try:self.session.mouse_report(x,y,buttons=buttons,wheel=wheel)
        except Exception:self.disable_control();self.fail('limit')

    def scan_enabled(self):
        return getattr(self.session,'scan_control',False) is True

    def pause_control(self):
        if self.auto_step is not None or not self.scan_enabled():
            self.disable_control()
            return
        if not self.control_allowed:return
        if not self.session.pause_inputs(True):
            self.disable_control()
            return
        self.control_allowed=False
        self.display.paused=True
        self.display.enable_input(False)
        self.control_mark(11)
        self.control_notice('反控暂停，聚焦投屏窗口恢复。')
        self.update_controls()

    def focus_control(self):
        if self.display.paused and self.scan_enabled():
            if (self.display.hasFocus() and self.display.isActiveWindow() and self.display.isVisible()
                    and QApplication.applicationState()==Qt.ApplicationState.ApplicationActive
                    and self.control.isChecked() and not self.stop_pending and not self.closing
                    and self.session.state=='streaming' and self.session.pause_inputs(False)):
                self.display.paused=False
                self.control_allowed=True
                self.display.enable_input(True)
                self.control_mark(4)
                self.control_notice('反控已恢复。F8 停止。')
                self.update_controls()
            return
        if (self.focus_deadline and self.session and self.control.isChecked()
                and self.display.hasFocus() and self.display.isActiveWindow()
                and self.session.state=='streaming' and time.monotonic()<self.focus_deadline
                and not self.stop_pending and not self.closing):
            self.focus_deadline=0
            self.control_allowed=True
            self.control_mark(4)
            self.control_notice('键鼠控制中，电脑指针进入画面后生效。F8 退出。')
            self.display.enable_input(True)
            self.update_controls()

    def input_keepalive(self):
        if self.focus_deadline:
            if time.monotonic()>=self.focus_deadline or not self.display.isVisible():
                self.control_mark(7)
                self.disable_control()
                self.control_notice('投屏聚焦超时，请先回手机 v3 主界面再重新勾选。')
                return
            self.focus_control()
        if self.control_allowed and (not self.display.hasFocus() or not self.display.isActiveWindow()):
            self.pause_control()
        if self.display.paused:self.focus_control()
        if self.session and (self.control_allowed or self.focus_deadline or self.display.paused):
            try:self.session.input_keepalive()
            except Exception:self.disable_control()

    def application_state(self,state):
        if state!=Qt.ApplicationState.ApplicationActive:
            if self.control.isChecked():self.control_mark(11)
            self.pause_control();self.clear_pairing('配对二维码已隐藏，返回窗口后刷新')

    def frame_ready(self,token):
        if token is not self.token or self.decoder is None:return
        if not self.accepting:
            with self.decoder.lock:
                if self.decoder.error is None:return
        timed=getattr(self.decoder,'take_timed',None)
        picture,error=timed() if timed else self.decoder.take()
        if error:
            self.fail(error);self.disconnect_session();return
        if not (picture and self.session and self.session.state=='streaming' and self.accepting and not self.stop_pending and not self.closing):return
        if self.generation is not None and picture[0]<self.generation:return
        self.generation=picture[0]
        started=time.perf_counter_ns()
        self.display.present(picture[1])
        self.display.show();self.present_ns+=time.perf_counter_ns()-started;self.presented+=1
        self.actual_size=(picture[1].width(),picture[1].height())
        if self.quality:
            self.quality.present(time.perf_counter_ns(),picture[2] if len(picture)>2 else None)
            if len(picture)>=5:
                self.quality.latest.update(decoded_w=picture[3],decoded_h=picture[4])
            self.quality.latest.update(content_w=self.actual_size[0],content_h=self.actual_size[1])
        if not self.last_error and not self.control_note:self.status.setText('AOA 画面已解码 · 实际坐标精度与性能尚未验证')

    def show_pairing(self,info):
        self.clear_pairing()
        if self.stop_pending or self.closing:return False
        try:
            payload=self.protocol.build_pairing_payload(info,expires_at_unix_ms=int(time.time()*1000)+info.expires_in_seconds*1000)
        except Exception:
            self.fail('qr_payload')
            self.qr.setText('二维码生成失败：配对资料无效')
            return False
        try:
            image=qr_image(payload)
            if image.isNull():raise ValueError()
            pixmap=QPixmap.fromImage(image)
            if pixmap.isNull():raise ValueError()
        except Exception:
            self.fail('qr_render')
            self.qr.setText('二维码生成失败：本机渲染不可用')
            return False
        self.deadline=time.monotonic()+info.expires_in_seconds
        self.qr.setPixmap(pixmap)
        self.manual.setPlainText(payload)
        self.status.setText('扫码即同意本次投屏的键鼠与触控。请核对手机并确认系统屏幕共享。')
        return True
    def touch_diagnostics(self, kind, data):
        # Core already checked grant, protocol and numeric bounds. Keep this
        # separate from hid_test: manual observation carries no pass verdict.
        if self.monitor:
            self.monitor.record(kind, dict(data))
        if kind == 'touch_diag_start':
            self._diag_start = dict(data)
            self.logs.appendPlainText('手机触控诊断开始 · 等待专页结果')
            return
        d = data['touch_diag']
        start, self._diag_start = self._diag_start, None
        if d['manual']:
            def counts(suffix):
                values = []
                for phase in ('down','move','up'):
                    key = f'touch_{phase}_{suffix}'
                    a = start.get(key) if start and data.get('touch_diag_pair')==1 else None
                    b = data.get(key)
                    values.append(str(b-a) if type(a) is int and type(b) is int and 0<=a<=b else '未测')
                return ' / '.join(values)
            self.logs.appendPlainText(
                f"电脑手动诊断区间 · 按下 / 移动 / 抬起 · 入队（合并前） {counts('queued')} · USB 成功 {counts('sent')}")
        mode = '手动' if d['manual'] else '自动'
        error = '未测' if d['max_bp'] < 0 else f"{d['max_bp']/100:.2f}%"
        motion = any(d[k] for k in ('down','move','up','cancel','button','hover'))
        lag = f"{d['lag_ms']} ms" if motion else '未测'
        self.logs.appendPlainText(
            f"手机专页 · {mode}诊断 · 最大偏差 {error} · 最大分发延时 {lag}\n"
            f"触屏 / 鼠标 / 其他 {d['screen']} / {d['mouse']} / {d['other']} · 来源异常 {d['source_error']}\n"
            f"设备 {d['devices']} · 外接 / 虚拟 {d['external']} / {d['virtual']} · 轴跨度 X / Y {d['span_x'] or '未测'} / {d['span_y'] or '未测'}\n"
            f"按下 / 移动 / 抬起 / 取消 {d['down']} / {d['move']} / {d['up']} / {d['cancel']}\n"
            f"拖动 / 长按 {d['drag']} / {d['hold']} · 悬停 / 按钮 {d['hover']} / {d['button']}")

    def hid_summary(self,result,steps,cause=None,items=None,ms=None,errors=None):
        labels=('完成','用户取消','失去焦点','控制已停止','挑战超时','无外接键盘','无外接鼠标',
                '收到触摸源','未收到预期事件','坐标异常','意外事件','信号异常','心跳中断','未测','未见安全指针','边缘风险')
        label=labels[cause] if cause is not None else {1:'观察到全部事件',2:'已取消',3:'超时或意外操作'}[result]
        mode='五点触控' if self.display.touch_mode else '手机外接键鼠'
        self.logs.appendPlainText(f"{mode}实测 · {label} · {steps}/5")
        fields=dict(hid_result=result,hid_steps=steps,touch_v=int(self.display.touch_mode),touch_profile=self.active_profile)
        if errors is not None:fields['hid_error_bp']=errors
        if cause is not None:fields['hid_cause']=cause
        if items is not None and ms is not None:
            fields.update(hid_items=items,hid_ms=ms)
            names=('中心','左上','右上','左下','右下') if self.display.touch_mode else ('左 Shift','移动','单击','拖动','滚轮')
            for i,(name,code,elapsed) in enumerate(zip(names,items,ms)):
                detail=''
                if self.display.touch_mode:
                    detail=f' · 偏差 {errors[i]/100:.2f}%' if errors is not None and errors[i]>=0 else ' · 偏差未测'
                self.logs.appendPlainText(f"  {name} · {labels[code]} · {elapsed} ms{detail}")
        if self.monitor:self.monitor.record('hid_test',fields)

    def handle_event(self,event):
        data=event.metadata
        if event.kind in ('touch_diag_start', 'touch_diag'):
            self.touch_diagnostics(event.kind, data)
        elif event.kind=='paired':
            self._diag_start=None
            self.clear_pairing('已配对，二维码已消费')
            self.logs.appendPlainText('paired')
            if not self.last_error and not self.capture_queued and not self.capture_retry:
                self.status.setText('已配对，正在请求手机屏幕授权。')
        elif event.kind=='video_config':
            config=data.get('config')
            if config is not None:
                if self.quality:
                    self.quality.latest.update(config_w=config.width,config_h=config.height,
                                               source_w=config.display_width,source_h=config.display_height)
                if self.generation is None or config.generation>self.generation:
                    self.generation=config.generation;self.display.clear()
                self.accepting=True;self.frame_ready(self.token)
        elif event.kind in ('error','stopped'):
            if self.monitor:
                final=self.quality_snapshot()
                self.monitor.record(event.kind,{**final,**data})
            if event.kind=='stopped':self.quality=None
            code=data.get('code') if event.kind=='error' else data.get('first_error','none')
            first=not self.last_error and code!='none'
            if first:self.fail(code,data.get('operation'))
            details=diagnostic_fields(data)
            if details:
                self.logs.appendPlainText(event.kind+' '+details)
                if first:
                    self.status.setText(self.status.text()+'\n'+details)
            if not self.last_error and event.kind=='stopped':
                self.status.setText('会话已停止。'+details)
            self.stop_pending=True;self.token=None
            if self.decoder:self.decoder.suspend()
            self.disable_control(notify_core=False)
            self.clear_pairing('连接已失败或结束，二维码失效；请断开后重新选择设备')
            self.clear_frame()
        elif event.kind=='hid_progress':
            if data['control_id']!=self.control_id:return
            self.auto_step=step=data['hid_step']
            label=(('中心','左上','右上','左下','右下') if self.display.touch_mode else ('左 Shift','向右移动','单击','拖动','向上滚轮'))[step]
            if data.get('hid_skip'):label+='（安全跳过）'
            self.logs.appendPlainText(f"手机自动实测 · {step+1}/5 · {label} · F8 停止")
            if self.monitor:self.monitor.record('hid_progress',dict(hid_step=step,touch_v=int(self.display.touch_mode),touch_profile=self.active_profile))
            d=self.display
            if (self.control_allowed and self.control.isChecked() and not self.stop_pending
                    and not self.closing and d.hasFocus() and d.isVisible() and d.isActiveWindow()
                    and QApplication.applicationState()==Qt.ApplicationState.ApplicationActive
                    and not (d.buttons or d.usages or d.modifiers)):
                d.automatic=True
                d.release_all()
                self.session.confirm_hid_focus(self.control_id,step)
            else:
                self.disable_control()
        elif event.kind=='control':
            number=data.get('control_id')
            if self.retry_until and type(number) is int:return
            if type(number) is int and type(self.control_id) is int and number!=self.control_id:
                return
            if self.grant_until and time.monotonic()>=self.grant_until:
                self.check_control_request()
                return
            app=QApplication.instance()
            active=app is not None and app.applicationState()==Qt.ApplicationState.ApplicationActive
            mode_ok = (data.get('touch_v') == 1) == self.display.touch_mode
            permitted=(mode_ok and data.get('enabled') is True and self.control.isChecked()
                       and type(number) is int and number>0 and number==self.control_id
                       and self.session.state=='streaming' and (active or self.scan_enabled()) and self.display.isVisible()
                       and self.capabilities and not self.stop_pending and not self.closing)
            if permitted:
                self.display.pending_control(False)
                self.grant_until=0
                self.control_mark(3)
                if self.scan_enabled():
                    self.display.paused=True
                    if not self.session.pause_inputs(True):
                        self.disable_control()
                        return
                    self.display.enable_input(False)
                    self.focus_control()
                    self.update_controls()
                    return
                self.focus_deadline=time.monotonic()+8
                # Focus transfer is restricted to this explicitly requested grant.
                self.display.raise_()
                self.display.activateWindow()
                self.display.setFocus(Qt.FocusReason.OtherFocusReason)
                self.focus_control()
            else:
                if ('hid_result' in data and data.get('enabled') is False and self.control_allowed
                        and number==self.control_id and self.display.hasFocus()):
                    self.hid_summary(data['hid_result'],data['hid_steps'],data.get('hid_cause'),
                                     data.get('hid_items'),data.get('hid_ms'),data.get('hid_error_bp'))
                    self.auto_step=None
                self.disable_control(notify_core=data.get('enabled') is True)
                if data.get('reason') in ('denied','expired','locked'):
                    self.control_mark(dict(denied=8,expired=7,locked=9)[data['reason']])
                    self.control_notice('控制已撤销或失效，请核对手机状态，必要时重新扫码。' if self.scan_enabled() else '控制未获允许或已过期，请先回手机 v3 主界面再重新勾选。')
        elif event.kind=='status':
            caps=data.get('control_capabilities')
            if isinstance(caps,(list,tuple)):
                self.capabilities=frozenset(cap for cap in caps if type(cap) is str and cap in ('aoa_keyboard','aoa_mouse'))
                if not self.capabilities:self.disable_control(notify_core=False)
            state=data.get('state');reason=data.get('reason')
            messages={'connecting':'正在连接所选 USB 设备…','awaiting_app':'请在手机允许配件访问，并扫描本机二维码。',
                'awaiting_tls':'等待手机扫码并建立安全连接…','paired':'已配对，正在请求手机屏幕授权。',
                'awaiting_projection':'请在手机确认本次屏幕共享。','starting':'等待首个真实视频帧…',
                'streaming':'正在接收 AOA 视频。','stopping':'正在释放会话资源…','stopped':'会话已停止。'}
            if type(state) is str and state in messages and not self.last_error and not self.capture_retry:
                if state=='awaiting_projection' and reason=='permission_denied':
                    self.status.setText('手机未授权。可在手机点击“手动申请屏幕共享”重试，或断开。')
                elif state!='streaming' or not self.control_note:
                    if state!='paired' or not self.capture_queued:self.status.setText(messages[state])
                    if state!='streaming':self.control_note=False
            if data.get('projection_granted') is False:
                stale=state in ('paired','awaiting_projection') and reason=='none' and self.session.state=='streaming'
                if not stale:self.disable_control(notify_core=False);self.clear_frame()
            # Ordinary STATUS false can arrive while the phone is awaiting consent.
            if data.get('user_control_enabled') is False and (self.control_allowed or self.display.paused):
                self.disable_control(notify_core=False)
            if state in ('stopping','stopped'):self.disable_control(notify_core=False);self.clear_frame()

    def sample_geometry(self):
        if not self.quality or not self.actual_size:return
        pixmap=self.display.pixmap()
        if pixmap is None or pixmap.isNull():return
        rect=self.display.contentsRect()
        size=pixmap.deviceIndependentSize()
        self.quality.latest.update(self.display.view_metrics())
        self.quality.latest.update(geometry((rect.width(),rect.height()),(size.width(),size.height()),
                                            self.actual_size,self.display.devicePixelRatioF()))

    def quality_snapshot(self,reset=False):
        if not self.quality:return {}
        self.sample_geometry()
        result=self.quality.snapshot(time.perf_counter_ns(),reset)
        result.update({key:self.display.wheel_metrics[key] for key in WHEEL_FIELDS})
        if self.decoder:
            result.update(overwritten_images=self.decoder.performance_snapshot().overwritten_images,
                          presented=self.presented)
        if not reset and self.session:
            if hasattr(self.session,'diagnostics_snapshot'):
                diagnostics=self.session.diagnostics_snapshot()
                for k in (*PHONE_FIELDS,'bp_frames','bp_bytes','bp_age','bp_stale'):
                    if k in diagnostics:
                        result[k]=diagnostics[k]
            network=self.session.metrics_snapshot()
            result.update(video_bytes_received=network.video_bytes_received,frames_received=network.frames_received,
                          frames_accepted=network.frames_accepted,backpressure_events=network.backpressure_events,
                          idr_requests=network.idr_requests,idr_received=network.idr_received)
        return result

    def change_scene(self,index):
        if not self.quality or self.stop_pending:return
        if self.monitor:self.monitor.record('segment',self.quality_snapshot())
        self.quality.begin_scene(time.perf_counter_ns(),index)
        self.rates,self.transport_rates=RateWindow(),NetworkRateWindow()
        self.metrics_due=0

    def update_metrics(self):
        now=time.monotonic()
        if self.stop_pending or now<self.metrics_due or not self.decoder or not self.session:return
        self.metrics_due=now+1
        decoded=self.rates.sample(self.decoder.performance_snapshot(),self.presented,self.present_ns)
        network=self.session.metrics_snapshot()
        received=self.transport_rates.sample(network)
        sample=dict(vars(network),presented=self.presented)
        sample.update(self.quality_snapshot(reset=True))
        if received:
            sample.update(received_mfps=round(received[0]*1000),rx_video_bps=round(received[2]*1_000_000))
        if decoded:
            sample.update(zip(('decoded_mfps','presented_mfps','decode_us','convert_us','present_us'),
                              (round(v*1000) for v in decoded)))
        timing=getattr(self.session,'video_timing_snapshot',None)
        if timing:
            queued,idr,peak=timing()
            sample.update(queue_ms=queued,idr_ms=idr,peak_au=peak)
        if hasattr(self.session,'diagnostics_snapshot'):
            sample.update(self.session.diagnostics_snapshot())
        if self.monitor:
            self.monitor.record('sample',sample)
            if sample.get('chart_v') in (1,2):
                self.log_location.setText('自动跑测 · 结果见 v3/.runtime/monitor/chart.jsonl（约 2 秒同步）')
            if self.monitor.failed:self.log_location.setText('本机监控日志写入失败，请检查 v3/.runtime/monitor 权限。')
        size=f'{self.actual_size[0]}×{self.actual_size[1]}' if self.actual_size else '—'
        rx=f'{received[0]:.1f}' if received else '—'
        output=f'{decoded[0]:.1f}' if decoded else '—'
        shown=f'{decoded[1]:.1f}' if decoded else '—'
        self.metrics.setText(f'实际尺寸 {size} · 接收 {rx} · 解码 {output} · 呈现调用 {shown} fps')
        if 'draw_w' in sample:
            rate=f'{received[2]:.2f}' if received else '—'
            def percentile(key):
                n=sample.get(key)
                return '>2000' if n==2001 else str(n if n is not None else '—')
            mobile=''
            if sample.get('phone_v')==1:
                def mobile_p95(key):
                    return percentile('phone_'+key+'_p95_ms') if sample.get('phone_'+key+'_n') else '—'
                mobile=(f"\n手机累计 P95（ms） · 采集代理 {mobile_p95('pts')} · 输出间隔 {mobile_p95('output')} · "
                        f"排队 {mobile_p95('wait')} · 发送 {mobile_p95('send')} · 快照距今 {sample['phone_age_ms']/1000:.1f}s")
            self.quality_text.setText(
                f"请求最长边 {sample['request_max_size']} · {sample['request_fps']} fps · {sample['request_bps']//1_000_000} Mbps · "
                f"接收 {rate} Mbps · 绘制 {sample['draw_w']}×{sample['draw_h']} 物理像素 · "
                f"DPR {sample['dpr_milli']/1000:g} · 横向缩放 {sample['scale_x_milli']/1000:.2f} 倍\n"
                f"整轮呈现间隔 P95/P99 {percentile('run_gap_p95_ms')}/{percentile('run_gap_p99_ms')} ms · "
                f"超过 100 ms 共 {sample['run_stalls']} 次 · "
                f"本机收帧至呈现 P95 {percentile('run_process_p95_ms')} ms"+mobile)
        if decoded:
            stages=f'本机平均解码 {decoded[2]:.2f} ms / 转换 {decoded[3]:.2f} ms / 呈现调用 {decoded[4]:.2f} ms'
            if timing:
                queue_ms='—' if queued<0 else str(queued)
                idr_ms='—' if idr<0 else str(idr)
                stages+=f'\n本机出队最长等待 {queue_ms} ms · 队列峰值 {peak} 帧 · 最近请求至 IDR {idr_ms} ms'
            self.stages.setText(stages+'；不是屏幕实显FPS或跨端延迟')

    def tick(self):
        if (self.device_change_due is not None and time.monotonic()>=self.device_change_due and
                not self.worker and not self.session and not self.closing):
            self.refresh_devices()
        if self.worker and not self.worker.is_alive():
            self.worker.join(0);self.worker=None
            self.worker_kind=None
            kind,value,error=self.results.get_nowait()
            if self.device_change_due is not None and kind in ('refresh','auto_refresh','drivers'):
                pass  # The snapshot began before the latest hardware notification.
            elif kind=='drivers':
                if not self.closing:
                    self.driver_summary=() if error or not value else value
                    self.driver_result.setText('\n'.join(self.driver_summary) or '驱动快照不可用')
            elif kind=='capture' and error and not self.last_error and self.session and self.session.state=='paired':
                self.capture_retry=True
                self.logs.appendPlainText('ui_start_failed '+error)
                self.status.setText('投屏请求未发出，请点击“手动重试投屏请求”。')
            elif error:
                if kind not in ('refresh','auto_refresh') or not self.last_error:self.fail(error)
                if kind in ('refresh','auto_refresh'):
                    self.devices.clear();self.devices.addItem('设备识别失败',None)
                    self.device_hint.setText('设备识别失败，请检查数据线和手机模式后重新刷新。')
                if kind=='disconnect':self.closing=False
            elif kind in ('refresh','auto_refresh'):
                self.device_cache=tuple(value)
                self.rebuild_devices()
                if kind=='refresh' and not self.last_error:self.status.setText(self.device_hint.text())
            elif kind=='connect':
                if self.stop_pending or self.closing:self.disconnect_session()
                else:
                    self.token=object();token=self.token
                    self.rates,self.transport_rates=RateWindow(),NetworkRateWindow()
                    self.metrics.clear();self.stages.clear()
                    self.quality_text.clear()
                    if isinstance(self.monitor,Monitor):
                        self.monitor.new_session()
                        self.log_location.setText('本机监控日志 · v3/.runtime/monitor/aoa.jsonl')
                    self.display.wheel_metrics.clear()
                    self.quality=Quality(self.settings,time.perf_counter_ns(),self.scene.currentIndex())
                    self.presented=self.present_ns=0;self.actual_size=None;self.metrics_due=0
                    self.control_attempted=False
                    self.control_note=False
                    self.decoder=Decoder(source=self.session.take_video,notify=lambda:self.notice.frame.emit(token),
                                         source_ready=getattr(self.session,'video_ready',None))
                    if value is None:
                        self.pending_reconnect_qr=True
                        self.status.setText('核验旧配件并等待通道静默，请稍候再扫码。')
                    elif not self.show_pairing(value):self.disconnect_session()
            elif kind=='capture':
                self.capture_retry=False
                self.capture_queued=True
                self.logs.appendPlainText('ui_start_queued')
                if not self.last_error:self.status.setText('已请求屏幕共享，请在手机确认授权。')
            elif kind=='pairing':
                if not self.show_pairing(value):self.disconnect_session()
            elif kind=='disconnect':
                for event in self.session.drain_events():
                    if event.kind in ('error','stopped','touch_diag_start','touch_diag'):self.handle_event(event)
                self.reconnect=getattr(self.session,'reconnect',None)
                self.history_name=self.connection_name if self.reconnect else None
                self.connection_name=None
                self.session=self.decoder=None;self.capabilities=frozenset()
                self.display.close()
                self.device_hint.setText('已断开。点击“刷新 USB 设备”，核对手机或原配件，再连接并重新扫码。')
                if not self.last_error:self.status.setText('AOA 已断开。')
                if not self.closing:
                    self.device_hint.setText('正在刷新手机和配件…')
                    self.job('auto_refresh',lambda:self.api.enumerate_devices(wait_for_metadata=True))
            self.update_controls()
        if self.deadline and time.monotonic()>=self.deadline:
            self.clear_pairing('二维码已过期，请刷新')
        if self.session and self.worker is None and not self.closing:
            try:
                for event in self.session.drain_events():self.handle_event(event)
                self.check_control_request()
                self.update_controls()
                self.maybe_request_control()
                if (not self.auto_start_attempted and not self.last_error and
                        not self.stop_pending and self.session.state=='paired'):
                    self.start_capture()
                if (self.pending_reconnect_qr and not self.stop_pending and
                        self.session.state in ('awaiting_app','awaiting_tls')):
                    self.pending_reconnect_qr=False
                    self.job('pairing',self.session.renew_pairing)
                self.update_metrics()
            except Exception:self.fail('internal');self.disconnect_session()
            self.update_controls()
        if self.closing and self.worker is None:
            if self.session:self.disconnect_session()
            else:
                self.close_ready=True;self.display.close();self.close()

    def closeEvent(self,event):
        if self.close_ready:
            self.timer.stop();self.keepalive.stop();event.accept();return
        event.ignore()
        if not self.closing:
            self.closing=True;self.disconnect_session();self.update_controls()


def run_app() -> int:
    import sys
    app=QApplication.instance() or QApplication(sys.argv)
    monitor=Monitor(ERRORS)
    window=AoaWindow(monitor=monitor)
    app.applicationStateChanged.connect(window.application_state)
    window.show()
    try:return app.exec()
    finally:monitor.close()
