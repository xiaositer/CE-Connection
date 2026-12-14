# v3 Android 开发交付记录（2026-12-11）

当前范围为独立 AOA 客户端源码及允许的 assembleDebug 编译打包；**不执行 test/lint、JVM/模拟端、应用启动、手机/ADB、安装、驱动或系统网络操作**。编译结果另见本文件后续记录，源码静态阅读不代表运行验证或独立 QA 通过。v2 `android/` 产品源码、APK与v1保留。

## 源码与合同

- 项目 `v3/android/`，applicationId/namespace `com.ceconnection.aoa`，versionName `0.1.0-AOA` / code 1；可以与v2并存。min SDK33，compile/target34。
- 对齐 [v3-contract.md](v3-contract.md)：AOA accessory serial 精确等于二维码 channel_id，CEV3/major3/24字节头，TLS后HELLO、一次token认证、session/sequence/generation校验。无IP端口、TCP、RNDIS、ADB回退。
- 六字段严格离线二维码；不接受URL，重复/未知字段、BOM、非法整数/UTF8及非法pin/token拒绝。相机仅点击扫码后申请；退出扫描释放相机，拒绝时可手动输入同一JSON。凭据只保留本次内存，不写日志/偏好/文件/保存状态，窗口FLAG_SECURE。JVM不可变String无法保证物理内存即时抹除，不宣称内存零化。
- 只有用户点击确认后查找匹配配件并请求系统USB权限；权限后再读serial并匹配channel。UsbManager.openAccessory fd仅归本连接；detach/失败/关闭清理。自有fd设非阻塞，poll<=100ms、单次读写<=16384、写2秒，未完成短写只按明确返回字节数推进，不重放进度未知数据。
- `UsbTls` 为单独SSLEngine pump；所有wrap/unwrap/delegated task只在pump，队列锁不跨USB IO。TLS1.3优先，最低1.2；新context不复用会话，Android公开SSLEngines关闭session tickets，未握手完成前无应用报文。TrustManager验证叶证书有效期与完整DER SHA256 pin，握手完成再验证一次；不使用信任所有证书/明文回退。cipher/解密队列各有界256KiB；握手5秒，消息头/体各5秒、入站心跳6秒、整包writer watchdog2秒。
- `CaptureService` 是mediaProjection前台服务，只由系统同意结果启动。Android14/target34需要每次新授权、先startForeground再getMediaProjection、注册callback再创建VirtualDisplay；不复用授权Intent。codec/projection/VirtualDisplay创建、callback、setParameters及释放均在专用HandlerThread；UI主线程不处理编码回调。copy完整AU再releaseOutputBuffer，队列不持有codec buffer。
- 请求范围256..1920/1..60/0.1..20Mbps；PC合同默认1920/60/8M，回退1280/30/4M。尺寸按实际屏幕比例及codec alignment向下对齐、不放大小屏；编码硬件能力检查，不支持则失败。FRAME_RATE为提示，MAX_FPS_TO_ENCODER为上限，均不代表已实现稳定60fps；Baseline/B0、1秒I帧提示，真实IDR按AnnexB NAL5判定。
- 视频队列3AU/8MiB；溢出清旧GOP、重发相同CONFIG、等待IDR并限频请求sync。2秒恢复期限从codec实际setParameters成功返回起算，排队/限频不提前计时，重试不延长期限；合法IDR取消期限。STOP/锁屏/权限撤销/旋转尺寸变化/codec错误释放采集资源；无音频、Accessibility、中文任意文本。
- HID仅协商能力与手机本次许可，CONTROL_SET不能自动授予。手机显示确认框；无前台界面时拒绝。物理HID报告/按键释放由PC AOA host实现，App不能撤回第三方恶意host已注入的硬件报告；本项目PC必须遵守STATUS/CONTROL_STATE、锁屏/停止/断开及租约释放门禁，不能把本地UI许可当作Android系统级HID隔离。

## 依赖与构建边界

仅声明既有AGP8.7.3/Kotlin2.0.21、JourneyApps4.3.0、ZXing3.5.3，沿用公开NOTICE资产。JDK17/Gradle8.9/SDK34引用根android/.tools；未复制工具链、用户home、local.properties、证书私钥、token。调试签名仅引用已有被忽略的android/.user-home/debug.keystore（不复制/入库）。v3缓存/输出/本地属性/密钥路径均忽略。

