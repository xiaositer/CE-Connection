# v3.0-AOA-M1 跨端合同（2026-12-11，开发基线，未测试）

本轮只开发，允许纯AST/语法编译及Android assemble；不运行功能测试/模拟/产品导入或启动/手机或驱动操作。v1/v2保留；不得把静态阅读称QA通过。经理负责分支/提交。文件归属：核心负责`v3/desktop/ce_connection_v3/aoa/`、`protocol/`及本文、v3-core-notes.md；Android/UI工程师分别持有自己的v3端，不覆盖v2。合同增量先经经理协调。

经理后续明确允许仅AST/语法编译及Android编译，不执行功能测试/模拟/产品启动；本核心只做自有Python源AST检查，不安装依赖。初稿以下两处默认值/生命周期以此增量为准：默认请求**1920/60/8000000**，稳定回退1280/30/4000000；这只是请求，不是性能验收。USB打开后状态awaiting_app，用户授权/扫码等待受当前QR120秒权威期限及取消限制；收到首批ClientHello密文后才进入awaiting_tls并起5秒握手，不把等待用户时间计入握手5秒。刷新只换token/expiry，保持channel_id。

已在accessory模式的重开边界：同一AoaSession实例成功打开过的同一物理拓扑保留channel_id并允许重开；未知旧配件连接固定报usb_replug_required，提示退出后拔插，不自动reset/解绑。新物理配件lease才生成新channel_id；不读取USB iSerialNumber当Accessory serial。若新实例先选的是原OEM VID/PID但现场已换成accessory，不偷选替代目标，应明确选择accessory条目后得到replug提示。写超时进度未知时立即失败，不能重放可能部分完成的TLS片段。以上均未实测。

## 连接与TLS角色

PC=USB host/accessory、TLS server；Android=UsbAccessory fd、SSLEngine TLS client。不需要IP/端口/RNDIS/ADB/Root。手机仍必须安装自有App，用户许可配件访问与MediaProjection共享。PC显式选唯一USB设备，GET_PROTOCOL vendor IN 51返回little-endian uint16 1或2；52发送UTF8 NUL字符串各<=256 bytes（manufacturer=`CE-Connection`,model=`CE-Connection-v3`,description=`AOA screen sharing`,version=`3.0`,URI为空,serial=`channel_id`）；53启动并等待最多10秒重枚举。serial是配件应用标识，不假定它等于手机USB iSerialNumber。

PC仅打开选中bus+物理port_numbers路径；切换后必须同拓扑、VID18d1/PID2d00或2d01，不选择ADB interface。拓扑不可用或歧义就拒绝，交用户明确选择，不取全机第一个设备。interface0/alt0，恰好一个bulk IN和OUT，class=ff/subclass=ff/protocol=00；检查端点方向/类型。禁止自动安装/替换驱动、detach系统驱动或修改USB配置；若接口被占/未绑定兼容驱动，返回固定错误。PC初始接口和切换后的兼容驱动需事先具备，不能称免驱。

传输为纯TLS字节流，不加自制加密/裸文本前导。TLS>=1.2，优先1.3，不启压缩/会话ticket/0RTT；PC `ssl.MemoryBIO/SSLObject`，AndroidSSLEngine双方连续pump NEED_WRAP/UNWRAP，不假设USB read/write边界等于TLS record。PC持久证书/私钥由专属安全目录生成（复用v2 ACL实现的隔离副本）。手机在发送HELLO/AUTH之前校验完整DER SHA256 pin与证书有效期；badpin立即关闭，不发token。bulk单次IO<=16384 bytes；cipher pending<=256KiB；明确返回n的短写循环推进，0写失败，USBTimeoutError无可靠transferred时不重试。读轮询<=100ms、写总期限2秒、首密文到达后握手5秒、取消/关闭3秒；手机fd必须以可取消工作线程/关闭fd中断，不在主UI阻塞。不能用TLS关闭/换设备隐式恢复授权。

## v3二维码（只有输入封装，不是URL）

UTF8 JSON，1..1024 bytes，**恰好**6字段，重复/未知/缺失、BOM、非有限值、非精确整数拒绝，不唤起链接：

```json
{"type":"ce-connection-aoa-pairing","version":3,"channel_id":"00000000-0000-4000-8000-000000000003","certificate_sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","token":"AAAAAAAAAAAAAAAAAAAAAAAAAA","expires_at_unix_ms":1796947200000}
```

