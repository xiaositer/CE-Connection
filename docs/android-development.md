# Android 本地采集原型

## 2026-12-10扫码版0.3当前交付（优先于以下历史记录）

最终开发候选APK `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，0.3.0-M1/code3，SHA256 `484d94abebebfdfbf9075a31e1237b4a7380681cdcb7e31223038d54f6178878`，同原调试签名验签通过。源码/包冻结，正式assembleDebug和lintDebug通过（0错误6警告）。详见android-notes.md首节及android/qr-0.3-source-sha256.txt；安装由总管在独立QA门禁后协调，开发不执行。

手机流程：电脑开始接收→手机“扫码连接”→用户授权相机→扫自己电脑当前显示的配对QR→确认目标IPv4:端口→原TLS pin/一次token配对→电脑START后另点“授权并开始屏幕共享”。相机拒绝/不可用可选“高级手动配置”，不降低TLS校验。取消不连接，后台清暂存，退出关闭相机；不自动同意屏幕共享。二维码合同docs/pairing-qr-v1.md为七字段UTF8 JSON，不是URL/深链接。

扫码仅离线识别，固定依赖ZXing Android Embedded4.3.0+core3.5.3，官方许可/NOTICE在APK assets/notices。自测复现`& .\android\tools\check-pairing-qr.ps1`：同一生产解析器接受黄金假数据、拒绝29非法载荷，本地内存生成并识别0°/90°二维码，无相机或端口。本轮未重跑占用27189的TLS模拟。相机授权/拒绝、生命周期、确认前零连接、刷新失效和真实USB扫码/画面仍待独立QA；不能宣称手机扫码成功。

## 2026-12-10 JVM身份目录入口（待独立QA执行）

`check-jvm.ps1`现支持`-IdentityDirectory`，默认取`CE_ANDROID_JVM_IDENTITY_DIRECTORY`环境变量；Python入口支持`--identity-directory`，显式参数优先于环境变量。两者均未指定时，每次调用选择新的`android/.tools/jvm-identity-<随机UUID>`，同一次调用的badpin/normal共享该身份。不再默认读取旧`simulation-identity`。

路径仅允许`android/.tools`下名称以`jvm-identity-`开头的直接子目录，可为绝对路径或相对于仓库根的路径；拒绝.tools本身、外部路径、嵌套路径、符号链接/目录联接及非目录目标。入口不创建/修复ACL、不删除/复制旧身份；核心`ensure_identity`创建新私有目录，或严格校验已有目录/文件ACL及身份完整性，失败立即退出，不换路径重试。创建新私有目录所需的权限设置仍完全由核心实现负责，不在测试入口另做ACL操作。

QA等总管确认端口空闲后执行（固定loopback端口27189，勿与其他模拟并行；不要提前New-Item创建身份目录）：

```powershell
Set-Location D:\CE-Connection
$identity = Join-Path "$PWD\android\.tools" ('jvm-identity-qa-' + [guid]::NewGuid().ToString('N'))
& .\android\tools\check-jvm.ps1 -IdentityDirectory $identity
```

也可设置`$env:CE_ANDROID_JVM_IDENTITY_DIRECTORY = $identity`后不传参数。Python直调示例：`.venv\Scripts\python.exe android/tools/simulate_m1.py --identity-directory $identity`（需已有对应JVM编译产物）。身份目录路径会打印，token仍仅经stdin交JVM，pin校验保持原样。

本次仅Python AST语法、隔离路径选择正反例及PowerShell解析通过，未编译/运行模拟、未生成身份、未占端口或操作手机。QA入口SHA256：simulate_m1.py=`7b0c6d6f28559f61c69c5d0f5c56f446dc64d5312f49a1b109564443940cae7f`；check-jvm.ps1=`47f0b7668ed3970aa859648830ec3a831c3b3f1928dbd1861f61f8572b954ced`。App源码和APK未改，APK SHA256仍为下文f0a3a854...。

## 最终构建状态（2026-12-09）

assembleDebug与lintDebug已正式通过（0错误、5警告），生产传输真实loopback TLS模拟复测通过。候选APK `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，0.2.0-M1/code2，SHA256 `f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7`。调试签名与日志见android-notes.md首节。下文“尚待构建/lint”描述为此前阶段，现已完成；实机与USB QA仍未完成，安装由总管协调独立QA。

