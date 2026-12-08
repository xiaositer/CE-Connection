# CE-Connection

> **当前状态（2026-12-08）：开发中阶段快照，未完成新路线端到端验收。** 无ADB路线已有Android源码脚手架、协议D1草案、Windows安全基础和离线解码原型；Android尚未编译、无APK、无网络传输实现，协议尚未评审冻结。明天需先补工具链、确定协议并实现双端链路，满足前置条件后才能安排手机实测。详见[阶段交接](docs/handoff-2026-12-08.md)。

目标是面向 Windows 的 Android USB 投屏管理工具。当前保留 Python + PySide6 管理官方 scrcpy 的旧ADB兼容路径，同时开发自有手机APK通过USB网络共享传输的新路线。新路线不要求Root或ADB，但尚未验证Root与USB调试关闭条件下的真实运行；中文输入、剪贴板候选及旧窗口越界拖动本期延期，不能标为已修复。音频不在新路线MVP。

用户已接受安装自有APK、屏幕共享授权、无障碍服务及USB网络共享；实际安装与系统操作仍需总管协调。今晚仅保存阶段快照，不继续开发或测试，不据提交推送宣称验收通过。

## 旧ADB路径需求与历史范围

- 当前测试手机：一加 10 Pro（NE2210），ADB 读取 Android 13；替换原计划的一加 Ace 6T。
- 接受开启 USB 调试及首次手机授权；个人或团队内部使用。
- 第一版：单设备投屏、键鼠反控、设备状态、配置、停止会话、日志。
- 投屏使用独立窗口；声音默认关闭；不开发手机常驻 App。
- Windows 版本、实际设备兼容性、中文输入效果待验证。

## 项目组织

本总管对话负责接口、范围、集成和验收；开发子对话分别负责核心与界面。所有对话使用同一目录，不使用独立工作树，因此必须遵守文件所有权。

详见 [开发方案](docs/development-plan.md) 和 [模块接口](docs/contracts.md)。

## 开源参考

- https://github.com/Genymobile/scrcpy — 首选运行核心；已阅读开发文档和 server/controller/decoder 部分源码，未实机验证。
- https://github.com/barry-ran/QtScrcpy — Qt 客户端结构参考。
- https://github.com/viarotel-org/escrcpy — 图形化设备管理参考。
- https://github.com/DeviceFarmer/minicap 与 minitouch — 补充研究。

运行依赖及使用说明由总管在集成验收后补齐；当前不表示软件已可用。