固定假样例，不用于运行。channel_id为规范小写UUID，新物理配件lease生成，同一AoaSession已知lease重开/刷新保留；每次认证另有新session_id，不混为同一标识。pin64小写hex；token26大写Base32（128随机位）；expiry整数1..2^53-1，仅显示提示。无host/port。PC monotonic120秒、5次错误锁定、单次消费为权威；刷新旧码立即失效，已认证时拒绝刷新；过期清除显示，停止/失败/后台清除secret，不持久化QR/正文/剪贴板/日志/截图。内置扫码即确认本次连接，手动粘贴须确认。手机核对UsbAccessory serial==channel_id后才开始TLS，不能仅凭配件manufacturer信任主机。

## 二进制与消息（两端必须完全一致）

保留v2的24字节结构`!4sBBHIQI`，仅magic=`CEV3`、major=3；type uint8、flags uint16必须0、generation uint32、sequence uint64、length uint32，网络字节序。每方向seq从0严格+1；JSON<=16384、AU payload<=4194304且非空；完整头/体各5秒期限。不兼容v2。JSON严格UTF8 object/重复key拒绝/递归非有限数拒绝，最大深8、数组16、普通字符串256、csd_base64例外8192。所有未列可选字段均不发送，接收未知字段不得日志回显。

消息1–14延用v2字段/方向/语义，差异写全如下；uuid均规范小写，所有认证后JSON含session_id（ERROR允许无session_id）：

| type | 方向 / payload |
|---|---|
|1 HELLO|手机→PC `{versions:["3.0-AOA-M1"],app_version:str,app_instance_id:uuid,channel_id:uuid,codecs:["h264_annexb"],control_capabilities:["aoa_keyboard","aoa_mouse"],audio:false}`；手机无能力可发空数组；PC严格核channel_id |
|2 SERVER_HELLO|PC→手机 `{version:"3.0-AOA-M1",server_id:uuid,auth_method:"one_time_token",max_json_bytes:16384,max_video_bytes:4194304,heartbeat_ms:2000}` |
|3 AUTH|手机→PC `{token:str,app_instance_id:uuid}`，必须与HELLO相同instance |
|4 AUTH_OK|PC→手机 `{session_id:uuid,control_capabilities:[...]}`，cap为HELLO与实际AOAv2硬件能力交集，AOA1为空；HID仍默认关闭 |
|5 STATUS|手机→PC `{session_id,state,projection_granted:bool,accessibility_enabled:false,user_control_enabled:bool,control_capabilities:[...],reason}`；state=`paired/awaiting_projection/starting/streaming/stopping/stopped`；reason=`none/user/permission_denied/projection_revoked/locked/network/codec_error/unsupported`。手机为共享及本次控制许可权威；false立即本地释放HID |
|6 START|PC→手机 `{session_id,max_size:256..1920,max_fps:1..60,bit_rate:100000..20000000,codec:"h264_annexb",audio:false,capture_mode:"full_display",requested_controls:[]}`；默认1920/60/8000000，稳定回退1280/30/4000000；不改变上限 |
|7 VIDEO_CONFIG|手机→PC `{session_id,codec:"h264_annexb",width,height,display_width,display_height,rotation,content_rect:{x,y,width,height},csd_base64,timebase:"microseconds"}`；编码<=4096、display<=8192、rotation0/90/180/270、rect在编码内；csd解码<=6144且含SPS/PPS |
|8 VIDEO_FRAME|手机→PC：uint64 PTS微秒 + uint8 flags(bit0 IDR) + AnnexB完整AU；generation与CONFIG一致、PTS非递减，IDR flag与NAL5一致 |
|9 REQUEST_KEYFRAME|PC→手机 `{session_id,reason:"startup/backpressure/decode_error"}`，上述三个值是独立枚举；generation当前代 |
|10 PING /11 PONG|双向 `{session_id,ping_id:uint32}`，原整数回显；间隔2秒/6秒无完整入站失效 |
|12 STOP /13 STOPPED|双向 `{session_id,reason:"user/projection_revoked/locked/network/error"}`（独立枚举），STOPPED另含resources_released:true；先撤销控制/释放，再ack，PC最多等3秒 |
|14 ERROR|双向 `{code:"version/auth/expired/busy/bad_frame/bad_state/limit/unsupported/codec/timeout/internal",fatal:bool}`（独立枚举），不含异常正文 |
|15 CONTROL_SET|PC→手机 `{session_id,enabled:bool}`，请求本次用户确认，不能自授予许可；disable立即本地关HID |
|16 CONTROL_STATE|手机→PC `{session_id,enabled:bool,reason:"user/denied/locked/stopped"}`（独立枚举）；enabled true只能在手机明确本次用户同意、projection有效时发送 |

