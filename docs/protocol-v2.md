# 无ADB会话协议 v2.0-M1 — 实现基线

2026-12-09 总管批准D1的M1只投屏wire字段、24字节头、限长、TLS pin+一次性token、代际及超时作为 **v2.0-M1实现基线**，现可按此接入，不再等待草案冻结。M2仍排除。黄金报文见protocol-v2-golden.json，尚须Android互通与独立QA，不以基线批准代替验证。后续wire变更先提案，不擅改。本基线与旧ADB接口v1并存，不修改core/UI；中文与旧scrcpy越界拖动仍延期。

## 连接及身份边界

手机APK主动连接Windows用户选定的USB网卡IPv4地址和端口（建议固定默认27184，可配置1024–65535）。监听只绑定明确本地单播地址，拒绝0.0.0.0/广播/组播，不自动改网络共享、路由、防火墙。不把网卡地址、ADB serial或用户可编辑设备名当身份。生产不得自动回退明文；M0本机loopback仅供单测，M1需真实USB网卡。无云、无自动广播、无音频。

Windows生成独立持久server_id（UUID）和本机私钥/证书；手机app_instance_id为安装实例UUID，仅作显示标识，不代表经认证的硬件身份。每次连接使用随机session_id（UUID），仅成功配对后有效，重连必须新配对。本版单监听、单认证会话，不接入第二台控制端。

TLS最低1.2，优先1.3；禁TLS压缩、0-RTT和应用会话恢复。Windows私钥只本机保存，不写日志或Git。使用自签名服务器证书；UI显示完整DER证书SHA256指纹及一次性token。Android用户通过可信本机显示/手工输入确认指纹，**在发送token/屏幕数据前**严格比对服务端证书，校验证书有效期；不得“信任所有证书”、自动信任首次网络返回的指纹或失败后跳过校验。此方案以已核对的证书pin绑定服务器身份，不依赖动态USB IP的公网DNS证书；更换证书需重新核对。证书轮换和私钥存储实现经单独安全评审。

一次性配对token建议128位随机值，Base32大写无padding（26字符，可展示分组，线上不含分隔符），120秒有效。token仅在TLS保护下发送、不落日志、不得放进命令行；校验成功原子消费，竞争连接只有一个成功。每个监听实例同时仅一个待用token，累计5次错误后作废并要求电脑端用户重新生成；单连接一次AUTH、失败即关。最大2个待认证连接，TLS握手5秒、应用认证10秒，防止连接占满。token不等于TLS证书pin，两项都必须满足。

## 分帧与严格解析

单条TLS字节流承载双向报文。网络可能任意拆分/合并，必须read-exact，不假定一次read一帧。24字节固定头，大端：

| 偏移/长度 | 字段 | 约束 |
|---|---|---|
| 0/4 | magic | ASCII `CEV2` |
| 4/1 | envelope_major | 2；不支持直接关闭 |
| 5/1 | type | 下表；未知必需消息关闭 |
| 6/2 | flags | D1必须0，非0拒绝 |
| 8/4 | generation | 流代际；非视频/控制消息必须0 |
| 12/8 | sequence | 每方向从0逐报文+1，不重置/不复用，溢出关闭 |
| 20/4 | payload_length | 先验证上限和状态，再分配内存 |

JSON为严格UTF-8 object，不含BOM/重复key/NaN/Infinity；JSON单包最多16384字节、嵌套最多8层、字符串默认最多256字符，所有整数按文档范围检查（bool不能充当int）。协议标识统一snake_case；UUID使用带横线小写标准形式。未定义key忽略但计入长度/深度限制；版本、type、枚举不认识时不得猜测。VERSION不匹配只发固定错误码后关闭，不回显输入。视频帧payload最多4194304字节；连接一次只接收一个有界payload，读超限头立即断开，不尝试吞完垃圾包。