本轮经经理后续明确授权仅assembleDebug，不执行默认带lint的旧android/build-local.ps1。独立入口v3/android/build-local.ps1固定离线assembleDebug，使用既有依赖cache；不会安装依赖、驱动或应用。构建失败修编译错误，不将编译成功写成投屏/扫码/AOA性能成功。

## 未验证门禁

没有运行TLS/USB/扫码/授权/视频/HID/拔线/锁屏测试、lint或独立QA。USB accessory硬件支持、厂商fd O_NONBLOCK/poll/close取消行为、SSLEngine平台provider、1920/60硬件能力与实际fps/延迟、Android14共享授权顺序、PC/手机跨端报文及HID兼容性均须后续独立验证。AOA在Windows的驱动前提由核心说明，本App不安装驱动。

官方参考（仅文档核对）：[USB accessory overview](https://developer.android.com/develop/connectivity/usb/accessory)、[SSLEngines公开API](https://developer.android.com/reference/android/net/ssl/SSLEngines)、[MediaProjection](https://developer.android.com/media/grow/media-projection)。

## 最终冻结交付（2026-12-11）

产品源码现冻结；未在最终编译后改产品文件。`SOURCE-MANIFEST.sha256`包含app/src的15项公开源/资源以及7项构建/说明文件，共22项，不含其自身、缓存、工具、密钥、APK、报告。最终编译前app/src哈希记录与编译后逐文件一致（SOURCE_FREEZE_UNCHANGED）。清单SHA256：`19bfe386ec87aeb520242751cd0d0b7fc78603e6bee975df273f805e06193239`。

- 命令：仓库根执行 `& .\v3\android\build-local.ps1`，入口仅 `:app:assembleDebug --offline --no-daemon`。
- 首轮日志 `v3/android/.reports/assemble-debug.log`：BUILD SUCCESSFUL in 4m18s，33 executed，session36742已取得exit0。
- 收尾静态修正后第二轮已实际执行，并非额度拒绝未启动：`v3/android/.reports/assemble-final.log`，BUILD SUCCESSFUL in1m41s，33 tasks（4 executed/29 up-to-date），session87472已收取exit0。此前额度不足拒绝的是其后一次日志读取；没有绕过审批，恢复额度后正常完成核验。未额外重复编译。
- APK绝对路径：`D:\CE-Connection\v3\android\app\build\outputs\apk\debug\app-debug.apk`。
- 大小：**3193613 bytes**。SHA256：`f0ead4169f0877ca5e33dc1a093bed3c52917fed2f9e98abc894fe0f3202d179`。
- aapt静态元数据：applicationId=`com.ceconnection.aoa`，versionName=`0.1.0-AOA`，versionCode=`1`，minSdk33/targetSdk34，label=`CE v3 AOA`。Manifest权限仅CAMERA、FOREGROUND_SERVICE、FOREGROUND_SERVICE_MEDIA_PROJECTION、POST_NOTIFICATIONS；无INTERNET、音频、Accessibility。
- apksigner核验exit0，APK Signature Scheme v2=true、单一Android Debug签名；证书SHA256：`0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`，与已有调试证书相同，非发布签名。仅引用已有忽略目录内keystore，没有复制/入库密钥。
- 产物核验日志：`.reports/apksigner-final.log`、`.reports/aapt-final.log`。这些是静态包签名/元数据核验，不是App功能测试。
- 编译警告：首轮两处WindowManager.defaultDisplay弃用警告；两轮均有现有SDK工具理解XML v3但见到v4的版本警告。没有为消警告安装/升级工具；无编译错误。

**本轮不运行test/lint/JVM/模拟端，不安装或执行APK，不操作手机/ADB/驱动/网络；没有投屏、TLS互通、二维码实机、USB撤销、HID或1920/60性能通过结论。** APK仅作为已编译开发候选交经理和独立静态评审，用户恢复测试后再由QA安排安装/验证。build输出与报告忽略，不纳入源码提交；开发者未提交/推送。

## 格式收尾后的最终产物（2026-12-11，覆盖前述包与清单摘要）

按经理归档门禁仅清除AoaClient.kt:105、CaptureService.kt:153的尾空格，以及app/build.gradle.kts、AoaClient、CaptureService、MainActivity、Pairing、UsbTls、V3Wire、settings.gradle.kts的多余EOF空行。静态`git diff --ignore-all-space --ignore-blank-lines --exit-code`为0，确认无逻辑/依赖变更；`git diff --check`为0。没有改v2或他人文件，没有提交/推送。

更新`v3/android/SOURCE-MANIFEST.sha256`的22项公开源码/配置原始文件哈希；新清单SHA256：`d90da2aefbc069e1434f64c3d05315d694ec3a40f7c46520630871a5597ca26f`。编译后逐项核验仍一致（SOURCE_MANIFEST_UNCHANGED）。

仅再执行一次既有`build-local.ps1`离线assembleDebug，session43572取得exit0，`v3/android/.reports/assemble-format.log`记载BUILD SUCCESSFUL in2m30s，33 tasks（4 executed/29 up-to-date）。保留两处defaultDisplay弃用及现有SDK XML版本警告，不升级工具或更改依赖。

最终APK绝对路径仍为`D:\CE-Connection\v3\android\app\build\outputs\apk\debug\app-debug.apk`，大小**3193613 bytes**；最终SHA256为 **`93a5f49d3e61f5feb08b3cf77f79f349d8ed3823b5d6b57460baed1d94863e8b`**。上一包`f0ead416...`为格式清理前历史产物，不再作为最终安装候选。aapt元数据仍为`com.ceconnection.aoa` / `0.1.0-AOA` / code1 / min33 / target34，label CE v3 AOA。apksigner核验exit0、APK Signature Scheme v2=true；调试证书SHA256不变：`0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。包元数据/签名日志为`.reports/aapt-format.log`、`.reports/apksigner-format.log`。

本次仍未执行test/lint/JVM/模拟、App运行、安装、手机/ADB/驱动/系统网络操作。仅格式与编译产物同步，不产生功能/性能/独立QA通过结论。产物及日志继续被忽略；源清单可入库，源码和APK在此再次冻结，交经理单独提交格式修正，不重写已有历史。

## 2026-12-14 USB 读阻塞修复候选 code2

code1 在 UsbTls.pump 完成握手并通知 awaitReady 后，可在 AoaClient 提交 HELLO 之前进入 receiveInput → usb.read。即使 writer 已提交 outbound 并 notifyAll，正在执行 Os.read 的同一个线程也不能同时 wrap。PC 在握手后等 HELLO，认证前的 read_deadline 为 5 秒。相同调度问题也能影响 AUTH、主动 PING 和 PONG。poll 的 10ms 只约束 poll，不能保证后续 read 的返回时间。此为静态可证的线程依赖，尚无本机内核阻塞栈或 PC 首错证明本次实机命中。operation=protocol 还包括 auth_deadline、inbound_idle 和 idr_deadline。

code2 将读取交给独立 USB reader，按需发起一个读取并只交接一块最多 16384 字节的密文。TLS 仍由一个线程处理，等待输入时释放锁，writer 提交后唤醒，不再等待下一次 USB 输入才能发送。USB 写仍有原 watchdog，未改变 wire、pin、token、时限或视频参数。厂商阻塞读能否被 close 及时取消、投屏吞吐和实机效果仍待验证。

离线 assembleDebug exit 0，1m43s，日志 v3/android/.reports/assemble-code2.log。包 package: name='com.ceconnection.aoa' versionCode='2' versionName='0.1.1-AOA' platformBuildVersionName='14' platformBuildVersionCode='34' compileSdkVersion='34' compileSdkVersionCodename='14'。APK 位于 D:\CE-Connection\v3\android\app\build\outputs\apk\debug\app-debug.apk ，大小 3194201 bytes，SHA256 45A5D25E52EF3843F2514D028D888687181338ADA90D076B83379E706F1C5FD9 。apksigner verify exit 0，Signer #1 certificate SHA-256 digest: 0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d 。源码清单 SHA256 C8D83D263564B96BB83C3D5F05AD278D5E87C9939F865C044804EC55347C6E9E 。此包替代此前 code1 作为待测候选。

仅做静态检查、编译及包核验，未操作手机或运行端到端测试。QA 请在同一 PC 版本和 USB 拓扑下记录 phase、failure_point、last_type、buffered_bytes、双方心跳计数，确认 HELLO/AUTH、待授权期间持续双向心跳、授权后 CONFIG/IDR 首帧及停止后重连。若仍失败，保留首错和手机固定阶段码，不记录配对正文。
