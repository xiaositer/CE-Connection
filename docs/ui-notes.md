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

## 2026-12-10 扫码配对 UI 交付

按总管批准的 docs/pairing-qr-v1.md 七字段合同接入，调用核心 `network.pairing_qr.build_pairing_payload`，不自行定义schema、不改M1 TLS wire。主操作为“扫码连接”“刷新二维码”，状态含“等待手机扫码”“二维码已过期请刷新”。QR载荷使用当前PairingInfo的实际地址/端口/完整pin/token与UTC过期提示；本机单调时钟控制显示期限，server仍是实际过期权威。QR拒绝loopback等地址时显示不可用，保留高级手动方式，不能将loopback mock视作扫码实机成功。

新增 ui/pairing_qr.py：固定segno==1.6.6（纯Python，已安装项目.venv），make_qr标准QR、M纠错、4模块静区、整数4倍像素；matrix直接转RGB888 QImage深拷贝，再在GUI线程转QPixmap。没有调用save/PNG编码、网络生成、截图、剪贴板或日志，没有将二维码文本持久化。segno API参考：https://segno.readthedocs.io/en/stable/api.html 。依赖requirements已增加固定版本，不改全局环境。

指纹/token、端口、证书/私钥及身份目录默认隐藏于“高级配置 / 手动配对兜底”。二维码及高级token在刷新开始、过期、paired、stopped/error、停止和关闭时清除；刷新只允许无有效会话时调用核心renew_pairing，不只重画或延长旧码。等待中的配对结果如遇停止/关闭不再发布旧/新二维码。后端错误只显示固定安全文案，不拼接异常或载荷。

首次无需手选证书：路径空时，点击扫码连接先后台调用已有ensure_identity，默认项目忽略目录 `.runtime/network-identity-ui`，成功后使用其证书/私钥继续监听。已有身份按核心严格ACL/期限/完整性检查复用；拒绝时不放宽ACL、不修既有目录、不删除或轮换文件，提示在高级配置选择新的专属身份目录/证书再重试。仅允许核心在新专属目录创建安全权限。本轮使用mock验证后台执行与fail-closed，未实际生成身份或修改ACL。真实路径权限验证仍由核心/独立QA负责。

### 开发自测

`PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m unittest discover -s tests -p 'test_ui*.py' -v`：14项通过、0跳过，4.250秒。新增5项QR UI测试覆盖：准确七字段经核心解析核对、真实内存非空QR与白色静区、隐藏高级配置、后台身份准备、过期清除、renew新假token、paired清除、有效会话拒绝刷新、停止清除、刷新期间停止后晚到结果不复活、ACL失败不回显异常。原9项仍通过。所有输入均固定假值，mock不创建文件/监听，未存储QR PNG或真实token。pip check与本任务diff --check通过。

### 独立 QA / 手机扫码证据

本轮尚未交付独立QA扫码与生命周期复测结果；未运行手机、系统网络设置、旧ADB/v1，未测试手机相机识码。此前手动配对实机未通过的状态保持，不能把本轮内存二维码和mock测试写成手机已连接或真实画面已通过。QA应分别验证实际扫描可识别、手机确认前无网络、完整pin/有效期和token保持、旧码被刷新后AUTH拒绝，以及过期/消费/停止清除和后台身份ACL错误路径。未提交/推送Git。

## 2026-12-10 短时有画面后清空：UI诊断修复

用户补充已确认首帧/短时实际画面，随后手机提示连接结束或协议验证失败；不能归类“从未采集/从未出帧”。本轮读取时 docs/qa-v2-no-frame-2026-12-10.md 尚未落盘，未读取手机/现场窗口或重新连接，因此尚不能确定真实断连首因。延迟/模糊作为后续独立项，本轮未改码率、分辨率、队列阈值或安全校验。

已证实的UI缺陷：network error事件的metadata.code被丢弃，只显示通用结束；随后stopped/status及close完成又覆盖状态，独立画面清除只剩“无有效画面”。因此先补诊断而不猜手机或线缆故障。

最小改动：NetworkView增加最多200行的内存诊断日志，固定白名单错误码；首个接收帧及每30帧记录计数/代际/PTS微秒/AU字节数/解码队列项数与字节数，首个解码图像及每30帧记录解码计数和尺寸。PTS是远端媒体时间，不拿它与PC时钟相减冒称端到端延迟。没有正文、画面、token、pin、地址、异常repr或持久文件。清帧记录配置/代际/未授权/停止路径；缺少projection_granted不误判，初始false只记projection_not_granted，显式reason=projection_revoked/locked/permission_denied才显示相应错误。

backend固定code保留于主状态和独立窗口文字，后续停止/状态不会吞掉；未知code白名单映射unknown_error，不回显输入。Decoder现在分别返回decoder_init、idr_missing、dimension_mismatch、decode_error、queue_limit，保留尺寸一致性、IDR及3AU/8MiB限制。这里没有为未知的实际协议失败添加绕过或恢复策略。

开发自测：17项UI测试通过、0跳过，4.935秒。新增回归证明bad_frame→stopped→listening不丢错误，任意secret样例不进入日志/状态；初始未授权不冒称撤销，真正撤销保持其原因；畸形IDR得到固定idr_missing；原真实H264/代际/清帧/扫码生命周期继续通过。diff --check通过。独立QA应保留现场、读取当前会话后端固定code，并在协调后用本版复测；开发并未操作手机/网络设置/旧ADB，未提交推送。当前只修复可见诊断缺口，真实断流根因及用户性能问题尚未验证修复。

