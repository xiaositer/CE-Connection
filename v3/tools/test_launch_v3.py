"""Offline checks only. Never initialize libusb or run the desktop."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from usb.backend import libusb1

import launch_v3


class LaunchTests(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]

    @patch.object(Path, "is_file", return_value=False)
    def test_missing_dll(self, _):
        with self.assertRaisesRegex(SystemExit, "libusb-1.0.dll"):
            launch_v3.prepare_usb(self.root)

    @patch.object(Path, "is_file", return_value=True)
    @patch.dict(sys.modules, {"usb.backend": None})
    def test_missing_pyusb(self, _):
        with self.assertRaisesRegex(SystemExit, "导入 PyUSB"):
            launch_v3.prepare_usb(self.root)

    @patch.object(Path, "is_file", return_value=True)
    @patch.object(libusb1, "get_backend", return_value=None)
    @patch.object(launch_v3.runpy, "run_module")
    def test_no_backend_stops_launch(self, run, backend, _):
        with self.assertRaisesRegex(SystemExit, "初始化 PyUSB"):
            launch_v3.main()
        run.assert_not_called()

    @patch.object(Path, "is_file", return_value=True)
    @patch.object(libusb1, "_lib_object", None)
    @patch.object(libusb1, "_lib", None)
    @patch.object(libusb1, "_LibUSB")
    @patch.object(libusb1, "_setup_prototypes")
    @patch.object(libusb1, "_load_library")
    def test_backend_reused(self, load, setup, init, _):
        launch_v3.prepare_usb(self.root)
        self.assertIs(libusb1.get_backend(), init.return_value)
        load.assert_called_once()
        self.assertEqual(load.call_args.kwargs["find_library"]("usb-1.0"),
                         str(self.root / ".runtime/libusb/libusb-1.0.dll"))


if __name__ == "__main__":
    unittest.main()
