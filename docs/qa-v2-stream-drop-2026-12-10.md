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

## code4诊断APK独立验包与安装（14:18–14:19）

### Android验包与证据审查

经理明确授权保留数据升级及受控Windows载入。独立Get-FileHash匹配APK SHA256 EF6687B3E9332A4AD8B0FB9A181343009CF0D57B76775E5A992194A44389F41C；aapt2实际包内com.ceconnection.capture、0.3.1-M1/code4、min33/target34；apksigner verify退出0/Verifies/v2=true，1个RSA2048调试签名，证书SHA256 0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d，与此前安装code3已验签名及经理指定一致。

android/diagnostic-0.3.1-source-sha256.txt逐文件独立核对0差异。只读审阅M1Client/CaptureService新增日志：固定CECapture tag，N_*/S_*调用点固定码，peer ERROR仅白名单映射，阶段内部赋值、队列/计数及相对时间，不输出token/pin、payload、图像、异常正文或任意用户文字。未发现通过诊断放宽原条件。

核查开发实际日志：diagnostic-031-build.log为assemble/lint BUILD SUCCESSFUL，44任务；lint结果0 errors/6 warnings；heartbeat-numbers-final.log为生产parse/receive10个合法PING/PONG和5非法数字检查PASS；timeout-baseline.log badpin/normal PASS。此为证据审查，不冒称QA独立重新构建/执行JVM或实机验证这些机制。

仅serial6723adef执行adb install -r固定APK，输出Success，无卸载、无-g、无系统许可操作。安装后只读包信息versionCode=4/versionName=0.3.1-M1，lastUpdateTime=2026-12-10 14:18:55。没有启动共享或配对。

### Windows受控重载失败：正常关闭未退出

载入前重新核对session.py/network_view.py/decoder.py均匹配已独立回归冻结值。核对旧PID11768实际-m ce_connection后正常CloseMainWindow=True，但WaitForExit(10000)未退出，命令按预设失败即停止，后续Start-Process和手机am start均未执行。未强杀、未启动第二实例、未自动配对。

14:19:45只读复核：PID11768仍在，Responding=true，标题CE-Connection，启动时间仍14:00:45；launcher18260仍在。27184连接列表已为空，说明原监听已释放，但进程未退出，不能把释放监听当作关闭成功或新版本加载成功。USB接口49仍192.168.131.247/24。HEAD只读核对为48e67ab；不因已提交磁盘源码而声称旧进程热加载。

新增QA缺陷：正常关闭断流后的实际产品未在10秒退出，尚未定位具体后台资源/窗口原因，交开发处理。当前Windows最终诊断候选尚未载入，Android已code4，此时不请求用户扫码，避免不一致版本采证。手机未执行前台启动，安装后的实际前台状态未读取，不声称已前台就绪。

证据忽略目录`logs/qa-v2-code4-load-20261210-141836/`：验签、badging、installed-before/after、install.txt、APK哈希、close-failure-process/connections及USB元数据。git check-ignore确认。未修改产品、未提交推送。此次仅Android诊断包安装准备通过，Windows重载阻塞，实机断流/延迟/画质仍未修复验收。依经理“若失败停在证据并交开发”要求停止，等待协调关闭失败处理后再安排用户一次受控复现。

## 用户吞吐假设与USB只读基线（14:21）

用户提出延迟/断流可能共同来自实际吞吐不足，导致包或心跳超时，作为待证伪假设保留，不凭配置4Mbps推定链路足够，不直接调参或放宽超时。

只读接口49：以太网3/Remote NDIS based Internet Sharing Device #2/Up，标称LinkSpeed=426.0Mbps，Receive/TransmitLinkSpeed均425984000bps。累计ReceivedBytes=8351408、SentBytes=417092，ReceivedUnicastPackets=8220、SentUnicastPackets=5462，ReceivedPacketErrors/OutboundPacketErrors/ReceivedDiscardedPackets/OutboundDiscardedPackets均0。这是单时点累计基线，不是本次v2会话流量隔离值、实测吞吐、丢包率或TCP重传统计；零接口错误不能排除应用写阻塞/慢传、TLS背压或心跳受阻。未测速、未扫描、未改路由/防火墙/USB，未以ADB传输速度代替v2网络速度。

证据`logs/qa-v2-link-baseline-20261210-142105/`，含capture时间、adapter.json/statistics.json与旧进程元数据。PID11768仍为14:00:45启动、Responding=true，Windows载入阻塞没有消失。code4此前已安装，不重复安装，不擅自强杀关闭。

