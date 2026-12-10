# v2 串流中断独立 QA（2026-12-10）

## 现场保存

13:58（Asia/Shanghai）开始保存；未重启、重装、清日志、重新配对或改变手机/网络设置。仅本人执行本轮设备读取。未修改产品或提交推送。

证据目录：`logs/qa-v2-stream-drop-20261210-135804/`，git check-ignore 已确认忽略。含 host-state.json、app-pid-9907-logcat.txt、app-services.txt、usb-gateway.json、network-tests.txt、ui-tests.txt、candidate-sha256.json。没有保存画面、剪贴板或真实配对材料；日志 token 类字段脱敏。

Windows 实际产品 PID21148，父 launcher18568，启动于13:45:52，标题CE-Connection，Responding=true。27184仅监听192.168.131.247，没有已建立连接。USB接口49/以太网3，192.168.131.247/24、网关192.168.131.62，符合原链路。未启动v1。

手机固定serial6723adef，包com.ceconnection.capture当前PID9907；只读取该PID最近200条logcat（含buffer标题共略多于200行），不读取全局logcat。限定服务查询仅返回ACTIVITY MANAGER SERVICES标题，未返回本App活动服务记录。没有查询其他App正文或屏幕。

## 第一条可定位事实与时间顺序

现存限定日志中13:50:04.466开始CreateByComponentName c2.qti.avc.encoder，13:50:04.472组件创建完成。13:50:07.770及之后多次codec pipeline诊断；13:50:19.001显式MediaCodec stop，13:50:19.024 stop完成并releaseAsync，13:50:19.026 release完成；13:50:27.463 CaptureActivity visible:true。

这是编码器生命周期终止的证据，不能据此判定是codec故障、网络timeout、peerError或权限撤销。13:50:10.509 Activity visible:false同样不等于锁屏或MediaProjection撤销；不据此否定用户保持解锁的陈述。

首个具体产品error/code仍缺失。日志内厂商统计provider缺失、BAD_INDEX配置查询及IPC警告没有与断流建立因果联系，不作为根因。用户此前看到短时画面、明显延迟模糊和双方通用断开提示属于用户报告，本轮未重新采画面或量化延迟。

旧进程尚未载入本轮磁盘诊断增量。现有logs目录没有本次v2产品持久会话日志，旧UI会覆盖错误为通用结束（开发已记录此缺陷）。按computer-use技能使用官方sky读取窗口，node_repl初始化直接因windows sandbox setup refresh had errors退出；未通过临时注入、内存或自造UI Automation绕过。因此无法恢复旧进程内第一错误，不再无限追索。

## network 诊断独立验证

项目venv、PYTHONPATH=src，unittest discover tests/test_network*.py：35项全部通过、0跳过，15.961秒，exit0。真实TLS测试只在loopback，不使用手机或现有USB接收会话。变更只读审阅：保留超时、序号、授权、配置/IDR、PTS与背压门禁；新增安全阶段/计数/失败点以及peer ERROR/STOP原因。没有放宽校验或调整性能参数；对无效peer ERROR增加固定字段校验。

## UI 诊断独立验证

QT_QPA_PLATFORM=offscreen，unittest discover tests/test_ui*.py：17项全部通过、0跳过，4.707秒，exit0。包括固定bad_frame经过stopped/listening后保持、未知secret不回显、初始未授权与撤销区分、IDR错误、真实合成H264解码及代际/清帧/关闭。无真实手机画面、性能、桌面视觉验收。

## 受控载入建议与剩余缺口

同意经理协调下一次受控载入Windows诊断候选并请用户只重现一次；本轮未载入、未请求扫码。该结论仅表示诊断候选离线回归通过，不表示断流已修复或实机QA通过。

候选主UI目前只保留event.code，没有消费核心origin/phase/failure_point/last_message_type/configs/frames_received/frames_accepted；rg核查无引用。故可以获取固定code，但若是timeout或bad_frame，单靠现主UI仍可能不能定位具体子层或peer/local来源。建议开发将这些固定白名单元数据纳入安全诊断（由开发实现），经理决定是否先以现候选重现。Android新诊断源码存在不代表当前已安装code3具有该诊断，本轮不替换APK。

测试时候选5文件SHA256见candidate-sha256.json。报告保存后等待经理安排进一步采证或复测，不自行操作设备。

## 经理追加授权后的实际载入

