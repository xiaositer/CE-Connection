"""Network UI consumes only the reviewed NetworkSession API, never raw sockets."""
from collections.abc import Mapping
import ipaddress
from pathlib import Path
import queue
import threading
import time

from PySide6.QtCore import QTimer, Qt, Signal, QObject
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QLineEdit,
    QSpinBox, QPushButton, QLabel, QHBoxLayout, QFileDialog, QPlainTextEdit, QGroupBox, QCheckBox, QComboBox)
from .decoder import Decoder
from .performance import StreamSettings, RateWindow, NetworkRateWindow
from .pairing_qr import qr_image
from ce_connection.network.pairing_qr import build_pairing_payload


DIAGNOSTIC_ENUMS = {
    "origin": frozenset(("peer", "local_validation")),
    "reason": frozenset(("user", "projection_revoked", "locked", "network", "error")),
    "phase": frozenset(("tls_handshake", "hello", "auth", "paired", "awaiting_projection",
                        "remote_stop", "video_config", "video_frame", "waiting_idr", "streaming")),
    "failure_point": frozenset(("none", "auth_deadline", "read_deadline", "idr_deadline",
                                "inbound_idle", "peer_eof", "remote_error", "config_state",
                                "config_same_generation_changed", "video_state", "frame_flags",
                                "idr_flag_mismatch", "pts_regression")),
}


def safe_event_diagnostics(metadata):
    """Format only fixed backend diagnostics; never serialize an event or payload."""
    if not isinstance(metadata, Mapping):
        return ""
    parts = []
    for key, allowed in DIAGNOSTIC_ENUMS.items():
        if key in metadata:
            value = metadata[key]
            safe = value if type(value) is str and len(value) <= 64 and value in allowed else "unknown"
            parts.append(f"{key}={safe}")
    for key, maximum in (("last_message_type", 16), ("configs", 2**64-1),
                         ("frames_received", 2**64-1), ("frames_accepted", 2**64-1),
                         ("pending_bytes", 4194304), ("buffered_bytes", 4194304),
                         ("rx_ping", 2**64-1), ("rx_pong", 2**64-1),
                         ("tx_ping", 2**64-1), ("tx_pong", 2**64-1),
                         ("last_complete_age_ms", 2**64-1)):
        if key in metadata:
            value = metadata[key]
            safe = value if type(value) is int and 0 <= value <= maximum else "unknown"
            parts.append(f"{key}={safe}")
    return " ".join(parts)


