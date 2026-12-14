# 12 月 14 日 v3 独立 QA

首次候选未通过实机验收。使用 v3/.venv Python、PYTHONPATH=v3/desktop、进程内 PATH 前置 v3/.runtime/libusb。

- unittest discover -s v3/desktop/ce_connection_v3/aoa/tests -v 通过 12 项，0.014 秒。
- QT_QPA_PLATFORM=offscreen，-m ce_connection_v3.ui.offline_checks -v 通过 15 项，0.885 秒，含 QR 图像、错误、失活和到期状态，未验证真机扫码。
- Get-PnpDevice -PresentOnly 返回 OnePlus 10 Pro，MTP、ADB、Composite 均为 OK。当前为 OEM 模式，不能将上次 AOA MI00 缺驱动数据当成当前模式。
- 两个独立进程先后调用 enumerate_devices(wait_for_metadata=True) 后读取 metadata_status() 和 device_entries(ds, DeviceSelector)，6.45 秒和 6.20 秒均为 unavailable 和空候选。第二次无并行 PnP 查询。第一次 PyUSB 发现五个非 Hub 设备，含 22d9:2765，但均为 unknown。请开发检查 6 秒 PnP 子进程期限和逐设备 Get-PnpDeviceProperty 性能，优先批量读取。

未发现旧 Python 窗口，未启动失败候选。未操作 ADB、驱动、配件切换或真实配对。

## 第二轮独立 QA

SetupAPI 候选的核心清单 19 项与工作区文件匹配。核心离线 15 项通过（0.012 秒），UI 离线 15 项通过（0.322 秒）。模拟 MI00 缺驱动时走实际刷新完成分支，界面显示连接已禁用，按钮禁用，状态与提示一致，无“点击连接”。

两个独立进程用 Qt offscreen 创建 AoaWindow，调用真实 refresh_devices 并处理事件至后台刷新完成，分别耗时 0.531 和 0.516 秒，均为 ready。默认列表仅占位行和 OnePlus 10 Pro · 便携设备候选。无 class 9 Hub。默认无选择、连接按钮禁用，明确选中后按钮启用，选择器为 22d9:2765、bus 1、ports (13,)，未产生会话。

确认无旧 v3 进程后，通过进程内 PATH 加入本地 libusb 并打开新版窗口，启动器 PID 3196，窗口 PID 8424，标题 CE-Connection · AOA v3（开发版，未测试），Responding=True。以上识别结果来自真实设备与离屏 Qt 控件，未目视核对该窗口，未发起配对、AOA 切换、扫码、投屏或反控，未操作 ADB 或驱动。
