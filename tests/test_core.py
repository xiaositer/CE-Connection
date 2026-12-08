"""Run with PYTHONPATH=src python -m unittest discover -s tests -p 'test_core*.py'."""
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from ce_connection.core import (CoreError, Device, MirrorOptions, MirrorSession,
                                ToolPaths, build_mirror_command, list_devices, resolve_tools)
from ce_connection.core import _parse_devices


TOOLS = ToolPaths(Path("/tools/adb.exe"), Path("/tools/scrcpy.exe"))
USB = Device("abc", "device", "OnePlus", True)


class DiscoveryTests(unittest.TestCase):
    @patch("ce_connection.core.subprocess.run")
    def test_windows_usb_without_transport_field(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 0, "abc device model:OnePlus transport_id:1\nremote:5555 device\n", ""),
            subprocess.CompletedProcess([], 0, "abc\n", ""),
        ]
        devices = list_devices(TOOLS)
        self.assertEqual(devices[0], USB)
        self.assertFalse(devices[1].is_usb)
        self.assertEqual(run.call_args.args[0], [str(TOOLS.adb), "-d", "get-serialno"])

    @patch("ce_connection.core.subprocess.run")
    def test_ambiguous_usb_does_not_enable_unknown_devices(self, run):
        for fallback in (subprocess.CompletedProcess([], 1, "", "more than one device"),
                         subprocess.TimeoutExpired("adb", 1)):
            run.side_effect = [subprocess.CompletedProcess([], 0, "abc device\n", ""), fallback]
            self.assertFalse(list_devices(TOOLS)[0].is_usb)

    def test_usb_requires_explicit_nonempty_transport_field(self):
        output = ("List of devices attached\n* daemon started successfully\n"
                  "abc device usb:1-2 product:x model:OnePlus transport_id:1\n"
                  "def unauthorized usb:1-3 transport_id:2\n"
                  "ghi offline usb:1-4\n"
                  "192.168.1.2:5555 device model:remote\n"
                  "emulator-5554 device model:emulator\n"
                  "unknown device usb:\nlonely\n")
        devices = _parse_devices(output)
        self.assertEqual(devices[0], USB)
        self.assertEqual([d.is_usb for d in devices], [True, True, True, False, False, False])
        self.assertEqual([d.state for d in devices[:3]], ["device", "unauthorized", "offline"])

    @patch("ce_connection.core.subprocess.run")
    def test_query_uses_list_timeout_and_no_shell(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "abc device usb:1 model:OnePlus\n", "")
        self.assertEqual(list_devices(TOOLS, timeout=3), [USB])
        args, kwargs = run.call_args
        self.assertEqual(args[0], [str(TOOLS.adb), "devices", "-l"])
        self.assertFalse(kwargs["shell"])
        self.assertEqual(kwargs["timeout"], 3)

    @patch("ce_connection.core.subprocess.run")
    def test_query_errors_become_core_errors(self, run):
        for failure in (FileNotFoundError("missing"), subprocess.TimeoutExpired("adb", 1)):
            run.side_effect = failure
            with self.assertRaises(CoreError):
                list_devices(TOOLS)
        run.side_effect = None
        run.return_value = subprocess.CompletedProcess([], 1, "", "broken")
        with self.assertRaisesRegex(CoreError, "broken"):
            list_devices(TOOLS)

    def test_explicit_directory_never_falls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("ce_connection.core.shutil.which") as which:
                with self.assertRaises(CoreError):
                    resolve_tools(directory)
                which.assert_not_called()

    def test_complete_pair_resolves(self):
        import os
        with tempfile.TemporaryDirectory() as directory:
            suffix = ".exe" if os.name == "nt" else ""
            for name in ("adb", "scrcpy"):
                (Path(directory) / (name + suffix)).touch()
            tools = resolve_tools(directory)
            self.assertEqual(tools.adb.parent, Path(directory).resolve())
            self.assertEqual(tools.scrcpy.parent, tools.adb.parent)

    @patch("ce_connection.core._pair", return_value=None)
    @patch("ce_connection.core.shutil.which", return_value="/other/scrcpy.exe")
    def test_path_does_not_mix_unrelated_adb(self, which, pair):
        with self.assertRaises(CoreError):
            resolve_tools()
        which.assert_called_once_with("scrcpy")
        self.assertEqual(pair.call_args.args[0], Path("/other/scrcpy.exe").resolve().parent)


