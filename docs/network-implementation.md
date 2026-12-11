# v2.0-M1 Windows网络后端交付（最新：2026-12-10）

## 最新：1920/60/8M性能观测合同与候选

用户实际确认上一轮断流修复、延迟降低，来源为用户实测；1920/60/8M性能尚未验收。本地e6146df祖先a3052de包含已通过修复，本轮保留。现有request_start参数范围已支持目标，不改wire/队列/超时。新增`NetworkSession.metrics_snapshot()->NetworkMetrics`，固定不可变非负整数快照，UI每秒delta，字段与精确口径见[v2-performance-plan.md](v2-performance-plan.md)；AU吞吐不等物理带宽、accepted不等解码/显示、不推算跨钟延迟。无逐帧事件/日志或secret。

开发网络全套44通过、0跳过、44.924秒；transport24通过、32.791秒。候选冻结：session.py `8E6B68C9CC02848FA212295782CA39A0B7EF3A2E44D7B82202DA57CF6615E96B`；network/__init__.py `1FA5DBD1D4272BC94E467D87D6E24C8027B9D8FE320258394CA1A29107964E6F`；test_network_transport.py `D5A3D71F73E27EDE552B709575366C83845614639DF7A4F70AA2E4374DA71507`。待独立QA，不称实机60fps通过；无设备/系统设置/依赖/UI/Android改动，不提交。下方41项及hash为前批历史。

## 最新：IDR恢复计时局部修复候选（开发41项通过，待独立QA）

本轮PC实机`idr_deadline/configs=1/received=371/accepted=53`且心跳正常，结合冻结源码调用点可确定首次IDR成功后发生PC网络队满/背压恢复；不是read_deadline/inbound_idle，也不能据此确定IDR迟到原因。详见[v2-idr-recovery-fix.md](v2-idr-recovery-fix.md)。

已复现并最小修复：限频抑制尚未发送的REQUEST_KEYFRAME原先提前消耗2秒窗口；现保存单个pending reason，在实际首请求sendall成功后启动原2秒期限，重试/P帧/心跳不续期，合法IDR取消pending/deadline，新连接重置。无公开API/wire/UI枚举变更，3AU/8MiB及安全门禁不变，没有增大超时。

最终网络全套**41通过、0跳过、44.091秒、exit0**（transport21项，新增3项真实TLS恢复测试）。同一最终回归在内存加载已核哈希旧生产实现时失败，并单独核对诊断确为idr_deadline/configs1/accepted4，合法P帧/心跳未中断；新实现收到实际请求后1.5秒给IDR可恢复。负例证明无IDR时仍约2秒失败，重试不续期；早到IDR取消限频pending。首轮测试负例因关闭瞬间测试端继续写而遇SSLEOFError，已停止临近预期关闭时继续产测试数据修正夹具，最终全套通过，未为测试放宽产品行为。

冻结：`session.py` SHA256 `F16A3C13A079E361196C0EEAD4A70CC493BAB9CF0144CFEAB812F7F819EA6D0B`；`test_network_transport.py` `3D8FCDAA054290EB657AACAAD36BEA5FEBA766F70FB328E0AC1D7A03115ECD99`。仅开发自测，不代表QA/实机断流修复通过；本次未触设备、UI/Android、v1、依赖或系统设置，不提交。经理需协调QA重新加载候选，旧窗口不热更新。以下18/26/35项及旧hash为历史，不是本轮待交数量。

最新timeout协作见v2-timeout-investigation.md：真实TLS单帧后正常心跳超过6秒保持streaming；不回应则准确inbound_idle（非初始IDR）；PING0/1原值回显。transport18项通过，阈值和wire不变。新增诊断含固定心跳收发计数、半包字节数、距完整消息毫秒，均无secret/帧正文。最新session/test冻结hash以该调查文档顶部为准，下方35项/旧hash仅为前批历史。实际手机根因仍未确认，不能拿模拟重现代替实机归因。

## 2026-12-10 首帧后断连诊断候选（待QA，不是根因修复）

