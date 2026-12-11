# 无开发者选项的Android→Windows USB替代路线：有限审查

> 当前结论以末尾2026-12-11增量为准：用户已明确仅指Android Open Accessory协议，没有指定第三方项目；下方ScreenMirror只保留为此前经理提供的研究示例。1920/60优化暂停，未提交候选保留，不改当前成功配置。

2026-12-10；仅资料/有限源码审查，未运行第三方代码、下载二进制、安装APK/驱动、探测手机或改变v1/v2。目标为不Root、不开发者选项、不USB调试，后续鼠键反控。

## 结论

**AOA数据通道+自有MediaProjection APK在官方机制上可行，值得作为独立原型候选；当前不能以第三方ScreenMirror证明本机即插即用或完整反控可用。** Windows驱动绑定是比现有USB网卡路线更明显的新成本。优先保留v1备用与v2成果，不替换现有成功路径。

AOA不是USB网卡：PC作为USB host，手机进入accessory模式，由bulk端点与APK传数据；不要求ADB接口。官方列出纯accessory PID 0x2D00与可选ADB的0x2D01，后者才要求USB调试。AOAv2 HID可通过endpoint0注册鼠标/键盘并发送输入，与bulk视频是不同机制；HID不是采屏权限，也不保证中文文本/绝对坐标映射。支持程度须GET_PROTOCOL及目标机验证。[AOSP AOA2](https://source.android.com/docs/core/interaction/accessories/aoa2)

Android公开UsbAccessory API要求用户允许配件访问，设备不保证全支持；APK用UsbManager.openAccessory取得fd传输。画面仍由MediaProjection用户授权采集，Android14的每次session授权/令牌限制不可绕过；关闭开发者选项不等于没有共享授权。[USB accessory官方说明](https://developer.android.com/develop/connectivity/usb/accessory)、[MediaProjection官方说明](https://developer.android.com/media/grow/media-projection)

## ScreenMirror有限源码证据

审阅2026-12-10公开master文本，未能锁commit：GitHub API限流、git ls-remote连接失败；以下为移动分支链接，必须在任何后续采用前固定commit。不是完整依赖/安全审计。

- [README](https://github.com/balaji-premkumar/screenmirror)明确pre-release、未广泛验证硬件；宣称AOA无ADB。它使用自有APK+MediaProjection/MediaCodec(HEVC)，不是无App抓屏。现阶段不把其宣称当本机成功证据。
- [Cargo.toml](https://github.com/balaji-premkumar/screenmirror/blob/master/desktopApp/mirror_backend/Cargo.toml)实读依赖`rusb=0.9`、ffmpeg-next8.1；[receiver.rs](https://github.com/balaji-premkumar/screenmirror/blob/master/desktopApp/mirror_backend/src/pipeline/receiver.rs)实读AOA vendor握手、claim_interface(0)、bulk管道及关键帧请求，支持它确实采用AOA而非仅README换名。未证明整个仓库无任何ADB开发工具；更未测试调试关闭运行。
- [windows.rs](https://github.com/balaji-premkumar/screenmirror/blob/master/desktopApp/mirror_backend/src/platform/windows.rs)实读优先检测可打开接口，然后提权运行捆绑wdi-simple/libwdi；否则生成INF并pnputil安装。代码说明涉及手机原USB模式及切换后的accessory VID/PID，不仅复制libusb DLL；[wdi.rs](https://github.com/balaji-premkumar/screenmirror/blob/master/desktopApp/mirror_backend/src/platform/wdi.rs)Target有VID/PID及可选interface，None表示整个设备。因此不能自动执行或承诺对MTP/RNDIS无影响，需单独审核确切接口、签名/提权及恢复步骤。
- [AndroidManifest](https://github.com/balaji-premkumar/screenmirror/blob/master/mobileApp/android/app/src/main/AndroidManifest.xml)实读必需usb.accessory、USB_ACCESSORY_ATTACHED、MediaProjection前台服务，也声明音频/网络权限。声明INTERNET不等于已证联网/泄露；需要后续运行与调用点审计。README调试签名及构建配套限制意味着不能当正式可信发行包分发。
- [架构说明](https://github.com/balaji-premkumar/screenmirror/blob/master/docs/ARCHITECTURE.md)是采集→USB→播放/OBS。此次所审文件没有确认AOA HID注册/输入事件通路，**不宣称该项目已经可反控**；官方AOA HID可作为我们后续独立实现选项，须按键释放/焦点/撤销等验收。

## Windows与授权安全边界

libusb Windows需要受支持驱动绑定，常见WinUSB/libusbK；Zadig是安装此类绑定的工具，不是AOA本身、不是本项目必选，更不代表免管理员。[libusb官方Windows文档](https://github.com/libusb/libusb/wiki/Windows)

WinUSB是Windows内置驱动，但自动匹配取决于设备描述符；无法保证任意手机自动绑定。自定义INF/接口GUID、签名与管理员分发是实际工程成本，不能称“只装App即可”。[Microsoft WinUSB安装说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/winusb-installation)

USB物理连接不等于主机身份认证；manufacturer/model匹配不是密码学身份。所审文件未建立与现有TLS pin+一次token等价的认证证据，不能断言它安全等价或完全无认证。自有AOA原型须明确主机确认、共享停止/拔线释放、控制默认关闭/主动开启、拒绝未知协议/超长包，不能自动静默注册可注入HID。音频不纳入本项目MVP。

## 原型门槛与替代边界（尚未执行）

1. 固定源码commit/许可证及Windows具体驱动安装和回滚方案；先决定是否接受新增管理员驱动前提，未决定不触设备。
2. 专门授权的目标机验证：开发者选项/调试关闭，Accessory许可+屏幕共享后实际视频、持续吞吐、拔线/停止清理；驱动前后MTP/RNDIS功能与恢复独立核对。AOA不能凭协议支持推定NE2210成功。
3. 视频成功后再独立评估AOA2 HID鼠键或已授权Accessibility路径；成功标准是实际手势/按键与可靠释放，不以HID枚举成功代替反控验收，中文不作自动承诺。

与v2可复用MediaProjection/MediaCodec、尺寸/GOP/framing/解码和权限生命周期知识；要重做USB传输/设备发现、Windows驱动分发、身份绑定及控制后端。AOA不能自动修复编码/解码瓶颈；换通道不是既有延迟根因结论。此阶段仅建议候选研究，不推进替换/安装。

## 2026-12-11 官方机制复核与当前路线比较

用户已实际确认v2断流修复、延迟降低；这是用户实测结论，不是新一轮自动QA或关闭调试的独立验收。AOA研究不撤销这一成功基线；当前1920/60性能优化暂停，产品/测试/重载/设备动作均不推进。没有指定外部项目，更没有批准采用ScreenMirror。

官方复核：AOA1明确连接配件不要求USB调试；初始厂商VID/PID下GET_PROTOCOL→标识字符串→START，切换后重新枚举、打开accessory bulk端点。PC要先有能力访问初始接口，不能只准备切换后的驱动。bulk提供字节通道，不提供截图API。[AOSP AOA1](https://source.android.com/docs/core/interaction/accessories/aoa)

Android仍需App通过UsbAccessory许可取得fd；视频继续MediaProjection/MediaCodec与屏幕共享授权，不因AOA而免授权。AOA HID是独立输入机制，不授予读取画面权限。[Android UsbAccessory](https://developer.android.com/develop/connectivity/usb/accessory)、[AOSP AOA2](https://source.android.com/docs/core/interaction/accessories/aoa2)

与本地v1版本一致的scrcpy **v5.0.1** [doc/otg.md](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/otg.md)明确：OTG用AOA模拟鼠键，可不使用ADB/USB调试，但该模式禁用video/audio。它证明免调试输入机制存在，不证明scrcpy能免调试同时投屏。HID模拟物理键盘，不是任意Unicode文本注入；中文输入依赖手机IME/布局与输入方式，不能据HID支持承诺中文成功。此前UHID/中文实测也不能外推AOA表现。本轮只核官方协议与OTG文档，不继续泛搜或运行scrcpy。

| 项目 | 当前MediaProjection+RNDIS+TLS | 候选MediaProjection+AOA bulk |
|---|---|---|
| Root/开发者选项/USB调试 | 运行架构不依赖；安装/QA曾使用ADB须与运行条件分开 | 官方协议不要求；目标机关闭调试仍需单独实测 |
| 手机App/抓屏授权 | 自有APK、用户屏幕共享许可 | 同样保留，另需accessory访问许可 |
| USB连接体验 | 用户开启USB网络共享；当前UI选择USB网卡地址，QR封装IP/port/pin/token，已避免手机手抄 | 可免网络共享/IP配置/网络防火墙路径；仍有USB设备选择、配件授权、主机身份确认，非无确认连接 |
| Windows适配 | 本机RNDIS已可用，现有成功路径保留 | 需核初始接口与切换后VID/PID/复合接口的可访问性，重枚举后重新打开；不能保证系统自动绑定 |
| 反控 | 当前M1仅投屏；后续Accessibility等另做权限/功能验证 | AOA2 HID可作为鼠键候选，不是bulk自动附赠反控，也不等于任意文本/触控能力 |
| 性能 | 断流/GUI门控局部问题已修；60fps优化暂停 | 去掉IP层不保证更快，1920/60无保证；编码、解码、GUI或恢复缺陷不会自动消失 |
| 复用/重做 | 现有TLS认证、采集/解码/状态与停止路径 | 可复用采集/解码与有界framing思路；重做USB发现/传输/撤销，认证需适配字节通道，不能静默丢掉现有身份安全目标 |

Windows内置WinUSB不等于任何接口自动可用。Microsoft说明自动匹配依赖设备条件；否则涉及INF、接口GUID及签名分发。此工程必须逐接口确认，保留原驱动绑定/恢复计划，不能把整部手机随意改绑为WinUSB，也不能承诺MTP/RNDIS不受影响。[Microsoft WinUSB安装](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/winusb-installation)

### 阶段性原型与量化比较（提案，未实施）

以下为单工程师有效工作量粗估（1人日约6–8小时），不是排期承诺；假设只先支持当前Windows x64与一款已授权测试机、有现成构建环境。签名证书采购/审批、正式驱动分发、额外机型兼容及独立QA时间另算，失败需重新估计，不拿阶段总和当产品交付日。

| 阶段 | 粗估增量 | 进入下一阶段的判据 |
|---|---|---|
| P0：固定合同/初始与重枚举接口、驱动回滚设计 | 0.5–1人日 | 明确精确接口/支持协议/授权与原绑定恢复；若用户不接受所需驱动影响则停止，不动稳定路线 |
| P1：bulk双向合成数据及生命周期原型 | 1–3人日 | 单次授权后10次连接/断开均能释放；同一16MiB固定测试数据往返校验全部一致，记总时长/有效Mbps/超时；不读用户文件。驱动操作另经经理安排授权 |
| P2：复用采集编码/解码接AOA并保留认证/撤销 | 3–6人日 | 与稳定RNDIS档同分辨率/帧率/码率和固定非敏感动态页，各连续10分钟；分别记录接收/解码/显示fps、背压/IDR/断连，正常停止/拔线无残留。不得拿更低参数或仅首帧判成功 |
| P3：独立HID鼠键原型 | 2–4人日 | 明确用户开启控制；固定100次点击/键按抬及10次窗口失焦/拔线，释放全部配对、无粘键；IME文字另列能力，不以中文失败阻断基础键鼠判定也不声称中文通过 |

量化决策先看体验收益（免网络共享/IP选择）与驱动代价，再看同参数性能差值；以上10分钟/次数是原型建议门槛，不是已跑数据或正式可靠性承诺。端到端延迟可在用户同意的非敏感固定动作下用同一外部计时/录像方法对比；不相减手机PTS与PC时钟。吞吐原型只能说明通道能力，不能代替实际视频/反控验证。

推荐保留稳定v2与v1备用，先评审P0的Windows兼容/回滚成本，再决定是否授权隔离原型；主价值是连接流程和HID候选，不是自动提帧。当前仅追加本方案文档，未编写原型、未安装驱动、未操作手机/ADB/窗口、未构建或测试、未提交推送。