待关闭问题处理、最终Windows候选载入后，由经理统一请求下一次受控复现。最小分流依据：read_deadline结合pending/buffered与last_complete_age看慢传半包；inbound_idle结合双方心跳计数看完全缺少入站或心跳被阻；idr_deadline结合CONFIG/accepted计数看背压后重新等待IDR；peer_eof/remote_error及Android首个N_*判对端先停。手机writer阶段/write_ms/queue/tx_frame与PC事件顺序共同验证吞吐假设，标称速率不能替代这些证据。目前尚无实测结果支持或排除此假设。

## 经理追加定向终止授权后最终载入完成（14:22）

经理明确授权仅结束核实过的本项目旧会话。重新保存PID11768实际exe/commandline/Parent18260/14:00:45启动时间及launcher18260项目venv路径、commandline/启动时间，均精确匹配；27184无任何连接。仅Stop-Process -Id 11768,18260，随后确认两PID退出、端口释放。未按进程名全杀、未触碰ADB或其他程序；这是恢复操作，不是正常退出缺陷修复。

载入前再次核对session.py/network_view.py/decoder.py与最终独立QA冻结哈希完全一致（loaded-sha256.json）。使用真实项目venv pythonw -m ce_connection启动，launcher40488、实际38848，14:22:07启动；Responding=true，标题CE-Connection，stderr为空。27184数量0，未预先生成二维码/配对。手机固定serial的本App am start命令成功，当前PID27351；code4已在14:18:55核验安装，不重复安装。USB接口49仍192.168.131.247/24。完整身份与新进程证据在code4-load忽略目录。

诊断安装准备现已完成，断流/延迟/画质仍未修复验收。下一步由经理统一安排用户选择APK / USB 网络只投屏标签，填写192.168.131.247后点扫码连接；手机扫码确认，电脑请求共享授权，手机手动确认共享。QA不自动授予许可或反复配对。

用户进一步要求固定分辨率放开速度限制试验，由开发核实是否存在真正网络限速项；4Mbps编码参数不能直接称网络cap。当前停在就绪，不新增吞吐实验/扫码，等待开发给出明确单变量控制项；不取消安全超时、队列或协议限制来称放开速度。USB只读基线保留。

## 有限TLS吞吐对照结果只读复核（14:25）

按经理要求仅阅读已存在`.runtime/throughput-20261210/run.py`与results.json，未运行/修改脚本、未操作设备或改已加载候选。读取时调查文档首节仍为设计，结果以既有JSON为准，本节不冒称QA独立重跑通过。

现有5组结果：目标约4Mbps节奏加256KiB IDR组，3.344秒、91帧received/accepted、streaming、无error；首个256KiB IDR人为32KiB/s组，2秒idr_deadline，pending262153/buffered66536，accepted0；先正常IDR再256KiB P帧人为128KiB/s组，P帧约2015ms完整写入、accepted2且streaming无error；相同P帧人为32KiB/s组，约5秒read_deadline，pending262153/buffered164840、accepted1、tx_ping2/rx_pong0；独立TLS慢读组缩小socket缓冲至4096，生产_send第4次调用约2015ms出现TimeoutError。

脚本实际通过sleep控制应用每1KiB写入节奏；慢帧期间同一发送锁防止PONG插进未完成帧，所以rx_pong0不能单独解释为物理网络无入站。这里是有界loopback/固定结构性NAL，未做真实手机编码、PC实际解码、USB吞吐、用户画面或网络质量测量。4Mbps组仅约3.3秒，不是稳定性验收。慢读组直接调用孤立生产_send，没有认证/完整状态机，不冒称Android写入看门狗已复现。当前JSON实际没有单独“初始IDR128KiB/s”组，128KiB/s对照是先成功IDR后的P帧，不混写组别。

结论：结果可支持大包应用交付过慢/停顿会触发既有IDR或半包总期限的机制，也支持不能仅凭平均4Mbps或标称426Mbps排除瞬时阻塞；不能证明实机当次吞吐不足，更不能将人为256KiB慢发送当实际手机帧大小或真实USB测量。保持已就绪code4+最终Windows诊断，等待经理转交用户一次复现后采限定日志；没有新增设备/压力测试或请求用户操作。

## code4最新实机：用户先延迟/卡住再断流，已取得首失败码（14:31采证）

### 用户观察与边界

经理转交用户最新明确顺序：**画面先明显延迟/卡住，随后才断流**。用户对照同机位v1可1k/30甚至60fps/8Mbps投屏反控，而v2低参数仍停顿timeout。这里完整保留为用户观察，未本轮重启v1或独立测量帧率/延迟；不能因没有网络cap就排除吞吐、编码、传输、解码或UI处理瓶颈。也不能据用户对照直接认定某一层根因。v1数据线恢复已确认，不重开无关线缆排查。

