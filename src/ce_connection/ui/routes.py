"""Route selector preserving the legacy ADB manager."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMainWindow, QTabWidget
from .window import MainWindow
from .network_view import NetworkView


class ConnectionWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CE-Connection")
        self.resize(850, 750)
        self.tabs = QTabWidget()
        self.legacy = MainWindow()
        self.network = NetworkView()
        self.tabs.addTab(self.legacy, "旧版 USB 调试 / scrcpy")
        self.tabs.addTab(self.network, "APK / USB 网络只投屏")
        self.setCentralWidget(self.tabs)
        self.last_tab = 0
        self.tabs.currentChanged.connect(self.choose_route)
        self.shutdown_timer = QTimer(self)
        self.shutdown_timer.timeout.connect(self.finish_close)
        self.exiting = False

    def choose_route(self, index):
        busy = (self.legacy.running or self.legacy.worker is not None) if self.last_tab == 0 else self.network.session is not None
        if busy:
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(self.last_tab)
            self.tabs.blockSignals(False)
        else:
            self.last_tab = index
    def closeEvent(self, event):
        if self.legacy.close_ready and self.network.close_ready:
            self.shutdown_timer.stop()
            event.accept()
            return
        event.ignore()
        if not self.exiting:
            self.exiting = True
            self.tabs.setEnabled(False)
            self.legacy.close()
            self.network.shutdown()
            self.shutdown_timer.start(100)

    def finish_close(self):
        if self.legacy.close_ready and self.network.close_ready:
            self.close()
        elif not self.network.closing or not self.legacy.closing:
            self.tabs.setEnabled(True)
            self.exiting = False
            self.shutdown_timer.stop()