| type | 方向 | 格式/作用 |
|---|---|---|
| 1 CLIENT_HELLO | 手机→PC | JSON，TLS后首包sequence=0 |
| 2 SERVER_HELLO | PC→手机 | JSON，首回应sequence=0 |
| 3 AUTH | 手机→PC | JSON，单次token |
| 4 AUTH_OK | PC→手机 | JSON，建立会话 |
| 5 STATUS | 双向 | JSON，状态/能力更新 |
| 6 START | PC→手机 | JSON，选择只投屏参数；手机仍需采集授权 |
| 7 VIDEO_CONFIG | 手机→PC | JSON，递增generation，新解码配置 |
| 8 VIDEO_FRAME | 手机→PC | 二进制，完整H264 access unit |
| 9 REQUEST_KEYFRAME | PC→手机 | JSON，要求当前代际IDR |
| 10 PING / 11 PONG | 双向 | JSON，心跳关联 |
| 12 STOP | 双向 | JSON，停止会话 |
| 13 STOPPED | 双向 | JSON，资源释放确认 |
| 14 ERROR | 双向 | JSON，固定code及fatal |
| 15 CONTROL / 16 CONTROL_RESULT | PC→手机 / 手机→PC | JSON，M2可选；M1不得启用 |

## 消息字段：Android与Python共享定义

以下字段除标注optional外全部必需；所有数组最多16项。v2.0只支持一种H264格式与全屏共享；不支持的能力明确拒绝，不静默降级安全要求。

```text
CLIENT_HELLO {versions:["2.0"], app_version:string,
              app_instance_id:uuid, codecs:["h264_annexb"],
              control_capabilities:[], audio:false}
SERVER_HELLO {version:"2.0", server_id:uuid, auth_method:"one_time_token",
              max_json_bytes:16384, max_video_bytes:4194304, heartbeat_ms:2000}
AUTH {token:string(26), app_instance_id:uuid}
AUTH_OK {session_id:uuid, mode:"view_only", control_capabilities:[]}
STATUS {session_id:uuid, state:STATE, projection_granted:bool,
        accessibility_enabled:bool, user_control_enabled:bool,
        control_capabilities:[CAP], reason:REASON}
START {session_id:uuid, codec:"h264_annexb", max_size:int[256,1920],
       max_fps:int[1,60], bit_rate:int[100000,20000000], audio:false,
       capture_mode:"full_display", requested_controls:[]}
VIDEO_CONFIG {session_id:uuid, codec:"h264_annexb", width:int[1,4096],
              height:int[1,4096], display_width:int[1,8192],
              display_height:int[1,8192], rotation:int(0|90|180|270),
              content_rect:{x:int>=0,y:int>=0,width:int>0,height:int>0},
              csd_base64:string<=8192, timebase:"microseconds"}
REQUEST_KEYFRAME {session_id:uuid, reason:"startup"|"backpressure"|"decode_error"}
PING/PONG {session_id:uuid, ping_id:uint32}  # PONG回显id，不能假设两端时钟同步
STOP {session_id:uuid, reason:"user"|"projection_revoked"|"locked"|"network"|"error"}
STOPPED {session_id:uuid, reason:同STOP, resources_released:bool}
ERROR {code:ERROR_CODE, fatal:bool}  # 不传正文/令牌/堆栈
```

STATE=`paired|awaiting_projection|starting|streaming|stopping|stopped`；REASON=`none|user|permission_denied|projection_revoked|locked|accessibility_disabled|network|codec_error|unsupported`。ERROR_CODE=`version|auth|expired|busy|bad_frame|bad_state|limit|unsupported|codec|timeout|internal`。未认证错误无session_id；其他消息session_id与当前连接严格匹配。AUTH.app_instance_id必须与HELLO一致。PC不能自报手机projection_granted=true；这三个权限布尔量的权威来源是手机。M1的CAP数组恒空。

