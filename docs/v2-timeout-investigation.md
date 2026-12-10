# v2首帧后timeout跨端调查提案（2026-12-10）

## 最新本机真实TLS证据与交付

收束更新：Android工程师已用生产解析/receive的10组合法心跳编号验证Long路径，经理确认该假设已证伪。Windows不再修改数值wire或扩张相关模拟。当前仍缺实机首先触发的failure_point及两端固定码时序；下一步由QA统一加载Android code4诊断APK（以Android工程师实际交付为准）、Windows网络与UI诊断候选，做一次对齐观测，不让用户盲配多次。本轮只诊断交付，不称断流修复。

### UI/Android诊断白名单契约（仅本地事件，不改wire）

UI只从network error/stopped事件挑以下字段，不dump任意metadata、peer对象或异常：

| 字段 | 固定类型/枚举 |
|---|---|
| code | error事件既有协议码version/auth/expired/busy/bad_frame/bad_state/limit/unsupported/codec/timeout/internal，或本地connection_closed |
| origin | optional；peer或local_validation，其余缺省为本地NetworkError/transport（不要凭缺省推定对端先停） |
| reason | stopped事件既有user/projection_revoked/locked/network/error |
| phase | tls_handshake/hello/auth/paired/awaiting_projection/video_config/waiting_idr/video_frame/streaming/remote_stop |
| failure_point | none/auth_deadline/read_deadline/inbound_idle/idr_deadline/peer_eof/remote_error/config_state/config_same_generation_changed/video_state/frame_flags/idr_flag_mismatch/pts_regression |
| last_message_type | 整数0..16，0表示尚无有效报文头 |
| configs/frames_received/frames_accepted | 非负内部计数；accepted是编码队列接受，不等于decoded |
| pending_bytes/buffered_bytes | 非负整数；pending是等待头24或当前body长度，0为空闲；buffered为该解析阶段已缓存body/头字节，不能当网络socket总排队量 |
| rx_ping/rx_pong/tx_ping/tx_pong | 非负内部合法收发计数；tx只在sendall成功后增加，rx只在整数校验后增加 |
| last_complete_age_ms | 非负整数；距最后完整报文毫秒，不是手机/电脑同步时钟 |

新增字段均是状态/计数/固定码，不带pin、token、session payload、NAL正文、任意异常或用户文本。UI枚举遇未知值只显示固定unknown，不回显原值；现有peer STATUS的未知字段尤其不能加入日志。Android诊断保持其固定N_*码、读写阶段与计数，与Windows通过相对顺序及观察时段对齐，不要求跨设备绝对纳秒可比较。经理协调双方按此合同接入，核心不修改UI/Android文件。

一次实机观测的停止条件：取得error/stopped这一组固定字段与Android首个N_*码即可停止；若read_deadline看pending/buffered，若inbound_idle看tx/rx PING/PONG，若idr_deadline看CONFIG/accepted计数及是否重新配置。若只有旧generic timeout，说明运行候选未对齐，先核版本而非重配多次。任何首因修复仍需此证据支持后最小修改，再独立QA。

当前transport测试**18项通过，22.769s**（不涉及手机）：

- 一帧PTS16474064798被接收后，静态不继续发视频，仅正常回PC PING；持续超过6秒、至少3次PING/PONG，仍streaming，_idr_deadline=None、无error。证明Windows当前实现不会因静态单帧本身自动触发初始IDR或6秒超时；不能外推Android实际心跳已成功。
- 同一单帧起点，客户端保持TLS打开但不发心跳/不回PONG，真实等待后准确timeout.failure_point=inbound_idle，frames_accepted=1、rx_pong=0、tx_ping至少2，IDR期限仍None。该现象可在本机重现“首帧后timeout”，但只证明缺入站心跳这一机制，不证明实机一定同因。
- 真实TLS发送手机PING0/1，PC回PONG0/1且JSON整数不变；另有CONFIG后无IDR准确2秒idr_deadline、peer codec ERROR/locked STOP原因保留等回归。没有改变原2/5/6秒阈值。

因此实机最小分流证据是现有错误事件的failure_point/phase及新增心跳和半包计数，而不是盲加超时或分辨率调参。manager已让Android工程师独立检查生产Long路径；Windows不重复修改Android。

冻结代码候选：session.py `3B75AE7077C401179749347C781C2A7749EB91D9273F2D64534D8254798FED0C`；test_network_transport.py `AB4B0FC5988D10C30910A6AE9DD068AFA351208B7119EB17DBBF0839DAA0E893`。本轮仅新增脱敏诊断和网络测试，没有已证实的画面断连根因修复，待独立QA与Android结果。旧运行进程必须由QA受控重新加载才能取得这些字段，不自动热更新、不由开发抢设备。

仅诊断/最小修复协作，不修改wire或放宽校验/超时。network、test_network_transport及本文由核心工程师持有；Android工程师只修改自己的范围，经理协调，不跨聊发送任务。QA独占手机，开发只在本机loopback复现，不要求用户盲扫码。

## 实际触发证据与当前结论

总管转交受控时序：paired→projection_not_granted两次→video_config→generation_change→frame count1/g1/pts_us16474064798/au_bytes16176/queue0/buffered_bytes0→decoded count1/572×1280→timeout→clear→stopped→clear。此前一轮仅video_config→timeout。用户确实短时看到画面，高延迟/模糊且随后手机显示通用结束提示。首帧已实际成立，不再把问题统称“从未收到画面”。这些元数据无secret，不等于已采集timeout具体分支；docs/qa-v2-no-frame-2026-12-10.md接管时未落盘，不能补造其日志。