用户已确认真实扫码连接后一度看到实际画面，随后断连，且高延迟/模糊；不能继续定性为“从未有首帧”，也不能用旧v1线缆问题解释v2。接管时docs/qa-v2-no-frame-2026-12-10.md尚未落盘（最后核对仍不存在），因此没有实际运行错误日志支持归因。开发未操作ADB、手机或现存窗口，未改UI/Android。

确认的代码诊断缺口：session收到手机ERROR(type14)原先直接return，finally统一reason=network，丢失对端固定code；STOP原因同样被统一覆盖。本候选保留合法peer ERROR code/fatal/origin及STOP原因，区分本地校验和socket异常，并在error/stopped事件加固定元数据：phase、last_message_type、configs、frames_received、frames_accepted、failure_point。无secret、pin、帧正文或异常堆栈。frames_accepted仅表示进入有界编码帧队列，不等于UI已解码/显示。

failure_point可区分auth_deadline/read_deadline/inbound_idle/idr_deadline/peer_eof/remote_error/config_state/config_same_generation_changed/video_state/frame_flags/idr_flag_mismatch/pts_regression。不改变wire，不放宽SPS/PPS/尺寸/PTS/代际校验、IDR2秒/心跳6秒等超时，也不乱调视频参数来遮挡断连。实际哪一项触发仍须新运行日志，不能由通用手机提示推定协议非法。

35项网络开发自测通过（17.160s，包含扫码5项），新增真实loopback手机codec ERROR保留、locked STOP保留、原2秒IDR截止分类、PTS倒退固定定位及secret不进入诊断。首轮transport14项也通过；外层命令当时因未落盘QA文档Get-Content而退出1，不是该14项测试失败，最终整组命令退出0。

冻结候选：session.py SHA256 `72DBED876F96C997C3FDEC59FDD48040070F3E7C569359FC703EFA8D47AA4582`；test_network_transport.py `36EF0A06AC0152C434BE03814D4C025B4B4154582B30AE6A97EF6C660C7CF7C0`。只改network及其测试，旧v1备用不动。已有运行窗口不会热加载此代码，需总管/QA在保存当前证据后安排受控重新加载，不能把旧窗口当候选复测。诊断事件需由QA/后续UI收集脱敏metadata；本轮没有修改其持久化或用户文案。等待独立QA及实际日志再做根因修复，不提交推送。

> **当前交QA的是最终26项候选：开发自测26通过、0跳过、21.683s，四个产品/测试文件已冻结；以下20/18项均为历史批次，不是当前交付不足或等待补测。** 独立QA尚未给本候选验收结论，开发不再修改或重复测试。v1原入口已恢复成功并保留备用。

## 2026-12-10 W01–W03修复候选（待独立QA）

保留并完成暂停时的部分改动，只修network及新增test_network_regressions.py，没有改UI/Android、v1代码或原包，没有手机/防火墙操作。**26项网络开发自测通过、0跳过、21.683s**；此结果不是独立QA或安全验收通过。命令与本文件下方相同，仍只loopback和.runtime临时测试身份。

| QA项 | 实现及回归 | 当前状态 |
|---|---|---|
| W01 P1 | 已有目录只检查、不改ACL；额外Allow主体（含Everyone）或不安全owner/NULL DACL/重解析点即拒绝。新建专属目录先用.NET设置仅当前用户+SYSTEM ACL，核对实际目录权限后才生成；生成后/复用时核对每个身份文件。监听入口也验证证书/私钥，不能绕过ensure_identity | 真实Windows ACL新/已有正负例通过，待QA独立复测 |
| W02 P2 | JSON递归拒绝所有非finite float，含未知字段/数组中1e999或-1e999；有限1e100仍接受 | 新负例与原严格JSON/黄金报文通过，待QA |
| W03 P2 | SSL对象在do_handshake前以锁保护发布；close拿到真实SSL socket并shutdown/close，握手可中断；accept后若已退出及时关闭raw | 客户端不主动关闭的半握手连做3次均首次close回收；即时close及错误TLS握手亦无活worker，待QA |

暂停时的3项回归错误来自Windows PowerShell的Set-Acl模块加载失败，已改成.NET File/Directory ACL API，不跳过权限检查、未依赖PowerShell模块自动加载。现有不安全目录/文件会**安全拒绝**而非擅自删除ACE或大范围修改用户目录；回归同时核对拒绝前后ACL文本完全不变。需要迁移旧身份时由用户/总管审查后使用新的独立目录，不能自动复制不安全私钥然后宣称安全。