离线回归通过后，经理明确授权正常关闭旧本项目窗口并启动真实入口。核对旧PID21148/标题后CloseMainWindow=True，等待正常退出，确认27184无残留，然后用项目venv pythonw -m ce_connection启动，launcher18260。没有强杀、没有手机操作、没有自动配对或授权。新进程核查见reloaded-process.json；启动stdout/stderr也保存在忽略证据目录。

主界面新启动默认位于旧版标签，但未启动v1投屏；用户下一步选择“APK / USB 网络只投屏”，电脑USB网卡地址填192.168.131.247，点击“扫码连接”，然后手机扫码并确认。二维码尚未生成。配对后请求共享授权、手机系统确认仍由用户完成。经理统一请求一次重现；QA不自行反复配对。自动身份目录使用产品默认.runtime/network-identity-ui；若身份ACL失败须保留operation_failed并交开发，不放宽权限。

## 第二轮用户受控复现现场（14:05采证）

### 用户提供的安全UI日志

经理转交的本轮顺序（非QA直接读取屏幕）：paired → projection_not_granted×2 → video_config → generation_change → frame count=1 g=1 pts_us=16474064798 au_bytes=16176 queue=0 buffered_bytes=0 → decoded count=1 size=572x1280 → timeout → clear → stopped → clear。用户报告短时画面模糊、延迟大，手机仍通用结束提示；前一轮只有video_config→timeout。

原UI行没有墙钟时间，不能虚构timeout精确发生时刻。PTS为媒体时间，不能换算为墙钟或据此计算延迟。可证明本轮至少接收一个AU并解码出572×1280图像；采样count=1不证明整个会话只收/解码一帧（后续每30帧记录）。初始projection_not_granted不证明授权被撤销。固定timeout仍缺origin/failure_point，不能在inbound_idle、idr_deadline、read_deadline等之间下根因结论。

### 本App PID限定日志与服务

14:05:32 +08:00核对PID仍9907，读取该PID最多最近200条logcat，脱敏保存于`logs/qa-v2-stream-drop-20261210-140531-round2/app-pid-9907-logcat.txt`。没有截图、全局logcat、清日志、重启、安装或配对。

手机日志：14:03:15.399 CreateByComponentName c2.qti.avc.encoder；14:03:15.404 Created component；14:03:26.471 stop；14:03:26.491 kWhatStopCompleted；14:03:26.495 kWhatReleaseCompleted。创建到stop约11.1秒。本限定窗口内未见ANR/am_anr/FATAL EXCEPTION命中，但仅据本App PID有限日志不能证明系统全局无ANR。Activity visible:false在14:03:20.503，不能当作锁屏或Projection撤销原因。厂商警告/统计事件不作为断流根因。

本App服务查询只返回ACTIVITY MANAGER SERVICES标题，未返回活动服务记录，见app-services.txt。没有扩大到其他App或全局服务正文。

### Windows与USB状态

实际产品PID11768/launcher18260，启动14:00:45，Responding=true，当前标题CE-Connection · 网络只读画面。27184仅监听192.168.131.247，OwningProcess11768，没有已建立连接。USB接口49地址192.168.131.247/24，网关仍192.168.131.62。元数据保存于同轮忽略证据目录host-process.json、connections.json、usb-address.json、usb-gateway.json，git check-ignore已确认。

### 暂停点

第二轮证据已保存，设备操作到此暂停。未修改产品、未提交；等待开发给出根因和候选后再进行独立QA，不以放宽协议/超时或先前52项离线通过代替实机修复验收。UI缺失origin/failure_point由开发处理，不再让用户盲配。

## UI白名单诊断增量独立QA（14:08）

### UI回归

按经理要求仅验证，不载入/重启现有产品、不操作手机。项目venv、PYTHONPATH=src、QT_QPA_PLATFORM=offscreen，unittest discover tests/test_ui*.py：19项全部通过、0跳过、5.034秒、exit0。忽略证据目录`logs/qa-v2-ui-diagnostics-20261210-140817/`保存完整ui-tests.txt和全部7个UI源码/3个UI测试文件sha256-before.json、sha256-after.json；前后完全一致，无并发修改影响此次结果，git check-ignore确认。

### 白名单与泄露审查

safe_event_diagnostics只读取7个固定键，不遍历输出未知字段、不序列化整个metadata。origin精确str限制peer/local_validation，phase精确str限制10项，failure_point精确str实际13项（开发说明称14项，此处以源码为准），各自字符串长度<=64。last_message_type精确int且0..16，三个计数精确int且0..2^64-1；bool、float、负数、超限或任意对象映射unknown。缺失字段不补造来源；非Mapping返回空。token/payload等未知键不输出，任意对象不调用str/repr。

