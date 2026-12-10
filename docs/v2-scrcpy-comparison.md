# v2卡顿后断流：与scrcpy v5.0.1的网络/协议对照

日期：2026-12-10。研究/诊断提案，未实施架构变更，未操作手机、ADB、窗口或防火墙，未调整产品参数/超时。开发研究不等于独立QA或实机根因验收。

## 成功基线与当前问题

用户明确观察到**画面先明显延迟/卡住，随后才断流**；延迟与断流可能同源于吞吐、编码、写入、解码或调度瓶颈，须保留此假设。“没有人为网络cap”不能排除这些瓶颈。用户报告同机位v1可约1k/30乃至60fps/8Mbps并可反控，这是成功能力的用户证据；独立QA已记录的固定入口是1920/30/8M/no-audio两轮成功，不把60fps写成已独立QA覆盖。

经理已实际执行本地v1官方exe --version，确认为**5.0.1**；本文所有上游链接固定`v5.0.1`，不采用master。v1原包/参数不动；此前线缆问题已由用户确认恢复，不重启该排查。v2采用MediaProjection APK、USB网络共享、TLS；v1采用ADB隧道/shell server，故v1成功说明现有硬件具备成功条件，却不能直接证明v2的网络路径/捕获编码/解码方式等价。

已读独立QA [断流报告](qa-v2-stream-drop-2026-12-10.md)14:31采证增量：code4在14:28:02.337发送唯一CONFIG，02.339发送首帧；07.469先出现`N_REMOTE_TIMEOUT/dispatch_14`，07.477才S_STOP_NETWORK并释放。收到PC ERROR14(timeout)是已证实顺序；不是手机N_WRITE_TIMEOUT先停。超时瞬间writer=idle/write_ms=0、控制/视频队列0、tx_config=1、tx_frame=201，ping_rx/pong_rx/ping_tx/pong_tx从首帧的2/3/3/2增至5/6/6/5。它证明期间有合法双向心跳与发送，却不等于PC收到/解码201帧，不排除此前阻塞。首发至失败约5.13秒也不是显示延迟，更不能单凭接近5秒就认定read_deadline。PC具体failure_point/包进度/config计数仍缺，经理正取已有UI行，不请求重配。用户首帧已实际出现，不能写成始终无画面。

因此当前验证优先级是**PC读包期限/重新等待IDR/背压及CONFIG恢复**，而非继续优先重现手机写入超时。tx_config=1不支持本轮已成功发出多次CONFIG的叙述；仍须PC configs/请求/队满证据，不能把源码中的反馈环可能性当作本轮事实。已有心跳成功也不能证明最终阶段未阻塞或PC处理持续通畅。

## 官方源码事实与本地差异

