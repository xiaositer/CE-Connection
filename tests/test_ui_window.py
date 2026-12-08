"""Run with QT_QPA_PLATFORM=offscreen and PYTHONPATH=src."""
import os
import time
import unittest
from dataclasses import dataclass
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from ce_connection.ui.window import MainWindow


@dataclass
class Device:
    serial: str
    state: str = "device"
    model: str = "测试手机"
    is_usb: bool = True


class Session:
    def __init__(self, tools):
        self.is_running = False
        self.stopped = False

    def start(self, serial, options):
        self.serial, self.options = serial, options
        self.is_running = True

    def stop(self):
        self.is_running = False
        self.stopped = True

    def poll(self):
        return None if self.is_running else 0

    def drain_logs(self):
        return []


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.backend = SimpleNamespace(
            resolve_tools=lambda directory: object(),
            list_devices=lambda tools, timeout: [Device("usb"), Device("bad", "unauthorized"),
                                                 Device("network", is_usb=False)],
            MirrorSession=Session, MirrorOptions=lambda **kwargs: SimpleNamespace(**kwargs),
        )
        self.window = MainWindow(self.backend)
        self.window.show()
        self.wait(lambda: self.window.tools is not None and self.window.worker is None)

    def wait(self, condition):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            self.app.processEvents()
            if condition():
                return
            time.sleep(.01)
        self.fail("UI operation did not finish")

    def tearDown(self):
        self.window.close()
        self.wait(lambda: not self.window.isVisible())

    def test_usb_selection_and_defaults(self):
        self.assertTrue(self.window.start.isEnabled())
        self.window.devices.setCurrentIndex(1)
        self.assertFalse(self.window.start.isEnabled())
        self.window.devices.setCurrentIndex(2)
        self.assertFalse(self.window.start.isEnabled())
        self.window.devices.setCurrentIndex(0)
        self.window.start_session()
        self.wait(lambda: self.window.running)
        options = self.window.session.options
        self.assertEqual((options.max_size, options.max_fps, options.video_bit_rate), (1920, 30, "8M"))
        self.assertTrue(options.no_audio)
        self.window.close()
        self.wait(lambda: not self.window.isVisible())
        self.assertTrue(self.window.session.stopped)

    def test_missing_tools_keeps_window_open(self):
        def missing(directory):
            raise RuntimeError("找不到 scrcpy")
        self.backend.resolve_tools = missing
        self.window.refresh_devices()
        self.wait(lambda: self.window.worker is None)
        self.assertTrue(self.window.isVisible())
        self.assertFalse(self.window.start.isEnabled())
        self.assertIn("找不到", self.window.status.text())
        self.assertTrue(self.window.browse.isEnabled())

    def test_refresh_is_async_and_close_waits(self):
        import threading
        release = threading.Event()
        self.backend.list_devices = lambda tools, timeout: (release.wait(1), [Device("usb")])[1]
        self.window.refresh_devices()
        self.assertIsNotNone(self.window.worker)
        self.assertFalse(self.window.refresh.isEnabled())
        self.window.close()
        self.assertTrue(self.window.isVisible())
        release.set()
        self.wait(lambda: not self.window.isVisible())

    def test_module_entry_launches_ui(self):
        import runpy
        from unittest.mock import patch
        with patch("ce_connection.ui.run_app", return_value=17) as run:
            with self.assertRaises(SystemExit) as result:
                runpy.run_module("ce_connection", run_name="__main__")
            self.assertEqual(result.exception.code, 17)
            run.assert_called_once_with()
    def test_log_is_bounded(self):
        for number in range(1100):
            self.window.logs.appendPlainText(str(number))
        self.assertLessEqual(self.window.logs.document().blockCount(), 1000)


if __name__ == "__main__":
    unittest.main()
