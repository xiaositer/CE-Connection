# CE-Connection v3：AOA

v3 是独立的 Android App + Windows 桌面程序，通过 Android Open Accessory USB bulk 通道传输视频，并提供 AOA 2.0 HID 基本鼠键控制。不使用 ADB、Root 或 USB 网络共享；仍需用户允许 USB 配件访问及屏幕共享。

## 当前交付边界

本轮按用户要求完成开发与源码评审，允许安卓编译打包和桌面语法检查，**暂不运行功能测试、模拟或实机联调**。构建结果、APK 信息及静态审查见仓库 `docs/v3-android-notes.md`、`docs/v3-core-notes.md`、`docs/v3-ui-notes.md`、`docs/v3-static-review.md`。

未验证事项包括 Windows 驱动及 USB 拓扑、手机 AOA 兼容性、TLS provider 交互、实际分辨率／帧率／延迟、HID 坐标／输入法、拔线与停止释放。源码或 APK 构建成功不代表这些能力已通过验收。

## 版本隔离

- `codex/v2` / `v2-progress-20261211`：保留 v2 当前进度。
- `v2-stable-20261211`：用户已确认断流修复、延迟改善的 v2 基线。
- `codex/v3-aoa`：本目录的新实现；不覆盖 v1/v2 产品代码。
- Android 包名 `com.ceconnection.aoa`，与 v2 App 分开。
- 桌面使用 `v3/.venv` 与 `v3/.runtime`，不修改 v2 环境或身份。

## 后续阶段准备与启动

下列命令是供后续准备环境时使用的说明，本轮不执行依赖安装或启动程序：

```powershell
py -3.12 -m venv .\v3\.venv
.\v3\.venv\Scripts\python.exe -m pip install -r .\v3\desktop\requirements.txt
.\v3\start.ps1
```

Windows 还需可供 PyUSB 使用的 libusb 原生库，以及原 USB 模式和 AOA 重枚举后接口的兼容驱动。程序不自动安装／替换驱动、不接管系统驱动。具体驱动准备与回滚应在后续设备验证阶段单独确认。

安卓仅构建入口为 `v3/android/build-local.ps1`，复用本仓库已有局部 SDK/JDK/Gradle 缓存；不安装 App、不运行测试。APK 默认输出 `v3/android/app/build/outputs/apk/debug/app-debug.apk`，是否已成功生成以安卓交付记录为准。调试密钥和工具缓存不入库。

## 后续操作流程

1. 电脑显式刷新并选择目标 USB 设备，启动连接；缺少驱动或拓扑歧义时按固定错误停止。
2. 手机打开 v3 App，允许配件访问，扫描电脑二维码并确认。无需填写 IP；高级手动兜底使用同一完整 JSON。
3. 电脑请求投屏，手机明确授权本次屏幕共享。
4. 默认请求最长边 1920、60fps、8Mbps；提供 1280／30fps／4Mbps 回退档。实际编码尺寸受设备能力和对齐约束，配置值不等于实测速率。
5. 鼠键默认关闭；需电脑显式开启并由手机确认，仅在有效共享期间提供基本 HID 输入。中文输入、精确触摸及坐标兼容性未验收；不包含音频、剪贴板、文件传输。

停止／失焦／撤销／断开应清除配对材料并释放输入。若配件已在 AOA 模式而程序无法确认旧通道，要求用户拔插重建连接，不自动重置设备。

协议与所有权基线见 `docs/v3-contract.md`。下一阶段先做独立测试，再做实机验收；本轮不将这些步骤标记为通过。