## 2026-12-10 timeout定位字段补齐

新的受控复现（用户/总管转交，不是本开发实机执行）：paired→projection_not_granted两次→video_config→generation_change→frame count=1 g=1 pts_us=16474064798 au_bytes=16176 queue=0 buffered_bytes=0→decoded count=1 size=572x1280→timeout→clear→stopped→clear。明确已经收帧并解码；当前片段不能区分peer ERROR(timeout)、IDR截止、半包读取截止或入站空闲截止。首帧队列为0仅说明该次入队前没有本地待解码积压，不能推定全链路无延迟或没有后续阻塞。

对照核心真实NetworkEvent，UI此前仅保留code，仍漏掉其新增_diagnostics。现只在error/stopped事件记录固定字段：origin仅peer/local_validation；phase按核心10个固定阶段；failure_point按核心13个固定失败位置。枚举要求精确str、<=64字符且在白名单，未知映射unknown；last_message_type精确int且0..16（0为未收消息哨兵），configs/frames_received/frames_accepted精确int且0..2^64-1，bool/float/负数/超限均unknown。缺失字段不猜测；特别是origin缺失不能自动宣称本地或手机。其他字段、token/QR/帧正文、异常对象均不str/repr/JSON序列化。仍是主界面200行有界内存日志，不持久写文件，不改核心诊断或计时器。

开发自测：19项UI测试通过、0跳过，5.022秒。新增2项覆盖真实MappingProxyType事件中的全部7项字段、error→stopped→status后仍保留timeout及原日志、peer和local_validation枚举、本地各类deadline/PTS失败点、整数边界、bool/浮点/超限/长枚举拒绝、恶意对象的str/repr若被调用立即使测试失败、secret未知字段不输出。原真实H264与扫码生命周期测试仍通过。差异检查通过。未启动产品/真实监听/手机/ADB，没有改network/Android/requirements，不提交Git。交独立QA静态/模拟复测后再由总管协调现场，不能让用户盲目反复配对；尚未宣称断流修复。

### 首帧572×1280与当前画质策略（只读核对）

- UI `NetworkView.request_capture` 明确调用request_start(max_size=1280,max_fps=30,bit_rate=4_000_000)，M1不复用旧v1默认1920/8M配置，也没有网络画质控件自动调参。
- Android `CaptureService` 从maximumWindowMetrics.bounds取得sourceWidth/sourceHeight；scale=min(1,1280/max(sourceWidth,sourceHeight))。编码宽高分别先乘scale取整，再向下对齐caps.widthAlignment/heightAlignment，至少一个alignment；不主动放大低分辨率屏幕。
- MediaFormat使用上面尺寸、4Mbps、30FPS、1秒关键帧间隔、Baseline及max B frames=0（实际采纳/性能仍需平台验证），VIDEO_CONFIG.width/height及content_rect使用该编码宽高，display_width/height保留源bounds。
- Windows Decoder核对真实解码宽高等于VIDEO_CONFIG，再按content_rect裁去padding；本APK当前content_rect等于编码整幅，因此日志572×1280对应APK该配置的有效编码画面。GUI随后KeepAspectRatio+SmoothTransformation缩放到独立窗口，只是显示缩放，不把码流改成另一个尺寸。原屏源尺寸/实际alignment未在本段现场记录中给出，不能猜测精确原屏或按截图反推alignment。
- 长边缩至1280再显示放大可影响清晰度，但现有证据不足以把“很糊/延迟大”唯一归因于它；4Mbps/降采样、传输与编码器实际输出需在断流定位后作为独立性能/画质项测量。本轮没有修改这些参数、队列限额或超时。

### 最终timeout诊断合同对齐（2026-12-10）

已读取 docs/v2-timeout-investigation.md 最新“UI/Android诊断白名单契约”及session.py实际_diagnostics。新增包进度pending_bytes/buffered_bytes（精确int，0..4194304），rx_ping/rx_pong/tx_ping/tx_pong/last_complete_age_ms（精确int，0..2^64-1），以及stopped.reason五项固定枚举user/projection_revoked/locked/network/error。全部仅从error/stopped事件取白名单，不扩展peer STATUS字段，不修改wire。包进度表示当前解析阶段的目标与缓存字节，不等于socket总排队量；last_complete_age_ms是PC相对计时，不当作跨设备延迟；frames_accepted不等于decoded。origin缺失原样缺失，不推断手机先停。

最终开发自测20项通过、0跳过，6.632秒；新增包进度/心跳/age字段边界回归，真实终止事件模拟包含全部新值并在stopped/status后保留。bool/float/负值/过大/任意字符串或正文均映射unknown或忽略，不调用str/repr(payload)。旧H264、二维码失效及安全诊断测试仍通过，diff --check通过。未启动真实产品/监听、未操作手机、未修改超时/码率/队列，未改network/Android或提交Git。候选交独立QA后再统一载入；本轮是诊断完整性修复，不称真实断流根因已修复，也不要求用户盲目重配。

## 2026-12-10 PC解码/显示与scrcpy 5.0.1对照研究（只读）

### 观察与证据边界

保留用户明确时序“画面先明显延迟/卡住，随后断流”，不因缺网络cap排除速度、吞吐或处理瓶颈，也不因Python就断言慢。经理已执行--version确认v1=5.0.1，启动参数1920/30/8M无音频；用户另报告同机位1k/30甚至60fps/8Mbps投屏反控可用，后者是用户观察，不冒称此次重新测量。v1数据线已恢复，不重开无关排查。