新增测试实际覆盖Windows ACL（本机未skip）、未知JSON溢出和三种真实loopback握手关闭路径。原20项认证/视频队列/黄金报文自测亦通过。证书pin、Android生产客户端、真实USB/Qt端到端和手机授权仍不由这26项证明；M1仅投屏，无音频/无障碍反控实现，旧中文/拖动延期。原QA报告不改写，交总管安排独立QA。

以下12-09“已有目录ACL仍可额外授权”的限制属于修复前历史；当前实现拒绝这些不安全输入，不能再沿用原成功返回行为。

### QA准备：新专属安全身份目录（示例未执行）

以下仅为QA按需准备的示例，不启动监听、不触碰手机。项目根目录运行Python，先确保.runtime存在，再选择**新的专属子目录**；不要直接把.runtime或已有共享目录作为身份目录：

```python
from pathlib import Path
from uuid import uuid4
from ce_connection.network import ensure_identity

Path('.runtime').mkdir(exist_ok=True)
directory = Path('.runtime') / ('qa-network-identity-' + uuid4().hex)
cert, key, server_id = ensure_identity(directory)
# 同一安全目录后续可复用：三项路径相同，不重新生成密钥
assert ensure_identity(directory) == (cert, key, server_id)
```

ensure_identity会先保护并验证新目录、再写身份并验证实际文件ACL；QA可仅检查ACL元数据和文件存在，不输出private.key正文。若任意已有目录或文件含Everyone/其他额外Allow授权，必须拒绝，**不能为让测试通过跳过校验、自动放宽ACL或复制旧不安全私钥**。旧目录留存不覆盖；不安全身份是否废弃/更换由总管安排，新身份指纹变化需重新确认，不能假装仍为旧身份。QA产生的临时目录与证书均置于忽略范围，不提交Git。

冻结文件SHA256（最终候选）：

| 文件 | SHA256 |
|---|---|
| network/certificates.py | 10394E791A0C69F993ADC8B32B848B29B03AC74D61780068DB9C5D78EEC638FC |
| network/wire.py | 93BB79648AD9B2B0608E76BCF40668CAE0993CE8D3452CF01AA56BC60386966F |
| network/session.py | E4EFD042E3A204AD0ABCFB6E5375A5EB5B9386B51A2418AFBCFFB6C581B65C81 |
| tests/test_network_regressions.py | DF1BF8604C15D825E1C3E8FA7A7D3246DD03B8744A9086C6F58478A2D8839845 |

总管已批准D1的M1 wire作为实现基线；协议入口docs/protocol-v2.md，黄金报文docs/protocol-v2-golden.json。不是等候冻结的计划，当前已有可运行标准库TLS后端。Android/UI各自在自己范围接入，wire变更先协调，不改旧core/UI或Android。M2、音频、旧中文和拖动专项均排除。

## 已实现与API

network/wire.py：24字节大端头、严格序号/方向/代际/限长、严格UTF8 JSON及重复key/NaN/深度/数组/字符串校验，Annex-B NAL类型校验。network/session.py：指定IPv4监听、TLS1.2以上、关ticket/压缩、一次性配对、只投屏START/STATUS、H264配置/尺寸/代际、IDR等待、3AU/8MiB队列、超时/心跳/有界关闭。只运行一个TLS会话worker，监听backlog为2，串行认证，不能让第二个会话争用已认证连接；尚未验证恶意连接压力下公平性。

导入 `from ce_connection.network import ListenOptions, NetworkSession, ensure_identity, NetworkError, VideoConfig, EncodedVideo`。VideoConfig/EncodedVideo不可变字段已在protocol-v2 PythonAPI节明确，UI经take_video()拿编码数据再交解码器，不能把返回值当已解码图像。drain_events()最多128条，126普通队列＋两个保留status/stopped槽；frame不塞事件。两方法不等待网络I/O。close最大3秒，超时明确NetworkError；request_stop是非阻塞标志，START使用8项有界命令队列。网络线程不调用Qt。状态是listening/paired/awaiting_projection/streaming/stopping/stopped，手机STATUS附原始权限状态，不能以PC按钮推断权限。