### 最新机器证据与首失败码

14:31:44核实指定手机本App PID27351未变，Windows PID38848仍14:22:07启动/Responding=true。只执行该PID限定logcat -d -t200，不截图、清日志、重启、安装或重新配对。ADB默认多buffer实际返回338行（与期望总200不一致）；发现后立即只保留所有CECapture固定行及其余最近行共200行，没有重复采集。原范围约14:27:50至14:28:08，少于5分钟。后续采证应显式限定main buffer并限制总行数，避免该参数语义差异。

最新保存证据`logs/qa-v2-code4-drop-20261210-143144/app-pid-27351-logcat.txt`（200行，已脱敏）：

- 14:28:02.337 S_CONFIG_QUEUED；同毫秒N_CONFIG_SENT，tx_config=1/tx_frame=0。
- 14:28:02.338 S_FIRST_AU_QUEUED；02.339 N_FIRST_FRAME_SENT，writer=flush/write_ms=0/control_q=0/video_q=0，ping_rx=2/pong_rx=3/ping_tx=3/pong_tx=2。
- **14:28:07.469 首个产品失败码N_REMOTE_TIMEOUT**，phase=dispatch_14，writer=idle/write_ms=0/control_q=0/video_q=0，ping_rx=5/pong_rx=6/ping_tx=6/pong_tx=5，tx_config=1/tx_frame=201。
- 14:28:07.477 S_STOP_NETWORK，stage=au_queue/output_count=201；07.498 codec stop完成；07.500 release完成。

只读源码核对N_REMOTE_TIMEOUT仅由收到PC ERROR(type14)的白名单timeout映射产生。故已证实本轮手机先接到电脑timeout，然后停止采集/释放；本限定日志没有更早的N_WRITE_TIMEOUT、N_READ_TIMEOUT、N_HEARTBEAT_TIMEOUT、S_FORMAT_REJECTED或S_AU_REJECTED。发送201帧是手机write完成计数，不是PC收到201帧或解码201帧；约5.13秒只是首发送至remote timeout时间差，不能当显示延迟。超时时队列0/write_ms0仅为该瞬时快照，不排除之前传输/处理停顿。心跳计数增长证明期间有双向合法心跳，不能据此排除最后半包、重入IDR等待或后来短时阻塞。

### 与用户观察是否一致、PC缺口

机器证据与“先有流，后由电脑timeout导致手机停止”一致；手机日志不记录电脑显示PTS/队列/UI停顿，不能独立证实或量化先前画面明显延迟/卡住的精确起点。延迟→断流相关性假设仍保留，尚未证明因果机制。

新启动windows.stdout.txt/windows.stderr.txt均0字节，现有logs根没有本次产品持久诊断记录。官方CUA先前初始化失败，未绕过注入或内存读取，本轮不要求用户重扫。故PC最终failure_point/pending/buffered/last_complete_age/心跳/config计数仍缺，不能将N_REMOTE_TIMEOUT直接细化为read_deadline/idr_deadline/inbound_idle。采证时27184连接数0，当前主窗仍响应；用户可能已停止，不能补造退出原因。

下一步应优先保留/取得用户当前主UI已有backend行（不重新配对），由经理协调；在具体PC分支出现前不放宽timeout、不推倒重构、不调码率称修复。此次没有产品修改、v1启动或新增设备实验。取得首固定码后设备采证停止。

## v2与scrcpy v5.0.1对照文档独立审阅（仅研究审阅）

只读审阅已落盘docs/v2-scrcpy-comparison.md、android-notes采集编码研究段、ui-notes PC研究段，并核对本地session.py/decoder.py/network_view.py/CaptureService/M1Client。没有测试、设备操作、v1启动或候选变更。另直接读取固定v5.0.1官方frame_buffer.c、DesktopConnection.java与develop.md复核关键外部事实；其余较细上游实现说明属于开发提供的固定源码研究，未将本轮局部复核冒称整套上游审计。

### 已证实差异

