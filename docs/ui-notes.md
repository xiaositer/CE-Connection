# T02 界面交付

实现 `ce_connection.ui.run_app() -> int`，延迟导入 PySide6，不在导入包时启动事件循环。遵循接口 v1；无接口变更。仅写 UI、UI 测试及本说明。

中文主界面包含完整工具包目录选择、设备序列号/授权状态/USB 标记、异步刷新、1920/30fps/8M 默认配置、默认关闭声音、启动/停止独立 scrcpy 窗口、会话状态及最多 1000 行日志。未授权、离线、非 USB 或未知连接类型禁用启动。工具缺失仍可打开窗口并重新选择目录；附 USB 调试和授权引导。不实现嵌入画面或手机导航。

刷新及启停使用单个 Python 工作线程串行调用核心，通过 Queue 与 GUI 线程交换结果；150ms QTimer 读取结果并轮询会话状态/非阻塞日志。操作进行中禁用冲突操作。关闭窗口先拒绝关闭事件，等待当前后台调用结束，再异步 stop 自有会话，完成后关闭；不调用全局 adb kill-server。没有 QThread 对象，避免其析构警告。设备查询显式 timeout=10；退出上界依赖核心 resolve/start/stop 自身有界，接口 v1 未指定 stop 超时参数。stop 失败时保留窗口及错误，允许重试而不假称已清理。总管需确认核心所有外部进程调用及 stop 的超时保证。

## 验证

实现后只读核对到核心代码：list_devices 使用 subprocess 10 秒超时；stop 的 terminate/kill 各等待最多 2 秒，并对日志线程 join 最多 0.2 秒；UI 串行调度不与这些生命周期操作交叉。上述为静态检查，并非已执行的超时实测。

已编写 `tests/test_ui_window.py`：mock 核心覆盖 USB 授权筛选、默认配置、启动/关闭清理、工具缺失可恢复、异步刷新及关闭等待、有界日志。建议命令：`$env:PYTHONPATH='src'; $env:QT_QPA_PLATFORM='offscreen'; python -m unittest discover -s tests -p 'test_ui*.py'`。

当前 `py -0p` 返回 No installed Pythons found，python/python3 指向 WindowsApps 别名，因此未运行测试、未验证 PySide6 安装或实际 Qt 窗口渲染。需总管在真实 Python 3.11+ 和 PySide6 环境执行。未连接手机，未验证 scrcpy/USB/反控/中文输入及 Windows 缩放等实机行为。

Qt API 核对依据：
- https://doc.qt.io/qtforpython-6/PySide6/QtCore/QTimer.html
- https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QPlainTextEdit.html
