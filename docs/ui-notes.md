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

## 2026-12-08 环境修复与启动交付

新增项目专用 `.venv`（Python 3.12.10），使用正常 site-packages 布局，停止将 `.runtime` 加入 PYTHONPATH。requirements.txt 固定 PySide6-Essentials 6.12.1（包含当前 UI 所需 QtCore/QtGui/QtWidgets，自动依赖匹配版本 shiboken6），无需 Addons/WebEngine。旧 `.runtime` 不删除、不引用。依赖及虚拟环境均在项目目录，不修改全局 Python。

首次准备（在项目根目录）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --no-cache-dir -r requirements.txt
```

启动（脚本自动设置源码路径、排除旧 .runtime、恢复原环境变量；无自动安装/无全局变更）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File D:\CE-Connection\start.ps1
```

或直接使用模块入口：

```powershell
$env:PYTHONPATH = 'D:\CE-Connection\src'
D:\CE-Connection\.venv\Scripts\python.exe -m ce_connection
```

UI 开发自测（mock 核心，不调用手机/ADB/scrcpy）：

```powershell
$env:PYTHONPATH = 'D:\CE-Connection\src'
$env:QT_QPA_PLATFORM = 'offscreen'
D:\CE-Connection\.venv\Scripts\python.exe -m unittest discover -s D:\CE-Connection\tests -p 'test_ui*.py' -v
```

测试导入缺少依赖现直接失败，不能以 skip 算作通过。以上更新替代上一轮“无 Python”的历史环境状态。开发自测结果另记于下方，须由独立 QA 复测与总管验收。

### 待接口协调

本轮不操作手机、不重启 scrcpy，不修改核心。键盘输入模式、中文输入途径及拖动性能方案仍待核心工程师排查和总管确认；UI 继续仅传接口 v1 的四项 MirrorOptions，使用核心其余默认值。将来需根据已确认接口增加键盘模式配置、对应输入法/授权引导，以及按设备实测结果建议的视频性能配置；当前不宣称中文输入或拖动卡顿已解决。

### 本轮开发自测结果（2026-12-08）

- Python 3.12.10，PySide6-Essentials / shiboken6 6.12.1，均从 `.venv/Lib/site-packages` 成功导入；不再出现 libshiboken 路径缺失。
- `unittest discover -s tests -p 'test_ui*.py' -v`：5 项通过，0 skipped，运行 2.511 秒。覆盖日志上限、缺工具可恢复、模块入口、异步刷新关闭等待、USB 筛选及默认值和停止清理。
- `python -m pip check`：No broken requirements found。
- PowerShell Parser 检查 start.ps1：无语法错误。
- mock 后端下实际调用 `run_app()`：Qt offscreen 事件循环启动、定时关闭与返回码 0 通过，没有调用真实核心发现或会话。
- 未对物理桌面窗口做视觉验收，未执行真实手机测试；启动脚本未启动连接真实核心的窗口，以遵守本轮手机操作独占约束。独立 QA 需复测依赖与启动入口及后续实机流程，以上仅开发自测。

执行环境备注：本轮默认沙箱的命令/Node helper 初始化反复报 `setup refresh had errors`；项目内安装与测试使用批准后的命令执行，未安装全局包或修改系统驱动。

## 新路线首阶段（2026-12-08）

新增 `docs/network-ui-plan.md`，定义人工USB网卡地址确认、配对与授权状态、独立网络画面、尺寸旋转及下一阶段反控边界；协议/Python API未冻结，不实现接入，不复用ADB is_usb身份。旧GUI保持原状。

新增独立离线模块 `ui/decode_probe.py`，仅运行时导入实验依赖av，无网络/手机调用，生成动态测试源并验证H.264→RGB→QImage；它未被启动入口引用。本地 `.venv` av19.0.2实验通过：12帧均不同，源流及PNG/JSON在系统临时目录；详细输入/输出哈希、依赖版本和局限见方案。本轮旧UI自测5项通过0跳过；requirements保持冻结，拟增av须总管汇总后统一更新。尚无真实手机投屏成功证据，等待协议协调与独立QA。
