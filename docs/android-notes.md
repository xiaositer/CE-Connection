# Android开发交付记录

## 2026-12-10断流改善后的帧率/分辨率优化提案（未实施）

经理转交用户最新实测：断流已修复、延迟降低；本节按此观察转入性能目标讨论，不将其扩写成独立QA全矩阵通过，也不因历史code5观测提案自动改包。目标尚由经理询问，本轮只读并写本文，不改已装code4、不构建、不操作手机。

### 现有APK能否直接1920/60/8M

**协议与APK现已接受，无需为传这些参数升级Android。** M1Client START严格范围max_size256–1920、max_fps1–60、bit_rate100000–20000000，因此1920/60/8000000合法。CaptureService直接取这些值配置尺寸与编码器；下一次经批准的正常新会话，PC发送相应START即可。当前PC UI request_capture仍写死1280/30/4M，需其文件负责人在目标确定后提供受控参数入口，不由Android对话越权修改。START不是运行中动态调参命令，既有会话不重复发START；停止/新配对与系统授权按现有生命周期，由经理/QA协调一次有明确目标的会话。

max_size为长边上限，不等于固定1920×1080，也不会放大原本较小的屏幕。按实际朝向尺寸计算scale=min(1,maxSize/长边)，宽/高各向下取codec alignment，再校验areSizeAndRateSupported(width,height,fps)。因此必须用VIDEO_CONFIG的实际width/height确认，不能只看UI数字。当前只选首个硬件AVC Surface编码器；如果其caps不支持该尺寸/60，现逻辑会明确失败，不自动降分辨率/帧率或改用软件。caps只是声明约束，不是持续满速承诺；真实输出仍需测。

仍保留Baseline/SPS66、MAX_B_FRAMES0、同代NAL/PTS/IDR门禁及全部安全超时。不能为60fps放宽这些条件，或把硬件支持“视频编码”当作该组合稳定输出保证。

### 最小改进优先级与证据

1. **P0：先用现有START表达用户确认目标，不先改App。** 把实际尺寸、codec名、输出/接收/解码/显示帧率分开；Screen静止时可变帧率低并不等于性能失败，使用相同持续变化的非敏感场景比较。若允许单变量诊断，可先比较相同分辨率30/60，或相同fps的尺寸档；若用户直接选1920/60/8M则标明多因素负载变化，不伪造单因素因果。
2. **P1：若现有code4计数不足，先提最低开销数值观测，而非盲优化。** 建议每秒最多一条汇总：monotonic窗口毫秒、codec输出AU数/字节及其中NAL5数、丢弃/排队/完成写出数与字节、IDR输出/发送数、队列高水位/最老项年龄、主回调总时耗/最大值/有限桶估计p95。codec系统名及实际width/height、profile/B0、请求fps/码率、可取得的实际output format白名单字段只在起流时记一次，不dump整个format。不记帧/正文/token/pin，不逐帧打日志。输出计数/窗口时间给实际fps；flush完成仅是本端写出，不是远端显示。
3. **P2：按测得瓶颈选唯一Android改动。** 当前MediaCodec回调在main Looper，先复制codec ByteBuffer→ByteArray，AnnexB转换/扫描，再在frame中复制到9字节前缀payload，finally释放codec buffer。若回调耗时/派发积压确实占满帧预算，再提专用codec线程/减少冗余扫描或有界复制方案；release后的codec ByteBuffer不得直接交异步writer，生命周期必须串行归属。未测前不宣称主线程必为瓶颈，也不一次上线程、池化与格式重构。
4. **P2另一条件分支：若实际输入超过用户帧率目标造成无效负载，再评估显式最大输入fps。** 我们仅设KEY_FRAME_RATE提示，未设KEY_MAX_FPS_TO_ENCODER，所以30/60均不能当严格实测cap。既有固定scrcpy5.0.1源码研究表明其用后者做Surface输入上限、独立视频线程，另显式设priority/latency；这些公开MediaFormat key可做单变量兼容性试验，但不保证设备接受/有效，不因上游用了就全加。目标未定前不实现。

帧预算参考：30fps约33.3ms/帧，60fps约16.7ms/帧；回调“最大/p95耗时+排队等待”比单看平均值更能说明是否吃掉预算。实际fps用单调时钟窗口统计，不把Android PTS直接与Windows墙钟相减。固定8M时60fps平均每帧位预算约为30fps的一半，提高分辨率/帧率不保证同时更清楚；4M只是平均目标生成量，writer本来无发送cap，不能把加码率叫网络提速。

**成功/失败判据：** 在相同受控场景、实际尺寸达到用户目标的前提下，持续输出/显示更接近目标fps，延迟分布不恶化、无再次idr_deadline且恢复/退出仍正确，才支持该候选；只有设置被接受、瞬时fps高或主观更清楚均不足。若caps拒绝，明确报告实际codec/尺寸/请求组合，不偷偷降档；若更高目标导致排队或IDR恢复增多，回到对应瓶颈，不放大队列/超时掩盖。详细时长和安装/采证次数由经理与独立QA确定，本文不承诺未测指标。

本轮未复做scrcpy源码研究或JVM探索，只核现有START/编码路径；未改冻结产品、协议或APK，哈希仍ef6687b3e9332a4ad8b0fb9a181343009cf0d57b76775e5a992194a44389f41c，未提交推送。

## 2026-12-10 IDR恢复链定位（code4不动，code5待协调）

