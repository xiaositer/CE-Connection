"""Network UI consumes only the reviewed NetworkSession API, never raw sockets."""
import ipaddress
from pathlib import Path
import queue
import threading
import time

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QLineEdit,
    QSpinBox, QPushButton, QLabel, QHBoxLayout, QFileDialog, QPlainTextEdit)
from .decoder import Decoder


class VideoDisplay(QLabel):
    dismissed = Signal()

    def closeEvent(self, event):
        self.dismissed.emit()
        event.accept()

class NetworkView(QWidget):
    def __init__(self, backend=None):
        super().__init__()
        self.backend = backend
        self.session = None
        self.decoder = None
        self.worker = None
        self.results = queue.Queue()
        self.closing = False
        self.close_ready = False
        self.accepting_video = False
        self.generation = None
        self.deadline = 0
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("仅投屏 · USB 网卡上的 IP 接收；请手动启用手机 USB 网络共享"))
        form = QFormLayout()
        self.address = QLineEdit()
        self.address.setPlaceholderText("填写本机具体 USB 网卡 IPv4，不能填 0.0.0.0")
        form.addRow("本地地址", self.address)
        addresses = []
        for interface in QNetworkInterface.allInterfaces():
            for entry in interface.addressEntries():
                addr = entry.ip().toString()
                if '.' in addr:
                    addresses.append(f"{interface.humanReadableName()}: {addr}")
        self.local_addresses = {entry.ip().toString() for interface in QNetworkInterface.allInterfaces()
                                for entry in interface.addressEntries()}
        local = QLabel("本机地址（请人工辨认 USB 网卡，不代表已验证 USB 身份）：\n" + '\n'.join(addresses))
        local.setWordWrap(True)
        layout.addWidget(local)
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(27184)
        form.addRow("端口", self.port)
        self.certificate = QLineEdit()
        self.private_key = QLineEdit()
        self.private_key.setEchoMode(QLineEdit.EchoMode.Password)
        for label, control in (("证书 PEM", self.certificate), ("私钥 PEM（仅本机）", self.private_key)):
            row = QHBoxLayout()
            row.addWidget(control)
            button = QPushButton("选择…")
            button.clicked.connect(lambda checked=False, target=control: self.choose_file(target))
            row.addWidget(button)
            form.addRow(label, row)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.listen = QPushButton("开始接收")
        self.capture = QPushButton("请求手机共享授权")
        self.renew = QPushButton("重新配对")
        self.stop = QPushButton("停止接收")
        for button in (self.listen, self.capture, self.renew, self.stop):
            row.addWidget(button)
        layout.addLayout(row)
        self.listen.clicked.connect(self.start_listening)
        self.capture.clicked.connect(self.request_capture)
        self.renew.clicked.connect(self.renew_pairing)
        self.stop.clicked.connect(self.stop_receiving)
        self.pairing = QPlainTextEdit()
        self.pairing.setReadOnly(True)
        self.pairing.setMaximumHeight(140)
        layout.addWidget(self.pairing)
        self.status = QLabel("未监听；不自动更改防火墙、路由或网络共享。证书生成由核心工具负责。")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.display = VideoDisplay("等待真实视频帧 · 仅投屏")
        self.display.dismissed.connect(self.stop_receiving)
        self.display.setWindowTitle("CE-Connection · 网络只读画面")
        self.display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.display.resize(600, 800)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.update_controls()

    def choose_file(self, target):
        path, _ = QFileDialog.getOpenFileName(self, "选择本机 PEM 文件")
        if path:
            target.setText(path)

    def update_controls(self):
        idle = self.worker is None and not self.closing
        state = self.session.state if self.session else "idle"
        self.listen.setEnabled(idle and self.session is None)
        self.capture.setEnabled(idle and state == "paired")
        self.renew.setEnabled(idle and self.session is not None and state in ("listening", "stopped"))
        self.stop.setEnabled(idle and self.session is not None)
        for control in (self.address, self.port, self.certificate, self.private_key):
            control.setEnabled(idle and self.session is None)

    def job(self, kind, operation):
        if self.worker is not None:
            return
        def work():
            try:
                self.results.put((kind, operation(), False))
            except Exception:
                # Backend errors may include secret material: never render repr or exception text.
                self.results.put((kind, None, True))
        self.worker = threading.Thread(target=work, daemon=True, name="ce-network-ui")
        self.worker.start()
        self.update_controls()

    def start_listening(self):
        if self.session is not None or self.worker is not None:
            return
        try:
            address = str(ipaddress.IPv4Address(self.address.text().strip()))
            if address not in self.local_addresses or ipaddress.ip_address(address).is_unspecified or ipaddress.ip_address(address).is_multicast or address == '255.255.255.255':
                raise ValueError()
            if self.backend is None:
                from ce_connection import network
                self.backend = network
            options = self.backend.ListenOptions(bind_address=address, port=self.port.value(),
                certificate=Path(self.certificate.text()), private_key=Path(self.private_key.text()))
            self.session = self.backend.NetworkSession(options)
            self.decoder = Decoder()
            self.job("listen", self.session.start_listening)
        except Exception:
            self.status.setText("无法开始：请选择具体本机地址及证书/私钥；确认网络核心 API 已安装。")
        self.update_controls()

    def renew_pairing(self):
        self.clear_picture()
        self.pairing.clear()
        self.job("pairing", self.session.renew_pairing)

    def request_capture(self):
        self.job("capture", lambda: self.session.request_start(max_size=1280, max_fps=30, bit_rate=4_000_000))

    def clear_picture(self):
        self.accepting_video = False
        self.generation = None
        self.display.clear()
        self.display.setText("无有效画面")
        if self.decoder:
            self.decoder.reset()

    def stop_receiving(self):
        self.clear_picture()
        self.pairing.clear()
        self.deadline = 0
        if self.session and self.worker is None:
            session = self.session
            self.job("close", lambda: session.close(timeout=3.0))

    def tick(self):
        if self.worker and not self.worker.is_alive():
            self.worker.join(0)
            self.worker = None
            kind, result, failed = self.results.get_nowait()
            if failed:
                self.status.setText("网络操作失败；检查地址、端口、证书及防火墙授权后停止重试。")
                if kind == "close":
                    self.closing = False
            elif kind in ("listen", "pairing"):
                self.deadline = time.monotonic() + result.expires_in_seconds
                self.pairing.setPlainText(f"地址 {result.address}:{result.port}\n完整 SHA256 指纹：{result.certificate_sha256}\n一次性配对码：{result.token}\n请手机核对完整指纹后配对；有效 {result.expires_in_seconds} 秒。")
                self.status.setText("等待手机连接并认证；尚未投屏")
            elif kind == "close":
                if self.decoder:
                    if not self.decoder.close():
                        self.status.setText("解码线程未及时结束；窗口保留，等待退出")
                        self.closing = False
                        return
                    self.decoder = None
                self.session = None
                self.status.setText("已停止接收")
            self.update_controls()
        if self.deadline and time.monotonic() >= self.deadline:
            self.pairing.clear()
            self.deadline = 0
        if self.session and self.worker is None and not self.closing:
            try:
                for event in self.session.drain_events():
                    if event.kind == "paired":
                        self.pairing.clear()
                        self.status.setText("已配对；请请求手机共享授权")
                    elif event.kind == "video_config":
                        self.clear_picture()
                        self.accepting_video = True
                        self.status.setText("配置已更新，等待本代际关键帧")
                    elif event.kind in ("stopped", "error"):
                        self.clear_picture()
                        self.pairing.clear()
                        self.status.setText("会话已停止或断开；请停止接收后重新配对")
                    elif event.kind == "status":
                        data = event.metadata
                        self.status.setText("手机状态：" + str(data.get("state", "unknown")) + " / " + str(data.get("reason", "none")))
                        if data.get("projection_granted") is False or data.get("state") in ("stopping", "stopped"):
                            self.clear_picture()
                for _ in range(3):
                    video = self.session.take_video()
                    if video is None:
                        break
                    if not self.accepting_video:
                        continue
                    if self.generation is not None and video.generation < self.generation:
                        continue
                    if self.generation != video.generation:
                        self.clear_picture()
                        self.accepting_video = True
                        self.generation = video.generation
                    self.decoder.push(video)
                picture, error = self.decoder.take()
                if error:
                    self.status.setText(error)
                    self.stop_receiving()
                elif picture and picture[0] == self.generation:
                    self.display.setPixmap(QPixmap.fromImage(picture[1]).scaled(self.display.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    self.display.show()
                    self.status.setText(f"已解码画面 {picture[1].width()}×{picture[1].height()} · 仅投屏")
            except Exception:
                self.status.setText("网络事件或解码接口异常，请停止重试")
                self.stop_receiving()
            self.update_controls()
        if self.closing and self.worker is None:
            if self.session:
                self.stop_receiving()
            else:
                self.close_ready = True
                self.display.close()
                self.timer.stop()

    def shutdown(self):
        self.closing = True
        self.update_controls()
        self.clear_picture()
        self.pairing.clear()
