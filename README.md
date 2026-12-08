# CE-Connection

面向 Windows 的 Android USB 投屏管理工具。Python + PySide6 图形界面，调用官方 scrcpy，在独立窗口中显示手机画面并提供键鼠反控。

## 已确认需求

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