VIDEO_FRAME payload：前8字节uint64 presentation_time_us，其后1字节frame_flags（bit0=IDR，其余0），剩余为非空Annex-B完整access unit；payload上限含这9字节。编码器输出AVCC时必须在手机转换Annex-B；不跨消息拆AU。csd_base64解码为Annex-B SPS/PPS序列，总长度≤6144字节，必须包含SPS/PPS；无B帧为MVP配置目标，无法做到则能力拒绝/另评审，不按猜测重排。EOS不作为视频帧，使用STOP。PTS每代际非递减，解码失败不继续显示旧数据冒充新帧；AU标IDR仍需核实NAL类型，不能仅信flags。

## 屏幕尺寸、旋转、背压和恢复

首个generation=1，此后每次编码器/尺寸/旋转变化+1，不绕回；VIDEO_CONFIG先于本代际帧。content_rect在编码帧内且非空，表示全屏有效画面（排除编码对齐padding）；display_width/height为当前方向下输入坐标对应的全屏逻辑尺寸，rotation仅作元数据，PC不得重复旋转已正确朝向的图像。配置改变清空旧解码队列并等待新IDR；不把旧generation的帧/控制映射到新尺寸。MVP禁止单应用裁剪共享控制。

手机编码输出队列最多8MiB且最多3个AU，PC解码队列同限；单AU不能超过4MiB包限制。任一队列溢出时丢整个未送出的GOP尾部，进入等待IDR状态，发/触发REQUEST_KEYFRAME并重新发当前CONFIG；不能丢任意P帧后继续显示后续P帧。应用层丢帧不能撤销已进入TCP/TLS缓冲的字节；写阻塞2秒判会话失败并断开，不无限堆积或用不断重连掩盖性能问题。PC每代际请求关键帧最多每秒一次，2秒仍无可解码IDR报错并停止。参数调整/旋转期间同样遵守代际规则。

心跳间隔2秒；认证后两端发PING、必须回PONG，6秒无任意有效入站消息判死。报文头/体各自5秒完整读取上限（不因逐字节到达无限续期），写阻塞上限2秒。正常STOP优先于未发送视频队列，立即本地禁控、停产帧、清队列；对端收到STOP先禁控再释放，2秒内STOPPED，PC最多3秒等待后关闭连接。网络异常无需等ACK也释放资源。权限撤销、锁屏由手机本地先停采集和禁控，不依赖PC发STOP；Android13由App生命周期/锁屏监测落实，不能假定新版系统行为自动覆盖旧版。重连不恢复令牌、授权、控制、旧队列；重新配对/授权。

## M2控制能力（只定义边界，M1一律拒绝）

CAP候选=`tap|swipe|navigate`；文字/剪贴板、任意keycode、持续鼠标拖动、多指、自动发送与密码/授权弹窗操作均不在此版。未来需要另行提案，不借本方案恢复已延期专项。实际能力取双方支持、手机无障碍启用、用户本次允许控制的交集，必须先由手机STATUS更新；PC按钮状态不是权限凭据。

```text
CONTROL {session_id:uuid, command_id:uint32>=1, generation:uint32>=1,
         action:"tap"|"swipe"|"navigate", arguments:object}
tap.arguments {x:number[0,1), y:number[0,1)}
swipe.arguments {x1:number[0,1), y1:number[0,1), x2:number[0,1),
                 y2:number[0,1), duration_ms:int[100,1000]}
navigate.arguments {target:"back"|"home"}
CONTROL_RESULT {session_id:uuid, command_id:uint32,
                result:"completed"|"cancelled"|"rejected"|"unsupported",
                reason:"none"|"permission"|"stale_generation"|"busy"|"invalid"|"callback"}
```

每连接command_id严格递增，禁止重放/自动重试；PC控制队列最多1条待发，手机最多1条正在执行，超额busy。仅streaming且当前代际已CONFIG+IDR、手机仍有采集授权+无障碍+本次用户控制开关时才接受。tap/swipe坐标针对content_rect表示的完整显示，手机映射floor(x*display_width)，剔除PC窗口黑边；无尺寸一致性不能执行。navigate也需当前代际避免旧命令在新场景执行。控制5秒无结果即取消本地待处理状态，不重发；断开/撤销时取消并禁新命令，未完成不得补发。dispatchGesture完成/取消回调才上报结果；“发送成功”不等于执行完成。敏感界面和功能受系统限制，服务不自授予权限。

