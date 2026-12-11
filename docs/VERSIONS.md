# 版本与验收状态

## v1：ADB / scrcpy 备用

保留既有独立启动方案，不纳入 AOA 改造。

## v2：USB 网络共享 + 手机 App

- 已确认有效的基线：`e6146df`，包含用户实机确认的断流修复与延迟改善。
- 当前进度快照还包含 1920/60fps/8Mbps 配置及性能观测候选。
- 该性能候选不是已验收版本：独立 UI 30 项通过；网络 44 项中 43 项通过、1 项 peer-error 终止事件用例异常，随后工作区额度中断。未加载该候选或宣称实机达到 1920/60fps。
- 用户于 2026-12-11 要求暂停性能优化并保存全部当前进度。分支 `codex/v2` 与标签 `v2-progress-20261211` 保存此快照；标签 `v2-stable-20261211` 指向已确认基线。

## v3：AOA

- 分支：`codex/v3-aoa`；新源码位于 `v3/`，不覆盖 v1/v2 产品代码。
- 路线：MediaProjection/MediaCodec 手机 App + AOA USB bulk 数据通道；基本鼠键使用 AOA 2.0 HID。
- 本轮范围：完整源码开发、静态评审与构建交付（安卓 APK 编译打包、桌面语法检查）。依用户要求暂不运行自动测试、模拟联调、实机测试或安装驱动/APK。
- 自动测试、USB/驱动兼容性、实际画质帧率和反控均留待下一阶段验收；不得把“源码交付／编译成功”写为“已运行通过”。
- 开发交付：Android `com.ceconnection.aoa`，`0.1.0-AOA` / code 1；最终 assembleDebug 成功，APK 签名与包元数据核验完成。Windows 核心与界面已完成源码语法检查，限定独立静态复核未留未解决项，均非功能测试结论。
- 本地 APK：`v3/android/app/build/outputs/apk/debug/app-debug.apk`；SHA256 `93a5f49d3e61f5feb08b3cf77f79f349d8ed3823b5d6b57460baed1d94863e8b`。构建产物、缓存和密钥不进入源码仓库。
