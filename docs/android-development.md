# Android 本地采集原型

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