| 项目 | scrcpy v5.0.1可核查行为 | v2当前行为与含义 |
|---|---|---|
| 通道 | `DesktopConnection.open`分别accept/connect video、audio、control LocalSocket；无音频仍可视频+控制两条。见[DesktopConnection.java L51–108](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/device/DesktopConnection.java#L51)。 | Android M1Client在一条TLS有序流复用CONFIG、AU、STATUS、PING/PONG、STOP；不同消息没有独立流级调度。 |
| 并发 | PC `sc_controller_start`启动发送worker和receiver，`process_msg`发控制socket；视频demux另有worker。见[controller.c L131及L201](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/controller.c#L131)、[receiver.c run_receiver](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/receiver.c#L171)。 | Android reader/writer独立，Windows单worker接收并顺序发送小控制包。Android控制优先仅在取下一条消息时生效；不是抢占正在写的AU。 |
| framing | `Streamer.writeFrameMeta/writePacket`以12字节PTS/标志/长度再写编码数据，另有session尺寸头；`sc_demuxer_recv_packet`完整读payload。见[Streamer.java L61–111](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/device/Streamer.java#L61)、[demuxer.c L63–173](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/demuxer.c#L63)。 | 24字节CEV2头、AU再含9字节PTS/flag。头差异本身没有证据可解释秒级停顿；关键是同一方向完整AU先于之后PONG。不能在AU正文中插控制报文。 |
| 心跳/超时 | 所审阅视频/控制framing与收发路径没有v2式应用PING/PONG，也没有2秒IDR/5秒整包/6秒完整入站期限。`net_recv_all`使用阻塞MSG_WAITALL，`IO.writeFully`循环Os.write；关闭通过socket interrupt/shutdown等中断。见[net.c L195–239](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/util/net.c#L195)、[IO.java L20–55](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/util/IO.java#L20)。这不是声称ADB/OS内部不存在任何超时。 | v2写2秒、包体/包头阶段5秒、完整入站空闲6秒、CONFIG后IDR2秒、PING间隔2秒。一次底层慢写可能先手机N_WRITE_TIMEOUT；慢到达也可先PC read_deadline。无源码依据直接照搬“无限等待”。 |
| 编码背压 | `SurfaceEncoder.encode`在取得codec输出后同步`streamer.writePacket`，finally才releaseOutputBuffer；慢写会向编码输出施加背压。默认I帧间隔10秒，支持捕获reset；编码错误重试是特定错误恢复。见[SurfaceEncoder.java encode/createFormat](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/video/SurfaceEncoder.java#L229)、[Controller.resetVideo](https://github.com/Genymobile/scrcpy/blob/v5.0.1/server/src/main/java/com/genymobile/scrcpy/control/Controller.java#L803)。 | CaptureService异步回调复制AU→M1Client有界视频队列→释放codec输出；队列满则清队列、重排CONFIG、请求sync frame，不阻塞编码持续生产。该设计有不同的拥塞反馈，不能假设同码率同延迟。 |
| 解码/显示 | `sc_decoder_push/sc_decoder_decode`把编码packet交独立解码worker；`sc_decoder_process_packet`向sink施加背压；`sc_frame_buffer_push`替换未消费的**已解码帧**。见[decoder.c L178及L352](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/decoder.c#L178)、[frame_buffer.c L43–64](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/frame_buffer.c#L43)。不把它误说成编码AU队列永远只有一帧或任意丢P帧安全。 | v2网络与UI解码各有3AU/8MiB边界；慢解码/主线程调度可能触发恢复，而不是物理带宽不足。v1 QA有D3D11VA证据；v2解码成本需UI负责量测，不在网络侧臆定CPU/硬解原因。 |

官方[开发说明](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/develop.md#overview)也明确分socket及专用线程。分socket解决应用层视频阻塞控制解析的耦合，却**不增加物理带宽**；ADB隧道仍可能共享底层USB资源。TLS全双工本身允许反向PC PING进入手机；风险是手机同方向PONG排在未完成视频AU之后，不应笼统声称“任何大帧把双向TLS都锁死”。AndroidTLS provider内部锁假设仍待固定阶段日志，不由分通道事实直接推出。

## 本地可能的恢复反馈环（未证实实机发生）

当前源码链：`M1Client.frame`发现排队>=3AU或>8MiB→清队列→重排原CONFIG→post请求关键帧→等待IDR；Windows `_video_config`收到同代相同CONFIG仍清视频队列、发video_config事件并进入waiting_idr、请求startup IDR，`_request_keyframe`设置2秒期限、请求发送最多每秒一次；PC网络队列满也会丢旧GOP并请求backpressure IDR。Android收到REQUEST_KEYFRAME转交CaptureService `PARAMETER_KEY_REQUEST_SYNC_FRAME`。

如果写出/解码持续赶不上产生速度，重发CONFIG、增大IDR突发、再次队满可能形成重复恢复；同代配置事件还可能让下游重置。本地代码只证明**存在可形成此反馈的路径**，没有证明实机重复CONFIG、重复请求或队列溢出。Android没有对每次队列溢出的sync请求显式时间合并；PC的一秒请求抑制也不抑制Android本地请求。首次IDR已接受时会清2秒deadline；只有后续CONFIG/背压等重新等待时它才可能再次适用。

不能直接把“清CONFIG事件”改成忽略、不解码全部P帧、或关闭超时来消除症状；每一候选均需可重放证据及完整GOP恢复测试。

## 已有吞吐证据的可用范围

保留[有限TLS调查](v2-timeout-investigation.md)：4Mbps节奏+256KiB IDR本机接受91个结构AU、约3.3秒无错；已首帧后256KiB P帧128KiB/s交付正常，32KiB/s在约5秒出现read_deadline、pending262153/buffered164840、tx_ping2/rx_pong0；初始慢IDR先触发2秒idr_deadline。孤立生产_send慢读触发约2015ms写超时。它们证明到达/处理停顿能够触发既有门限，不能证明手机实际AU达256KiB或USB真实吞吐如此，也未覆盖可解码屏幕、真实编码/provider或长时稳定性。

应用sleep分段写、同包不交错控制是受控变量；TCP/TLS缓冲会吸收写入，缓冲未满时sendall返回并不代表对端收到。426Mbps网卡标称、4Mbps编码配置、无网络cap均不足以排除停顿。实测“先卡后断”与吞吐/处理瓶颈相关，但因果归属仍须计数。

## 最小验证（最多三步，由经理协调，不在本文实施）

1. **先消费code4现成实机证据，不再盲扫码**：本轮首码已是N_REMOTE_TIMEOUT，先取得当前UI留存PC首错failure_point/phase、pending/buffered、configs、accepted、tx/rx心跳，与上述Android顺序对齐。read_deadline且半包增长支持包交付/解析慢；idr_deadline需确认重新等待还是首IDR始终未接受；inbound_idle需解释为何末段未完成合法入站，即使手机此前发过201帧/心跳。重复CONFIG/请求/队满才支持恢复环；若configs=1，不把“反复CONFIG”当本轮事实。之后才按命中分支考察provider/接收反压等上游诱因。若缺这些日志就明确缺项，不回读画面或完整logcat。
2. **仅复现已命中的分支**：若队满/CONFIG循环，离线固定AU与受控慢消费，数CONFIG/请求/IDR/丢GOP，检查是否能稳定恢复一次，而非不断重置。若半包/PONG耦合，沿用真实TLS慢AU、固定主动PING时刻，量控制入队→写起→完整读出；现有实验只证明可能性，不再泛化成物理测速。仅合成AU不能验证解码；需要可解码固定测试片段时由经理指定可共享素材和UI测试边界。
3. **一项候选一轮同参数验证**：保持1280/30/4M、授权和网络接口，修复已确认环节后由独立QA比较启动/首帧/持续输出/首错与资源清理；短暂改善不足以验收。保留pin/token/长度/队列/超时门禁，拒绝以放宽限制通过测试。需要阶段耗时只能记单端monotonic差值，不能拿手机PTS减PC时钟宣称端到端延迟。

## 可实施方案选项（均需评审，尚未批准/实现）

推荐顺序：**先保留当前架构取得PC具体分支，再修复被证实的局部缺陷；仅在确认AU/控制耦合是主要触发机制后评审双TLS通道；分片复用最后考虑。** 当前不推荐直接改wire或重构，也不把较慢的UI定时刷新单独当作秒级延迟/timeout根因：例如20Hz只提供约50ms轮询尺度，只有实际阻塞、积压或恢复循环的计时/计数才可支持秒级解释。相同线缆下v1成功不能证明RNDIS+TLS路径没有瓶颈。

各阶段判据（提案，不是已执行测试）：

| 验证目标 | 支持该假设/候选成功的判据 | 反证/失败/证据不足判据 |
|---|---|---|
| 本轮PC首先触发的分支 | 留存UI明确给出failure_point和对应phase/包进度/计数，能与手机N_REMOTE_TIMEOUT→停止顺序一致解释 | 缺字段、unknown或仅generic timeout：证据不足；不同分支则否定原定分支猜测，不按5.13秒时间差硬归类 |
| AU阻塞控制 | 受控慢AU时控制已入队但完整发送/解析须等AU结束；独立通道候选在同等视频压力下仍按原心跳期限完成控制，停止可达，身份/清理测试通过 | 现有单流控制已及时完成而PC仍超时，则不支持控制排队为该次首因；双通道仍断或视频迟滞则未解决整体问题，不称性能修复 |
| CONFIG/IDR恢复环 | 受控慢消费可重复产生CONFIG/请求/丢GOP计数循环；局部候选在同等压力下抑制重复恢复、恢复到可解码完整GOP并持续消费，且资源不增长 | configs=1且无重新等待/队满证据则不支持反复CONFIG解释；候选只减少事件但仍无连续可解码输出、破坏参考帧或扩大队列则失败 |
| 实机延迟/断流改善 | 同参数、非敏感固定操作，由QA记录持续画面、各阶段进度/首错、用户可见响应和正常停止；验收时长/操作由经理事先指定 | 单帧/约3秒本机成功、仅发送计数增加、换低参数、放宽门禁或没有对照延迟记录均不足以验收 |

只在命中分支后实施相应最小实验；不把表中全部候选变成新一轮无界模拟。用户当前UI证据可取得时优先使用，不为补表重新请求手机操作。

| 优先条件 | 最小方案 | 范围及验证要求 |
|---|---|---|
| 固定日志证明恢复环或provider锁/调度故障 | 先在原M1修复具体路径：恢复请求合并、CONFIG与真实配置变化区分，或修正被证实的锁/调度 | 先提精确合同；不擅改wire。必须保持参考帧依赖，连续拥塞时受控丢弃到IDR、一次恢复能完成；不能凭源码推测直接实施全部改动。 |
| 固定日志证明长AU把有效PONG/STOP长期压后 | **控制TLS与视频TLS分通道**，借鉴scrcpy职责隔离，保留MediaProjection APK和USB网络 | 需新协议版本/协商；第二连接同pin且绑定已认证会话的短时一次用途凭据，禁第二通道绕过认证/跨会话串线；控制独立读写与停止撤销，视频仍有严格长度/有界资源/进度保护。需慢视频时控制仍可达、孤儿通道回收、旧M1拒绝错协商测试。不是简单再开一个未认证端口。 |
| 希望单连接但需控制插队 | 有界分片AU+控制在分片间调度 | 同样需版本协商、AU标识/总长/偏移/限额/重组期限与拒绝乱序；TCP丢包仍会阻塞后续字节，增加复杂度，首选排序在双通道之后。绝不能把现有AU任意切片后插入PING来冒充原wire兼容。 |

即使双通道让心跳不再受AU影响，视频若不能及时交付仍应报告视频失败；它不会自动解决采集、编码、解码或USB链路瓶颈。因此不在实机首错未明时直接重构，也不照搬scrcpy未设置应用期限的做法。

权限边界：[官方Privileges说明](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/develop.md#privileges)中的server作为shell运行。普通自有APK不能获得这些权限；可复用的是通道分离、framing、并发与低积压思路。继续使用用户授权MediaProjection/MediaCodec路径，不把shell捕获/注入或ADB部署移植为无需授权的APK能力，不恢复M2反控/音频/延期中文拖动。

交付仅本文研究与提案；产品session.py、测试及Android/UI保持现有冻结候选，未做新设备复测、未提交推送。