QA报告最新事实：code4在14:28:07.469先N_REMOTE_TIMEOUT，随后S_STOP_NETWORK和释放；该刻writer=idle、write_ms=0、video/control队列0，tx_config=1、tx_frame=201，ping_rx5/pong_rx6/ping_tx6/pong_tx5。已证本轮手机接收PC ERROR(timeout)后停，不是日志先出现手机N_WRITE_TIMEOUT。201是手机写完成数，非PC接收/解码数；瞬时idle不能排除此前阻塞，曾有心跳不能排除后来半包或重入IDR等待。tx_config=1降低“手机反复重发CONFIG”的支持度，但不排除PC接收队列背压单独置等待。优先取电脑failure_point及configs/accepted/pending/buffered/心跳，用户不需再盲配。

### 固定官方来源与适用版本

全部scrcpy引用固定 **v5.0.1 tag**，不使用master替代已验证版本；以下链接行号以本轮读取的tag源码为准。GitHub tree API因匿名限流未取得解析后的commit SHA，故明确固定tag而不编造commit。

- [demuxer.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/demuxer.c#L129)：按header长度收完整媒体packet，附PTS和key/config标记，不靠每次socket read当帧。
- [packet_merger.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/packet_merger.c#L18)：配置保留并拼至后续媒体包；可类比本地csd+首IDR，但不是相同wire。
- [decoder.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/decoder.c#L178)：send_packet/receive_frame，后台线程消费压缩packet队列；创建ctx设置LOW_DELAY，允许硬解配置/软件回退，此文件未显式设置thread_count，不能声称其固定某个并行数。
- [frame_buffer.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/frame_buffer.c#L43)：AVFrame引用替换pending，消费时移动引用，避免保存一串待显示旧帧。
- [screen.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/screen.c#L441)：覆盖待显示帧时复用已有NEW_FRAME事件，否则唤醒主线程；显示/缩放走SDL纹理。
- [interop_software.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/interop/interop_software.c#L121)：软件解码也可直接上传Y/U/V平面，区别于本地每帧先生成RGB888再拷贝/缩放。不是声称零拷贝或一定使用GPU解码。
- [app/meson.build](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/meson.build#L21)列frame_buffer/video_regulator，未列video_buffer.c；本轮未将其他旧tag的video_buffer.c混充5.0.1实现。[scrcpy.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/scrcpy.c#L841)仅配置video_buffer非零时接入[video_regulator.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/video_regulator.c#L157)的可选PTS延迟/背压路径。不能把该可选缓冲当默认低延迟路径，也不能拿其阈值直接套到本项目。
- [PyAV 19.0.2 codec文档](https://pyav.basswood.io/docs/stable/api/codec.html#av.codec.context.CodecContext.parse)：parse会缓存未完整解析包，decode接受Packet；FRAME线程可能增加逐线程帧延迟。[官方线程说明](https://pyav.basswood.io/docs/stable/cookbook/basics.html#threading)说明默认SLICE、AUTO可更高吞吐但引入更多输出延迟。不能照搬示例中的机器倍数为本机结果。

### 与冻结本地代码逐项比较

| 项 | 本地静态事实 | 诊断含义与最小验证 |
|---|---|---|
| 是否GUI线程解码 | Decoder._run在独立Python线程调用FFmpeg/PyAV并做RGB转换；GUI仅取结果/建QPixmap/平滑缩放 | 不是“UI线程直接decode”。但压缩AU到解码器的搬运由GUI tick执行，GUI卡顿仍会间接阻断供给；测GUI tick间隔和队列等待，不凭语言推断GIL瓶颈 |
| AU/parse | 生产路径直接codec.decode(av.Packet(csd+video.data))，没有parse；只有离线decode_probe对任意字节分片使用parse/末尾flush | “完整AU被parse拖到下一包”是可验证机制，但不是当前生产路径事实；不建议加parse来修复。对同一合成无B帧首IDR做仅一次decode、无后续包/flush的对照，既有小样本已有即时输出，仍需相同编码特征样本 |
| 解码后帧 | self.image只保留最新一张QImage，GUI take后清空，epoch挡迟到旧代际 | 与上游最新帧目标相近，不是无界排队显示历史帧。显示可落后于源头，因为更前面的压缩队列或转换尚未赶上，单槽不等于全链路低延迟 |
| 参考P帧 | network._videos和Decoder.queue各3AU/8MiB。network溢出清GOP尾，等IDR；decoder溢出报queue_limit并停会话，不继续随意丢P帧 | 必须区分丢已解码图像与丢压缩参考帧。scrcpy的pending覆盖发生在已解码帧层，本地不能照搬为任意P包覆盖。测各层溢出/等待次数，当前没有queue_limit证据不能硬归因 |
| IDR/CONFIG反馈 | Android队列溢出重发同代CONFIG并request sync，周期I帧请求间隔1秒；PC CONFIG清视频队列并进入等IDR，背压也可置等待，期限2秒、请求最多每秒一次 | 这是高优先假设：GUI突停/传输突发→小队列满→CONFIG/IDR恢复→再次突发/超时。1秒I帧目标不保证拥塞时2秒内送达。最新tx_config1不能证实手机循环；先看failure_point/configs/accepted，不能先调大缓冲/期限 |
| FFmpeg线程 | 本地thread_count=1，未显式thread_type/LOW_DELAY，不启硬解；没有FRAME多线程预取的直接依据 | 单线程可能限制吞吐但降低某些帧等待；不是必然根因。预案仅同码流单变量比较单线程与2/auto-SLICE、LOW_DELAY，记录吞吐与首帧/输出间隔；不直接AUTO/FRAME追吞吐反而增加延迟 |
| GUI节拍 | QTimer 50ms；一次最多取3AU；同tick最多显示1张图像 | 理论AU搬运上限60/s，20次/s显示（实际可更低），30fps平均每tick约1.5AU，60fps约3AU几乎无余量；30fps下3AU约100ms、60fps下约50ms的帧数容量，不等于任何流的固定时间缓冲。约一次长GUI停顿即可触碰帧数阈值，必须测分位间隔/突发而不是只看平均码率 |
| 转换/缩放 | 每个解码帧reformat RGB→bytes拷贝→QImage.copy→content_rect.copy；即使随后被最新帧覆盖也已付转换代价。GUI QPixmap.fromImage+SmoothTransformation按窗口尺寸每次缩放 | 572×1280单份RGB约2.20MB，30fps一份写入量约66MB/s，尚未计多次拷贝/缩放。这是数量估算非带宽测量；不能凭此断言机器扛不住。上游YUV纹理路径提供保留Python管理器而替换像素热路径的可行对照 |

注意：UI60AU/s理论限值不是网络强制60fps，不保证MediaCodec按请求帧率输出；本次tx_frame201也不能在没有PTS/接收数时用来断言真实fps或瓶颈。网络心跳由独立network线程维护，GUI慢不会直接让网络停止解析；但可通过网络视频队列背压、CPU竞争及恢复链间接相关，须拿最终失败点验证。

### 最小对照提案（本轮均未运行）

1. **先消费已采证据**：电脑error/stopped的failure_point和新增进度/心跳字段是最高优先。read_deadline看半包进度，idr_deadline看CONFIG/IDR/accepted，inbound_idle看合法入站/心跳最后时刻。N_REMOTE_TIMEOUT把PC超时分支放在优先位置，但不据此排除之前吞吐下降。
2. **同一受控动态合成H264源、固定AU/PTS列表，分三段本机离线对照**：A=逐AU PyAV decode只计帧；B=A+RGB/QImage转换但不显示；C=完整现有50ms GUI。固定同样无B帧、SPS/PPS、尺寸及30/60fps节奏，另加受控短突发；记录每段p50/p95/p99、GUI tick最大间隔、接收/解码/显示帧数、各队列高水位及IDR重入。只在合成样本或用户另行同意的受控画面上取数据，不保存真实用户画面/secret。这能隔离native decode、转换和显示，避免用另一台手机/另一编码器混淆。
3. **分层后再单变量**：若C显著恶化而A/B平稳，先比较独立搬运AU线程和事件合并的最新已解码帧展示；若B显著恶化，再比较延后/减少RGB转换或YUV纹理；若A就跟不上，再比较低延迟线程/硬解或native sink。每轮保持码率/超时/安全校验不变；要改冻结实现先派单，不在本研究中改。
4. **恢复链单独用本机合成流验证**：同代重复CONFIG、可控队列拥塞、IDR延迟分别隔离；确保不任意丢参考P帧、不被重复CONFIG无休止重置可见画面，记录首次背压与期限起点。不能因为1秒I帧设置就直接放宽2秒等待。

### 保留Python管理器、借用scrcpy显示路径的边界

优先保留配对/TLS/身份/状态/Qt配置，不推倒业务管理器。可以设计仅接收已认证完整AU/配置的native FFmpeg+SDL sink子进程或小型扩展，借鉴固定tag的decoder/frame_buffer/texture，安全本地IPC限长/限队列/显式代际与关闭，不新建对外无认证端口；需单独实现/验证IPC、退出、尺寸和许可分发，不宣称现成模块可直接import。

原版scrcpy.exe不是通用stdin H264播放器：其[连接文档](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/connection.md)仍围绕ADB，demuxer期望它自己的codec/session/12字节包协议而非CEV2 TLS。--no-control不代替无ADB采集；不能把v2 token或明文媒体直接交未改的scrcpy程序宣称复用完成。若复用其客户端需受控adapter/定制入口或独立sink，保留现有安全边界。更小对照可先在同一合成码流上比较PyAV与独立native FFmpeg SDL展示，不碰手机；若差异不明显，不能为“C更快”而重构。v1既有成功经验说明当前设备/电脑具有更高参数可用路径，但ADB服务与APK网络共享路径不同，不单独证明v2唯一瓶颈在PC或线缆。

本轮只研究并追加本节；未改任何冻结代码/依赖、未跑程序或测试、未碰设备/网络设置、未提交。官方video_buffer.c同tag路径未读到，以固定tag构建清单/实际video_regulator实现说明，不用其他版本补造。等待经理结合现有PC错误行决定最小对照，不要求用户重配。

### 研究收束：优先级与可证伪判据（供独立QA审阅，尚未运行）

不再扩张上游搜索；保留v5.0.1已有来源。事实与推断严格区分：用户确实先见延迟/卡住后断流；QA记录手机先收到PC timeout，累计201个写完成帧且曾有双向心跳。尚未得到PC最终失败点，不知道哪一级首先积压。同线v1高参数可用只说明另一条ADB/scrcpy链路可用，**不能证明RNDIS＋TLS无瓶颈**；20Hz显示造成的节拍限制通常只是几十毫秒量级的一个环节，**单独不足以解释秒级延迟或timeout**，须证明持续积压、长阻塞或恢复循环，不能把推断写成根因。

| 优先级/最小实验 | 支持假设的判据 | 反对假设/转向判据 |
|---|---|---|
| P0：先读取这次PC已有backend行，与手机N_REMOTE_TIMEOUT对齐，不重配 | failure_point=read_deadline且pending/buffered显示未完成包，支持先查传输/读取处理；inbound_idle结合last_complete_age及rx/tx心跳，支持查完整合法入站为何停止；idr_deadline结合configs/accepted，支持查恢复链 | 没有backend行则不能细化timeout来源，结论保持未知，先核候选及现有证据；不能用猜测代替。peer错误、读包和IDR分支互为分流，不一概归“带宽不足” |
| P1：同一动态合成AU序列、固定分辨率/无B帧，先仅decode，再加RGB/QImage，最后加完整GUI；同速率与同一短突发分别比较 | 同机同输入重复出现：A解码能持续跟上输入，B/C出现持续增长的本地等待年龄和队列高水位，且差异定位到转换或GUI，支持对应处理瓶颈；若A已跟不上，优先查解码配置/源流而非窗口渲染 | A/B/C均能持续消费完整AU、没有增长积压且无恢复/timeout，则当前“PC像素路径导致该故障”缺支持，应转网络/手机/线程竞争；离线样本通过不能覆盖实际编码器复杂度 |
| P2：仅在P1有证据时比较事件驱动AU搬运/最新已解码帧通知，与50ms轮询；其他条件不变 | 网络消费停顿/高水位和本地入队至显示年龄明显降低，且不丢压缩参考P帧，支持原GUI节拍间接造成积压；展示可丢已解码旧帧，因此不要求display帧数等于输入 | 只提高显示fps而秒级等待/timeout不变，或本来GUI间隔稳定无积压，则不能称解决用户问题；不为20Hz这个数字单独重构 |
| P3：独立控制队列拥塞/同代CONFIG重发/IDR迟到，各自只改变一个因素，期限不变 | 首次溢出→重新CONFIG或等待IDR→截止的因果时序可重复，并在解除拥塞的对照中消失，支持恢复反馈问题 | accepted IDR后无新等待且_idr_deadline清除仍timeout，则反对“初始IDR期限”解释；若是read/idle分支，应转其证据，不以I帧每秒一次推定必能恢复 |

所有对照使用单机monotonic记录AU入队、decode完成、转换完成、GUI取帧/呈现调用的相对年龄，报告持续输入/消费计数、丢弃层级、阶段耗时p50/p95/p99、队列高水位与是否随时间增长。远端PTS只看媒体顺序/间距，不直接减PC墙钟；呈现调用时间也不是屏幕实际出光时间。A/B/C“成功”仅表示在该测试源与输入节奏下持续消费、无无界年龄增长/无违规丢P帧，不代表实机端到端或视觉验收。失败必须标出第一个落后阶段，而不是只有总CPU或平均fps。30/60fps等负载按同源节奏分别固定，先不改变码率/期限；码流难度、分辨率、硬解和线程数须记录，避免混杂因素。

只有阶段证据支持时才推荐下一实现：优先保留Python管理器，先缩小已定位的热路径（事件搬运或YUV显示），native/scrcpy派生显示sink是后备对照，不预先判定必需。原版scrcpy.exe不能直接承接CEV2 TLS/认证流；引入adapter或native IPC需另立实现/QA任务，不在本轮执行。此增量只将既有提案收束为可判定门槛，产品与候选保持冻结，待独立QA审阅后由经理归档提交。

## 2026-12-10 IDR恢复修复：UI候选线程契约（实现前记录）

新PC现场failure_point=idr_deadline、phase=video_frame、last_message_type=11、configs1、received371/accepted53、pending/buffered0、四项心跳各6、last_complete_age328ms，已明确等IDR超时而非半包/入站空闲。尚不能仅凭此确定哪层首次溢出；GUI50ms搬运与3AU网络队列耦合是本任务验证目标。核心恢复提案由核心持有，本开发不修改network/Android。

精确所有权：network worker仍独占TLS/权限/帧合法性与其3AU队列；UI Decoder后台线程作为唯一take_video消费者，直接逐个完整AU解码，取消GUI对压缩AU的搬运以及第二个生产解码FIFO。Decoder只在自己的线程使用CodecContext；独立离线push接口保留供测试，不与生产source混用。解码后仅一个最新QImage槽，若已有待处理显示通知，只替换图像不重复排队；GUI线程仅接收合并的ready通知、建QPixmap并绘制，主timer继续处理有界网络状态/诊断。只丢可替换的已解码显示帧，不跳过压缩P帧；解码吞吐不足时仍由原网络门禁/队列恢复报告，不能宣称消灭所有背压。

退出契约：先标stop_pending/closing并立即清图/配对；后台source不再取新AU，通知/epoch防旧结果复活。以现有有界session.close关闭网络后，再有界join Decoder（0.5s）；未结束保留错误和可重试引用，不强杀线程/不绕过真实资源状态。直接source是既有非阻塞take_video方法，不引入wire/API或native依赖。配置由每个EncodedVideo附带的不可变config和代际驱动解码器，UI消费迟到video_config事件不得reset已经连续解码的同代流；授权/停止仍立即禁显示和reset。新版候选后必须独立QA，当前不启动产品/手机，不放宽期限/队列。

### UI连续消费候选交付与冻结（2026-12-10）

已按经理认可契约实现，无network/Android/依赖/API/wire变更。Decoder(source=session.take_video)在同一后台线程连续取一个完整AU并解码，没有source→Decoder的第二压缩FIFO；source为空时Event可中断等待5ms，不忙等，关闭唤醒立即检查closed。离线push模式保留原3AU/8MiB队列；source模式push明确抛RuntimeError，测试禁止混用。生产唯一消费者不在Qt timer内，慢decode时原network仍可背压/等IDR，不转移成新的Decoder.queue_limit，也不无限缓存。

显示：单槽最新已解码QImage，notification_pending合并ready；GUI queued signal消费图像后允许下个通知。50ms timer仅状态与诊断，不再搬运压缩包或周期取图；当GUI刚处理CONFIG解锁门禁时额外取一次已等待图像，避免静态源首帧丢失。视频配置/代际随每个AU进入后台；迟到同代video_config不reset连续解码器。ready携带本地不透明会话token，停止/新会话即失效，旧queued通知不能take或ack新decoder。

初始paired/awaiting_projection、reason=none、projection_granted=false的迟到事件，仅在核心当前state仍streaming时可视为历史等待状态，不清已验证图像。核心已不streaming或显式撤销/锁屏/拒绝仍执行禁显示/reset。present_frame还要求当前核心streaming、accepting_video、无stop_pending/closing；权限判断不是GUI按钮自授。停止/关闭立即使ready token失效并suspend source、清图/递增epoch；网络close后有界join0.5秒，不成功仍保留引用和错误可重试。此候选未修复独立主窗退出协调缺陷，不把它夹带为断流修复。

### 新增前后对照与安全回归（开发执行，非QA）

`tests/test_ui_flow.py`使用真实libx264合成12个逐帧变化的128×72 YUV420P AU（无B帧、gop120、首IDR其后真实依赖P帧），生产NetworkSession._video_frame与take_video及同一个Decoder实现。测试直接准备受控会话字段并stub _send，只验证内部真实队列/消费，不启动TLS或产品入口，不冒称wire/认证/手机端到端。

- 旧路径模拟首tick最多取3AU给push模式Decoder，随后GUI在剩余11个30/60fps间隔不再取包（约367/183ms输入时间）。真实网络3AU队列可重复填满，进入_waiting_idr、触发keyframe请求，尾部依赖P帧不再出队；Decoder已真正解出首帧。此测试断言**背压→等待IDR**，未运行完整网络serve循环等2秒，不冒称本测试实测抛idr_deadline；实际期限回归由核心任务负责。
- 同样生产网络队列和同一12个压缩AU，新source模式以30/60fps平均节奏每次短突发3AU；整个测试不处理Qt事件/不取显示图像，12个均后台解码、无网络重入等待/无keyframe请求、Decoder生产queue恒空，至多一个合并通知、保留最新图像。证明在这个小尺寸受控输入上，纯GUI停顿不再使网络消费停摆；不外推572×1280或复杂手机编码吞吐。
- 慢解码替身在首次出队与decode之间阻塞后台线程，其间继续给真实P帧，原network仍有界溢出/请求IDR，Decoder.queue仍空；放行后只保留已取首帧，直到新的真实IDR到达才恢复解码，未乱丢P帧继续。不给IDR时应由原网络期限失败；本UI不放宽该期限，也不承诺解码慢无风险。
- source独占push拒绝、suspend后不再调用source、有界关闭；唯一首帧ready先于CONFIG时不take丢弃，随后迟到初始false不清帧（仅核心streaming）；若核心不再streaming则同样false会清帧；stop→新session后旧ready不能消费新图或清新notification标志。原代际/reset、授权撤销、QR/secret生命周期与诊断白名单继续通过。

最终命令：`$env:PYTHONPATH='D:\CE-Connection\src'; $env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_ui*.py' -v`。**24项通过，0跳过，6.734秒**；本任务diff --check通过。此前顺序回归暴露了ready先于config吞掉唯一图像的开发失败，已按保留单槽+解锁时取图修正并重复回归；不将那个失败版本交QA。

已读取核心docs/v2-idr-recovery-fix.md：无公开API增量；实际请求发送后计2秒及pending请求修复由核心独立实现，本UI未修改其代码。新的现场configs1/accepted53且首IDR已过，结合核心调用点可确认曾PC网络队满重入等待；消费为何落后、Android为何未按时返回IDR仍需候选QA与实机，不以本机小样本通过冒称最终修复。冻结仅本UI候选与测试，交独立QA，不自行载入/请求用户复现，不操作手机或旧ADB，不提交推送。

## 2026-12-10 用户确认断流修复后的性能阶段提案（只读基线，不实施）

经理转交最新用户验收：断流已修复、延迟降低，用户希望继续优化分辨率与帧率。保留该真实反馈；不把之前未通过记录覆盖为过去已成功。此轮经理尚在确认1920/60、1920/30或原生60目标，当前已验收代码不改、产品不启动、设备不操作，不重启v1或中文/拖动专项。

### 当前实际基线与参数边界

- NetworkView.request_capture固定request_start(max_size=1280,max_fps=30,bit_rate=4_000_000)。当前request_start公开API及Android START解析已经支持max_size256..1920、max_fps1..60、bit_rate100000..20000000；1920/60/8M本身无需wire增量，但是否能按请求输出还取决于设备编码器能力、对齐和实际帧生成，不能将请求帧率当测得帧率。
- Android仍从原屏bounds按min(1,max_size/长边)等比例缩小，编码宽高分别向下对齐硬件alignment并检查尺寸/速率支持；PC必须展示VIDEO_CONFIG与真实解码/有效内容尺寸，不承诺请求1920就会得到精确某个短边。当前上限1920不能表达长边大于1920的“原生分辨率”；若用户选择原生60而原屏超限，需要核心/Android另立接口与资源界限提案，UI不得自行传0或越界扩大上限。
- 已验收连续Decoder source模式是唯一take_video消费者，生产无第二压缩FIFO；thread_count=1，未显式thread_type、未开启硬解，软件FFmpeg/PyAV。RGB888 reformat、bytes拷贝、QImage深拷贝及内容区域copy在后台；GUI事件合并只拿最新已解码图像，GUI内QPixmap创建和平滑缩放。50ms timer只状态/诊断，不再是AU搬运或显示节拍门控，不能沿用“新基线只有20fps显示”的旧结论。
- Decoder.stats目前返回consumed/decoded/last_generation/last_pts：consumed是从已通过核心校验/接受的队列取出的AU，不是全网络接收数；decoded在转换成有效QImage后计数，不是独立的纯codec输出计数。NetworkView.decoded_frames字段实际是在呈现路径计数，日志已标presented；它不能称屏幕真实fps，更不能据此知道手机原始采集fps。

### 最小可配置方案（目标等待经理确认）

UI增加一组明确的受控预设，保留已验收1280/30/4M可一键回退；候选1920/30/8M与1920/60/8M先作为待确认选择，不自动启用。高级自定义控件限制为现有API范围，码率用明确Mbps显示并转换为整数bps。请求共享前将不可变参数快照送既有后台request_start，当前会话开始后锁定；调整时先停止，再显式重配/共享授权，不向运行会话偷偷重发START。显示“请求上限/实际编码尺寸/只投屏”以免混淆协商和实测。

同宽高比从1280到1920，像素约2.25倍；再从30到60，像素处理量合计约4.5倍，单线程解码/转换/缩放都可能增加成本。这是数量关系，不是本机测量或必慢结论。若按此前572×1280近似比例推算1920的短边，仍须真实alignment/CONFIG确认，不能把推算当实际输出。提高码率到8M可减少部分压缩损失，但不保证编码器实际码率、真实帧率或整条链路延迟。

### 有界单端性能测量提案（接口增量先协调）

建议主界面独立性能行每1秒更新一次，不每帧写日志；新会话/代际切换清窗口，停止冻结最后摘要并标“已停止”，无数据标“等待/不可用”而不是把请求fps或0填成实测。

| 指标 | 定义与来源 | 可独立推进/待协调 |
|---|---|---|
| 手机采集/编码输出 | 真正采集fps只有手机明确计数才可报；编码回调输出AU另列编码输出fps，不能充当屏幕采集fps | 当前PC无周期权威数据，先显示不可用；如需远端统计由Android/core先提字段与频率，不擅改wire |
| PC网络完整视频AU接收/接受 | 本机monotonic窗口内核心完整合法VIDEO_FRAME数、accepted数及视频字节数的增量，分别标接收/接受 | 当前仅终止诊断事件提供累计数，不能靠读私有属性做周期统计；向核心提readonly有界snapshot API，包含会话/代际标识、累计计数和本机采样时刻，明确计数归零语义，不含peer/secret/帧正文 |
| PC解码输入/codec输出/转换 | consumed输入AU；新增codec实际返回帧计数、转换有效QImage计数；分别累计decode、RGB/copy耗时 | 可在UI Decoder内部做不可变PerformanceSnapshot与线程安全stats扩展，保留原stats兼容，不改network接口；实现仍待本轮经理目标/范围确认 |
| PC呈现调用 | GUI成功提交setPixmap的次数/本机窗口秒数，另报最新已解码帧被覆盖数 | 命名呈现调用fps，不命名屏幕真实fps；既无屏幕采样也无出光反馈。可独立在UI计数，不恢复压缩AU搬运 |
| 本机处理年龄/耗时 | source出队→decode结束→转换结束→GUI取/提交之间的PC monotonic差值；GUI tick间隔另计 | 仅同端同clock；不将远端PTS减PC墙钟/monotonic冒称端到端延迟。图像槽可带本地时间戳，不带画面副本；输出为聚合数值 |

内部使用固定大小计数器、总耗时/最大耗时及固定桶直方图（例如64桶），或明确最多256项的短窗口；不可累计无限逐帧样本。UI每秒一次获取不可变快照，用delta_count/delta_monotonic_seconds计算速率，遇代际/会话变更或dt<=0标预热，计数类型和范围检验。聚合只读，不在统计锁内decode/Qt绘制。需要长时证据时另经经理安排周期摘要，不能每帧刷200行日志造成观测负担，也不能保存画面、pin/token/QR或用户正文。

建议Decoder新增performance_snapshot()而非改变stats()现有tuple位置；字段含epoch/generation、consumed_au、codec_output_frames、converted_frames、overwritten_images、阶段耗时聚合/采样monotonic。呈现端自己的display_calls由GUI所有，不跨线程反写解码状态。核心snapshot API的命名/字段由核心负责人评审后冻结，本UI不先假造实现。采集不可获、核心周期统计未提供时明确缺项，不拿consumed去冒充全接收fps。

### 推荐推进顺序与可独立工作

1. 先由经理确认受控目标。UI预设/自定义参数校验与参数快照送START、会话期间锁定及回退，可在mock核心完成，不需要操作手机；已有API支持1920/60/8M，无需用户选择实现技术。
2. UI内部有界monotonic测量、速率计算和假时钟/会话切换回归可独立开发；核心周期snapshot与手机采集/输出计数须分工协调。当前仅提案，不为“可独立”擅自改已验收代码。
3. 在同源合成流上先测1280/30→1920/30→1920/60单变量阶梯，记录真实decode/转换/呈现调用计数、阶段耗时和恢复次数，再由独立QA协调唯一产品/手机实测。高负载仍保留非阻塞后台消费、原3AU/8MiB及原超时，不任意丢参考P帧；性能失败要显式报错/受控回退，不能隐藏为自动降参。
4. 只有聚合证据定位转换/缩放为瓶颈后，再评估YUV纹理或减少重复copy；只有decode明显跟不上才比较SLICE线程/硬解或native sink。Python管理器保留，native/YUV不是预设必选；FRAME/AUTO线程不能只追吞吐忽略额外帧等待。独立退出协调缺陷继续另列，不夹带全面重构。

此节为baseline分析与接口/测量提案，无产品改动、无新增测试执行/性能结果、无依赖变更、无设备/网络操作或Git提交。待经理目标确认再实施，开发自测、独立QA与用户实机验收仍分列。

### 1920/60性能实现合同（目标已确认，实施前记录）

经理确认最长边1920、动态稳定60fps、优先低延迟，初始8Mbps。UI以1920/60/8M为默认受控预设，1280/30/4M为显式稳定回退；开始连接前选取不可变快照，连接及活动会话锁定，不静默降参。现有START范围无需改wire。新增Decoder.performance_snapshot()仅为UI内部不可变本机计数/耗时，保留stats()兼容；接收FPS待核心snapshot合同落盘再按真字段接入，未提供时显示不可用，不假造API。每秒一次本机delta速率，codec输出与呈现调用分开、呈现不称屏幕真实fps；内部仅累计计数/总耗时，固定内存，不每帧日志。正常页只显示配置、实际尺寸与fps；实现级诊断放高级配置。保留连续唯一AU消费者及合并latest，不做无证据copy/native/FRAME线程优化。

### 1920/60配置与周期指标候选交付（2026-12-10）

已实施经理确认的两档：默认“清晰流畅 · 最长边1920 / 60fps / 8Mbps”，可选“稳定回退 · 最长边1280 / 30fps / 4Mbps”。连接开始前取frozen StreamSettings，逐项严格int与现有START范围检查；连接后锁定选择，request_capture只用该快照，非paired/后台操作中不再次START。程序测试中强改已禁用选择框也不会改变发给核心的快照。无自动降参/运行中重配置，无wire增量。

新增ui/performance.py：不可变DecoderPerformance；Decoder新增performance_snapshot而保留旧stats tuple。累计记录取出AU、FFmpeg实际返回帧、转换后有效帧、decode调用/耗时、转换耗时及被覆盖的已解码图像数；不新增逐帧样本队列。阶段时长与本地解码快照用perf_counter_ns高精度单调计时，区间只在该时钟内相减；Windows初版monotonic_ns对短操作出现0，开发回归已暴露并改为高精度区间计时，不编造非零值。GUI呈现成功提交计数与调用区间耗时由GUI独占，不能称屏幕真实显示fps。

已读取并对齐核心docs/v2-performance-plan.md实际NetworkMetrics/metrics_snapshot合同，接收/接纳fps、视频正文Mbps与背压/IDR请求增量按其sampled_at_ns/epoch/generation独立计算；不将该monotonic采样时间与Decoder perf_counter或手机PTS混减。Decoder窗口和网络窗口各只保留上一份快照、固定累计数；首样本/新epoch/新代际/dt<=0/计数下降标预热。每秒至多一次更新，不逐帧写统计日志。正常页仅显示实际有效尺寸、接收/解码/呈现调用fps；接纳/视频正文Mbps/背压请求变化、平均decode/转换/呈现耗时与固定诊断日志在高级配置。未获手机采集计数，不能以请求60或网络帧数冒称采集fps；停止保留最后摘要并标已停止。当前实现只有窗口速率与平均耗时，不声称已提供p50/p95/p99或端到端延迟。

保留已验收唯一source消费者、无第二生产压缩FIFO、合并最新图像与会话token/授权门禁。没有减少像素copy、延迟RGB、调整线程/hwdec/native/YUV或改变超时/队列；因此不以暂无完整阶段吞吐证据为由先改热路径。1920请求仍以实际VideoConfig/解码有效尺寸为准，首次测试模拟860×1920只是合法示例，不承诺用户机短边860。

开发自测命令同前UI全套：**30项通过、0跳过，7.820秒**。新增tests/test_ui_performance.py的6项覆盖两档参数真实送mock START、连接后快照锁定、类型/边界拒绝、frozen快照、假时钟速率/epoch及负增量预热、接收与接纳/解码/呈现计数分离、周期更新不写帧日志、真实NetworkMetrics字段展示，以及真实libx264 860×1920无B帧4AU解码/尺寸校验/非零高精度阶段耗时/仅一次合并ready。4帧源不构成持续60fps测试；原连续消费30/60突发、慢解码恢复、首帧顺序、扫码及关闭回归均仍通过。差异检查通过。

交付文件：ui/decoder.py、ui/network_view.py、新增ui/performance.py、新增tests/test_ui_performance.py及本说明。无依赖更新，未修改network/Android，不启动产品入口/实际监听，不操作手机/旧ADB或当前成功窗口，不提交。候选待独立QA冻结复测后由经理统一载入；用户此前已确认断流/延迟改善，新1920/60动态稳定目标尚未验收。已知独立主窗退出协调问题继续保留。