## 2026-12-09 M1当前实现（替代下文首轮范围说明）

当前源码版本0.2.0-M1/versionCode2，已加入INTERNET权限、电脑IPv4/端口/完整DER SHA256/一次性token输入。手机主动TLS连接，pin与证书有效期校验通过才发HELLO/AUTH，配对后等PC START，再由用户点击系统屏幕授权。API34使用默认全屏配置。采集成功先STATUS再CONFIG/Annex-B完整AU；独立写线程、有界3AU/8MiB队列、溢出清掉依赖帧并重发CONFIG/请求IDR、写阻塞看门狗、心跳与STOP释放。编码器请求Baseline、无B帧，非递增PTS/部分帧/不支持的输出失败即停止。未实现音频、Accessibility、中文输入或拖动。旋转/内容尺寸变化会结束当前会话，需重新配对和授权；未实现会话内连续代际切换。

此为开发实现，仍需正式构建/lint与实机QA，不能凭模拟通过宣称可用投屏。端口默认27184，USB网卡地址、证书指纹和token由电脑界面展示，手机用户手填核对。M0主机模拟使用127.0.0.1，不能算USB验证。无自动广播或明文降级；不持久化token/pin/授权Intent，安装UUID存私有偏好。调试版勿用于敏感页面。

工具已仅项目内准备：Temurin17.0.21.1+2/Gradle8.9/SDK34/BuildTools34.0.0。2026-12-09按经理明确授权由开发工具接受标准`android-sdk-license`（SDK安装日志呈现January16,2019版），不是用户手工执行。来源[SDK标准许可](https://developer.android.com/studio/terms)，实际全文和提示见忽略日志`android/.tools/sdk-install.log`。JDK、Gradle、Google command-line tools ZIP均核验官方SHA256；SDK组件由官方sdkmanager安装，未额外独立重下载核验其归档。

构建命令仍为`& .\android\build-local.ps1`，默认assembleDebug+lintDebug，日志可用`*> android/.tools/build-m1.log`重定向。构建成功后预期APK路径仍为下文路径；当前实际产物以android-notes.md最后记录为准。

主机模拟复现：`& .\android\tools\check-jvm.ps1`。它编译同一生产网络代码并与Python后端做真实loopback TLS（pin错误拒绝、黄金头/JSON/Annex-B检查、正常配对/START/结构性AU/STOP），不启动ADB或接触手机。额外测试运行库`org.json:json:20240303`只放`.tools/json.jar`，来自`https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar`，与同源`.jar.sha1`核验一致，不加入APK依赖。模拟AU不是可解码画面。

下文为2026-12-08初始原型及工具准备说明的历史记录；与本节冲突时以本节为准。

2026-12-08：本轮仅脚手架与采集生命周期，未接 Windows。没有 INTERNET、音频或无障碍权限，没有网络协议、录屏文件、控制命令或自动重连。用户明确点开始后系统授权，前台服务使用硬件 AVC Surface 编码器，输出立即释放丢弃。目标长边不超过1280、30fps、4Mbps，能力不满足直接失败，不承诺实机性能。旋转/共享内容尺寸改变停止，要求重新授权；不支持会话内无缝旋转。

## 工具与构建

固定 AGP 8.7.3、Kotlin 2.0.21、Gradle 8.9、JDK17，compile/target34，min33。AGP版本的Gradle/JDK要求见[官方兼容表](https://developer.android.com/build/releases/agp-8-7-0-release-notes)。项目不带伪造 wrapper；需要真实 Gradle 发行包。工具尚未下载/安装，先与总管协调体积、来源及许可证。仅解压到以下被忽略目录，不全局安装：

- `android/.tools/jdk-17/bin/java.exe`：可信发行源 JDK17，解压后目录按此命名。
- `android/.tools/gradle-8.9/bin/gradle.bat`：从[Gradle发行页](https://gradle.org/releases/)取得8.9并核验发行校验和。
- `android/.tools/android-sdk/`：从[Android命令行工具](https://developer.android.com/studio#command-tools)取得SDK manager；安装到此目录的 `cmdline-tools/latest`。

工具就位并由操作者审阅 Android SDK 许可证后，在 PowerShell 中执行（仅当前进程环境）：

```powershell
Set-Location D:\CE-Connection
$env:JAVA_HOME = "$PWD\android\.tools\jdk-17"
& .\android\.tools\android-sdk\cmdline-tools\latest\bin\sdkmanager.bat --sdk_root="$PWD\android\.tools\android-sdk" 'platforms;android-34' 'build-tools;34.0.0'
& .\android\build-local.ps1
```

默认任务为 assembleDebug 和 lintDebug，首次构建需要访问 Google Maven、Maven Central 和 Gradle Plugin Portal。缓存限定 `android/.gradle`；Android用户配置与调试签名限定 `android/.user-home`。调试签名非发行密钥，禁止提交。若签名校验提示缺少密钥，可用项目JDK显式创建：

```powershell
New-Item -ItemType Directory -Force .\android\.user-home | Out-Null
& .\android\.tools\jdk-17\bin\keytool.exe -genkeypair -keystore .\android\.user-home\debug.keystore -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 3650 -dname 'CN=Android Debug,O=Android,C=US'
& .\android\build-local.ps1
```

成功后预期产物 `android/app/build/outputs/apk/debug/app-debug.apk`，再执行 `Get-FileHash ... -Algorithm SHA256` 记录实际哈希。此路径是构建契约，不表示当前已有APK。

## 无ADB侧载说明（由用户执行）

构建/QA通过后将实际APK通过MTP文件复制到手机“下载”目录，手机文件管理器打开，按系统提示允许该来源安装并确认签名来源。无需USB调试或Root。此轮未复制文件、未安装、未操作手机。此APK仅本地生命周期测试，USB网络共享不是当前版本启动条件，不能显示电脑端画面。启动应用，允许通知便于看到停止入口，点“授权并开始本地采集”，确认系统屏幕授权。停止按钮、返回键、停止并退出、通知停止均结束采集；移除任务、锁屏、系统撤销也应释放。后台切换保留持续通知，不能自动恢复已停止会话。没有无障碍服务，不需为本版开启受限设置。

## 授权和版本规则

Android13使用公开MediaProjection同意流程及mediaProjection前台服务；POST_NOTIFICATIONS由用户选择，拒绝不会自授。target34声明FOREGROUND_SERVICE_MEDIA_PROJECTION；先取得授权，再启动前台服务并startForeground，最后getMediaProjection/registerCallback/createVirtualDisplay。每次开始只使用新授权一次，不持久化授权Intent。Android14允许单应用共享，本原型内容大小变化会停止；有限反控未来须专门限定全屏并校验坐标。Android15 QPR1+锁屏系统停止，Android13另以SCREEN_OFF主动停止；onStop清理虚拟显示、编码器、Surface、Projection。系统强杀由OS回收进程资源，START_NOT_STICKY不重启采集。参见[MediaProjection指南](https://developer.android.com/media/grow/media-projection)、[Manager API](https://developer.android.com/reference/android/media/projection/MediaProjectionManager)、[前台服务类型](https://developer.android.com/develop/background-work/services/fgs/service-types#media-projection)。受保护内容不绕过。

## 后续协调与QA

等待总管冻结 `docs/protocol-v2.md` 后才实现认证传输、电脑IP/配对输入、帧配置和时间戳；当前没有协议假实现。随后才考虑用户手动开启无障碍的点击、固定滑动、返回/主页，中文输入和旧越界拖动继续延期。

独立QA须在实际APK上验证：授权拒绝、通知拒绝、连续开始/停止、撤销、锁屏、旋转、后台、返回/退出/移除任务、编码器不支持及资源异常；确认停止无残留系统采集指示、无持续编码、每次重启需新授权。Android13为首要实机；14/15另测。开发静态检查不等于构建通过、QA通过或最终验收。