接口示例（启动真实指定接口会监听，未经协调不要在共享设备时执行；loopback只用于本机验证）：

```python
from pathlib import Path
from ce_connection.network import ensure_identity, ListenOptions, NetworkSession
cert, key, identity = ensure_identity(Path('.runtime/network-identity'))
session = NetworkSession(ListenOptions('127.0.0.1', cert, key, 27184))
pairing = session.start_listening()
# UI专门展示pairing.address/port/certificate_sha256/token，不记日志；token的repr隐藏
# paired事件后：session.request_start()
# 定时：session.drain_events(); video = session.take_video()
# 停止：session.request_stop(); 最终session.close()
```

START与证书生成应在UI后台运行，调用者捕获NetworkError、OSError及证书配置错误；不自动调整防火墙/路由。每次重新配对须显式renew_pairing，不能沿用已消费token。身份server-id和证书同目录持久；重连每次session_id新建。

## 证书依赖与权限

项目.venv已安装cryptography **51.0.1**（cffi2.1.1、pycparser3.12）；提给UI统一固定cryptography版本，当前未改root依赖。证书生成用P256自签名，365天有效期，既有身份不覆盖，部分文件存在则拒绝。文件为server.pem/private.key/server-id，仅放忽略目录.runtime/network-identity，不输出私钥。Windows生成前icacls收紧目录继承，只授当前用户SID与SYSTEM；没有管理员/系统网络变更。**现有目录可能已含显式额外ACL，独立QA必须核查实际私钥读权限；不可据调用icacls就宣称所有目录都安全。** 建议使用全新专属目录。

传输使用stdlib ssl；Android必须在发送token前核对用户输入的完整证书DER SHA256并检查X509有效期，不能网络自动学习pin。Windows后端不能替客户端证明pin已核对。模拟客户端测试因使用自签名，通过测试专用CERT_NONE获取证书后立即显式pin比较，不能把该配置复制成不核对pin的生产TrustManager。证书生成功能不等于完整密钥生命周期/权限验收。

## 开发验证与限制

最终补充复测：**20项通过，0.419s**，新增读取已发布黄金文件逐字节比对、队列溢出后清掉依赖P帧并等待IDR的负例。未继续扩展到设备或真实USB接口。此前18项为首批记录，不是最终总数。

执行环境：项目.venv Python3.12.10。命令：`$env:PYTHONPATH='D:\CE-Connection\src'; .venv/Scripts/python.exe -m unittest discover -s tests -p 'test_network*.py' -v`。首批18项通过：真实loopback TLS、显式pin比较、分片hello、token错误及一次性基础、认证前media拒绝、M1 control拒绝、真实配置/IDR传递/STOP、事件容量/保留、证书身份持久、严格头/JSON负例。H264样例为结构性NAL测试数据，不是可解码画面；不能算真实视频或USB互通。

生成黄金文件包含准确packet_hex及明文字段（全为固定无敏感样例），Android可对照构造报文；极简JSON向量仅校验envelope，不满足HELLO schema。独立QA须补齐：证书X509/ACL/错误pin客户端路径、读取慢速/半关闭/总超时、真实高码率背压恢复、旋转连续代际、STOP撤销资源、恶意连接洪泛。现实现不是安全审计通过或性能验收。真实USB、Android编译/互通、Qt解码接入、授权/撤销/锁屏与持续稳定性仍未测。

已知跨端注意：等待关键帧时2秒截止，不可只发CONFIG而长时间不给IDR；同代际CONFIG仅能重复相同内容，变化必须generation+1；手机STATUS projection_granted必须先到，再发CONFIG/FRAME；PC开启只投屏不会假授予手机权限。撤销时PC清队列并停止连接。帧队列溢出后停止接收依赖旧P帧，要求IDR恢复；发送端仍须实现自己的队列限额和CONFIG重发，Windows实现不能替代手机端。

未操作手机、ADB或scrcpy，未改系统网络、旧core/UI/root依赖，未提交推送。开发自测不等于QA或最终验收。
