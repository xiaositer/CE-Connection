# 无 Root、无 ADB 的 Android → Windows 投屏与反控方案

研究日期：2026-12-08。仅方案评估；未操作设备、窗口或共享 ADB，未安装 APK/驱动，未恢复延期专项。目标参考一加10 Pro NE2210 / Android13；该机无调试条件下的新链路尚未验证。用户描述的 Root 与 USB 调试开关关系不能据此确定系统原因，连接状态由独立QA另行报告。

## 建议与范围

**首选：自有手机 APK + MediaProjection/MediaCodec + USB 网络共享形成的局域网 + Windows 接收端。** 先证明只投屏，再以独立用户授权加有限反控。仍优先用 USB 数据线，但必须如实称为“USB 网卡上的 IP 传输”，不是 AOA 自定义 USB bulk 通道。屏幕数据只在配对的电脑与手机间传输，设计不依赖云、互联网或移动数据；目标机能否在无上网条件下维持共享和本机互通必须原型验证，不能从通用文档推断成功。

**备选：同一 APK 的采集/控制层 + AOA accessory 自定义 USB 通道。** 若不能接受 USB 网络共享再验证这一条。AOA 不要求 USB 调试，但设备必须支持，Windows 初始 USB 接口访问、切换后重新枚举及驱动绑定是主要风险。AOA HID 只能提供输入通道，不授予屏幕采集权限。没有 APK 或厂商另行提供的投屏能力时，这两种应用层方案都不能仅凭 USB 线抓屏。[AOA1 官方协议](https://source.android.com/docs/core/interaction/accessories/aoa)、[AOA2 官方协议](https://source.android.com/docs/core/interaction/accessories/aoa2)

| 通道 | 仅投屏 | 加有限反控 | 主要新增成本 |
|---|---|---|---|
| USB 网络共享/IP（首选原型） | APK用户授权采集，编码后socket发送 | 同通道传控制命令，手机用户启用Accessibility | APK、视频接收解码、配对、网络接口/防火墙处理 |
| AOA bulk自定义USB（备选） | 同样需要APK和屏幕采集授权 | 同样可用Accessibility；AOA HID另作输入实验 | Windows USB接口访问、AOA握手/重枚举、权限、分帧/流控及驱动分发 |
| 普通同局域网Wi-Fi（对照/兜底） | 复用首选的socket层 | 同上 | 不满足优先USB，环境抖动另测；不作为默认承诺 |

音频不在 MVP：不申请麦克风或音频采集权限，不实现播放音频捕获。AOA旧音频功能也不采用。

## 现有程序为什么不能直接关掉 ADB

项目 `list_devices()` 用 adb枚举与确认USB；`MirrorSession`启动官方scrcpy，后者用ADB部署/启动匹配版本的server并建立连接。现有文档和实测均沿这一链路；Root不是现有核心接口要求，但USB调试及电脑授权是ADB前提。将USB调试关闭后，保留scrcpy窗口参数不能代替服务端启动通道。[Android ADB 官方说明](https://developer.android.com/tools/adb)、[scrcpy 官方连接文档](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/connection.md)

可复用中文管理界面框架、配置项、日志队列/状态轮询方式、进程错误呈现经验和视频尺寸/FPS概念。`Device.serial/is_usb` 是ADB语义，不能直接冒充网卡或AOA身份；工具定位、ADB刷新、scrcpy命令构建和当前MirrorSession后端不适用于新方案。必须另立配对设备身份、传输抽象、会话状态及权限状态契约，先提案再开发，不破坏现有v1后端。现有scrcpy server也不能作为普通APK直接运行并继承shell输入权限。Windows H.264解码/渲染需新增或明确复用有许可依据的模块，现有Python包装器本身没有视频解码能力。

## APK采集与编码：两种通道共享

建议 Kotlin/Java APK，用户可见Activity发起屏幕采集请求，前台服务管理会话；将MediaProjection虚拟显示输出接至MediaCodec编码器输入Surface，输出H.264帧及配置/时间戳，独立线程送传输层。具体编码器、尺寸、旋转处理由原型检测决定，不承诺所有机型都硬编或达到同一延迟。[MediaProjection 指南](https://developer.android.com/media/grow/media-projection)、[MediaCodec API](https://developer.android.com/reference/android/media/MediaCodec)

授权与版本边界：

- Android13：采用公开MediaProjection用户同意流程与mediaProjection前台服务，保持可见会话状态；不能靠普通安装权限、无障碍或USB授权静默开始抓屏。Android13侧载安装还可能限制无障碍开关，需要用户在确认来源可信后手动允许受限设置；OEM行为仍需验证。[前台服务类型](https://developer.android.com/develop/background-work/services/fgs/service-types#media-projection)、[Android受限设置](https://support.google.com/android/answer/12623953)
- Android14+：会话授权不可当长期凭据重复使用；同一授权Intent/MediaProjection实例重复使用创建采集会话会触发安全异常。target34+声明FOREGROUND_SERVICE_MEDIA_PROJECTION及对应服务类型。Android14提供单应用共享，单应用区域与全屏坐标不同；MVP反控只在全屏共享模式验收，不能把裁剪视频坐标直接当屏幕坐标。[授权、服务类型、单应用共享](https://developer.android.com/media/grow/media-projection)
- Android15 QPR1+：系统提供明显共享状态入口，锁屏自动停止采集；必须响应onStop并释放资源，重开走新会话授权。target35+也不应计划从BOOT_COMPLETED启动mediaProjection前台服务。[新版停止行为](https://developer.android.com/media/grow/media-projection#status_bar_chip_and_auto_stop)、[前台服务限制](https://developer.android.com/develop/background-work/services/fgs/service-types#media-projection)
- FLAG_SECURE等受保护内容不保证可见，不绕过银行/DRM/密码界面限制。拒绝授权、撤销、锁屏、旋转都应有明确状态与恢复流程。[FLAG_SECURE](https://developer.android.com/reference/android/view/WindowManager.LayoutParams#FLAG_SECURE)

## 首选通道：USB tethering 是 USB 网络设备

用户在手机系统设置手动启用USB网络共享；Windows获得USB网络接口后，本项目通过该接口进行配对和TCP连接。Android官方说明支持USB tethering；Windows提供RNDIS over USB支持。**不能因此保证目标机一定呈现RNDIS、所有系统版本都免驱、或开关不受OEM/运营商限制。** 需检查真实枚举结果；协议也可能随设备变化。不要让普通APK擅自切USB功能或依赖隐藏/特权tethering API。[Android USB共享说明](https://support.google.com/android/answer/9059108)、[Microsoft RNDIS](https://learn.microsoft.com/en-us/windows-hardware/drivers/network/overview-of-remote-ndis--rndis-)

工程设计推断：优先让APK主动连接Windows接收端，避开手机tethering接口入站可达性的假设；Windows仅绑定确认的USB网卡地址，用配对码/二维码确认本机、TLS会话认证和随机令牌，不能在所有网卡无认证开放控制端口。原型可由手机手填电脑USB网卡IP和一次性配对码，不依赖广播发现或ADB端口转发。断线不缓存输入指令，配对过期和授权关闭立即停控。Windows防火墙可能需要用户允许明确的应用入站规则，不能无提示关闭防火墙。USB共享可能改变电脑路由，验证不抢占正常上网、不产生意外移动流量。

## 备选通道：AOA自定义USB，先证驱动可达性

Windows电脑充当USB host，按AOA协议查询支持、发送标识并切入accessory模式，重新枚举后使用bulk端点；Android APK经UsbManager获取accessory权限、openAccessory读写双方定义的帧协议。视频与控制复用同一传输时需长度上限、通道号、背压和控制优先级；AOA只搬运应用数据，不负责编码或抓屏授权。[AOA1](https://source.android.com/docs/core/interaction/accessories/aoa)、[Accessory APK API及权限](https://developer.android.com/develop/connectivity/usb/accessory)

Windows瓶颈分两段：切换前必须能向手机当前USB配置发控制传输；切换后必须能打开正确accessory接口。系统是否已绑定可用WinUSB驱动要实测，不能假定libusb或一个普通APK能修正手机USB描述符。WinUSB自动匹配依赖设备报告特定兼容描述符，否则可能需要适配INF/驱动包。严禁为了演示覆盖整台手机复合设备驱动，影响MTP、网卡或其他接口。[Microsoft WinUSB自动安装条件](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/automatic-installation-of-winusb)

如果该机不能在无需高风险驱动替换的条件下完成“切换前控制请求→重枚举→读写bulk”，该原型判失败，回到USB网络通道。真实无ADB验证时也应确认没有打开ADB接口；AOA协议区分accessory-only与带ADB的接口组合。AOA2的HID可作为物理键盘/鼠标输入实验，不等同Accessibility，也不等同通用绝对触摸；文字/布局由手机处理，不能承诺任意Unicode文本或游戏兼容。[AOA2 HID及接口组合](https://source.android.com/docs/core/interaction/accessories/aoa2)

## 反控档：Accessibility可做什么，不能承诺什么

用户必须在手机设置明确开启本APK的AccessibilityService；APK不能自授予。仅投屏档不需要开启无障碍服务。[服务生命周期和用户启用](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService)

建议有限反控MVP只含点击、固定时长滑动、返回/主页和对可访问编辑控件显式设置文本。dispatchGesture要求canPerformGestures，发起手势会取消进行中的手势，放大/触摸探索等可影响结果；不能把高频每次鼠标移动都作为新完整手势发送。连续拖动须另设计分段继续/完成/取消并单独验收，不能承诺与ADB原始触控或物理鼠标相同；窗口越界旧缺陷仍延期。[dispatchGesture及能力要求](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService#dispatchGesture(android.accessibilityservice.GestureDescription,android.accessibilityservice.AccessibilityService.GestureResultCallback,android.os.Handler))

ACTION_SET_TEXT通过CharSequence对支持该动作的节点设置内容，可作为显式文本入口；它不是全局键盘注入，也不保证所有WebView、自绘/游戏控件、密码控件或IME组合操作可用，返回值也不等于用户界面最终正确。默认不读取/记录正文或同步剪贴板。若要更通用键盘行为，另选用户手动启用的自定义IME或AOA HID，均需额外设计，不属于本MVP。[ACTION_SET_TEXT参数](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo#ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE)

输入仅在已配对、采集授权有效、用户启用反控时接收；手机始终能暂停/关闭。权限安全弹窗、锁屏解锁、后台静默授权不作为可控目标。新方案能力研究不代表恢复此前延期的中文修复或越界拖动专项。

## Windows分发与许可

USB网络首选使用Windows已有网络类支持；若真实设备要求厂商驱动，先核对来源及支持系统，不分发来源不明的驱动。AOA若需要驱动包，需评估匹配范围、签名、管理员安装、卸载恢复和Windows更新兼容，不能把“使用微软WinUSB”表述成“任意设备都无需INF/签名”。涉及自建内核驱动时遵循微软签名政策；本方案优先避免自建内核驱动。[驱动签名政策](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-)

APK使用自己的签名密钥和受控更新分发，安装由用户批准后手动执行；侧载可能有受限设置步骤。Windows应用打包须清点实际使用的Qt/PySide、FFmpeg、SDL/libusb等许可证及具体构建选项，保留NOTICE/源码提供义务等适用材料；不能将实验工具链整个作为发行包。FFmpeg默认大部为LGPL，启用GPL组件会改变许可要求，nonfree构建可能不可再分发；H.264相关专利问题需另评估发行地域/用途，不能从API可用推断免除分发义务。[FFmpeg官方许可说明](https://ffmpeg.org/legal.html)

## 开发增量、估算与技术原型门槛

这是新手机端与新Windows接收后端，不是加几个scrcpy参数。总管负责决定协议、仓库范围、构建方式和实现顺序，不需要用户选择编码器/端口/第三方库。以下仅工程量估计，假设一位熟悉Android及Windows视频栈的工程师、已有签名开发环境，设备兼容失败可使估计失效，不是排期承诺：

| 工作包 | 初步人日估计 | 产物 |
|---|---:|---|
| APK采集/前台服务/编码生命周期 | 4–7 | 可授权、停止、旋转恢复的无音频采集原型 |
| USB网络配对和Windows解码展示 | 4–8 | 无ADB的端到端只投屏原型 |
| Accessibility有限反控与坐标校验 | 5–10 | 受控测试页面点击/滑动/显式文本能力矩阵 |
| AOA可行性尖峰（替代网络通道） | 3–5起 | 先只证握手和bulk回环；驱动阻塞不承诺解决期限 |
| 集成、安装更新、QA与发布 | 另估 | 原型通过后按兼容矩阵重估，不能算进演示通过 |

首选原型先在用户同意安装测试APK后进行，QA独立验证：

1. Root关闭、USB调试关闭，不安装/启动ADB，证明连接来自USB网卡而不是现存隧道；先记录Windows/Android/OEM版本和接口。拒绝权限仍可正常退出。
2. 用户主动采集授权后，系统设置等非敏感页面可见；候选目标为长边1280/30FPS，连续30分钟、旋转10次、拔插10次均能恢复或明确重新授权。首帧/延迟实测记录；首帧5秒、交互延迟中位数200ms仅为原型目标，不引用上游性能当结果。
3. 结束采集、用户撤销、锁屏后不再出帧或接受控制；Android14+/15QPR1+单独验证授权与停止，不能拿Android13结果覆盖新版。
4. 反控档在测试APK自有空白页面验证点击/滑动/返回及允许的编辑动作，记录完成/取消回调、旋转后坐标；不读取用户正文、不自动发送消息。测试结果决定是否接受“有限反控”，不宣称全局键鼠等价。
5. 无障碍被关闭后立即禁用反控，保持可用的只投屏档；未配对端拒绝，断线旧输入不重放；拔线/停共享不导致僵死触摸。AOA备选先证无ADB切换与回环，不先投入完整视频协议。

## 仅需用户决定的两项

1. 是否接受手动安装我们的签名手机APK，并在每次开始投屏时确认系统屏幕共享授权；若选反控档，还需手动启用无障碍服务？可选“仅投屏”或“投屏＋有限反控”。未确认前不安装。
2. 是否接受USB网络共享作为线缆传输方式？接受则先做首选原型；若坚持不出现USB网卡/不改变共享设置，再做AOA驱动可达性尖峰，先验证再决定能否投入产品化。

本研究只新增此文档，未修改现有产品、延期备份或QA文件，未提交Git。以上均为基于官方能力边界的设计建议，目标机实用性及性能尚未测试。
