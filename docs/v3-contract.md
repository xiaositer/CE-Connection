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

固定假样例，不用于运行。channel_id为规范小写UUID，新物理配件lease生成，同一AoaSession已知lease重开/刷新保留；每次认证另有新session_id，不混为同一标识。pin64小写hex；token26大写Base32（128随机位）；expiry整数1..2^53-1，仅显示提示。无host/port。PC monotonic120秒、5次错误锁定、单次消费为权威；刷新旧码立即失效，已认证时拒绝刷新；过期清除显示，停止/失败/后台清除secret，不持久化QR/正文/剪贴板/日志/截图。用户扫码后核对本电脑并确认；手机核对UsbAccessory serial==channel_id后才开始TLS，不能仅凭配件manufacturer信任主机。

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

3AU/8MiB有界网络队列；背压清GOP，等待合法IDR，最多每秒一次请求；首实际请求成功后2秒期限（复用已验收v2修复，限频pending不提前耗期限，重试不续期）；合法IDR取消pending。手机队满重发当前CONFIG并请求sync frame；相同代不同CONFIG拒绝。停止/撤销/锁屏清队列，旧session不能复用授权。

## HID安全与Python API（UI合同）

AOA2 endpoint0请求54注册、56描述符、57报告、55注销；键盘ID1为8字节boot报告，鼠标ID2为6字节（buttons uint8、x/y little-endian uint16绝对0..32767、wheel signed int8）。最多6个非modifier键（usage4..231），modifier0..255；不支持任意Unicode。鼠标8按钮，wheel -127..127。UI按完整画面/有效rect映射，不能重复旋转。手机实际支持/IME行为未实测。

有效配对+streaming+共享有效+本次PC显式启用+手机STATUS/CONTROL_STATE许可+AOA2+协商cap才注册/发送HID。协议认证控制与硬件HID不共用密钥，但本机实现不能绕过门禁；拒绝任何其他session/设备复用。GUI失焦立即`release_inputs()`，持键期间每250ms `input_keepalive()`；2秒无keepalive自动零报告/注销、关闭控制。断开/STOP/撤销/错误/close均尽力发送零报告再注销；USB已拔时物理释放依靠设备断开，不宣称写入成功。

公开入口：`from ce_connection_v3.aoa import AoaSession,SessionOptions,DeviceSelector,enumerate_devices`；协议模型与QR从`ce_connection_v3.protocol`导出。

- `enumerate_devices()->tuple[DeviceInfo,...]`：显式用户动作才调用，不安装驱动。
- `DeviceSelector(vid:int,pid:int,bus:int,ports:tuple[int,...])`：唯一物理路径；拒绝无拓扑。
- `SessionOptions(certificate:Path,private_key:Path,selector:DeviceSelector)`；`AoaSession(options)`。
- `start()->PairingInfo(channel_id,certificate_sha256,token repr隐藏,expires_in_seconds=120)`：返回当前QR资料，worker切换/握手；`renew_pairing()`未认证时刷新；`state`只读。
- `request_start(max_size=1920,max_fps=60,bit_rate=8000000)`；`request_stop()`；`close(timeout=3)`；`drain_events()`<=128；`take_video()->EncodedVideo|None`（非阻塞，唯一后台消费者）。视频模型字段与v2相同，均frozen。
- `set_control_enabled(bool)`；`keyboard_report(modifiers:int,keys:tuple[int,...])`；`mouse_report(x:int,y:int,buttons=0,wheel=0)`；`release_inputs()`；`input_keepalive()`。UI入有界命令队列，只有worker访问USB/TLS，满队列fail closed；命令返回不等手机已处理。
- `metrics_snapshot()`固定数值结构延用v2性能合同，仅观测不优化；event kind=`paired/status/video_config/error/stopped/control`，metadata固定码/数值。USB本地错误用`usb_unavailable/usb_ambiguous/usb_topology/usb_permission/usb_disconnected/usb_descriptor/usb_timeout/tls/auth/version/...`，不打印异常或设备用户文本。`control`只含enabled bool/reason固定枚举。

控制关闭幂等：空闲重复release/remote false/STATUS false不回发CONTROL_SET(false)，只在真实已请求/授权/注册输入状态向关闭转换时通知；等待用户grant时普通STATUS false不取消未完成启用意图，真正共享撤销/CONTROL_STATE false仍撤销。输入队列里的启用可取消，不存在隐式恢复。stopped.metadata.resources_released仅表示PC核心本地清理结果，新增peer_resources_released bool只在预期stopping阶段收到手机STOPPED且resources_released严格true时置true；缺失/false报bad_frame，非预期STOPPED报bad_state。不能把本地关闭当手机已确认释放；UI/Decoder清理仍由UI负责人管理。

依赖声明PyUSB1.3.1、cryptography51.0.1及沿用v2 UI声明PySide6-Essentials6.12.1/PyAV19.0.2/segno1.6.6；libusb需项目本地合法分发DLL并另审版本/许可证/驱动。本轮不安装，未来只能v3/.venv隔离，不用root v2.venv安装v3依赖。核心不依赖v2运行时，复用逻辑以隔离源码副本实现，v2不变。当前合同为并行开发基线，不代表编译/运行/QA通过，跨端黄金报文与实机均未执行。