generation只允许7/8/9携带非0；15/16为0。M1不含音频/剪贴板/文件/任意文本命令。字段中的斜杠均表示枚举说明，不是拼接后字面量。

双端视频等待队列上限 5 AU、8 MiB，入队及出队检查队首 AU 等待 ≥100 ms，背压清 GOP，等待合法 IDR。新合法 IDR 优先替换积压。远程、合并请求和重试至少间隔 1 秒。仅前次成功已获 IDR 后再次本地丢链允许提前。code9/10 最少 500 ms，冷却 2 秒。code11 最少 300 ms，两次快速机会耗尽后恢复 code10 限频，本地丢链和提前成功均静默至少 3 秒后补满，详见 v3-sync-burst.md。首实际请求成功后 2 秒期限，限频 pending 不提前耗期限，重试不续期，合法 IDR 取消 pending。手机保留未发 CONFIG，队满仅请求 sync frame，同代不同 CONFIG 拒绝。停止/撤销/锁屏清队列，旧 session 不能复用授权。可选 phone_sync 监控见 v3-quality-batch4.md。

HELLO_ACK 可选整数 queue_v=1（桌面 2104 起）。code8 手机缺此能力保持 3 AU，收到后启用 5 AU 及可选认证后监控 phone_pressure，见 v3-quality-batch3.md。旧手机仍可重发相同 CONFIG，保留原监控语义。

HELLO_ACK 可选整数 chart_v=1（桌面 2108 起）。code12 手机可在认证后 PONG、STOP、STOPPED 回传仅含整数的 chart 对象。只标记本地合成图跑测进度，不接受远程启动。格式与时序见 v3-chart-benchmark.md。

code13 HELLO 可选整数 chart_v=2，2109 仅对该能力确认 HELLO_ACK chart_v=2，其余仍返回 1。v2 采用 126 秒、11 段，旧版继续使用 54 秒、5 段。

## HID安全与Python API（UI合同）

code15 仅在本地 HID 测试结束的 16 号禁用报告可附带 hid_test 数值摘要，2111 核对授权编号后使用；任何异常摘要不妨碍撤权。详见 v3-hid-benchmark.md。

2110/code14 起 HELLO/HELLO_ACK 双方声明整数 control_v=1 才能授权，旧端继续投屏。15 号启用携带递增 control_id（1..2147483647），16 号允许必须原样回送，取消立即本地失效。set_control_enabled(True) 返回编号，control 事件新增 control_id，详见 v3-hid-control.md。

AOA2 endpoint0请求54注册、56描述符、57报告、55注销；键盘ID1为8字节boot报告，鼠标ID2为6字节（buttons uint8、x/y little-endian uint16绝对0..32767、wheel signed int8）。最多6个非modifier键（usage4..231），modifier0..255；不支持任意Unicode。鼠标8按钮，wheel -127..127。UI按完整画面/有效rect映射，不能重复旋转。手机实际支持/IME行为未实测。

有效配对+streaming+共享有效+本次PC显式启用+手机STATUS/CONTROL_STATE许可+AOA2+协商cap才注册/发送HID。协议认证控制与硬件HID不共用密钥，但本机实现不能绕过门禁；拒绝任何其他session/设备复用。GUI失焦立即`release_inputs()`，持键期间每250ms `input_keepalive()`；2秒无keepalive自动零报告/注销、关闭控制。断开/STOP/撤销/错误/close均尽力发送零报告再注销；USB已拔时物理释放依靠设备断开，不宣称写入成功。

公开入口：`from ce_connection_v3.aoa import AoaSession,SessionOptions,DeviceSelector,enumerate_devices`；协议模型与QR从`ce_connection_v3.protocol`导出。

- `enumerate_devices(*,wait_for_metadata=False)->tuple[DeviceInfo,...]`：显式用户动作才调用，不安装驱动。默认不等待元数据；UI后台刷新传`wait_for_metadata=True`，单次等待最多8秒，禁止在GUI线程等待。

2026-12-11实机首错后的最小增量：DeviceSelector保持原4字段不变。DeviceInfo新增必需`device_class:int, eligible:bool, eligibility_reason:str`，不默认为已证Android；enumerate_devices只读描述符并过滤class9 Hub，class9判定函数为eligible=false/reason=usb_hub；descriptor非法为usb_descriptor；其他为eligible=true/reason=protocol_probe_required，只表示允许用户明确选择后探测，**不是已确认Android/AOA**，不采用厂商白名单。UI不得默认自动选首设备、不得允许Hub连接；核心BulkTransport.open在51之前独立重复拒绝Hub，防止绕过UI。首请求51未返回合法1/2不发52/53。