## Python公开API（2026-12-09实现补充）

NetworkError(Exception)为协议/状态错误；ListenOptions、PairingInfo、NetworkPeer、VideoConfig、EncodedVideo、NetworkEvent均frozen。VideoConfig字段：generation,width,height,display_width,display_height,rotation:int；content_rect:tuple[int,int,int,int]；csd:bytes；codec='h264_annexb'；timebase='microseconds'。EncodedVideo字段：generation,presentation_time_us:int；is_idr:bool；data:bytes；config:VideoConfig。NetworkEvent.metadata为只读Mapping，只有video_config事件含不可变config，不含视频帧或secret。126个普通事件＋最新status和stopped两个保留槽，共最多128条；后两种事件合并保留最新，不能被日志挤掉。帧仅经take_video()非阻塞获取。

证书使用ensure_identity(directory:Path)返回(certificate,private_key,server_id_file)三个Path；持久目录应置于项目忽略目录（推荐.runtime/network-identity）。Windows生成前收紧目录继承ACL，只授权当前用户SID和SYSTEM；已有目录显式ACL及实际私钥权限仍需独立QA核查。ListenOptions证书同目录必须存在server-id文件。测试允许port=0/127.0.0.1；生产需明确USB网卡地址与1024–65535端口。没有实际USB接口验证前不能标生产绑定已通过。

模块 `ce_connection.network`，标准库传输与协议层；证书生成、H264解码依赖另审。旧Device/MirrorSession保持原义。API不得从导入时启动线程/监听。

```python
@dataclass(frozen=True)
class ListenOptions:
    bind_address: str
    certificate: Path
    private_key: Path
    port: int = 27184
@dataclass(frozen=True)
class PairingInfo:
    address: str
    port: int
    certificate_sha256: str  # 64位小写hex
    token: str               # secret，repr必须隐藏，不记日志
    expires_in_seconds: int
@dataclass(frozen=True)
class NetworkPeer:
    app_instance_id: str
    session_id: str
    app_version: str
    remote_address: str
@dataclass(frozen=True)
class NetworkEvent:
    kind: str   # paired/status/video_config/frame/error/stopped
    peer: NetworkPeer | None
    metadata: dict  # 固定结构，不含secret；frame事件不在此携带巨大bytes
class NetworkSession:
    def __init__(self, options: ListenOptions): ...
    def start_listening(self) -> PairingInfo: ...  # 有界，仅绑定指定接口
    def renew_pairing(self) -> PairingInfo: ...   # 仅无有效会话时；旧token失效
    def request_start(self, max_size=1280, max_fps=30, bit_rate=4_000_000) -> None: ...
    def request_stop(self) -> None: ...           # 非阻塞请求
    def close(self, timeout=3.0) -> None: ...      # 有界释放监听/连接/线程
    def drain_events(self) -> list[NetworkEvent]: ...  # 非阻塞、有界队列
    def take_video(self) -> EncodedVideo | None: ...   # 非阻塞，附代际/PTS/IDR/AU
    @property
    def state(self) -> str: ...
```

上述NetworkSession已在network/session.py实现；事件kind没有frame，只有paired/status/video_config/error/stopped。生产UI需在后台调用监听/close，主线程用drain_events/take_video；库本身无Qt依赖。解码器接入与证书展示由UI工程师持有。

## 评审及互通门槛

M1基线已批准实现；Android工程师同步核实API可落地，QA独立验证拆包/超长/无效UTF8/重放/代际切换/超时/取消、证书权限与pin行为。SSL库可用不代表安全互通通过；M1只投屏，控制能力为空。
