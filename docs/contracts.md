# 核心与界面接口 v1

核心仅依赖 Python 标准库，无 Qt 依赖；所有进程调用使用参数列表和 shell=False。

模块路径：ce_connection.core。必须在 core/__init__.py 导出下列接口。

```python
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Device:
    serial: str
    state: str  # device / unauthorized / offline 等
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

class CoreError(Exception): ...

def resolve_tools(directory: str | None = None) -> ToolPaths: ...
def list_devices(tools: ToolPaths, timeout: float = 10.0) -> list[Device]: ...
def build_mirror_command(tools: ToolPaths, serial: str,
                         options: MirrorOptions) -> list[str]: ...

class MirrorSession:
    def __init__(self, tools: ToolPaths): ...
    def start(self, serial: str, options: MirrorOptions) -> None: ...
    def stop(self) -> None: ...
    def poll(self) -> int | None: ...  # 未启动或运行中均可返回 None，以 is_running 区分
    @property
    def is_running(self) -> bool: ...
    def drain_logs(self) -> list[str]: ...  # 非阻塞，线程安全
```

工具目录优先显式目录，其次项目 tools/scrcpy，最后 PATH；不能混用用户指定发行包与 PATH 中其他版本的工具。USB 优先依据 adb devices -l 的 usb: 字段。Windows 缺少该字段时，用 adb -d get-serialno 确认唯一 USB 设备，并只标记完全匹配的 serial；失败或多 USB 设备歧义时保守禁用。不得调用 adb kill-server 影响其他程序。

界面模块 ce_connection.ui 必须导出 run_app() -> int，由总管入口调用。不在导入时运行事件循环。设备刷新放入后台线程；会话状态和日志使用 QTimer 轮询；关闭窗口停止自有会话，不停止全局 ADB。工具缺失时界面仍可启动并选择工具目录。后台工作线程退出必须有界，避免 QThread destroyed while running。
