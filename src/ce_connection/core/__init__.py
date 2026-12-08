"""Standard-library USB discovery and owned scrcpy process lifecycle (interface v1)."""

from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path
import os
import re
import shutil
import subprocess
import threading

__all__ = ["Device", "MirrorOptions", "ToolPaths", "CoreError", "resolve_tools",
           "list_devices", "build_mirror_command", "MirrorSession"]


@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    model: str = ""
    is_usb: bool = False


@dataclass(frozen=True)
class MirrorOptions:
    max_size: int = 1920
    max_fps: int = 30
    video_bit_rate: str = "8M"
    no_audio: bool = True


@dataclass(frozen=True)
class ToolPaths:
    adb: Path
    scrcpy: Path


class CoreError(Exception):
    """An actionable tool, device, configuration, or process error."""


def _pair(directory: Path) -> ToolPaths | None:
    suffix = ".exe" if os.name == "nt" else ""
    adb, scrcpy = directory / ("adb" + suffix), directory / ("scrcpy" + suffix)
    if adb.is_file() and scrcpy.is_file():
        return ToolPaths(adb.resolve(), scrcpy.resolve())
    return None


def resolve_tools(directory: str | None = None) -> ToolPaths:
    if directory is not None:
        result = _pair(Path(directory).expanduser())
        if result is None:
            raise CoreError("指定目录必须同时包含 adb 和 scrcpy 可执行文件。")
        return result
    bundled = Path(__file__).resolve().parents[3] / "tools" / "scrcpy"
    result = _pair(bundled)
    if result is not None:
        return result
    scrcpy = shutil.which("scrcpy")
    # Never silently mix two releases found independently on PATH.
    if scrcpy:
        result = _pair(Path(scrcpy).resolve().parent)
        if result is not None:
            return result
    raise CoreError("未找到同一目录中的 adb 和 scrcpy；请选择完整官方发行包目录。")


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _parse_devices(output: str) -> list[Device]:
    devices = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith(("List of devices", "*", "adb:")):
            continue
        fields = line.split()
        if len(fields) < 2:
            continue
        serial, state = fields[:2]
        if state == "no" and fields[2:3] == ["permissions"]:
            state = "no permissions"
        attributes = dict(item.split(":", 1) for item in fields[2:] if ":" in item)
        devices.append(Device(serial, state, attributes.get("model", ""),
                              bool(attributes.get("usb"))))
    return devices


def list_devices(tools: ToolPaths, timeout: float = 10.0) -> list[Device]:
    if timeout <= 0:
        raise CoreError("设备查询超时必须大于零。")
    try:
        result = subprocess.run([str(tools.adb), "devices", "-l"], shell=False,
                                capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout,
                                creationflags=_creation_flags())
    except subprocess.TimeoutExpired as exc:
        raise CoreError("ADB 设备查询超时，请检查工具和 USB 连接。") from exc
    except OSError as exc:
        raise CoreError(f"无法运行 ADB：{exc}") from exc
    if result.returncode:
        raise CoreError(f"ADB 查询失败 ({result.returncode})：{result.stderr.strip()}")
    devices = _parse_devices(result.stdout)
    if any(not device.is_usb for device in devices):
        # Windows ADB may omit usb: even for an authorized physical device.
        # -d explicitly selects USB; with multiple USB devices it fails safely.
        try:
            usb = subprocess.run([str(tools.adb), "-d", "get-serialno"], shell=False,
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=timeout,
                                 creationflags=_creation_flags())
            serial = usb.stdout.strip()
            if usb.returncode == 0 and serial and serial != "unknown":
                devices = [replace(device, is_usb=True) if device.serial == serial
                           else device for device in devices]
        except (OSError, subprocess.TimeoutExpired):
            pass  # Keep unconfirmed transports disabled.
    return devices