友好名称增量（仅显示，不改变DeviceSelector）：DeviceInfo再加`display_name:str,device_kind:str,identification_confidence:str`，默认`未知设备/unknown/unknown`。device_kind仅`android_accessory/portable_candidate/phone_candidate/unknown`；confidence仅`usb_descriptor/pnp_topology/unknown`。18d1:2d00/1的描述符可标Android Accessory；其他必须唯一匹配present-only PnP的VID/PID+USB物理端口链，且该签名在libusb/PnP两边都唯一，才用PnP名；同签名多bus/控制器/多个根设备一律unknown，不拿bus号猜Windows控制器。根设备自身或其后代设备的WPD证据仅标portable_candidate（便携设备候选，也可能相机），不称Android手机；只有明确Android命名证据且无WPD优先项时可标phone_candidate，仍不证明AOA。名称保留NE2210等系统值，不造营销名；仅名称不判手机。名称最长80字符，去控制/格式字符、合并空白，仅纯文本显示；禁止执行/作为命令参数或匹配选择器。

Windows 在同一 Python 环境的独立子进程中用原生 SetupAPI 只读采集一次快照。SetupDiGetClassDevsW 使用 DIGCF_PRESENT 和 DIGCF_ALLCLASSES，最多枚举 4096 个节点，仅保留 USB/WPD 的名称、类型、HardwareIds、LocationPaths、父子关系及下述驱动属性，最多 1024 条、2 MiB。无需 PowerShell；不读用户数据/USB字符串、不open设备或发vendor请求。后台单次子进程限6秒，缓存30秒，同一时间只允许一个metadata worker。默认枚举不等待，未就绪先unknown；UI后台等待模式在一次刷新中最多等8秒以取得元数据，失败/超时降级unknown并明确提示，不要求用户猜测是否需第二次刷新。不会在GUI线程阻塞或自动重复循环。PnP快照与libusb非原子，仍需连接前唯一选择器+类别检查，友好名不替代身份/配对。

设备处于 AOA 模式时，不能沿用旧OEM名称。DeviceInfo额外`driver_status:str='unknown'`，仅`missing/bound/unknown`；present-only快照追加ProblemCode/DriverInfPath/Service，只对唯一匹配AOA根设备的MI00数据接口判断：28且INF/Service空→missing；0且有INF/Service→bound（仅绑定存在，不保证libusb可打开）；其他unknown。MI01 ADB永不作为bulk驱动依据。唯一匹配的MI00 FriendlyName优先作为配件名，例如Android Accessory Interface，禁止贴旧NE2210。UI若missing应提示“AOA数据接口驱动未准备”，禁止盲连接，由经理另行安排精确驱动准备；核心不改驱动，不发51/52/53来填补metadata。原四字段选择器仍不变。

冷启动衔接最终合同：`enumerate_devices(*,wait_for_metadata=False)`保持默认不等；**UI后台刷新使用wait_for_metadata=True，GUI线程禁止调用等待模式**，一次最多等待8秒（PnP subprocess实际限6秒），只读描述符枚举一次、等待既有metadata任务，不重新探测USB。`from ce_connection_v3.aoa import metadata_status`返回固定pending/ready/unavailable，仅内存，不触发刷新。UI任务开始显示“正在识别设备”，完成后一次显示候选或明确“设备识别未完成/不可用，请查看高级候选”，不要把pending隐藏成无设备、不要自动选择首项。极端情况下8秒后仍pending，可仅轮询内存状态并在完成时做一次后台刷新，不无界USB重枚举。