error/stopped事件在清画面前将白名单细节追加backend行，保留于最多200块的只读QPlainTextEdit内存日志；error的固定code仍由既有白名单处理。测试覆盖MappingProxyType、全部7字段、error→stopped→status后timeout及原记录保持、未知secret、恶意str/repr对象及整数边界，测试与静态审查相符。未发现本次增量将未知字段或未知枚举正文回显。结论限定真实NetworkEvent/内建Mapping元数据，非通用任意Python对象安全审计。

本轮诊断元数据缺口在磁盘候选已补齐；当前PID11768尚未加载此次新UI，不能将候选通过误写为现场已可读取failure_point。白名单日志仍不含墙钟时间；核心若未提供origin则UI不推断。200行保留有上限，后续长时间大量事件可淘汰旧行，不承诺永久保存。

### 冻结关键SHA256与结论

- network_view.py：5D91937D17356590674A142C6EE59548D0C03950A14EA303E7C587166E419BEF
- decoder.py：4F39F67AD9B37C0555F2F13547DEE718645FE6177AA2D292FAC3702629DC6952
- test_ui_network.py：D3339117DA24D45FC469DF9199093CAB4FEBC32B3CCAF2E67EFD785393949C10

此次UI诊断增量独立离线QA通过，可与后续确认的核心/Android候选协调载入。没有断流根因、性能或实机修复通过结论；暂不加载，等待经理下一步。

## 最终核心诊断候选独立QA（14:13起）

network全套38项通过、0跳过、80.063秒、exit0。证据`logs/qa-v2-network-final-20261210-141305/`包含network-tests.txt及全部network源码、network测试、调查文档的前后哈希，前后完全一致。耗时较开发transport单文件长，本轮运行的是全套，不混用计数。

只读审查确认写入2秒、读取阶段5秒、入站空闲6秒、IDR2秒及心跳发送2秒条件未改变；授权、帧类型/PTS、IDR与队列门禁未放宽。新增pending_bytes/buffered_bytes为解析阶段目标/缓存量，非socket总排队；rx心跳只在整数校验后增加，tx只在sendall成功后增加。last_complete_age_ms使用PC monotonic，非跨设备延迟；error/stopped仍只附固定码、枚举、数值，不输出正文。

新增真实loopback TLS对照独立通过：接受一帧后静态但正常回心跳超过6秒仍streaming且初始IDR期限已清；保持TLS而不回心跳触发timeout/inbound_idle，accepted=1、rx_pong=0、tx_ping>=2；另覆盖手机PING0/1原整数回显、CONFIG后无IDR的idr_deadline、peer ERROR和STOP原因保持。此证据仅证明Windows机制，不证明实机首因，不外推Android心跳实际成功。

冻结SHA256：
- session.py：3B75AE7077C401179749347C781C2A7749EB91D9273F2D64534D8254798FED0C
- test_network_transport.py：AB4B0FC5988D10C30910A6AE9DD068AFA351208B7119EB17DBBF0839DAA0E893
- v2-timeout-investigation.md：E2C3B004583D57FA1A2C0CEE6B0FD76BA26073DC59AAB86B190DF51E4E711989

## 最终UI计数合同独立QA（14:14起）

确认ui-notes最终交付后运行UI全套：20项通过、0跳过、6.946秒、exit0。证据`logs/qa-v2-ui-final-20261210-141409/`保存ui-tests.txt及全部UI源码/测试前后哈希，完全一致；关键哈希与经理交付一致。

新增白名单复核：stopped.reason仅user/projection_revoked/locked/network/error；pending_bytes/buffered_bytes精确int且0..4194304；rx_ping/rx_pong/tx_ping/tx_pong/last_complete_age_ms精确int且0..2^64-1。缺失origin不推断，未知枚举和非法数值仅unknown，未知字段忽略。真实MappingProxyType模拟的error/stopped/status顺序覆盖新计数及reason保留；边界测试覆盖bool/负值/float/超限/secret字符串，旧任意对象str/repr拒绝测试仍通过。仍200行有界内存，不持久保存。

冻结SHA256：
- network_view.py：6D4C3DF40B4126A49B519D66F96E6DAB554221F045F84573F1F4EE464006CD2E
- test_ui_network.py：5FCEE25CD165869EFF4A1474878ED1838B041F404A03F7229B907FD6C1FC14A3

两项均为诊断候选离线QA通过，不是断流修复或实机验收通过。本轮未载入/重启产品、未安装APK、未操作手机、未修改产品/提交，等待经理核对Android诊断包后统一安排。
