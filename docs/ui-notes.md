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

## 2026-12-09 v2.0-M1 GUI/解码实现交付

按总管今日批准的D1实现基线开发（协议文档旧标题尚写草案，以总管最新授权为准）。新增 ui/network_view.py、ui/decoder.py、ui/routes.py，入口仍为原 run_app，但增加两个路线标签。旧MainWindow及接口v1保留；路线活动/操作中禁止切换，退出协调两个后台清理。未调用手机或旧scrcpy窗口。

网络页：显示本机网卡名称和IP，必须人工填写属于本机的具体IPv4，不把IP或ADB is_usb当网络身份。用户选择核心生成的PEM证书/私钥，私钥路径密码样式显示；UI不生成另一套身份。开始后展示完整SHA256指纹、一次性token及有效秒数；配对成功、过期、停止均清除token。支持请求手机共享授权、停止接收、无有效会话时重新配对；只显示固定安全失败提示，不输出后端异常repr以免泄漏秘密。不改共享/路由/防火墙、不实现控制。

NetworkView(backend=...)可注入mock，真实模式仅调用network.ListenOptions/NetworkSession；不自建socket或第二种协议。本轮结束前已核对核心落地的VideoConfig：csd为已解码bytes、content_rect为(x,y,w,h) tuple，EncodedVideo附config；直接按此契约消费。事件metadata接受只含state的本地状态事件，不将缺少projection_granted误判为授权撤销。证书路径需先通过核心ensure_identity工具准备，具体cryptography固定版本待总管统一汇总，不擅自新增猜测版本。

解码工作线程：压缩队列最多3个AU/8MiB，超载清队列并明确停止会话，不任意丢P帧继续；等待IDR并检查NAL类型，代际变化重建codec，csd+AU送PyAV。解码尺寸与config核对，RGB按line_size深拷贝QImage，content_rect去padding；rotation只作元数据，按D1不重复旋转。GUI只取最新解码图像、按比例显示，无鼠标反控。停止/断流/权限撤销清画面、清压缩队列并递增本地epoch，迟到解码结果不能重新显示。解码线程close最多join 0.5秒；若未结束，保留窗口及错误供重试，不宣称线程已退出；Python无法强杀阻塞原生解码调用，畸形流隔离仍是QA风险点。

## 本轮开发自测

项目.venv Python3.12.10，PySide6/shiboken6 6.12.1，av19.0.2；requirements新增固定av==19.0.2。`pip check`通过。`PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m unittest discover -s tests -p 'test_ui*.py' -v`：9项通过，0跳过，2.516秒。tests/test_ui_network.py覆盖mock配对与token清除/停止、非法监听地址、3轮有界解码线程关闭、真实H264 AU解码、reset清结果、新代际非IDR等待及新IDR恢复；既有5项UI测试均通过。

H264回归输入为测试中使用libx264实时编码得到的128×72 YUV420P帧（Y=80，UV=128，ultrafast/zerolatency），不是把静态PNG当视频；实际传入压缩H264 AU，PyAV解码并生成QImage，验证尺寸和代际。不依赖手机或外部媒体，未写入私密图像。原动态12帧decode_probe仍可单独运行，原证据与边界仍适用。

尚未执行手机端到端、TLS真实配对、可见窗口视觉/旋转验收、1280/30性能或畸形流原生阻塞测试；需要独立QA，开发自测不是验收。正常启动仍用start.ps1；用户需先准备核心身份文件，网络页选择地址与PEM后开始接收。本轮未提交/推送Git，未改network目录或其他工程师文件。

### 真实核心 API 对齐补充（2026-12-09）

已阅读 docs/network-implementation.md 并对照实际公开API。requirements统一固定 PySide6-Essentials==6.12.1、av==19.0.2、cryptography==51.0.1；后者由核心工程师安装在项目.venv，已用pip show确认路径和版本，未全局安装。此记录替代上文cryptography待定说明。

网络GUI运行时直接使用真正的 ListenOptions/NetworkSession；不保留自造wire。新增回归使用核心真实 PairingInfo、NetworkEvent、VideoConfig、EncodedVideo，并以mock仅替换会话I/O；VideoConfig.csd bytes与content_rect tuple均按实际API传递。真实libx264编码样本通过mock take_video进入NetworkView→Decoder→QImage→QPixmap，已验证显示非空及projection_granted=false后清帧；测试在Qt offscreen运行，无网络监听或手机访问。

最终命令同上，9项全部通过、0跳过，2.879秒；pip check通过，改动文件diff --check通过。代际2回归使用replace生成generation=2的真实不可变VideoConfig，非IDR不显示、新IDR恢复；3轮空闲Decoder关闭均在0.7秒断言内完成。未运行核心QA职责的真实TLS测试或旧ADB，不将核心20项开发自测冒记为UI执行结果。端到端网络/手机和可见窗口验收仍待独立QA。
