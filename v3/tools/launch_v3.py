"""Start the desktop in this interpreter so PyUSB reuses its local backend."""
import os
from pathlib import Path
import runpy
import sys


def prepare_usb(root):
    dll = root / ".runtime/libusb/libusb-1.0.dll"
    if not dll.is_file():
        raise SystemExit(f"AOA v3 缺少本地 USB 库：{dll}")
    try:
        from usb.backend import libusb1
    except ImportError as exc:
        raise SystemExit("AOA v3 无法导入 PyUSB，请检查 v3/.venv 和 desktop/requirements.txt") from exc

    # PyUSB 1.3.1 caches the initialized backend for usb.core.find().
    backend = libusb1.get_backend(find_library=lambda _: str(dll))
    if backend is None:
        raise SystemExit(f"AOA v3 无法初始化 PyUSB 后端，请检查 DLL 架构与依赖：{dll}")


def main():
    root = Path(__file__).resolve().parents[1]
    prepare_usb(root)
    os.environ.pop("QT_QPA_PLATFORM", None)
    sys.path.insert(0, str(root / "desktop"))
    runpy.run_module("ce_connection_v3", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
