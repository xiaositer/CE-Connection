"""Interface v1 consumer; all widget access stays on the GUI thread."""
import queue
import sys
import threading

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ce_connection import core


class MainWindow(QMainWindow):
    def __init__(self, backend=core):
        super().__init__()
        self.backend = backend
        self.tools = None
        self.session = None
        self.worker = None
        self.results = queue.Queue()
        self.closing = False
        self.close_ready = False
        self.running = False
        self.setWindowTitle("CE-Connection · USB 投屏管理")
        self.resize(820, 650)
        body = QWidget()
        self.setCentralWidget(body)
        layout = QVBoxLayout(body)
        self.directory = QLineEdit()
        self.directory.setPlaceholderText("留空自动查找；或选择完整 scrcpy 官方发行包目录")
        self.browse = QPushButton("选择工具目录…")
        self.browse.clicked.connect(self.choose_directory)
        path_row = QHBoxLayout()
        path_row.addWidget(self.directory, 1)
        path_row.addWidget(self.browse)
        layout.addLayout(path_row)
        self.devices = QComboBox()
        self.devices.currentIndexChanged.connect(self.update_buttons)
        self.refresh = QPushButton("刷新设备")
        self.refresh.clicked.connect(self.refresh_devices)
        device_row = QHBoxLayout()
        device_row.addWidget(self.devices, 1)
        device_row.addWidget(self.refresh)
        layout.addLayout(device_row)
        form = QFormLayout()
        self.size = QSpinBox()
        self.size.setRange(240, 7680)
        self.size.setValue(1920)
        self.fps = QSpinBox()
        self.fps.setRange(1, 240)
        self.fps.setValue(30)
        self.bitrate = QComboBox()
        self.bitrate.addItems(["4M", "8M", "12M", "16M", "24M"])
        self.bitrate.setCurrentText("8M")
        self.no_audio = QCheckBox("关闭声音")
        self.no_audio.setChecked(True)
        form.addRow("最长边（像素）", self.size)
        form.addRow("最大帧率（FPS）", self.fps)
        form.addRow("视频码率", self.bitrate)
        form.addRow("声音", self.no_audio)
        layout.addLayout(form)
        self.start = QPushButton("启动投屏窗口")
        self.stop = QPushButton("停止投屏")
        self.start.clicked.connect(self.start_session)
        self.stop.clicked.connect(self.stop_session)
        actions = QHBoxLayout()
        actions.addWidget(self.start)
        actions.addWidget(self.stop)
        layout.addLayout(actions)
        self.status = QLabel("未启动")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.guide = QLabel(
            "使用数据线连接手机，开启开发者选项 → USB 调试，并在手机上允许此电脑。\n"
            "仅允许已授权且 ADB 确认为 USB 的设备投屏。未知连接类型不视为 USB。\n"
            "画面与键鼠反控位于独立 scrcpy 窗口；关闭该窗口也会结束会话。"
        )
        self.guide.setWordWrap(True)
        layout.addWidget(self.guide)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(1000)
        layout.addWidget(self.logs, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(150)
        self.update_buttons()
        QTimer.singleShot(0, self.refresh_devices)

    def choose_directory(self):
        path = QFileDialog.getExistingDirectory(self, "选择包含 adb 与 scrcpy 的发行包目录")
        if path:
            self.directory.setText(path)
            self.refresh_devices()

    def submit(self, kind, operation):
        if self.worker is not None:
            return
        def work():
            try:
                self.results.put((kind, operation(), None))
            except Exception as exc:
                self.results.put((kind, None, str(exc)))
        self.worker = threading.Thread(target=work, name="ce-ui-" + kind, daemon=True)
        self.worker.start()
        self.update_buttons()

    def refresh_devices(self):
        if self.closing or self.worker is not None or self.running:
            return
        directory = self.directory.text().strip() or None
        self.tools = None
        self.devices.clear()
        self.status.setText("正在查找工具及刷新设备…")
        def discover():
            tools = self.backend.resolve_tools(directory)
            return tools, self.backend.list_devices(tools, timeout=10.0)
        self.submit("refresh", discover)

    def start_session(self):
        device = self.devices.currentData()
        if self.worker is not None or self.closing or not self.tools or not device:
            return
        if not device.is_usb or device.state != "device" or self.running:
            return
        options = self.backend.MirrorOptions(
            max_size=self.size.value(), max_fps=self.fps.value(),
            video_bit_rate=self.bitrate.currentText(), no_audio=self.no_audio.isChecked(),
        )
        self.session = self.backend.MirrorSession(self.tools)
        self.status.setText("正在启动投屏…")
        self.submit("start", lambda: self.session.start(device.serial, options))

    def stop_session(self):
        if self.session is not None and self.worker is None:
            self.status.setText("正在停止投屏…")
            self.submit("stop", self.session.stop)

    def update_buttons(self, *_):
        idle = self.worker is None and not self.closing
        editable = idle and not self.running
        for control in (self.directory, self.browse, self.refresh, self.devices,
                        self.size, self.fps, self.bitrate, self.no_audio):
            control.setEnabled(editable)
        device = self.devices.currentData()
        self.start.setEnabled(bool(editable and self.tools and device
                                   and device.is_usb and device.state == "device"))
        self.stop.setEnabled(idle and self.running)

    def tick(self):
        # A queued result can arrive just before Thread.run returns.
        if self.worker is not None and not self.worker.is_alive():
            self.worker.join(timeout=0)
            self.worker = None
            kind, value, error = self.results.get_nowait()
            if error:
                if self.closing and kind == "stop":
                    self.closing = False
                self.status.setText("操作失败：" + error)
                self.logs.appendPlainText(error)
                self.logs.appendPlainText(
                    "请选取完整官方 scrcpy 发行包；检查数据线、USB 调试和手机授权后刷新。"
                )
            elif kind == "refresh":
                self.tools, devices = value
                states = {"device": "已授权", "unauthorized": "待手机授权", "offline": "离线"}
                for device in devices:
                    connection = "USB" if device.is_usb else "非 USB / 无法确认"
                    self.devices.addItem(
                        f"{device.model or 'Android'} · {device.serial} · "
                        f"{states.get(device.state, device.state)} · {connection}", device)
                self.status.setText("设备列表已更新" if devices else "未发现设备：请检查 USB 数据线与调试授权")
            elif kind == "start":
                self.status.setText("投屏运行中：请在 scrcpy 窗口操作手机")
            elif kind == "stop":
                self.status.setText("投屏已停止")
                if self.closing:
                    self.close_ready = True
            if self.session is not None:
                self.running = self.session.is_running
            self.update_buttons()
        if self.worker is None and self.session is not None:
            code = self.session.poll()
            for line in self.session.drain_logs():
                self.logs.appendPlainText(line)
            was_running = self.running
            self.running = self.session.is_running
            if was_running and not self.running:
                self.status.setText(f"投屏已结束（退出码 {code}）；可检查手机连接后重新启动")
                self.update_buttons()
        if self.closing and self.worker is None:
            if self.close_ready or self.session is None:
                self.close_ready = True
                self.close()
            else:
                self.stop_session()

    def closeEvent(self, event):
        if self.close_ready:
            self.timer.stop()
            event.accept()
            return
        self.closing = True
        self.status.setText("正在退出，等待后台操作完成并停止本软件投屏会话…")
        self.update_buttons()
        event.ignore()


def run_app() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from .routes import ConnectionWindow
    window = ConnectionWindow()
    window.show()
    return app.exec()
