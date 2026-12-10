# v1 独立QA结果（2026-12-09）

## 2026-12-10 原线同口最新复测：两轮恢复

用户明确换回此前成功原线、同机同口后，独立QA用原v1/start.ps1及原官方哈希/1920-30FPS-8M-no-audio完成两轮正式启动/正常关闭。两轮均有新server部署、Android13 server启动、D3D11VA解码、864×1920 Texture及Responding=True；launcher均退出0、自有scrcpy数量均归零，无本次窗口残留。首轮前唯一已知项目残留精确清理及不存在复核通过。未使用native/stream/repair、未换后端/压缩、不加载Python开发代码。详见[原线复测报告](qa-cable-2026-12-10.md)，新日志为logs/cable-20261210-100853-r1与logs/cable-20261210-100925-r2的stdout/stderr。

本轮实际画面仍待用户确认，不以解码日志代视觉；昨日画面/鼠标成功是已确认事实。换回原线后两轮恢复支持线缆/连接质量相关性，未A-B-A，不直接证明线内部损坏。旧失败保留；中文/剪贴板/拖动和新路线仍暂停，不额外启动第三轮、不提交Git。

## 昨日成功基线澄清

2026-12-08投屏实际画面可见、鼠标可用已由用户确认，是确定的功能成功基线。下文引用某次日志“视觉未确认”仅指该条日志本身的证据范围，不否定昨天整体功能成功。今日原v1失败是待定位的回归；昨日未采集的具体server/USB后端状态仍标未知，不补造。非sync候选未采用，新路线暂停；后续仅原v1两端有限元数据和单变量诊断，不用EOF、小文件成功或PnP正常单独定故障归属。

## 14:00 用户再次完成手机准备后的单次v1实测（最新）

13:59:40核实当前5037的server-status executable_absolute_path仍为D:\CE-Connection\v1\scrcpy\adb.exe（37.0.1/build15733141）；同副本devices -l列唯一6723adef为device，product/model NE2210，-d get-serialno精确匹配。启动前无scrcpy会话。

14:00:07仅调用v1/start.ps1一次，launcher PID32780，固定v1官方5.0.1副本及1920/30/8M/no-audio、CE-Connection-v1标题，不加载Python开发代码。新日志：logs/qa-20261209-140007.stdout.log和.stderr.log。

实际stdout确认ADB USB设备NE2210；stderr仍为：

```text
adb: error: failed to read copy response: EOF
D:\CE-Connection\v1\scrcpy\scrcpy-server: 1 file pushed, 0 skipped. 148.1 MB/s (733930 bytes in 0.005s)
adb: error: failed to read copy response: EOF
ERROR: "adb push" returned with value 1
ERROR: Server connection failed
```

等待6秒后launcher已退出1，未找到其父PID+v1实际路径匹配的存活scrcpy进程；finally再核对，剩余自有scrcpy数量0，launcher退出已确认。没有窗口可做响应/视觉验证，没有server启动、解码或Texture成功证据。**本次连接前置通过，投屏失败，清理通过，无本次窗口残留。**

没有额外reconnect、kill全局server、管理员提升/repair脚本/服务控制，未改手机设置、未读正文/剪贴板、未测延期中文/拖动。失败后立即停止，不再枚举或要求反复拔线。此结果只属v1旧路线，与新APK/无ADB进度分开；旧失败和昨天成功证据均保留。

## 13:57 新server单次离线重连（最新）

总管依据用户授权安排一次有界恢复：先server-status核实5037来源仍为D:\CE-Connection\v1\scrcpy\adb.exe，devices -l核实唯一6723adef为offline，随后只执行一次本v1 adb reconnect offline。返回reconnecting 6723adef，等待8秒后仅一次devices -l，列表为空。新日志v1/logs/reconnect-20261209-135742.log保留前后及命令输出。

结果：未恢复device，也未出现unauthorized，投屏前置仍阻塞。本轮没有启动start.ps1或任何scrcpy窗口，无本次窗口残留。按要求立即停止，没有循环重连、kill-server、修改手机授权设置或恢复旧管理员脚本。v1自有ADB后台仍保留。

必要后续由手机端解锁并重新确认USB连接；仅出现授权弹窗时确认，不能将空列表描述为必然未授权。需要总管协调手机端就绪后另行明确复测，不让后台不断盲试。连接恢复不等于视频通过，本次无新服务/解码/Texture证据，旧失败保留。

## 13:56 用户卸载OPPO互联后的复测（最新）

用户明确卸载OPPO互联后，原管理员repair-adb.ps1审查/执行流程已取消。本轮未运行该脚本、未触发UAC、未恢复/重装厂商服务、未改手机设置/Root/驱动，也没有kill-server。

13:56:03只读检查未发现O+Connect Service、OplusRemoteService这两个已确认旧服务，无5037监听、无adb.exe或scrcpy.exe进程。未据此穷尽所有名称的厂商组件，但没有需要释放的已确认旧ADB。

v1/scrcpy中的adb.exe、scrcpy.exe、scrcpy-server三项哈希重新与原tools/scrcpy一致，值与下方表格相同。随后仅用v1/scrcpy/adb.exe正常start-server，返回daemon started successfully。server-status确认LIBADBUSB、version 37.0.1、build 15733141，executable_absolute_path精确为D:\CE-Connection\v1\scrcpy\adb.exe。

