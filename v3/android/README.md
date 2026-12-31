# CE v3 AOA Android

独立包 `com.ceconnection.aoa`，版本 `0.1.21-AOA` / code 22。v2并存。协议见 ../../docs/v3-contract.md，开发状态见 ../../docs/v3-android-notes.md。只含AOA+TLS投屏及本次HID许可，不含ADB/Root/网络地址、音频、Accessibility或中文输入。

开发依赖与现有v2一致：JDK17、Gradle8.9、Android SDK34/build-tools34、AGP8.7.3、Kotlin2.0.21、JourneyApps4.3.0、ZXing3.5.3。没有复制工具/SDK/用户home/凭据。build-local.ps1引用 ../../android/.tools 的既有工具以及依赖cache；调试签名引用 ../../android/.user-home/debug.keystore。缺失时入口直接报错，不安装工具、不接受额外条款。

在仓库根目录用 PowerShell 离线编译调试包。常规命令会更新默认构建目录，保留旧版时请先单独存放。

```powershell
& .\v3\android\build-local.ps1
```

入口固定 `:app:assembleDebug --offline --no-daemon`，不执行测试/lint，不安装或运行App。产物在 `v3/android/app/build/outputs/apk/debug/app-debug.apk`（仅实际构建成功才存在）。证据日志放忽略目录 `.reports/`。首次打包前先做源码静态审查；构建结果不表示功能通过。

本次 0.1.2-AOA 在独立目录构建，使用 Gradle 初始化脚本将各模块 buildDirectory 指向 `.reports/p0-code3/<模块>/build`。供本机安装的副本为 `.reports/p0-code3/CE-Connection-0.1.2-AOA-code3.apk`。签名公钥须与原包一致。

在电脑选择手机，使用 App 内置扫码器扫描本机配对码。按需批准系统 USB 访问。配套桌面端认证后自动发送 START，手机在前台自动打开系统共享对话框。拒绝后可手动重试。扫码即同意本次共享期间的键鼠控制，手动粘贴只投屏。专页自动测试仍需用手机手指单独开始，轻触可结束测试。停止共享、锁屏或断开连接会结束控制。

任何二维码/令牌/证书私钥/用户画面不得入库或日志。`.tools/`、`.user-home/`、`.gradle/`、build输出、local.properties及签名密钥均忽略；不复制整个根Android项目。