- 官方DesktopConnection独立video/audio/control socket及develop专用线程说明支持分通道对照。v2单TLS复用不同消息，控制优先不能穿插进未完成AU；分通道不会增加物理带宽，也不能单凭单连接断言TLS双向死锁。
- 官方frame_buffer_push接收AVFrame并替换pending引用，确为已解码帧层。不能移植成随意覆盖压缩P帧；本地解码器也有最新QImage单槽，但更前面AU队列/转换仍可能积压。
- 本地Decoder在独立线程decode(Packet)，thread_count=1，并执行RGB/QImage转换；GUI搬运压缩AU、取最新图像并平滑缩放。QTimer50ms、每tick最多3AU、至多一次显示：名义约20Hz显示与60AU/s搬运上界，不保证实际达到，也不是网络限速。该结构可降低流畅度，无法单独解释全部秒级延迟或timeout，需tick间隔、队列及阶段耗时。
- Android callback绑定main Looper、1秒I帧目标及有界AU队列；本地PC背压可重新等待IDR。三方对这些本地差异描述相符；不据参数推定实际帧率/CBR/编码器性能。

官方复核链接：[frame_buffer.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/frame_buffer.c#L43)、[DesktopConnection.java](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/device/DesktopConnection.java#L51)、[develop.md](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/develop.md)。

### 候选机制与当前实机证据

三方均正确保留“先延迟/卡住再断流”、N_REMOTE_TIMEOUT在手机释放之前、tx_frame201只是手机写完成、当刻idle/队列0不能排除此前停顿等边界。tx_config=1不足以支持“手机实际反复CONFIG恢复环”；PC自身视频队列溢出也可能置IDR等待，仍须failure_point/configs/accepted/包进度证明。约5.13秒时间差不能直接判read_deadline。没有把256KiB人为慢流当真实USB测量或把标称426Mbps当实测容量。

GUI50ms、主线程编码回调、转换拷贝、单TLS控制耦合、请求IDR恢复反馈均可列候选；目前不能选定任何一个为根因。当前缺用户主UI backend文本，不能细化PC timeout；不要求用户为该缺口重扫。

### 方案与shell权限边界

同源合成流分离decode/转换/完整GUI测量，及按已命中分支验证恢复，是合理待派单方案，不是已跑结果。独立搬运、减少转换/native sink、编码HandlerThread、请求合并或双TLS通道都尚未实现/批准；涉及wire/第二通道认证须先提合同，不能无认证旁路、任意丢参考帧或取消超时过关。

官方develop明确server由shell执行。普通MediaProjection APK不能直接获得scrcpy隐藏采集、静默授权或输入注入权限；可研究线程/缓冲/公开编码提示与客户端显示思路，必须保留用户授权、前台服务/撤销、TLS pin和协议边界。原scrcpy程序不能未经adapter当作CEV2 stdin播放器。

### 审阅结论与未验收项

三份研究的关键结论与本地代码/最新现场无实质冲突，可作为后续最小诊断方案的依据；不等于选定架构或验证修复。用户60fps成功属于用户基线，独立QA此前30fps固定入口证据不扩成60fps验收。仍未验收：PC实际首错分支、秒级延迟发生层、真实USB有效吞吐/瞬时停顿、采集/编码/解码/显示阶段耗时、恢复环是否发生、持续稳定性与正常退出失败修复。保持当前候选，无产品改动或修复成功声明。

## 最新决定性PC证据及371帧手机对齐（15:10采证）

### 用户提供PC原文（与旧201帧轮次分开）

```text
backend reason=error phase=video_frame failure_point=idr_deadline last_message_type=11 configs=1 frames_received=371 frames_accepted=53 pending_bytes=0 buffered_bytes=0 rx_ping=6 rx_pong=6 tx_ping=6 tx_pong=6 last_complete_age_ms=328
stopped
clear
```

用户仍观察“先明显延迟/卡住，随后断流”。原文由经理转交，未附PC墙钟时间，不虚构。新证据目录`logs/qa-v2-idr-deadline-20261210-150949/`内user-pc-backend.txt单独保存；不能用旧14:28的201帧手机快照当本轮。

### 当前App限定采证

15:09:49核对serial6723adef本App仍PID27351。仅查询main buffer、该PID、-d -t200；不清日志、不重启/扫码/安装。ADB该参数限制的是日志记录，返回337个物理文本行（包括多行消息），脚本仅保留最近5分钟内末尾总200行，scope.txt记录原物理行数/保存行数/截点15:05:12。没有扩大查询；之后不再采集。最终保留200行且全在最近5分钟，主要CECapture行完整。

15:07:44.250 S_CONFIG_QUEUED；44.251 N_CONFIG_SENT；44.252 S_FIRST_AU_QUEUED；44.253 N_FIRST_FRAME_SENT，write_ms=1/video_q=1。15:07:51.639首次产品失败N_REMOTE_TIMEOUT/phase=dispatch_14/writer=idle/write_ms=0/control_q=0/video_q=0，ping_rx=6/pong_rx=6/ping_tx=6/pong_tx=6，tx_config=1/tx_frame=371。51.644 S_STOP_NETWORK/output_count=371。手机371帧和四项心跳6与PC新日志吻合，足以对齐这一轮而非旧201轮。未见本范围更早N_WRITE_TIMEOUT或S_AU_REJECTED；无额外关键帧请求/生成/接受固定日志，不能补造其时刻。

### 已定位层级及仍未证实项

本轮直接终止条件已确定为**PC等待IDR期限到期**，不是read_deadline或inbound_idle。pending/buffered=0、最后完整报文年龄328ms与合法心跳继续到达吻合，不支持本轮“完全无入站”叙述；last_message_type=11为PONG，不代表phase=video_frame错误。configs=1无重复CONFIG证据。received371/accepted53分别是完整FRAME计数与网络编码队列接受计数，不是53张已显示或解码图像；不能用二者相减直接称318个物理网络丢包。

已收帧后仍触发idr_deadline，与本地网络队列背压可重新进入waiting_idr路径一致；这是高优先且可重放的恢复路径候选。尚缺背压起点、请求/生成/送达/接收关键帧时刻及GUI/解码阶段耗时，不能把上游唯一根因定为网速不足、GUI50ms、手机编码器或CONFIG循环。用户延迟先行观察仍保留，PC恢复链失效与卡顿的因果细节待候选验证。

## 恢复修复候选独立验收矩阵（先定义，候选到齐后执行）

本矩阵未执行，不改产品。固定现有1280/30/4M、安全身份/授权/超时/3AU与8MiB边界；优先使用可共享动态合成、可解码无B帧H264固定AU/PTS列表及真实TLS，强制停顿仅在测试夹具/受控注入点，不修改生产计时器。记录单端monotonic，跨设备仅对齐事件顺序，不用手机PTS减PC时钟。

| 场景 | 必须观察的证据 | 独立通过条件 |
|---|---|---|
| 无停顿基线 | 收/接受/解码/显示计数、PTS推进、queue高水位、心跳、IDR请求/接受 | 固定样本可持续输出，未误入恢复/误超时；画面动态正确，无旧代际回放 |
| 一次短GUI停顿触发网络队满 | 夹具暂停GUI搬运至确认实际队满，记录队满→waiting_idr→REQUEST_KEYFRAME→真实IDR→网络接受→解码→显示的单端时序 | 松开后保持原参考依赖保护，获得正确IDR并在原2秒恢复窗口内重新显示后续动态帧；不能靠放宽期限或跳过校验通过 |
| 非IDR参考链负例 | 队满后继续送依赖旧GOP的P帧，随后正确IDR | 恢复前P帧不被错误接收/显示，无花屏；正确IDR后连续P帧恢复。不得照搬已解码帧覆盖为任意丢压缩参考帧 |
| IDR缺失/伪标志/错误代际 | 分别延迟IDR超出原期限、标IDR却无IDR NAL、旧代际迟到 | 固定失败点/码正确，有限时间受控停止；旧帧不能复活，错误不能被stopped覆盖 |
| 重复拥塞及恢复请求 | 连续几个有界短停顿，记录请求/CONFIG/IDR次数和恢复窗口 | 每次恢复可完成或明确受控失败；不无限重发CONFIG/请求、持续重置期限或永久黑屏；内存/队列有界，不能靠无限积压维持连接 |
| 同代CONFIG与真实新代际 | 相同配置重复、真实代际变化分别输入 | 行为符合经理批准的新合同；重复事件不造成不可完成的恢复循环，真实配置仍正确清理/等待对应IDR；不跳过必需配置验证 |
| 心跳与原安全门禁 | 视频拥塞时持续合法PING/PONG，另独立停止入站/半包负例 | 视频恢复问题不误报inbound_idle；真正空闲/半包仍按原门限拒绝，认证/pin/长度/PTS校验保持，来源/失败点日志不泄密 |
| 退出与资源 | 恢复中/恢复后停止接收并正常关闭主窗、监听/线程/解码器清理 | 无残留监听、旧结果复活或重复实例；正常关闭可在既定有界窗口完成。此前10秒未退出缺陷单独追踪，定向终止不算通过 |

执行顺序：开发交付明确修改范围/接口提案/自测及冻结哈希→QA离线有界回放矩阵→通过后经理授权一次同参数手机复测。需同时比较用户可感卡顿、恢复与持续输出；短时首帧不能当验收。当前仅第一失败层级确定，未实施修复、未跑新测试、不声明验收通过。