class FrameNotifier(QObject):
    ready = Signal(object)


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
        self.notifier = FrameNotifier(self)
        self.notifier.ready.connect(self.on_frame_ready, Qt.ConnectionType.QueuedConnection)
        self.decode_token = None
        self.worker = None
        self.results = queue.Queue()
        self.closing = False
        self.close_ready = False
        self.accepting_video = False
        self.generation = None
        self.deadline = 0
        self.stop_pending = False
        self.last_failure = None
        self.received_frames = 0
        self.presented_calls = 0
        self.present_ns = 0
        self.active_settings = None
        self.actual_size = None
        self.rate_window = RateWindow()
        self.network_rate_window = NetworkRateWindow()
        self.metrics_due = 0
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("仅投屏 · USB 网卡上的 IP 接收；请手动启用手机 USB 网络共享"))
        self.advanced_toggle = QCheckBox("高级配置 / 手动配对兜底")
        self.advanced = QGroupBox("端口、证书与手动配对")
        self.advanced.setVisible(False)
        self.advanced_toggle.toggled.connect(self.advanced.setVisible)
        advanced_layout = QVBoxLayout(self.advanced)
        self.advanced_toggle.setChecked(False)
        form = QFormLayout()
        basic_form = QFormLayout()
        self.address = QLineEdit()
        self.address.setPlaceholderText("填写本机具体 USB 网卡 IPv4，不能填 0.0.0.0")
        basic_form.addRow("电脑 USB 网卡地址", self.address)
        self.stream_preset = QComboBox()
        self.stream_preset.addItem("清晰流畅 · 最长边1920 / 60fps / 8Mbps", StreamSettings(1920,60,8_000_000))
        self.stream_preset.addItem("稳定回退 · 最长边1280 / 30fps / 4Mbps", StreamSettings(1280,30,4_000_000))
        basic_form.addRow("投屏配置", self.stream_preset)
        layout.addLayout(basic_form)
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
        self.identity_directory = QLineEdit(str(Path(__file__).resolve().parents[3] / '.runtime' / 'network-identity-ui'))
        form.addRow("自动身份专属目录", self.identity_directory)
        self.private_key = QLineEdit()
        self.private_key.setEchoMode(QLineEdit.EchoMode.Password)
        for label, control in (("证书 PEM", self.certificate), ("私钥 PEM（仅本机）", self.private_key)):
            row = QHBoxLayout()
            row.addWidget(control)
            button = QPushButton("选择…")
            button.clicked.connect(lambda checked=False, target=control: self.choose_file(target))
            row.addWidget(button)
            form.addRow(label, row)
        advanced_layout.addLayout(form)
        row = QHBoxLayout()
        self.listen = QPushButton("扫码连接")
        self.capture = QPushButton("请求手机共享授权")
        self.renew = QPushButton("刷新二维码")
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
        advanced_layout.addWidget(self.pairing)
        self.qr = QLabel("点击扫码连接，等待手机扫码")
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.qr)
        layout.addWidget(self.advanced_toggle)
        layout.addWidget(self.advanced)
        self.status = QLabel("未监听；不自动更改防火墙、路由或网络共享。首次连接在后台准备本机身份，手机扫码后仍需确认。")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(200)
        self.logs.setMaximumHeight(100)
        self.logs.setPlaceholderText("会话诊断：仅固定状态/错误码，不含配对材料或画面")
        advanced_layout.addWidget(self.logs)
        self.performance_label = QLabel("实际尺寸 — · 接收 — · 解码 — · 呈现调用 — fps")
        layout.addWidget(self.performance_label)
        self.stage_label = QLabel("等待性能采样")
        advanced_layout.addWidget(self.stage_label)
        self.display = VideoDisplay("等待真实视频帧 · 仅投屏")
        self.display.dismissed.connect(self.stop_receiving)
        self.display.setWindowTitle("CE-Connection · 网络只读画面")
        self.display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.display.resize(600, 800)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.update_controls()

    def diagnostic(self, code, *, failure=False):
        # Accept only local fixed codes: never render peer strings or exceptions.
        allowed = {"paired", "video_config", "permission_revoked", "stopping", "stopped",
                   "version", "auth", "expired", "busy", "bad_frame", "bad_state", "limit",
                   "unsupported", "codec", "timeout", "internal", "connection_closed",
                   "unknown_error", "queue_limit", "projection_not_granted", "permission_denied", "locked", "projection_revoked", "generation_change", "clear", "decoder_init", "decode_error",
                   "idr_missing", "dimension_mismatch", "ui_adapter", "operation_failed"}
        safe = code if isinstance(code, str) and code in allowed else "unknown_error"
        self.logs.appendPlainText(safe)
        if failure:
            self.last_failure = safe
            self.status.setText(f"投屏中断 [{safe}]；请保留诊断记录并重新配对（证书问题请检查 ACL，勿降低权限）")
            self.display.clear()
            self.display.setText(f"无有效画面 [{safe}]")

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
        self.stream_preset.setEnabled(idle and self.session is None)
        for control in (self.address, self.port, self.certificate, self.private_key, self.identity_directory):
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
        self.stop_pending = False
        self.last_failure = None
        self.clear_pairing()
        try:
            self.active_settings = self.stream_preset.currentData().validate()
            address = str(ipaddress.IPv4Address(self.address.text().strip()))
            if address not in self.local_addresses or ipaddress.ip_address(address).is_unspecified or ipaddress.ip_address(address).is_multicast or address == '255.255.255.255':
                raise ValueError()
            if self.backend is None:
                from ce_connection import network
                self.backend = network
            if not self.certificate.text() and not self.private_key.text():
                self.clear_pairing()
                identity_dir = Path(self.identity_directory.text())
                self.status.setText("正在安全准备本机身份…")
                self.job("identity", lambda: self.backend.ensure_identity(identity_dir))
                return
            options = self.backend.ListenOptions(bind_address=address, port=self.port.value(),
                certificate=Path(self.certificate.text()), private_key=Path(self.private_key.text()))
            self.session = self.backend.NetworkSession(options)
            self.rate_window = RateWindow()
            self.network_rate_window = NetworkRateWindow()
            self.presented_calls = 0
            self.present_ns = 0
            self.actual_size = None
            self.metrics_due = 0
            self.decode_token = object()
            token = self.decode_token
            self.decoder = Decoder(source=self.session.take_video,
                                   notify=lambda: self.notifier.ready.emit(token))
            self.job("listen", self.session.start_listening)
        except Exception:
            self.status.setText("无法开始：请选择具体本机地址及证书/私钥；确认网络核心 API 已安装。")
        self.update_controls()

    def clear_pairing(self):
        self.pairing.clear()
        self.qr.clear()
        self.qr.setText("等待手机扫码")
        self.deadline = 0

    def renew_pairing(self):
        if self.worker is not None or self.closing or self.session is None or self.session.state not in ("listening", "stopped"):
            return
        self.last_failure = None
        self.clear_picture()
        self.clear_pairing()
        self.job("pairing", self.session.renew_pairing)

    def request_capture(self):
        if self.session is None or self.worker is not None or self.closing or self.session.state != "paired":
            return
        try:
            settings = self.active_settings.validate()
        except (AttributeError, ValueError):
            self.diagnostic("operation_failed", failure=True)
            return
        self.job("capture", lambda: self.session.request_start(max_size=settings.max_size,
                 max_fps=settings.max_fps, bit_rate=settings.bit_rate))

    def clear_picture(self, reason="clear"):
        self.diagnostic(reason)
        self.accepting_video = False
        self.generation = None
        self.display.clear()
        self.display.setText(f"无有效画面 [{self.last_failure}]" if self.last_failure else "无有效画面")
        if self.decoder:
            self.decoder.reset()

    def stop_receiving(self):
        self.stop_pending = True
        self.decode_token = None
        if self.decoder:
            self.decoder.suspend()
        self.clear_picture()
        self.clear_pairing()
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
                self.diagnostic("operation_failed", failure=True)
                self.status.setText("网络操作失败；请检查证书及私钥目录安全权限，勿降低 ACL；停止后重试或选择新的专属身份目录。")
                if kind == "close":
                    self.closing = False
            elif kind == "identity":
                self.certificate.setText(str(result[0]))
                self.private_key.setText(str(result[1]))
                if not self.closing and not self.stop_pending:
                    self.start_listening()
                return
            elif kind in ("listen", "pairing"):
                if self.closing or self.stop_pending:
                    self.stop_receiving()
                    return
                self.deadline = time.monotonic() + result.expires_in_seconds
                self.pairing.setPlainText(f"地址 {result.address}:{result.port}\n完整 SHA256 指纹：{result.certificate_sha256}\n一次性配对码：{result.token}\n请手机核对完整指纹后配对；有效 {result.expires_in_seconds} 秒。")
                try:
                    payload = build_pairing_payload(result, expires_at_unix_ms=int(time.time() * 1000) + int(result.expires_in_seconds * 1000))
                    self.qr.setPixmap(QPixmap.fromImage(qr_image(payload)))
                    self.status.setText("等待手机扫码，扫码后请在手机确认连接；尚未投屏")
                except Exception:
                    self.qr.clear()
                    self.qr.setText("二维码不可用，请使用高级手动配对")
                    self.status.setText("二维码合同或组件不可用，请停止后检查版本；可在高级配置查看手动信息")
            elif kind == "close":
                if self.decoder:
                    if not self.decoder.close():
                        self.status.setText("解码线程未及时结束；窗口保留，等待退出")
                        self.closing = False
                        return
                    self.decoder = None
                self.session = None
                self.performance_label.setText(self.performance_label.text() + "（已停止）")
                if not self.last_failure:
                    self.status.setText("已停止接收")
            self.update_controls()
        if self.deadline and time.monotonic() >= self.deadline:
            self.clear_pairing()
            self.deadline = 0
            self.qr.setText("二维码已过期请刷新")
            self.status.setText("二维码已过期请刷新")
        if self.session and self.worker is None and not self.closing:
            try:
                for event in self.session.drain_events():
                    if event.kind == "paired":
                        self.diagnostic("paired")
                        self.clear_pairing()
                        self.status.setText("已配对；请请求手机共享授权")
                    elif event.kind == "video_config":
                        # Decoder has already consumed config-attached AUs off-thread.
                        # Do not reset its codec/image on a delayed GUI config event.
                        self.diagnostic("video_config")
                        config = event.metadata.get("config")
                        if config is not None and (self.generation is None or config.generation > self.generation):
                            self.generation = config.generation
                            self.display.clear()
                            self.display.setText("等待本代际画面")
                        self.accepting_video = True
                        self.status.setText("配置已更新，等待本代际关键帧")
                        self.present_frame()
                    elif event.kind in ("stopped", "error"):
                        details = safe_event_diagnostics(event.metadata)
                        if details:
                            self.logs.appendPlainText("backend " + details)
                        if event.kind == "error":
                            self.diagnostic(event.metadata.get("code"), failure=True)
                        else:
                            self.diagnostic("stopped")
                            if event.metadata.get("reason") == "network" and not self.last_failure:
                                self.diagnostic("connection_closed", failure=True)
                        self.clear_picture()
                        self.clear_pairing()
                        if not self.last_failure:
                            self.status.setText("会话已停止；请重新配对")
                    elif event.kind == "status":
                        data = event.metadata
                        state = data.get("state")
                        reason = data.get("reason")
                        state = state if state in ("paired", "awaiting_projection", "starting", "streaming", "stopping", "stopped", "listening") else "unknown"
                        reason = reason if reason in ("none", "user", "permission_denied", "projection_revoked", "locked", "network", "codec_error", "unsupported", "accessibility_disabled") else "unknown"
                        if data.get("state") == "listening" and not self.qr.pixmap().isNull():
                            self.status.setText("等待手机扫码，扫码后请在手机确认连接；尚未投屏")
                        else:
                            self.status.setText("手机状态：" + state + " / " + reason)
                        if (data.get("projection_granted") is False
                                and state in ("paired", "awaiting_projection") and reason == "none"
                                and self.session.state == "streaming"):
                            # Initial permission-wait status may be delivered after
                            # an already validated config/AU. It is not a revocation.
                            self.diagnostic("projection_not_granted")
                        elif data.get("projection_granted") is False:
                            if reason in ("permission_denied", "projection_revoked", "locked"):
                                self.diagnostic(reason, failure=True)
                            self.clear_picture("projection_not_granted")
                        elif data.get("state") in ("stopping", "stopped"):
                            self.diagnostic(data["state"])
                            self.clear_picture()
                if self.decoder:
                    self.update_performance()
            except Exception:
                self.diagnostic("ui_adapter", failure=True)
                self.stop_receiving()
            self.update_controls()
        if self.last_failure:
            self.status.setText(f"投屏中断 [{self.last_failure}]；请保留诊断记录并重新配对（证书问题请检查 ACL，勿降低权限）")
        if self.closing and self.worker is None:
            if self.session:
                self.stop_receiving()
            else:
                self.close_ready = True
                self.display.close()
                self.timer.stop()

    def on_frame_ready(self, token):
        if token is self.decode_token:
            self.present_frame()

    def present_frame(self):
        if self.decoder is None:
            return
        # A queued frame signal can precede the GUI's config event. Keep that
        # one latest image until the config/permission gate is processed.
        if not self.accepting_video:
            with self.decoder.lock:
                if self.decoder.error is None:
                    return
        picture, error = self.decoder.take()
        if error:
            self.diagnostic(error, failure=True)
            self.stop_receiving()
        elif (picture and self.accepting_video and not self.stop_pending and not self.closing
              and self.session is not None and self.session.state == "streaming"
              and (self.generation is None or picture[0] >= self.generation)):
            self.generation = picture[0]
            started = time.perf_counter_ns()
            self.display.setPixmap(QPixmap.fromImage(picture[1]).scaled(self.display.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.presented_calls += 1
            self.actual_size = (picture[1].width(), picture[1].height())
            self.display.show()
            self.present_ns += time.perf_counter_ns() - started
            self.status.setText(f"已解码画面 {picture[1].width()}×{picture[1].height()} · 仅投屏")

    def update_performance(self):
        now = time.monotonic()
        if now < self.metrics_due or self.decoder is None:
            return
        self.metrics_due = now + 1.0
        result = self.rate_window.sample(self.decoder.performance_snapshot(), self.presented_calls, self.present_ns)
        received = "—"
        network_text = "接收统计预热中 / 不可用"
        snapshot = getattr(self.session, "metrics_snapshot", None) if self.session else None
        if snapshot is not None:
            network = self.network_rate_window.sample(snapshot())
            if network is not None:
                received = f"{network[0]:.1f}"
                network_text = f"接纳 {network[1]:.1f} AU/s · 视频正文 {network[2]:.2f} Mbps · 背压 +{network[3]} · IDR请求 +{network[4]}"
        size = f"{self.actual_size[0]}×{self.actual_size[1]}" if self.actual_size else "—"
        self.stage_label.setText(network_text)
        if result is None:
            self.performance_label.setText(f"实际尺寸 {size} · 接收 {received} · 解码/呈现调用预热中")
            return
        decoded, presented, decode_ms, convert_ms, present_ms = result
        self.performance_label.setText(f"实际尺寸 {size} · 接收 {received} · 解码 {decoded:.1f} · 呈现调用 {presented:.1f} fps")
        self.stage_label.setText(network_text + f"\n本机平均：解码 {decode_ms:.2f} ms · 转换 {convert_ms:.2f} ms · 呈现调用 {present_ms:.2f} ms；非端到端延迟")

    def shutdown(self):
        self.closing = True
        self.decode_token = None
        if self.decoder:
            self.decoder.suspend()
        self.update_controls()
        self.clear_picture()
        self.clear_pairing()