def build_mirror_command(tools: ToolPaths, serial: str,
                         options: MirrorOptions) -> list[str]:
    if not isinstance(serial, str) or not serial or serial.startswith("-") or any(
            char.isspace() or ord(char) < 32 for char in serial):
        raise CoreError("设备序列号无效。")
    for name, value in (("max_size", options.max_size), ("max_fps", options.max_fps)):
        if type(value) is not int or value <= 0:
            raise CoreError(f"{name} 必须是正整数。")
    if (not isinstance(options.video_bit_rate, str)
            or re.fullmatch(r"[1-9][0-9]*[KM]?", options.video_bit_rate) is None):
        raise CoreError("视频码率必须是正整数，可带 K 或 M 后缀，例如 8M。")
    if type(options.no_audio) is not bool:
        raise CoreError("no_audio 必须是布尔值。")
    command = [str(tools.scrcpy), f"--serial={serial}",
               f"--max-size={options.max_size}", f"--max-fps={options.max_fps}",
               f"--video-bit-rate={options.video_bit_rate}"]
    if options.no_audio:
        command.append("--no-audio")
    return command


class MirrorSession:
    """Own one process. start/stop may block boundedly; logs/poll never wait for I/O."""

    def __init__(self, tools: ToolPaths):
        self.tools = tools
        self._process = None
        self._reader = None
        self._lifecycle = threading.RLock()
        self._log_lock = threading.Lock()
        self._logs = deque(maxlen=2000)

    def _log(self, message: str) -> None:
        with self._log_lock:
            self._logs.append(message)

    def _read_logs(self, stream) -> None:
        try:
            # Bounded chunks also protect against a child emitting a huge line.
            while True:
                line = stream.readline(8192)
                if not line:
                    break
                self._log(line.rstrip("\r\n"))
        except (OSError, ValueError) as exc:
            self._log(f"日志读取结束：{exc}")
        finally:
            stream.close()

    def start(self, serial: str, options: MirrorOptions) -> None:
        with self._lifecycle:
            if self.is_running:
                raise CoreError("已有投屏会话正在运行。")
            command = build_mirror_command(self.tools, serial, options)
            devices = list_devices(self.tools)
            selected = next((device for device in devices if device.serial == serial), None)
            if selected is None or not selected.is_usb:
                raise CoreError("目标设备未被确认为 USB 连接，请刷新并检查数据线。")
            if selected.state != "device":
                raise CoreError(f"设备尚未就绪：{selected.state}；请检查手机授权。")
            if self._reader is not None and self._reader.is_alive():
                self._reader.join(timeout=0.2)
                if self._reader.is_alive():
                    raise CoreError("上一次会话日志尚未结束，请稍后重试。")
            environment = os.environ.copy()
            environment["ADB"] = str(self.tools.adb.resolve())
            try:
                process = subprocess.Popen(command, shell=False, stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                           text=True, encoding="utf-8", errors="replace",
                                           env=environment,
                                           cwd=str(self.tools.scrcpy.resolve().parent),
                                           creationflags=_creation_flags())
            except OSError as exc:
                raise CoreError(f"无法启动 scrcpy：{exc}") from exc
            self._process = process
            self._reader = threading.Thread(target=self._read_logs, args=(process.stdout,),
                                            name="scrcpy-log-reader", daemon=True)
            self._reader.start()
            self._log(f"投屏进程已启动：{serial}")

    def stop(self) -> None:
        with self._lifecycle:
            process = self._process
            if process is None:
                return
            try:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2.0)
            except (OSError, subprocess.TimeoutExpired) as exc:
                # Keep the handle, so callers may retry stopping the owned child.
                if process.poll() is None:
                    raise CoreError(f"无法停止投屏进程：{exc}") from exc
            if self._reader is not None:
                self._reader.join(timeout=0.2)
            self._log(f"投屏进程已停止：{process.poll()}")

    def poll(self) -> int | None:
        process = self._process
        return None if process is None else process.poll()

    @property
    def is_running(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    def drain_logs(self) -> list[str]:
        with self._log_lock:
            result = list(self._logs)
            self._logs.clear()
        return result