经理转交PC真实分支：idr_deadline、phase=video_frame、last_type11、configs1、frames_received371、accepted53、pending0、buffered0、PING/PONG各6、last_complete_age328ms；手机首错N_REMOTE_TIMEOUT。结合已加载冻结PC调用点约束（CONFIG/背压/已有期限重试），最初IDR已被接受、单CONFIG后再进入IDR等待，**本次发生过PC视频队列满后背压恢复等待**可据代码与事件确定。不能从这些数值断言3AU还是8MiB先满，也不能断言手机是否收到/执行请求或编码器是否产IDR；371-53不是318个已显示帧。

已完整读取核心docs/v2-idr-recovery-fix.md：其确认PC存在“先设2秒期限、后经1秒限频才真正发请求”的局部窗口缺陷，拟只从实际首个成功发送请求开始既有期限，重试不续命、有效IDR才清除。不改wire/公开API/参数，Android无需字段适配；该修复是否足以解释本次较晚实机失败仍须其真实TLS前后对照，不能代替手机根因证据。

### Android确切路径与最小本地证据

1. M1Client.receive(type9)校验同会话、generation1、streaming和固定reason后，通过dispatch投递onKeyframe。生产dispatch是main Handler；CaptureService也把MediaCodec回调放main Looper。因此网络收包成功不等于调用已执行，主线程是否饿死目前无时耗证据。
2. Service.requestKeyframe使用PARAMETER_KEY_REQUEST_SYNC_FRAME=0，参数值符合[官方API](https://developer.android.com/reference/android/media/MediaCodec#PARAMETER_KEY_REQUEST_SYNC_FRAME)。API语义为请求“soon”，不是2秒内产IDR承诺；返回不等于产出。当前`runCatching { codec?.setParameters(...) }`结果未检查，异常、null codec跳过与成功提交无法区分；这是确定的可诊断性缺陷，不是已证实手机该次实际抛错。
3. KEY_I_FRAME_INTERVAL=1只是配置。官方说明很多编码器按配置帧率换算帧数，实际输入率变动时墙钟间隔不等于该值，不能由此保证每秒一次IDR：[间隔语义](https://developer.android.com/reference/android/media/MediaFormat#KEY_I_FRAME_INTERVAL)。恢复门禁要求NAL type5，不能把普通I帧/BUFFER_FLAG_KEY_FRAME一律改标IDR。
4. 临时宿主harness复用真实M1Client.receive、内存TLS流及Android13 JSON类。startup/backpressure/decode_error三种请求均只投递一次；故意不运行测试dispatcher时回调执行数保持0，运行后为1。这证明阶段区分，不证明真实main Looper饥饿。生产AnnexB的3/4字节起始码、P(type1)/IDR(type5)、带00 00 03 01的SEI及简单AVCC转换均通过，未发现这些样例漏认IDR。日志`.tools/idr-request-check.log`为IDR_REQUEST_PASS，无相机/端口/设备。收束时已撤回HeartbeatNumbersCheck中MemoryTls的单行可见性变更，恢复private；临时IdrRequestCheck.kt和当时internal宿主helper副本保留在忽略目录`android/.tools/idr-request-evidence-20261210/`，不作为持久测试入口提交。该临时harness依赖当时宿主helper可见性，不可直接拿恢复private后的脚本编译；未改生产解析，不借此声称实机回归。
5. 仍有精确观测缺口：Service跳过CODEC_CONFIG标志buffer且不记录其NAL组成；无法由code4判断设备是否把VCL/IDR与config合并、实际keyframe标志和NAL5是否一致、请求后是否只有P帧。没有真实计数前不改flag过滤或AnnexB识别，也不声称主机NAL样例覆盖全部厂商输出。

### code5最小计划（仅提案，需经理协调后再实现/构建）

建议0.3.2-M1/code5只补IDR链观测与不再静默吞掉请求结果，其他行为保持：网络type9接收/投递/执行次数及main派发等待毫秒；Service请求attempt/submitted/failed/skipped-ending/skipped-null固定码；实际输出NAL5、codec keyframe/config/partial标志计数；已排队和完成发送IDR计数。只记枚举、计数和同机单调时钟差，不记NAL字节、图像、正文、pin/token。重复请求不能重置“最早未满足请求”时刻而伪装延迟缩短；API submitted不能显示成“IDR已生成”。暂不换线程/编码器、不调GOP/码率、不开大队列、不续命门禁，也不绕过NAL校验。

前置回归应在生产请求派发路径验证“排队未执行/正常执行/API异常/null或ending”可区分，NAL5只按内容分类；随后正式assemble/lint、同签名/哈希冻结，交独立QA一次对照。实机判据是PC实际REQUEST发送→手机收到→main执行→setParameters结果→真实IDR输出/发送→PC同代IDR接受的阶段链；断在哪一段才修哪一段。若PC修正窗口后即恢复，仍不能伪造“Android原来吞异常”的因果。不得以新诊断源当已装code4的日志。

收束后本轮只保留本文研究/提案及忽略目录的真实临时实验材料，持久测试入口恢复冻结状态。生产代码、code4 APK/版本未改；未构建APK、未操作手机/ADB、未安装、未提交。冻结包SHA256仍ef6687b3e9332a4ad8b0fb9a181343009cf0d57b76775e5a992194a44389f41c。

## 2026-12-10 scrcpy固定版本采集编码对照（仅研究，不改code4）

### 收束：交QA审阅的最小可证伪实验（未执行）

不再扩张源码搜索。以下由经理协调核心/独立QA，均是方案而非已完成测试，失败判据用于否定假设，不据一次通过宣布修复。

| 顺序 | 唯一变化与固定条件 | 支持该路径的判据 | 否定/不足判据 |
|---|---|---|---|
| E0/P0 | 不重新配对，先取本次已存在PC首个timeout.failure_point/origin/phase、configs/完整帧与心跳计数，对齐手机14:28:07.469 | 确认是哪一条门限先触发，并确定是否在重复CONFIG/等待IDR或半包中 | 只有通用timeout、无分支和时刻，仍不能选根因；继续分析已有日志而非让用户盲试 |
| E1/P0 | 核心真实TLS对照：同一固定分辨率、同一合法假视频AU/IDR突发序列与相同协议超时；仅比较不额外限速和低于实际输入字节率的受控限速。用实测序列字节率而非配置4M作参照 | 限速侧可重复出现队列/包体积压→恢复或心跳推迟→与实机一致首错；无额外限速侧持续至少30秒且无同类首错 | 两侧相同时间同分支失败，或限速只变慢但不出现相同状态链，不能把实机归因吞吐；主机不复现也不能排除Android provider/实际RNDIS瓶颈 |
| E2/P1条件式 | 仅在编码回调时耗/主线程积压获证后，提专用codec执行线程对照；分辨率、实际codec、profile、帧率/码率、GOP、安全及队列策略均固定。停止与释放仍串行归属，不只随意换一个Handler | 回调/持有buffer延迟及相关断流同步改善，且PC门限链也消失，可支持执行线程假设，交独立QA确认 | 只改善界面流畅而同分支超时不变，不能声称断流修复；无时耗证据则暂不实现此对照 |
| E3/P2 | 断流收敛后按批准范围逐个比较最大输入帧率、低延迟key或关键帧间隔，不动分辨率，不捆绑profile/码率变化 | 对应AU率/IDR突发/阶段耗时有可重复变化，且诊断解释相符 | 只有主观清晰度变化或单次未断，不证明吞吐/timeout因果 |

记录时间必须来自同一时基；Android PTS与Windows时钟未经校准不能直接相减当端到端延迟。20Hz理想刷新间隔约50ms，单独不能解释秒级延迟/timeout；若事件处理/解码队列积压则另须时耗证据。相同手机/数据线的v1成功只证明其ADB/scrcpy链可工作，不证明RNDIS+TLS链同吞吐/无瓶颈。所有实验保留2/5/6秒安全期限、完整pin及协议/队列边界；不以延长门限、降低分辨率或改包参数取得“通过”。

**观察与范围：** 保留用户明确顺序“先明显延迟/卡住，随后断流”，吞吐/处理积压可能同源，不能因writer没有人为cap便排除。用户报告相同机位v1曾可1k/30甚至60fps/8Mbps；本轮只读核查到v1/start.ps1实际配置为max-size1920/max-fps30/8M/无音频，二者分开记录，不补造60fps实测。数据线与v1恢复已确认，不再重开接线/ADB传输调查。

**版本锚点：** 本轮仅运行tools/scrcpy/scrcpy.exe及v1/scrcpy/scrcpy.exe的`--version`，均5.0.1；两exe SHA256均`64bcee493d9243dab1e84093928014348738e31f3225e67558210e6b6cfb9cd6`。未运行start.ps1、ADB或手机投屏。官方`git ls-remote`解析v5.0.1 annotated tag对象a0c27ff382c411af1301dcc1cd8205c9aeb81996，peeled commit **a60891aea193d92e7e5c3942700eca63f9d19a5f**；以下只引该commit，不用master。版本/hash不是本轮手机性能复测。

### 编码与发送的实质差异

上游编码锚点：[SurfaceEncoder encode](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/video/SurfaceEncoder.java#L229)、[format](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/video/SurfaceEncoder.java#L282)、[video线程](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/video/SurfaceEncoder.java#L320)。这些是源码事实，非性能因果证明。

| 项目 | scrcpy5.0.1 | 当前APK code4 | 诊断含义/可移植性 |
|---|---|---|---|
| 执行线程 | 独立video线程同步dequeue | callback明确投递main Looper；复制AU、Annex-B扫描、排队后释放 | 主线程停顿会推迟排空codec。独立编码HandlerThread/及时释放是普通APK可用方案，但须先有时耗或S_*证据，不盲重构 |
| output buffer生命周期 | 同步writePacket后finally releaseOutputBuffer | 正常回调finally释放；不在callback等网络写；异常则结束/释放codec | 上游也会受写阻塞反压，并非“异步天然优越”。不能让codec-owned ByteBuffer在release后被异步writer使用 |
| 帧率 | format frame-rate60作提示；另设max-fps-to-encoder落实maxFps | 仅KEY_FRAME_RATE=请求fps，无MAX_FPS_TO_ENCODER | “配置30”不证明输入真的30。可移植公开key；需实际AU率验证，不先改包 |
| 延迟相关key | priority0、latency1；100ms静止重复帧 | 未显式设置上述key | key是提示/依赖codec支持，不是必胜修复；重复画面不是M1心跳，不能用其掩盖空闲判定问题 |
| 压缩约束 | 此format不显式指定profile或MAX_B_FRAMES；可用户传codec-options | 明确Baseline/SPS66、MAX_B_FRAMES0 | 同码率不等于同质量/压缩效率；不能擅放宽M1无B帧约束 |
| 关键帧间隔 | 默认10秒 | 配置1秒，加恢复时请求IDR | 频繁IDR可能改变突发/质量分配；先统计恢复，不把模糊直接归因某一key |
| 码率模式 | 此format不显式选BITRATE_MODE | 同样未显式选择 | 不能仅以4M/8M或默认值推定CBR及每AU峰值；应核对实际codec/output format |
| 编码器选择 | 默认createEncoderByType，可指定名字 | 枚举首个硬件AVC Surface编码器 | 候选差异，不证明实际用的不同；须用既有脱敏codec名对齐 |

上游写出：[Streamer.writePacket](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/device/Streamer.java#L61)同步写元数据与codec ByteBuffer，[IO.writeFully](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/util/IO.java#L20)循环Os.write，不经我们的TLS/JSON/ByteArray队列。我们正常路径多次复制/扫描后排入3AU/8MiB队列，writer再写头/体/flush；这是不同的处理与缓冲链，不能据相同手机/线缆便认定吞吐相同，也不能据“同步写”认定上游无延迟。

上游[DesktopConnection](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/device/DesktopConnection.java#L20)分离视频/控制socket；[开发说明](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/doc/develop.md#L10)描述各socket专用线程。我们M1在一条TLS流复用视频与心跳，控制优先只能越过未发送视频，不能插进半AU；慢大包可能推迟PONG。分通道属于未来协议提案，非本轮直接移植或取消TLS的理由。

### 溢出恢复、权限及本轮优先级

上游该视频发送路径没有我们的“3AU满→丢队列→重发CONFIG→等IDR”应用队列循环。当前Android溢出会重发当前CONFIG并请求IDR，PC收到CONFIG会清队列重等IDR；若恢复期间再溢出，存在循环的代码条件，但是否本次发生须用configs/实际丢弃与IDR证据，不能仅凭201帧推定。上游尺寸重置/失败重试与当前按协议代际处理不是等价动作；本轮不借上游自动降分辨率回避用户固定分辨率要求。

[ScreenCapture](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/server/src/main/java/com/genymobile/scrcpy/video/ScreenCapture.java#L98)用DisplayManager包装/SurfaceControl等采集；[shell权限说明](https://github.com/Genymobile/scrcpy/blob/a60891aea193d92e7e5c3942700eca63f9d19a5f/doc/develop.md#L50)明确server由shell执行。这部分不能直接赋予普通APK。我们的MediaProjection用户授权、mediaProjection前台服务、持续通知和撤销释放必须保留；线程安排、缓冲生命周期、公开MediaFormat key可研究移植，shell输入/隐藏采集/静默授权不能借用。公开API依据：[MediaCodec callback handler](https://developer.android.com/reference/android/media/MediaCodec#setCallback(android.media.MediaCodec.Callback,%20android.os.Handler))、[MediaProjection](https://developer.android.com/media/grow/media-projection)。

**最新真实证据由经理转交（未冒称已读未落盘QA全文）：** code4在14:28:07.469先N_REMOTE_TIMEOUT，随后S_STOP及释放；当刻writer=idle、queue=0、tx_frame=201，双方心跳计数曾增长。说明本轮首先观察到PC发出的timeout，而非手机N_WRITE_TIMEOUT先触发；不能由瞬时idle/空队列排除此前阻塞/TLS-TCP积压，tx_frame只代表本端完成write/flush，不证明PC已接受或解码201帧。保留先卡顿后断流的相关性，码4首错并未证明低吞吐根因。

优先级方案（仅提案，冻结包不动）：

1. **P0：先取已有PC failure_point/origin/phase及configs/心跳/包体进度，与code4同一会话对齐。** idr_deadline则查恢复循环；read_deadline则查半帧/半头与期限起点；inbound_idle则查最近完整PING/PONG时刻。已接受首IDR会清初始IDR期限，不能把后续所有timeout说成最初无关键帧。核心负责真实TLS限速对照，本Android对话不重复，不要求用户盲配。
2. **P1：按首错分支选择唯一变量。** 若PC背压重配置反复，先审恢复状态与关键帧能否到达；若AU产出/排空停顿而网络心跳正常，核主线程callback/codec缓冲持有时长，再提专用线程最小试验；若写阶段时间积压，核TLS/getter/写体/flush与控制排队。当前没有证据允许选其中一个为根因。
3. **P2：断流原因收敛后再做固定分辨率的真实帧率、编码器名、低延迟key和IDR间隔单变量对照。** 保留M1安全边界及超时，不同时改码率/帧率/profile，不把“更清楚”当作修好了timeout。code4只有首帧及失败快照，无周期吞吐/峰值IDR/溢出次数；如P0仍不足，应先提最小数值观测，不未经批准再出包。

本节仅更新android-notes；核心docs/v2-scrcpy-comparison.md在本轮检查时尚未落盘，未代写/修改。未改冻结源码、参数、APK、协议或超时，未构建/测试手机/ADB；v1保留。APK只读复核仍ef6687b3e9332a4ad8b0fb9a181343009cf0d57b76775e5a992194a44389f41c。研究与代码差异不等于独立QA或根因证明。

## 2026-12-10最小Android诊断候选0.3.1（非断连修复结论）

经理批准离线无法定实机根因时交专诊断包，不再扩张主机模拟。现冻结`0.3.1-M1/code4`：APK `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，3,169,987字节，SHA256 **ef6687b3e9332a4ad8b0fb9a181343009cf0d57b76775e5a992194a44389f41c**。正式assembleDebug/lintDebug成功，日志`.tools/diagnostic-031-build.log`：BUILD SUCCESSFUL in3m30s、44任务（19执行/25最新）；lint0错误6警告。apksigner Verifies/v2通过，原调试证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。源文件/测试清单在`android/diagnostic-0.3.1-source-sha256.txt`。旧已安装0.3/code3与新0.3.1诊断包明确区分，开发未安装新包，交总管/QA决定一次升级采证。

**结论与对照：** 首帧后断连根因尚未证明，不宣称修复。生产writer离开队列synchronized后才取stream/write/flush；未发现业务队列锁持有网络I/O，不能仅凭读写同SSLSocket宣称死锁。已阅读docs/v2-timeout-investigation.md：首个IDR接受后PC会清初始IDR截止，除非重复CONFIG/背压重置，不把后续timeout归因初始2秒等待。Android native TLS/MediaCodec不等于宿主JVM，不能用主机通过排除设备特有问题。

**PING数值假设已证伪：** 用Android13官方libcore JSON源（https://android.googlesource.com/platform/libcore/+/refs/heads/android13-release/json/src/main/java/org/json/ ）原逻辑编译，仅补宿主注解声明，运行真实M1Wire及私有receive路径（内存TLS流，无网络）。直接JSONObject文本构造的小0为Int，但生产自定义M1Wire先raw.toLong再put，存取仍为Long。PING/PONG各覆盖0、1、2^31-1、2^31、2^32-1共10例，PING正常排出PONG、不关闭；5种非法数字值拒绝。日志`.tools/heartbeat-numbers-final.log`为HEARTBEAT_NUMBER_PASS，复现`& .\android\tools\check-heartbeat-numbers.ps1`。没有按猜测接收float/bool或改wire类型。宿主内存receive不是Android手机TLS运行证明。

**仅诊断变更：** CECapture固定tag，固定N_*失败码、readPhase、writer阶段get_stream/write_header/write_body/flush/idle、write_ms、控制/视频队列数、PING/PONG收发计数、CONFIG/FRAME发送计数及gen=1。Service固定S_*起停/格式/编码器/AU拒绝码及stage、首配置/首AU计数。peer ERROR只映射白名单N_REMOTE_*；不记录异常正文/堆栈、payload、图像、用户正文、token/pin或地址。版本仅为QA区分。未改TLS pin、配对、队列策略、锁策略、超时、分辨率/FPS/码率或MediaProjection校验；未缓存stream/改TLS provider去掩盖未证明的锁假设。原通用提示现带固定N_*code供定位。

既有JVM基线以全新专属身份跑过badpin/normal PASS（.tools/timeout-baseline.log），此为结构性AU/短时心跳，不认作实机原因复现或长时稳定性。未新增长时/压力模拟；测试入口临时保持时长/端口扩展已撤回。画质模糊/大延迟另列后续，不混入诊断改码率。

**QA明确目标：** 核对code4/哈希/签名后由独占设备QA安排是否更新；仅一次受控复现，采第一条N_*或S_*及其前后固定计数，和PC timeout.failure_point/origin/phase/配置帧计数对齐。区分N_WRITE_TIMEOUT发生在get_stream/写头/写体/flush，N_READ_TIMEOUT、N_HEARTBEAT_TIMEOUT、N_PEER_EOF与N_REMOTE_TIMEOUT；同时看S_FORMAT_REJECTED/S_AU_REJECTED的stage、撤销/尺寸变化/起停顺序。新源/新日志功能不能冒称已装0.3原有证据。手机/ADB只归QA，本开发未触碰、未安装、未改系统网络、未提交推送；v1不动。

## 2026-12-10首帧后断连排查（未定根因，未出新包）

经理转述真实现象：0.3扫码后短暂有画面，随后手机出现原通用“连接结束或协议验证失败”，同时延迟高/模糊。只读复核CaptureActivity/Service/M1Client/AnnexB/PairingQr及当前PC状态机：手机该句唯一由M1Client.fail发出，可来自读/写异常、5秒读取超时、6秒心跳、2秒写阻塞、服务端ERROR，不能仅凭该句认定授权失败。已见首帧说明该次TLS/配对/用户授权/首次SPS Baseline校验/CONFIG与IDR至少曾成功，不优先猜测首次授权或静态SPS拒绝。onStop仅清扫码暂存/输入框及确认框，不stop连接、不清授权Intent，不支持“切到系统授权页就自动断线”的归因。

优先待证分支：服务端ERROR(timeout/codec/bad_frame等)、网络写阻塞/读超时；高延迟仅支持优先核对背压/关键帧截止，不证明其为根因。编码后续PTS倒退/部分AU/重复格式、Projection撤销/尺寸变化也保留为待证。未改码率/FPS/分辨率、未放宽SPS/部分帧/PTS/权限校验或M1 wire。QA指定docs/qa-v2-no-frame-2026-12-10.md在本轮检查时尚未落盘，本开发未读取未脱敏手机日志、未ADB或手机操作。

仅增量加入脱敏诊断（尚未打入已安装0.3包）：CECapture标签，固定code、内部phase/stage、gen=1、配置/帧计数，不记异常正文/堆栈、token/pin、地址、图像或正文。N_READ_TIMEOUT/N_PEER_EOF/N_TLS/N_READ_OR_PROTOCOL/N_WRITE/N_WRITE_TIMEOUT/N_HEARTBEAT_TIMEOUT/N_AUTH_TIMEOUT/N_CONTROL_QUEUE_LIMIT区分失败层；服务端ERROR只接受固定白名单并映射N_REMOTE_*。Service区分S_START_FAILED、S_FORMAT_REJECTED、S_CODEC_ERROR、S_AU_REJECTED、撤销、尺寸变化及停止；stage定位dimensions/csd/baseline/au_partial_flag/au_length_pts/au_annexb等，首CONFIG/首帧只计数。App错误提示改成固定code以便定位，不回显输入。

上述诊断做过真实SDK34定向Kotlin编译，日志android/.tools/no-frame-compile.log，仅弃用提示；未宣称根因修复或回归通过。根因未确认，因此不升级versionName/code、不重建APK、不刷新冻结0.3哈希清单：现有484d94ab...包仍是原冻结0.3，当前两份生产源的诊断增量待后续证据/经理决策，不得将新源当已在该APK中运行。待QA脱敏证据对齐确定最小修复后，再按指示做有意义回归及正式build/lint/signature/hash。画质/延迟优化另列后续，不混入断连修复；未提交推送。

## 2026-12-10扫码版最终开发候选0.3（当前交付）

额度恢复后仅复核既有证据并补存报告，未改冻结源码/APK、未重建或扩大测试。此前报告写入因额度审核失败未执行；本节现已补存。本包可交独立QA审查，不能据开发通过直接安装或宣称实机验收通过。

APK：`D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，3,249,488字节，applicationId=com.ceconnection.capture，versionName=0.3.0-M1，versionCode=3，min33/target34。SHA256 **484d94abebebfdfbf9075a31e1237b4a7380681cdcb7e31223038d54f6178878**。首轮a1b232...预审包已作废；0.2/f0a3...不是扫码包。apksigner verify实跑Verifies/v2通过；原RSA2048调试证书CN=Android Debug,O=Android,C=US，证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。

**开发构建与自测：** 正式`& .\android\build-local.ps1`的assembleDebug/lintDebug均成功；`.tools/qr-final-build.log`记录BUILD SUCCESSFUL in1m48s、44任务（15执行/29最新）。Lint报告app/build/reports/lint-results-debug.txt为0错误6警告：CustomX509TrustManager、DataExtractionRules、MissingApplicationIcon和三处SetTextI18n，未屏蔽检查。`& .\android\tools\check-pairing-qr.ps1`已通过，`.tools/qr-host-check-final.log`记录核心黄金假样例、29非法载荷拒绝、内存生成QR的0°/90°离线解码；无相机、无网络、无手机。首轮测试的1.0被JSONObject序列化成1而失去负例意义，改原始文本负例后通过，未放宽生产校验。交付源文件SHA256清单见`android/qr-0.3-source-sha256.txt`，不含密钥/缓存/SDK。

实现按批准的docs/pairing-qr-v1.md七字段JSON，只改配对输入，不改M1 TLS wire。主入口“扫码连接”，高级手动配置折叠保留。扫码仅填参并显示目标地址，用户确认前不调用连接；TLS完整pin/有效期/一次token校验保持，屏幕共享另走系统授权。严格检查1024 UTF8字节、恰好七字段/类型/局域网IPv4/端口/小写完整pin/大写token/时间戳，固定错误不回显secret或原载荷。时钟仅提示可能过期，服务端TTL/消费/刷新仍权威。取消、后台、停止清除暂存及输入框秘密；不保存扫码结果/帧、不打开URL、不上传帧。ScanActivity不导出，仅用户点扫码后请求CAMERA；拒绝可手动兜底，onPause调用pauseAndWait，扫码页FLAG_SECURE防截图/任务缩略图。相机实际行为仍待QA。

新增固定离线依赖JourneyApps ZXing Android Embedded4.3.0及ZXing core3.5.3，AndroidX开启，工具/缓存仅项目内。已核对官方Maven HEAD SHA1：AAR=`148ce3deba556cc15fd0b2b32fd3d0c842d91f28`，core JAR=`ca1349214a356cd7958651b2d5a0e1f3811a9c4b`。官方Apache许可证及ZXing NOTICE保留在assets/notices。APK实际权限仅INTERNET、CAMERA、FOREGROUND_SERVICE、FOREGROUND_SERVICE_MEDIA_PROJECTION、POST_NOTIFICATIONS，无音频/存储权限；未恢复无障碍反控、中文或拖动。

**独立QA待验：** 包签名/manifest、确认前零连接、相机授权/拒绝/取消/后台与旋转释放、非法码提示、旧码刷新/过期/消费失效、零secret日志及实际USB扫码画面。总管已转达电脑QImage黄金解码及UI14项通过，属于其他对话证据，本开发未冒领。旧手动实机尚未通过，不把文本或本地QR测试当手机扫码成功。未操作用户手机/ADB、未安装APK、未改系统网络、未提交推送。由总管确认QA门禁后安排更新旧包。

## 2026-12-10专属测试身份入口增量

仅修改android/tools/simulate_m1.py、check-jvm.ps1及Android文档。新增可选IdentityDirectory/CE_ANDROID_JVM_IDENTITY_DIRECTORY，默认每次选新UUID专属路径；路径限制为.tools/jvm-identity-*直接子目录，核心ACL及证书pin保持严格。未删除旧身份、未改已有ACL、未自动迁移私钥或失败回退。核心创建新目录的权限操作保持原实现。

Python语法/隔离路径选择检查与PowerShell解析通过；未导入/启动后端、未监听27189、未运行JVM模拟/构建、未生成身份或改App。脚本SHA256与QA命令见android-development.md首节。APK只读复核仍为f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7。交总管安排QA在网络/UI任务不占模拟端口时独立执行，未宣称本增量互通通过；未提交推送。

## 2026-12-10恢复主线：Android待命状态

总管恢复v2主线，Android仅核对交付并待命处理具体缺陷。本轮只读核验APK SHA256仍为`f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7`；Gradle源码版本仍0.2.0-M1/code2，六个Kotlin源码修改时间均早于最终APK，未发现构建后新增的Android源码修改。未重编译、改包、重跑模拟或安装。

当前protocol-v2.md及黄金报文仍为原M1基线；W01–W03核心修复未改变本机模拟使用的ListenOptions/ensure_identity/NetworkSession公开方法，未发现新增Android wire/API适配项（本轮只读对照，不代表新互通验证）。旧`.tools/simulation-identity`目录可能被新的严格ACL检查拒绝；保持拒绝行为，不绕过pin/ACL、不自动复制或迁移旧私钥。Windows W01–W03独立QA及JVM模拟独立QA依总管安排推进。

Android剩余范围仍为实机采集/USB TLS/真实画面、授权撤销锁屏及稳定性验证；旋转停止后需重新配对授权，仍有此前5项lint警告。总管已确认独立包QA另行交付，本对话不冒称重测。未恢复反控/音频/中文或拖动，未操作手机/ADB、未提交推送。本轮仅更新本文恢复记录。

## 2026-12-09最终交付（本节优先于历史状态）

正式命令`& .\android\build-local.ps1`的assembleDebug及lintDebug均成功，日志`android/.tools/build-final.log`：BUILD SUCCESSFUL in2m4s，44任务（13执行/31最新）。Lint报告`android/app/build/reports/lint-results-debug.html`及.txt/.xml为0 errors、5 warnings。已修复两处固定频率定时器补跑风险，改为固定延迟；剩余为CustomX509TrustManager（协议要求显式pin）、DataExtractionRules、MissingApplicationIcon及两处SetTextI18n，未屏蔽检查。

最终APK：`D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，2,495,454字节，com.ceconnection.capture，0.2.0-M1/code2，min33、target/compile34。**SHA256 `f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7`**；此前57697d...为修复前旧构建，不再交付。apksigner验证通过（v2），RSA2048调试证书CN=Android Debug,O=Android,C=US，证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。密钥仅.user-home/debug.keystore，密钥/SDK/缓存/APK忽略规则均实查通过。

最终`& .\android\tools\check-jvm.ps1`复测通过，日志`.tools/simulation-final.log`：badpin PASS、normal PASS。正常场景跨3秒心跳后STOP，同一生产代码完成真实loopback TLS、配对/START、固定结构性AU和停止；黄金头、JSON负例、AVCC和SPS Baseline正反例亦通过。不是真实画面/USB测试。部分独立checksum文件404未导致绕过校验，后续Gradle完成原官方源下载；官方HEAD的X-Checksum-SHA1也已查到。

尚未手机安装/运行、USB网卡TLS、实际MediaProjection/硬编码/PC解码及30分钟稳定性QA；旋转/尺寸变化停止并要求重新配对授权，无连续代际恢复。无音频、无障碍反控、中文输入或旧拖动。开发未ADB/操作手机/安装APK/提交推送，由总管协调独立QA安装验收。

## 2026-12-09 SDK许可授权后继续开发（当前状态）

总管在聊天中明确授权开发工具接受仅本项目必要的Android SDK标准许可。开发工具于2026-12-09实际接受`android-sdk-license`，SDK安装提示中许可版本为January16,2019，名称Android Software Development Kit License Agreement，官方入口https://developer.android.com/studio/terms 。不是用户手动执行；没有接受账号、付费、商店发布或额外服务合同。安装日志`android/.tools/sdk-install.log`保留实际全文及Accept提示，sdkmanager退出0。

Google官方命令行包`https://dl.google.com/android/repository/commandlinetools-win-15859902_latest.zip`已实际下载，SHA256 `90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a`与官方https://developer.android.com/studio/公布值一致；解压到.tools/android-sdk/cmdline-tools/latest。SDK34与BuildTools34.0.0仅用官方sdkmanager安装在.tools/android-sdk，由工具处理组件归档校验，未另行独立重下载核验组件归档。未全局安装、未改驱动/路由/防火墙。

已读取冻结v2.0-M1及黄金报文，新增M1Wire/M1Client/AnnexB，接入Activity真实配对输入与CaptureService编码输出。版本0.2.0-M1/versionCode2。独立读写线程、严格UTF8/重复key/深度/数组/整数校验、完整DER证书pin/有效期、TLS后一次token、START后用户授权、3AU/8MiB队列、溢出CONFIG+IDR恢复、2秒写入看门狗、心跳、STOP/STOPPED、锁屏/撤销释放；不缓存token、不自动重连。API34默认全屏授权。实际SPS检查Baseline，输出部分帧/PTS倒退不猜测修复而停止。旋转/尺寸变化停止当前连接并需重新配对授权，无会话内连续代际恢复。无音频或反控。

恢复后正式Kotlin2.0.21编译及打包已实际完成，已生成 `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`（2,418,101字节），版本0.2.0-M1/code2，min33/target34。SHA256 `57697d2b798299a590e99485a676cd5a310fbde12c52782c1d2131111ef2e487`。apksigner verify --verbose --print-certs返回Verifies，APK v2签名通过，RSA2048调试签名，DN `CN=Android Debug, O=Android, C=US`，签名证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。密钥仅android/.user-home/debug.keystore，git check-ignore确认排除提交。此时整组Gradle构建尚未完成，lint依赖仍解析中，最终结果后续补记，不能把APK出现当lint已通过。

构建期间Gradle自动在同一项目SDK目录安装Platform-Tools37.0.3；没有运行其ADB或任何设备操作。部分Gradle官方依赖下载停滞时，停止本项目daemon后用PowerShell从同一Google Maven/Maven Central取得同版本构件并对照官方SHA1后填入项目缓存；未更换源/版本/关闭lint。Google lint构件校验通过；Kotlin-reflect1.9.20的官方校验URL返回404，手工下载文件未放入缓存，交Gradle从原官方源处理。日志.tools/build-resume.log、build-complete.log及此前分段日志保留真实中断与恢复过程。

主机测试入口android/tools/check-jvm.ps1，使用生产网络代码与已冻结Python后端真实loopback TLS：错误pin拒绝、正确配对/START/结构性AU传递/STOP通过；同时逐个黄金报文头比对，拒绝重复key/NaN/非法数字/多文档、bool冒充int，AVCC转换和不完整AU拒绝检查。模拟只发送固定结构性NAL，不是可解码屏幕画面；不算USB或实机验证。测试依赖org.json jar只在.tools，未加入产品依赖。

独立QA仍需验证实际APK安装、Android13硬件编码、授权拒绝/撤销/锁屏/停止、USB网卡TLS、真实解码与延迟、背压和持续稳定性。开发未操作手机/ADB/安装APK，手机由QA独占；未提交推送。以下为之前阶段的历史记录，许可阻塞已解除。

## 2026-12-09恢复：工具链与M1前置工作

经理授权仅项目内官方工具下载，未授权代接受SDK许可。已通过Adoptium官方API取得Temurin17 Windows x64 ZIP：版本17.0.21.1+2，SHA256 `eafba0944f777abdc74d5aad16049c9b5a1275b6ce99e2939ba9f7f3e6f08c87`；实际ZIP校验一致并解压至android/.tools/jdk-17。来源 `https://api.adoptium.net/v3/assets/latest/17/hotspot?architecture=x64&image_type=jdk&os=windows&vendor=eclipse`，实际发行包由adoptium/temurin17-binaries官方GitHub发布。Gradle8.9从services.gradle.org下载中；另启curl有界下载作为PowerShell下载诊断，不将未校验文件视作可用工具。

**SDK许可阻塞（未代接受）：** 官方下载页 https://developer.android.com/studio 的命令行工具下载要求事先同意Android Software Development Kit License Agreement；完整条款 https://developer.android.com/studio/terms 。第2.1/2.2条说明使用前须同意、点击接受或使用即视作同意；代表组织接受涉及2.4条授权。本对话未下载/使用SDK，未执行sdkmanager --licenses、未写licenses接受哈希、未自动回答y。需要总管取得用户对该官方许可的明确接受，再授权继续下载SDK command-line tools、platforms;android-34、build-tools;34.0.0；不需用户挑选工具或配置环境。

经理在聊天中批准D1 wire为M1实现基线，但仓库文档目前仍标未冻结，待核心负责人更新冻结文档/黄金报文。已开始独立PinnedTls基础实现：只接受用户事先输入的完整64位DER SHA256，检查证书有效期，每次新SSLContext，TLS1.2/1.3，握手成功且pin相符才返回socket；不信任首次网络指纹、不记录token。此工具尚未编译/测试、尚未接Activity，不代表网络协议完成。现有APK源码仍是本地采集原型；不宣称可投屏。

JDK实跑java -version成功，输出Temurin-17.0.21.1+2。构建前置检查再次退出1，现准确停于缺少android/.tools/android-sdk/platforms/android-34/android.jar；未进入Kotlin编译/lint。日志android/.tools/build-check-2026-12-09.log（忽略提交）。APK未生成，无实际APK路径、哈希或签名证书。Gradle官方SHA256文件已取得，值d725d707bfabd4dfdc958c624003b3c80accc03f7037b5122c4b1d0ef15cecab；包下载未完成时不得运行或声称校验通过。

随后PowerShell下载Gradle包完成，实际SHA256与上述官方值一致，解压到android/.tools/gradle-8.9，gradle --version实跑成功（8.9，JVM17.0.21.1）。备用curl JDK下载180秒超时，未使用其不完整ZIP；全部下载残留在.tools忽略目录。现构建所缺的主要本地工具为尚待许可的Android SDK。

独立基础代码验证：用已校验Gradle自带Kotlin1.9.23编译器对PinnedTls.kt执行JVM17编译，退出0，类文件只输出android/.tools/tls-compile。此检查只证明该独立文件可编译，不代表项目Kotlin2.0.21/Android编译、TLS负例测试或模拟端互通通过。备用curl Gradle下载亦180秒超时，未使用不完整文件；下载进程均结束。未操作手机、ADB或安装APK，未提交推送。

D1 Android侧重点：API34应以createConfigForDefaultDisplay请求全屏，不能允许单应用共享后假装全屏；MediaCodec回调需要处理CODEC_CONFIG/PARTIAL_FRAME、AVCC转AnnexB及SPS/PPS/IDR NAL校验；禁B帧并校验能力，不可只依赖关键帧标志。背压需要独立有界发送队列和可关闭socket的写入看门狗，不能在主线程/编码回调阻塞写入。上述是实现要求，未发现必须更改wire的字段阻断。完整连接配对UI、帧解析/状态机、心跳、背压、STOP、模拟端互通尚未交付。

2026-12-08，本开发对话仅新增android/与本文、android-development.md；未修改其他开发对话文件，未提交或推送。

## 本地工具只读检查

Get-Command java/gradle/adb/kotlinc未发现命令，JAVA_HOME、ANDROID_HOME为空。常见Program Files Java/Android/Eclipse Adoptium、用户LocalAppData Android SDK目录未发现工具；不声称已穷尽磁盘。仓库.runtime仅见既有Python/Qt内容。普通exec/node沙箱初始化失败，使用获准沙箱外PowerShell完成只读检查。未安装任何工具、未调用ADB、未操作手机。

## 实跑结果

项目文件已落盘。实跑 `& .\android\build-local.ps1` 返回退出码1，准确报告缺少 `android/.tools/jdk-17/bin/java.exe`；在Gradle启动前停止，未下载内容。缺少工具链，尚未执行Kotlin编译、Android lint或设备运行。未生成APK，无实际APK路径或哈希。交付是待构建原型，不是可投屏演示，不宣称生命周期实机通过。

## 待总管协调

需准备仅项目内的JDK17/Gradle8.9/SDK34工具与依赖下载条件，再构建并交独立QA。需冻结协议后才接Windows。硬件编码能力、旋转停止行为、锁屏释放及OEM前台服务行为均待实测；当前不支持自动旋转恢复。APK安装由用户手动进行，本开发对话不执行安装。调试密钥、工具、缓存、local.properties与SDK路径文件均排除提交。