同副本devices -l返回唯一6723adef为offline；adb -d get-serialno返回error: device offline，退出1。**当前仍未恢复device，未启动v1/start.ps1，未产生新的server/视频/Texture或窗口响应证据。** 遇offline即停止，没有循环枚举、反复启动或要求用户拔线。本段为新的连接前置阻塞，不把13:36旧push EOF日志当本次视频日志。

| 卸载后分项 | 结果 |
| --- | --- |
| 原两个服务/5037/ADB来源检查 | 已完成只读检查；启动前均无所列对象 |
| v1关键文件哈希 | 通过，三项与原包一致 |
| v1自带ADB正常启动及来源 | 通过，server-status精确匹配v1路径 |
| 手机可用device连接 | 阻塞：offline |
| 新投屏服务/解码/窗口 | 未测，前置未满足，未启动 |
| 本次窗口残留 | 无：检查时无scrcpy，本轮未创建任何投屏进程或窗口 |

遗留状态：按授权正常启动的v1 ADB后台服务保留于5037，不是投屏窗口；没有声称所有后台进程均关闭。不恢复已卸载Oppo服务，也不为清理而停共享ADB。故障原因未定位，不将offline直接归因Root或卸载行为。旧路线结果不代表新APK或无ADB路线进展；未读正文/剪贴板，中文/拖动仍延期，未提交Git。

## 结论

**v1副本身份核对通过；今天13:36一次投屏实测失败，server推送EOF，未进入视频阶段。已停止，无本次窗口或进程残留。** 昨天成功记录继续保留，不能据今天失败否定昨天证据，也不能将昨天成功写成今天通过。

## 副本及入口

独立读取v1/start.ps1：工作目录固定v1/scrcpy，ADB与SCRCPY_SERVER_PATH分别指向该副本adb.exe和scrcpy-server，调用同副本scrcpy.exe，不加载当前Python/MirrorSession/UI/网络开发代码。脚本结束恢复自身环境变量。本地客户端不代表共享5037 ADB服务被隔离；本轮没有kill/restart全局ADB或操作Oppo服务。

独立核对以下v1文件与tools/scrcpy原包SHA256完全一致：

| 文件 | SHA256 |
| --- | --- |
| adb.exe | B4A6B455702684652CCCF7B46258B29E653538904359A58FD4931CF3EF286B3F |
| scrcpy.exe | 64BCEE493D9243DAB1E84093928014348738E31F3225E67558210E6B6CFB9CD6 |
| scrcpy-server | 764EB6F79811D5211FE9DF341120882BA9994C7A61B897D7BF3FB662E53BC536 |

核心提供完整16文件SHA256SUMS.txt；本轮独立执行哈希比较的是上述三项关键文件，未把其余文件的开发核对冒记为QA执行。

## 本次新实测

13:35:41用v1/scrcpy/adb.exe枚举唯一设备6723adef，状态device、product/model NE2210；同副本adb -d get-serialno精确匹配，前提满足后只启动一次。未使用暂停前offline结果代替恢复后的检查。

13:36:11从D:\CE-Connection\v1工作目录以独立PowerShell执行v1/start.ps1，launcher PID35548，参数固定：

```text
--serial=6723adef --max-size=1920 --max-fps=30 --video-bit-rate=8M --no-audio --window-title=CE-Connection-v1
```

新证据：logs/qa-20261209-133611.stdout.log与.stderr.log，目录由v1/.gitignore忽略。实际输出：

```text
scrcpy 5.0.1
INFO: ADB device found:
INFO:     -->   (usb)  6723adef                        device  NE2210
adb: error: failed to read copy response: EOF
D:\CE-Connection\v1\scrcpy\scrcpy-server: 1 file pushed, 0 skipped. 20.8 MB/s (733930 bytes in 0.034s)
adb: error: failed to read copy response: EOF
ERROR: "adb push" returned with value 1
ERROR: Server connection failed
```

5秒检查时launcher已退出1，没有存活的自有scrcpy子进程，未获取server启动/视频解码/Texture或窗口响应证据。finally再按v1实际可执行路径及launcher父PID筛选，剩余自有scrcpy数量0；launcher确认退出1。本次无需强杀，未关闭其他窗口或服务。

| 分项 | 状态 |
| --- | --- |
| 关键副本哈希、入口独立路径 | 通过 |
| 当前USB device/目标身份 | 通过 |
| server部署/新视频 | 失败：push EOF / Server connection failed |
| 解码/Texture/窗口响应/实际可见性 | 未测：未进入该阶段 |
| finally清理 | 通过：launcher已退出，自有scrcpy数0，无本次窗口残留 |
| 昨日成功复现 | 未通过，今天连接环境下仍失败 |
| 新无ADB路线/中文/拖动/剪贴板 | 本轮未测，后面三项仍延期 |

昨天参考为2026-12-08 14:56官方5.0.1成功服务/解码/窗口响应记录（docs/qa-no-root-connection.md），未据此称今天成功。今天失败后按授权停止，不再枚举、反复启动、要求拔线或扩大调查。未改产品、手机系统、驱动或Git索引，未提交推送。Windows网络本机QA与此记录分开，不混为新无ADB手机通过。