start预检固定错误：identity_files/identity_permissions/identity_id/identity_certificate/tls_context，均不含路径/密钥/证书正文或底层异常；无worker创建就失败，不能映射为已发生TLS握手。worker.error新增operation固定枚举usb_open/awaiting_app/tls_handshake/protocol，未知USB阶段错误为usb_internal，仅握手阶段异常才为tls。UI需按白名单显示/保留，不能dump exception。二维码空白不证明算法失败：后台/失焦按安全设计清除secret须单独判断。
- `DeviceSelector(vid:int,pid:int,bus:int,ports:tuple[int,...])`：唯一物理路径；拒绝无拓扑。
- `SessionOptions(certificate:Path,private_key:Path,selector:DeviceSelector)`；`AoaSession(options)`。
- `start()->PairingInfo(channel_id,certificate_sha256,token repr隐藏,expires_in_seconds=120)`：返回当前QR资料，worker切换/握手；`renew_pairing()`未认证时刷新；`state`只读。
- `request_start(max_size=1920,max_fps=60,bit_rate=8000000)`；`request_stop()`；`close(timeout=3)`；`drain_events()`<=128；`take_video()->EncodedVideo|None`（非阻塞，唯一后台消费者）。视频模型字段与v2相同，均frozen。
- `set_control_enabled(bool)`；`keyboard_report(modifiers:int,keys:tuple[int,...])`；`mouse_report(x:int,y:int,buttons=0,wheel=0)`；`release_inputs()`；`input_keepalive()`。UI入有界命令队列，只有worker访问USB/TLS，满队列fail closed；命令返回不等手机已处理。
- `metrics_snapshot()`固定数值结构延用v2性能合同，仅观测不优化；event kind=`paired/status/video_config/error/stopped/control`，metadata固定码/数值。USB本地错误用`usb_unavailable/usb_ambiguous/usb_topology/usb_permission/usb_disconnected/usb_descriptor/usb_timeout/tls/auth/version/...`，不打印异常或设备用户文本。`control`只含enabled bool/reason固定枚举。

控制关闭幂等：空闲重复release/remote false/STATUS false不回发CONTROL_SET(false)，只在真实已请求/授权/注册输入状态向关闭转换时通知；等待用户grant时普通STATUS false不取消未完成启用意图，真正共享撤销/CONTROL_STATE false仍撤销。输入队列里的启用可取消，不存在隐式恢复。stopped.metadata.resources_released仅表示PC核心本地清理结果，新增peer_resources_released bool只在预期stopping阶段收到手机STOPPED且resources_released严格true时置true；缺失/false报bad_frame，非预期STOPPED报bad_state。不能把本地关闭当手机已确认释放；UI/Decoder清理仍由UI负责人管理。

依赖声明PyUSB1.3.1、cryptography51.0.1及沿用v2 UI声明PySide6-Essentials6.12.1/PyAV19.0.2/segno1.6.6；libusb需项目本地合法分发DLL并另审版本/许可证/驱动。本轮不安装，未来只能v3/.venv隔离，不用root v2.venv安装v3依赖。核心不依赖v2运行时，复用逻辑以隔离源码副本实现，v2不变。当前合同为并行开发基线，不代表编译/运行/QA通过，跨端黄金报文与实机均未执行。

## 2026-12-14 USB 打开错误与切换核验增量

操作阶段仍为 `usb_open`。控制传输明确 NO_DEVICE 才映射 `usb_disconnected`，权限和超时沿用原码，其余控制错误为 `usb_control`。仅请求 53 若遇旧句柄 NO_DEVICE，继续在原 10 秒窗口内核对同 bus、完整端口链和唯一的 18d1:2d00/2d01，绝不重发 53。未重现则保留断开错误。新设备仍需类别、接口、端点、通道和 TLS 配对校验。

重枚举后绕过旧展示缓存读取一次有界 PnP 快照。仅当双方签名唯一且该根设备唯一 MI00 的 ProblemCode 为 28、INF 与 Service 均空时返回 `usb_driver_missing`，不使用 MI01 推断。快照不可用或不确定时仍由原 USB 校验决定。无自动安装或驱动修改。

## 2026-12-14 协议超时诊断增量

本地 error/stopped 继续提供 phase、failure_point、last_message_type、pending_bytes（目标长度）、buffered_bytes、last_complete_age_ms、configs、帧数及双向 ping/pong 计数。新增 read_stage（none/header/body）、rx_messages、tx_messages、rx_plain_bytes、rx_polls_expired，分别记录读位置、收齐消息数、成功发出消息数、收到的协议明文字节总量和短轮询超时次数。只记录固定枚举和计数，不记录内容。UI 可按 operation=protocol、phase、failure_point、read_stage 区分 hello/auth 首头、部分头、待正文、inbound_idle、idr_deadline 和总 auth_deadline。错误通知前冻结首错快照。

TLS 完成后 HELLO 和 AUTH 各自等待新头，头和正文各限 5 秒，鉴权总计 10 秒不续期。已认证后空闲按 6 秒完整消息判定，2 秒心跳；已开始的部分头或正文限 5 秒。跨包残留按新头计时。wire、IDR 期限、认证和安全限制不变。