class CommandTests(unittest.TestCase):
    def test_defaults_and_audio_toggle(self):
        command = build_mirror_command(TOOLS, "abc", MirrorOptions())
        self.assertEqual(command, [str(TOOLS.scrcpy), "--serial=abc", "--max-size=1920",
                                   "--max-fps=30", "--video-bit-rate=8M", "--no-audio"])
        self.assertNotIn("--no-audio", build_mirror_command(TOOLS, "abc", MirrorOptions(no_audio=False)))

    def test_invalid_inputs_rejected(self):
        for serial in ("", "-x", "a b", "a\x00b"):
            with self.subTest(serial=serial), self.assertRaises(CoreError):
                build_mirror_command(TOOLS, serial, MirrorOptions())
        for options in (MirrorOptions(max_size=0), MirrorOptions(max_fps=True),
                        MirrorOptions(video_bit_rate="8M --no-control"),
                        MirrorOptions(video_bit_rate="0"), MirrorOptions(no_audio=1)):
            with self.subTest(options=options), self.assertRaises(CoreError):
                build_mirror_command(TOOLS, "abc", options)


class SessionTests(unittest.TestCase):
    def make_process(self):
        process = Mock()
        process.stdout = io.StringIO("first\nsecond\n")
        process.poll.return_value = None
        process.terminate.side_effect = lambda: setattr(process.poll, "return_value", 0)
        return process

    @patch("ce_connection.core.list_devices", return_value=[USB])
    @patch("ce_connection.core.subprocess.Popen")
    def test_start_logs_stop_and_restart(self, popen, devices):
        first, second = self.make_process(), self.make_process()
        popen.side_effect = [first, second]
        session = MirrorSession(TOOLS)
        self.assertIsNone(session.poll())
        self.assertFalse(session.is_running)
        session.start("abc", MirrorOptions())
        session._reader.join(timeout=1)
        self.assertTrue(session.is_running)
        _, kwargs = popen.call_args
        self.assertFalse(kwargs["shell"])
        self.assertEqual(kwargs["env"]["ADB"], str(TOOLS.adb.resolve()))
        self.assertEqual(kwargs["stderr"], subprocess.STDOUT)
        with self.assertRaises(CoreError):
            session.start("abc", MirrorOptions())
        self.assertIn("first", session.drain_logs())
        self.assertEqual(session.drain_logs(), [])
        session.stop()
        first.terminate.assert_called_once()
        self.assertEqual(session.poll(), 0)
        session.stop()
        first.terminate.assert_called_once()
        session.start("abc", MirrorOptions())
        session.stop()

    @patch("ce_connection.core.subprocess.Popen")
    def test_rejects_network_unauthorized_missing(self, popen):
        for devices in ([], [Device("abc", "device")], [Device("abc", "unauthorized", is_usb=True)]):
            with patch("ce_connection.core.list_devices", return_value=devices):
                with self.assertRaises(CoreError):
                    MirrorSession(TOOLS).start("abc", MirrorOptions())
        popen.assert_not_called()

    @patch("ce_connection.core.list_devices", return_value=[USB])
    @patch("ce_connection.core.subprocess.Popen", side_effect=OSError("denied"))
    def test_failed_spawn_is_not_running(self, popen, devices):
        session = MirrorSession(TOOLS)
        with self.assertRaises(CoreError):
            session.start("abc", MirrorOptions())
        self.assertFalse(session.is_running)

    def test_force_kill_after_bounded_terminate_wait(self):
        process = self.make_process()
        process.terminate.side_effect = None
        process.wait.side_effect = [subprocess.TimeoutExpired("scrcpy", 2), 0]
        process.kill.side_effect = lambda: setattr(process.poll, "return_value", -9)
        session = MirrorSession(TOOLS)
        session._process = process
        session.stop()
        process.kill.assert_called_once()
        self.assertEqual([call.kwargs["timeout"] for call in process.wait.call_args_list], [2, 2])

    def test_natural_exit_and_bounded_log_memory(self):
        session = MirrorSession(TOOLS)
        session._process = self.make_process()
        session._process.poll.return_value = 1
        self.assertFalse(session.is_running)
        self.assertEqual(session.poll(), 1)
        session.stop()
        session._process.terminate.assert_not_called()
        for number in range(2100):
            session._log(str(number))
        logs = session.drain_logs()
        self.assertEqual(len(logs), 2000)
        self.assertEqual(logs[-1], "2099")

    def test_drain_does_not_wait_for_reader_io(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        stream = Mock()
        def blocked_read(size):
            entered.set()
            release.wait(timeout=2)
            return ""
        stream.readline.side_effect = blocked_read
        session = MirrorSession(TOOLS)
        reader = threading.Thread(target=session._read_logs, args=(stream,), daemon=True)
        reader.start()
        try:
            self.assertTrue(entered.wait(timeout=1))
            session._log("available")
            self.assertEqual(session.drain_logs(), ["available"])
            self.assertTrue(reader.is_alive())
        finally:
            release.set()
            reader.join(timeout=1)
        stream.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