一个IDR已被接收时network._video_frame会清空_idr_deadline；所以**若之后没有重复CONFIG/背压重新置等待，不能归因最初的2秒IDR期限**。若手机又发CONFIG或队列溢出则会重新进入等待，必须核对configs计数而不是只看UI首帧。received/accepted/decoded分别属于网络完整包、编码队列、解码输出，不混用。

## timeout具体分支候选与代码依据

| 分支 | network/session.py判定 | 这次还缺什么证据 |
|---|---|---|
| idr_deadline | CONFIG/背压后等IDR2秒，接受IDR清除；不会因为静态屏幕不产帧自行设期限 | timeout.failure_point、configs计数及是否重复配置/等待 |
| read_deadline | 半头或半payload从其开始5秒总上限，不能靠逐字节到达续命 | 最后消息type/phase、正在读的包体进度与包长，仅记数值 |
| inbound_idle | 6秒没有完整合法入站包；任何正常PING/PONG也应刷新last_rx | 最后完整消息type、PING/PONG双方收发数及距上次完整包毫秒 |
| 写阻塞/SSL/对端关闭 | _send临时settimeout2；异常走OSError而非上述NetworkError(timeout)；peer ERROR14则origin=peer | 本地error code/origin、手机N_WRITE_TIMEOUT/N_HEARTBEAT_TIMEOUT/N_READ_TIMEOUT等固定码 |
| auth_deadline | 认证10秒以内；paired后该分支不再生效 | 若实际已paired并有帧，不能把它当解释 |

手机生产M1Client.fail记录固定码并关闭socket，不自行发送ERROR14；接收PC ERROR14(timeout)会记录N_REMOTE_TIMEOUT（最新生产实现）。因此手机通用“协议失败”文案本身不能证明非法协议；PC若先发timeout，再手机结束，是不同于手机先停的因果顺序。需核对实际APK/已加载Windows源码版本，新文件不会热加载既有进程。

## 同socket与锁的已读代码边界

Windows网络worker是同一线程接收和_send，settimeout(2)与恢复.1由该worker顺序执行，没有第二个Windows发送线程与recv同时改socket timeout。心跳只在外层循环派发；长写或长内层处理可能推迟派发，需真实TLS压力证据，不能先加线程或加超时猜修。视频队列锁只保护有界3AU/8MiB元数据与bytes引用；原backpressure的网络发送已移出该锁。UI不能持此锁做解码。

Android生产是独立reader/writer；writer从队列取出消息后已离开synchronized(lock)，随后writeStarted在获取outputStream前设置，连续写头/体/flush；reader每次exact读取会设置同SSLSocket.soTimeout，并读取inputStream。Java/Android不同TLS provider的getter/setter/读写内锁是否阻塞另一方向，目前无实机固定计数证据。不能仅凭“双线程同socket”断言死锁，也不能凭主机JVM模拟通过排除Android Conscrypt问题。

Android控制队列优先于视频，但writer不能在**同一帧payload中途**插入PING/PONG，否则破坏framing；遇到很慢的帧写，控制仍可能排队。N_WRITE_TIMEOUT会在writeStarted超过2秒关闭，6秒lastRead看门狗只统计完整PC消息；reader的exact也有5秒总期限，空闲头读取依赖PC心跳2秒到达。应比较两端固定码/时序再决定是PC读半帧、手机写阻塞、或心跳响应被某端堵住。

## 最小协作请求与不变条件

Windows诊断事件额外仅含固定数值：pending_bytes、buffered_bytes、rx_ping/rx_pong/tx_ping/tx_pong、last_complete_age_ms。read_deadline可据此区分半头/半包，inbound_idle可看PC是否发了心跳及是否收到响应；这些不包含消息正文或视频字节。既有UI若尚未输出这些字段，由经理协调UI工程师按固定白名单收集，不能dump全部metadata或token。后端没有开启文件日志/设备监听，只在原有error/stopped事件上补字段。

### PING数值类型假设（经理提出，待Android生产路径证伪）

PC主动PING的ping_id为`int(time.monotonic()) & 0xffffffff`，首个发送在认证后约2秒，不是从0递增的计数；手机主动PING从0/1开始，PC原值回PONG。PC只要求JSON整数0..2^32-1，不转成字符串/float。新增真实TLS用例覆盖手机PING0/1→PC PONG0/1，另对PC主动PING的整数范围与实际响应验证。

Android当前源码M1Wire.parseJson数字分支使用raw.toLong()再放JSONObject，生产receive才做`is Long`。因此不能只用“org.json默认可能返回Int”推定本次根因；须由Android工程师核对实际APK哈希/生产parseJson/Android JSONObject存取路径。主机JVM正常模拟不代表Android内建org.json行为已覆盖。该疑点由Android负责，不在Windows盲改数值wire或兼容接收float。

Android工程师请在本机生产transport/JVM复现中提供以下不含payload的证据：readPhase、writer阶段（取队列/取stream/写头/写体/flush）、writeStarted持续毫秒、控制/视频队列数量、PING/PONG发送/接收计数，以及首先触发的固定N_*码。是否缓存inputStream/outputStream或调整锁，仅在本地复现证明setter/getter阻塞后决定，不放松pin/wire/2秒写入/5秒读取/6秒心跳。

Windows侧计划增加真实TLS的两个可区分对照：一帧后静态但正常响应心跳持续超过6秒应保持streaming；同一帧/CONFIG后不回应心跳应准确inbound_idle而非初始IDR超时。半帧慢发送/阻塞发送另以固定测试数据分开，不能把UI延迟/模糊通过调分辨率掩盖timeout。先本机复现，QA再确认，后续手机只做有明确验证目标的一轮。

当前仅网络诊断缺口（peer ERROR/STOP原因被覆盖）已有复现与修正，尚未把它认作画面断连根因。v1备用不动，不提交推送。
